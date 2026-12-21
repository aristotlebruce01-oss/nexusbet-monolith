"""Internal simulated sports feed. No external sports provider."""
import asyncio
import hashlib
import secrets
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Literal
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response
from pydantic import BaseModel, Field, field_validator
from pymongo import ReturnDocument
from app.routers.nexusbet import db, require_admin

router = APIRouter(prefix="/api/v1", tags=["Internal sports"])
Sport = Literal["football", "basketball"]
Status = Literal["upcoming", "live", "halftime", "finished"]
Scope = Literal["sports:read"]

def now():
    return datetime.now(timezone.utc)

def uid():
    return uuid.uuid4().hex

class KeyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    scopes: list[Scope] = Field(default_factory=lambda: ["sports:read"], min_length=1)
    requests_per_minute: int = Field(default=120, ge=1, le=10000)

class Team(BaseModel):
    id: str = Field(default_factory=uid)
    name: str = Field(min_length=1, max_length=100)
    logo: str = ""

class League(BaseModel):
    id: str = Field(default_factory=uid)
    name: str
    sport: Sport

class Match(BaseModel):
    id: str = Field(default_factory=uid)
    sport: Sport
    league_id: str
    home_id: str
    away_id: str
    kickoff_at: datetime
    status: Status = "upcoming"
    clock_seconds: int = Field(default=0, ge=0)
    home_score: int = Field(default=0, ge=0)
    away_score: int = Field(default=0, ge=0)
    events: list[dict] = Field(default_factory=list)
    stats: dict = Field(default_factory=dict)
    odds: dict = Field(default_factory=dict)
    simulation: bool = False

    @field_validator("kickoff_at")
    @classmethod
    def utc_kickoff(cls, value):
        if value.tzinfo is None:
            raise ValueError("kickoff_at must include a timezone")
        return value.astimezone(timezone.utc)

class Odds(BaseModel):
    odds: dict

class Logo(BaseModel):
    logo: str

def clean(doc):
    return {k:v for k,v in doc.items() if k != "_id"}

async def indexes():
    for collection in ("sports_teams", "sports_leagues", "sports_matches"):
        await db[collection].create_index("id", unique=True)
    await db.sports_matches.create_index([("status",1),("sport",1),("kickoff_at",1)])
    await db.sports_matches.create_index("league_id")
    await db.api_keys.create_index("id", unique=True)
    await db.api_keys.create_index("key_hash", unique=True)
    await db.sports_key_windows.create_index("expires_at", expireAfterSeconds=0)

async def key_auth(x_api_key: str | None = Header(default=None)):
    if not x_api_key:
        raise HTTPException(401, "X-API-Key required")
    digest = hashlib.sha256(x_api_key.encode()).hexdigest()
    key = await db.api_keys.find_one({"key_hash":digest,"status":"active"})
    if not key:
        raise HTTPException(401, "Invalid or revoked API key")
    if "sports:read" not in key["scopes"]:
        raise HTTPException(403, "Insufficient scope")
    minute = int(time.time()) // 60
    window = f"{key['id']}:{minute}"
    counter = await db.sports_key_windows.find_one_and_update(
        {"_id":window}, {"$inc":{"count":1},"$setOnInsert":{"expires_at":now()+timedelta(minutes=2)}},
        upsert=True, return_document=ReturnDocument.AFTER)
    if counter["count"] > key["requests_per_minute"]:
        raise HTTPException(429, "Rate limit exceeded", headers={"Retry-After":str(60-int(time.time())%60)})
    result = await db.api_keys.update_one({"id":key["id"],"status":"active"},
        {"$inc":{"usage_count":1},"$set":{"last_used_at":now()}})
    if not result.matched_count:
        raise HTTPException(401, "Key revoked")
    return key

@router.post("/sports-api/keys", status_code=201)
async def create_key(body: KeyCreate, admin=Depends(require_admin)):
    raw = "nxsp_" + secrets.token_urlsafe(32)
    doc = {"id":uid(), **body.model_dump(), "key_hash":hashlib.sha256(raw.encode()).hexdigest(),
           "status":"active","created_at":now(),"created_by":str(admin["_id"]),"usage_count":0}
    await db.api_keys.insert_one(doc)
    return {"id":doc["id"],"key":raw,"message":"Copy now; the key is shown only once."}

@router.get("/sports-api/keys")
async def list_keys(admin=Depends(require_admin)):
    return [clean(d) async for d in db.api_keys.find({}, {"key_hash":0})]

@router.delete("/sports-api/keys/{key_id}")
async def revoke_key(key_id: str, admin=Depends(require_admin)):
    r = await db.api_keys.update_one({"id":key_id},{"$set":{"status":"revoked","revoked_at":now()}})
    if not r.matched_count:
        raise HTTPException(404, "Key not found")
    return {"status":"revoked"}

async def match_detail(match_id):
    m = await db.sports_matches.find_one({"id":match_id})
    if not m:
        raise HTTPException(404, "Match not found")
    m = clean(m)
    for side in ("home","away"):
        team = await db.sports_teams.find_one({"id":m[side+"_id"]})
        m[side] = clean(team) if team else {"id":m[side+"_id"],"name":"Unknown","logo":""}
    league = await db.sports_leagues.find_one({"id":m["league_id"]})
    m["league"] = clean(league) if league else None
    return m

@router.get("/matches/live")
async def live(sport: Sport | None = None, league: str | None = None, key=Depends(key_auth)):
    q = {"status":{"$in":["live","halftime"]}}
    if sport: q["sport"] = sport
    if league: q["league_id"] = league
    return [await match_detail(d["id"]) async for d in db.sports_matches.find(q).sort("kickoff_at",1).limit(200)]

@router.get("/matches/upcoming")
async def upcoming(sport: Sport | None = None, league: str | None = None, date: str | None = None, key=Depends(key_auth)):
    q = {"status":"upcoming"}
    if sport: q["sport"] = sport
    if league: q["league_id"] = league
    if date:
        try:
            start = datetime.strptime(date,"%Y-%m-%d").replace(tzinfo=timezone.utc)
        except ValueError:
            raise HTTPException(422,"Use YYYY-MM-DD (UTC)")
        q["kickoff_at"] = {"$gte":start,"$lt":start+timedelta(days=1)}
    return [await match_detail(d["id"]) async for d in db.sports_matches.find(q).sort("kickoff_at",1).limit(200)]

@router.get("/matches/{match_id}/odds")
async def odds(match_id: str, key=Depends(key_auth)):
    m = await match_detail(match_id)
    return {"match_id":match_id,"status":m["status"],"locked":m["status"] in ("halftime","finished"),"odds":m["odds"]}

@router.get("/matches/{match_id}")
async def details(match_id: str, key=Depends(key_auth)):
    return await match_detail(match_id)

@router.get("/teams/{team_id}/logo")
async def logo(team_id: str, key=Depends(key_auth)):
    t = await db.sports_teams.find_one({"id":team_id})
    if not t: raise HTTPException(404,"Team not found")
    return {"team_id":team_id,"logo":t.get("logo") or "/api/v1/sports-logo-fallback.svg"}

@router.get("/sports-logo-fallback.svg")
async def fallback():
    return Response('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><path fill="#64748b" d="M32 3 57 12v19c0 14-12 24-25 30C19 55 7 45 7 31V12z"/><circle cx="32" cy="30" r="12" fill="white"/></svg>',media_type="image/svg+xml")

@router.put("/sports-admin/teams")
async def save_team(body: Team, admin=Depends(require_admin)):
    await db.sports_teams.update_one({"id":body.id},{"$set":body.model_dump()},upsert=True)
    return body

@router.put("/sports-admin/leagues")
async def save_league(body: League, admin=Depends(require_admin)):
    await db.sports_leagues.update_one({"id":body.id},{"$set":body.model_dump()},upsert=True)
    return body

@router.put("/sports-admin/matches")
async def save_match(body: Match, admin=Depends(require_admin)):
    league = await db.sports_leagues.find_one({"id":body.league_id,"sport":body.sport})
    teams = await db.sports_teams.count_documents({"id":{"$in":[body.home_id,body.away_id]}})
    if not league or teams != 2: raise HTTPException(422,"Valid league and two distinct teams required")
    await db.sports_matches.update_one({"id":body.id},{"$set":body.model_dump()},upsert=True)
    return body

@router.put("/sports-admin/matches/{match_id}/odds")
async def override_odds(match_id: str, body: Odds, admin=Depends(require_admin)):
    r = await db.sports_matches.update_one({"id":match_id},{"$set":{"odds":body.odds,"simulation":False}})
    if not r.matched_count: raise HTTPException(404,"Match not found")
    return {"status":"updated","simulation":False}

@router.put("/sports-admin/teams/{team_id}/logo")
async def override_logo(team_id: str, body: Logo, admin=Depends(require_admin)):
    r = await db.sports_teams.update_one({"id":team_id},{"$set":{"logo":body.logo}})
    if not r.matched_count: raise HTTPException(404,"Team not found")
    return {"status":"updated"}

def simulated_update(m, current):
    elapsed = max(0, int((current - m["kickoff_at"].replace(tzinfo=timezone.utc)).total_seconds()))
    half = 45*60 if m["sport"] == "football" else 24*60
    total = half*2
    if elapsed < half:
        status, clock = "live", elapsed
    elif elapsed < half+900:
        status, clock = "halftime", half
    elif elapsed < total+900:
        status, clock = "live", elapsed-900
    else:
        status, clock = "finished", total
    update = {"status":status,"clock_seconds":clock,
              "halftime_remaining_seconds":max(0, half+900-elapsed) if status=="halftime" else 0}
    events = list(m.get("events", []))
    scores = [m.get("home_score",0),m.get("away_score",0)]
    old = m.get("clock_seconds",0)
    # Deterministic minute-based events; replaying a tick produces the same result.
    for minute in range(old//60+1, clock//60+1):
        digest = hashlib.sha256(f"{m['id']}:{minute}".encode()).digest()
        side = digest[1] % 2
        kind = None
        if m["sport"] == "football":
            if digest[0] < 24: kind = "goal"; scores[side] += 1
            elif digest[0] < 48: kind = "yellow_card"
        elif digest[0] < 190:
            kind = "basket"; scores[side] += 2 if digest[2]%3 else 3
        if kind:
            events.append({"minute":minute,"type":kind,"team_id":m["home_id"] if side==0 else m["away_id"]})
    update.update(home_score=scores[0],away_score=scores[1],events=events[-300:])
    stats = dict(m.get("stats", {}))
    for side, team in (("home", m["home_id"]), ("away", m["away_id"])):
        stats[side] = {"score":scores[0 if side=="home" else 1],
                       "goals" if m["sport"]=="football" else "points":scores[0 if side=="home" else 1],
                       "yellow_cards":sum(e.get("type")=="yellow_card" and e.get("team_id")==team for e in events)}
    update["stats"] = stats
    if status == "live":
        diff = scores[0]-scores[1]
        # Illustrative decimal prices, not calibrated betting probabilities.
        if m["sport"] == "football":
            home = max(1.12,min(8.0,2.4-diff*0.22))
            away = max(1.12,min(8.0,2.9+diff*0.22))
            update["odds"] = {"1X2":{"home":round(home,2),"draw":3.2,"away":round(away,2)}}
        else:
            update["odds"] = {"moneyline":{"home":round(max(1.1,min(5,1.9-diff*.025)),2),
                                           "away":round(max(1.1,min(5,1.9+diff*.025)),2)}}
    return update

async def tick():
    current = now()
    async for m in db.sports_matches.find({"simulation":True,"status":{"$in":["upcoming","live","halftime"]}}):
        kickoff = m["kickoff_at"].replace(tzinfo=timezone.utc)
        if kickoff > current: continue
        update = simulated_update(m,current)
        # Compare-and-swap prevents duplicate events across multiple workers.
        await db.sports_matches.update_one(
            {"_id":m["_id"],"simulation":True,"status":m["status"],"clock_seconds":m.get("clock_seconds",0)},
            {"$set":update})

async def scheduler():
    import logging
    while True:
        try:
            await tick()
        except asyncio.CancelledError:
            raise
        except Exception:
            logging.getLogger(__name__).exception("Internal sports tick failed")
        await asyncio.sleep(5)

# Public, read-only projection for the browser. The browser never receives a
# privileged API key. This is deliberately a simulated, non-wagerable feed.
def browser_match(m):
    odds = m.get('odds') or {}
    prices = odds.get('1X2') or odds.get('moneyline') or {}
    home, away, league = m.get('home') or {}, m.get('away') or {}, m.get('league') or {}
    return {
        'id': m['id'], 'sport': m['sport'].capitalize(), 'league': league.get('name', ''),
        'home': home.get('name', 'Unknown'), 'away': away.get('name', 'Unknown'),
        'home_logo_url': home.get('logo') or None, 'away_logo_url': away.get('logo') or None,
        'status': 'open' if m['status'] == 'upcoming' else m['status'],
        'kickoff_at': m['kickoff_at'], 'minute': m.get('clock_seconds', 0)//60,
        'clock_seconds': m.get('clock_seconds', 0), 'halftime_remaining_seconds': m.get('halftime_remaining_seconds', 0),
        'score': {'home': m.get('home_score', 0), 'away': m.get('away_score', 0)},
        'odds': {k: prices.get(k) for k in ('home', 'draw', 'away')},
        'events': m.get('events', []), 'stats': m.get('stats', {}),
        'simulated': True, 'wagering_enabled': False,
    }

@router.get('/sports-feed')
async def browser_feed():
    # Only the explicitly public projection is exposed, never key/admin data.
    docs = await db.sports_matches.find({'status': {'$in': ['upcoming','live','halftime']}}).sort('kickoff_at', 1).limit(200).to_list(200)
    team_ids = {m[k] for m in docs for k in ('home_id','away_id')}
    league_ids = {m['league_id'] for m in docs}
    teams = {t['id']: clean(t) async for t in db.sports_teams.find({'id': {'$in': list(team_ids)}})}
    leagues = {l['id']: clean(l) async for l in db.sports_leagues.find({'id': {'$in': list(league_ids)}})}
    return [browser_match({**m, 'home': teams.get(m['home_id']), 'away': teams.get(m['away_id']), 'league': leagues.get(m['league_id'])}) for m in docs]
