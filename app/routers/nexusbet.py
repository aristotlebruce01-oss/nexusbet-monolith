from fastapi import APIRouter, Depends, HTTPException, status
# ... bring over any other necessary imports from server.py (models, schemas, db sessions)

router = APIRouter(
        tags=["NexusBet"]
)

from dotenv import load_dotenv
from pathlib import Path

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

import os
import uuid
import random
import asyncio
import logging
import json
import math
import csv
import requests
import hmac
import hashlib
import io
import re
import base64
from urllib.parse import quote
from datetime import datetime, timezone, timedelta
from typing import List, Optional, Literal, Any

import bcrypt
import jwt
from bson import ObjectId
from pymongo import UpdateOne, ReturnDocument
from fastapi import FastAPI, APIRouter, HTTPException, Request, Depends, Security, UploadFile, File
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.responses import JSONResponse, Response
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
from pydantic import BaseModel, Field, EmailStr

# ------------------------------------------------------------------ setup
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

JWT_ALGORITHM = "HS256"
STARTING_BALANCE = 0.0
STAFF_STARTING_DEMO_BALANCE = 1000.0
REFERRAL_COMMISSION_RATE = 0.70
# The 70% referral commission is earned only by Sub-Admins. Admin and
# Super Admin accounts may have referral codes for onboarding, but they do not
# receive referral commission.

LEAGUE_CATALOG = {
    "premier-league": {
        "name": "Premier League", "country": "England", "season": "2026/27",
        "provider_leagues": ["English Premier League", "Premier League"],
        "teams": [
            "Arsenal", "Aston Villa", "AFC Bournemouth", "Brentford", "Brighton & Hove Albion", "Chelsea",
            "Coventry City", "Crystal Palace", "Everton", "Fulham", "Hull City", "Ipswich Town", "Leeds United",
            "Liverpool", "Manchester City", "Manchester United", "Newcastle United", "Nottingham Forest", "Sunderland", "Tottenham Hotspur"
        ]
    },
    "laliga": {
        "name": "LaLiga", "country": "Spain", "season": "2026/27",
        "provider_leagues": ["Spanish La Liga", "La Liga"],
        "teams": [
            "Athletic Club", "Atlético de Madrid", "CA Osasuna", "Celta", "Deportivo Alavés", "Elche CF", "FC Barcelona",
            "Getafe CF", "Levante UD", "Málaga CF", "R. Racing Club", "Rayo Vallecano", "RC Deportivo",
            "RCD Espanyol de Barcelona", "Real Betis", "Real Madrid", "Real Sociedad", "Sevilla FC", "Valencia CF", "Villarreal CF"
        ]
    },
    "bundesliga": {
        "name": "Bundesliga", "country": "Germany", "season": "2026/27",
        "provider_leagues": ["German Bundesliga", "Bundesliga"],
        "teams": [
            "FC Augsburg", "1. FC Union Berlin", "SV Werder Bremen", "Borussia Dortmund", "SV Elversberg", "Eintracht Frankfurt",
            "Sport-Club Freiburg", "Hamburger SV", "TSG Hoffenheim", "1. FC Köln", "RB Leipzig", "Bayer 04 Leverkusen",
            "1. FSV Mainz 05", "Borussia Mönchengladbach", "FC Bayern München", "SC Paderborn 07", "FC Schalke 04", "VfB Stuttgart"
        ]
    },
    "serie-a": {
        "name": "Serie A", "country": "Italy", "season": "2026/27",
        "provider_leagues": ["Italian Serie A", "Serie A"],
        "teams": [
            "AC Milan", "Atalanta", "Bologna", "Cagliari", "Como", "Fiorentina", "Frosinone", "Genoa", "Inter",
            "Juventus", "Lazio", "Lecce", "Monza", "Napoli", "Parma", "Roma", "Sassuolo", "Torino", "Udinese", "Venezia"
        ]
    },
    "ligue-1": {
        "name": "Ligue 1", "country": "France", "season": "2026/27",
        "provider_leagues": ["French Ligue 1", "Ligue 1"],
        "teams": [
            "Angers SCO", "AJ Auxerre", "Stade Brestois 29", "Havre AC", "Le Mans FC", "RC Lens", "FC Lorient", "LOSC",
            "Olympique Lyonnais", "Olympique de Marseille", "AS Monaco", "OGC Nice", "Paris FC", "Paris Saint-Germain",
            "Stade Rennais F.C.", "RC Strasbourg Alsace", "Toulouse FC", "ESTAC Troyes"
        ]
    },
    "liga-portugal": {
        "name": "Liga Portugal", "country": "Portugal", "season": "2026/27",
        "provider_leagues": ["Portuguese Primeira Liga", "Primeira Liga", "Liga Portugal"],
        "teams": [
            "Académico de Viseu", "Casa Pia", "CD Nacional da Madeira", "CD Santa Clara", "Estoril Praia", "Estrela Amadora",
            "FC Alverca", "FC Arouca", "FC Famalicão", "FC Porto", "Gil Vicente", "Marítimo", "Moreirense", "Rio Ave",
            "SC Braga", "SL Benfica", "Sporting CP", "Vitória SC"
        ]
    },
    "eredivisie": {
        "name": "Eredivisie", "country": "Netherlands", "season": "2026/27",
        "provider_leagues": ["Dutch Eredivisie", "Eredivisie"],
        "teams": [
            "ADO Den Haag", "Ajax", "AZ Alkmaar", "Excelsior", "FC Groningen", "FC Twente", "FC Utrecht", "Feyenoord",
            "Fortuna Sittard", "Go Ahead Eagles", "NEC Nijmegen", "PEC Zwolle", "PSV Eindhoven", "SC Cambuur", "SC Heerenveen",
            "Sparta Rotterdam", "Telstar", "Willem II"
        ]
    },
    "scottish-premiership": {
        "name": "Scottish Premiership", "country": "Scotland", "season": "2026/27",
        "provider_leagues": ["Scottish Premier League", "Scottish Premiership"],
        "teams": [
            "Aberdeen FC", "Celtic", "Dundee", "Dundee United", "Falkirk", "Heart of Midlothian (Hearts)",
            "Hibernian", "Kilmarnock FC", "Motherwell", "Rangers", "St Johnstone", "St Mirren"
        ]
    },
    "super-lig": {
        "name": "Süper Lig", "country": "Turkey", "season": "2026/27",
        "provider_leagues": ["Turkish Super Lig", "Turkish Super League", "Super Lig"],
        "teams": [
            "Alanyaspor", "Amed SK", "Başakşehir", "Beşiktaş", "Çaykur Rizespor", "Çorum FK", "Erzurumspor FK", "Eyüpspor",
            "Fenerbahçe", "Galatasaray", "Gaziantep FK", "Gençlerbirliği", "Göztepe Izmir", "Kasımpaşa", "Kocaelispor",
            "Konyaspor", "Samsunspor", "Trabzonspor"
        ]
    },
    "super-league-greece": {
        "name": "Super League Greece", "country": "Greece", "season": "2026/27",
        "provider_leagues": ["Greek Super League", "Super League Greece"],
        "teams": [
            "A.E Kifisia", "AEK Athens", "Aris Thessaloniki", "Asteras Tripolis", "Atromitos", "Iraklis", "Kalamata", "Levadiakos",
            "OFI Crete", "Olympiacos", "Panathinaikos", "Panetolikos", "PAOK", "Volos NPS"
        ]
    },
    "belgian-pro-league": {
        "name": "Belgian Pro League", "country": "Belgium", "season": "2026/27",
        "provider_leagues": ["Belgian Pro League", "Belgian First Division A", "Jupiler Pro League"],
        "teams": [
            "Cercle Brugge", "Club Brugge", "KAA Gent", "KRC Genk", "KV Kortrijk", "KV Mechelen", "KVC Westerlo", "Lommel SK",
            "OH Leuven", "RAAL La Louviere", "Royal Antwerp", "RSC Anderlecht", "Sint-Truiden", "SK Beveren",
            "Sporting Charleroi", "Standard Liège", "Union Saint-Gilloise", "Zulte Waregem"
        ]
    }
}

TEAM_ALIASES = {
    "brighton & hove albion": ["Brighton & Hove Albion", "Brighton"],
    "afc bournemouth": ["AFC Bournemouth", "Bournemouth"],
    "atletico de madrid": ["Atlético de Madrid", "Atletico Madrid"],
    "deportivo alaves": ["Deportivo Alavés", "Alaves"],
    "r. racing club": ["R. Racing Club", "Racing Santander", "Racing Club"],
    "rc deportivo": ["RC Deportivo", "Deportivo La Coruna", "Deportivo"],
    "rcd espanyol de barcelona": ["RCD Espanyol de Barcelona", "Espanyol"],
    "celta": ["Celta", "Celta Vigo"],
    "stade rennais f.c.": ["Stade Rennais F.C.", "Stade Rennais", "Rennes"],
    "stade brestois 29": ["Stade Brestois 29", "Brest"],
    "havre ac": ["Havre AC", "Le Havre"],
    "losc": ["LOSC", "Lille"],
    "paris saint-germain": ["Paris Saint-Germain", "Paris SG", "PSG"],
    "olympique lyonnais": ["Olympique Lyonnais", "Lyon"],
    "olympique de marseille": ["Olympique de Marseille", "Marseille"],
    "fc bayern münchen": ["FC Bayern München", "Bayern Munich"],
    "bayer 04 leverkusen": ["Bayer 04 Leverkusen", "Bayer Leverkusen"],
    "1. fc köln": ["1. FC Köln", "FC Cologne", "Cologne"],
    "1. fsv mainz 05": ["1. FSV Mainz 05", "Mainz"],
    "1. fc union berlin": ["1. FC Union Berlin", "Union Berlin"],
    "sv werder bremen": ["SV Werder Bremen", "Werder Bremen"],
    "sport-club freiburg": ["Sport-Club Freiburg", "SC Freiburg", "Freiburg"],
    "sc paderborn 07": ["SC Paderborn 07", "Paderborn"],
    "fc schalke 04": ["FC Schalke 04", "Schalke 04", "Schalke"],
    "sv elversberg": ["SV Elversberg", "Elversberg"],
    "hamburger sv": ["Hamburger SV", "Hamburg"],
    "tsg hoffenheim": ["TSG Hoffenheim", "Hoffenheim"],
    "heart of midlothian hearts": ["Heart of Midlothian", "Hearts"],
    "sporting charleroi": ["Sporting Charleroi", "Charleroi"],
    "raal la louviere": ["RAAL La Louvière", "RAAL La Louviere"],
    "a e kifisia": ["A.E Kifisia", "Kifisia"],
    "aek athens": ["AEK Athens", "AEK"],
    "aris thessaloniki": ["Aris", "Aris Thessaloniki"],
    "ofi crete": ["OFI", "OFI Crete"],
    "volos nps": ["Volos", "Volos NPS"],
    "panetolikos": ["Panetolikos"],
    "amed sk": ["Amed SK", "Amedspor"],
    "goztepe izmir": ["Göztepe", "Goztepe"],
    "st johnstone": ["St Johnstone"],
    "aberdeen fc": ["Aberdeen", "Aberdeen FC"],
    "kilmarnock fc": ["Kilmarnock", "Kilmarnock FC"],
    "fc alverca": ["FC Alverca", "Alverca"],
    "fc famalicao": ["FC Famalicão", "Famalicao"],
    "vitoria sc": ["Vitória SC", "Vitoria Guimaraes", "Vitoria SC"],
}

def _team_key(value: str) -> str:
    import unicodedata
    value = unicodedata.normalize("NFKD", str(value or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", value).strip()

async def sync_league_catalog():
    """Sync current club crests from TheSportsDB into MongoDB.

    The official league sites are the authority for the 2026/27 membership and
    display names above. TheSportsDB is used only as the football-data source
    for provider team IDs and current crest URLs.
    """
    for slug, league in LEAGUE_CATALOG.items():
        try:
            url = "https://www.thesportsdb.com/api/v1/json/3/search_all_teams.php"
            provider_teams = []
            for provider_league in league.get("provider_leagues", []):
                try:
                    response = await asyncio.to_thread(requests.get, url, params={"l": provider_league}, timeout=12)
                    response.raise_for_status()
                    payload = response.json() or {}
                    if payload.get("teams"):
                        provider_teams = payload.get("teams") or []
                        break
                except Exception:
                    continue
            by_key = {_team_key(t.get("strTeam")): t for t in provider_teams if t.get("strTeam")}
            for name in league["teams"]:
                candidates = [name] + TEAM_ALIASES.get(_team_key(name), [])
                found = next((by_key.get(_team_key(c)) for c in candidates if by_key.get(_team_key(c))), None)
                if not found:
                    logger.warning("No TheSportsDB crest match for %s / %s", league["name"], name)
                    continue
                doc = {
                    "league_slug": slug, "league": league["name"], "country": league["country"], "season": league["season"],
                    "name": name, "provider": "TheSportsDB", "provider_team_id": found.get("idTeam"),
                    "api_football_id": found.get("idAPIfootball"), "logo_url": found.get("strBadge"),
                    "updated_at": datetime.now(timezone.utc).isoformat()
                }
                await db.teams.update_one({"league_slug": slug, "name": name, "season": league["season"]}, {"$set": doc}, upsert=True)
            await db.leagues.update_one({"slug": slug}, {"$set": {"slug": slug, "name": league["name"], "country": league["country"], "season": league["season"], "team_count": len(league["teams"]), "updated_at": datetime.now(timezone.utc).isoformat()}}, upsert=True)
        except Exception as exc:
            logger.warning("League crest sync failed for %s: %s", league["name"], exc)

async def team_asset(name: str, league: Optional[str] = None) -> dict:
    query = {"name": name}
    if league:
        query["league"] = league
    doc = await db.teams.find_one(query)
    if not doc:
        doc = await db.teams.find_one({"name": name})
    return {"name": name, "logo_url": doc.get("logo_url") if doc else None, "team_id": doc.get("provider_team_id") if doc else None} 
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
STAFF_ROLES = {"super_admin", "admin", "sub_admin"}
MANAGER_ROLES = {"super_admin", "admin"}


def gen_code(n: int = 8) -> str:
    return "".join(random.choices(CODE_ALPHABET, k=n))


async def unique_code(collection, field: str, n: int = 8) -> str:
    for _ in range(25):
        code = gen_code(n)
        if not await collection.find_one({field: code}):
            return code
    return gen_code(n + 2)



@router.get("/odds")
def get_live_sports_odds():
    """Fetch real bookmaker odds for configured football, basketball and tennis feeds."""
    api_key = os.getenv("ODDS_API_KEY")
    if not api_key:
        raise HTTPException(status_code=503, detail="Sports odds provider is not configured (ODDS_API_KEY missing).")
    sport_keys = [x.strip() for x in os.getenv(
        "ODDS_SPORT_KEYS",
        "soccer_epl,soccer_uefa_champs_league,basketball_nba,tennis_atp_french_open"
    ).split(",") if x.strip()]
    payload_events = []
    successful_feeds = 0
    failures = []
    for sport_key in sport_keys[:8]:
        try:
            response = requests.get(
                f"https://api.the-odds-api.com/v4/sports/{sport_key}/odds",
                params={"apiKey": api_key, "regions": os.getenv("ODDS_REGIONS", "uk,us,au"),
                        "markets": "h2h", "oddsFormat": "decimal", "dateFormat": "iso"},
                timeout=15,
            )
            if response.status_code == 404:
                continue
            response.raise_for_status()
            payload = response.json()
            if isinstance(payload, list):
                successful_feeds += 1
                payload_events.extend(payload)
        except requests.RequestException as exc:
            logging.warning("Odds provider request failed for %s: %s", sport_key, exc)
            failures.append(sport_key)
        except ValueError:
            failures.append(sport_key)
    if successful_feeds == 0:
        detail = "Unable to fetch odds from the configured sports feeds."
        if failures:
            detail = "The configured odds provider feeds are unavailable. Check ODDS_API_KEY and ODDS_SPORT_KEYS."
        raise HTTPException(status_code=502, detail=detail)

    matches = []
    seen_ids = set()
    for event in payload_events:
        event_id = event.get("id")
        if not event_id or event_id in seen_ids:
            continue
        seen_ids.add(event_id)
        bookmakers = []
        for bookmaker in event.get("bookmakers", []) or []:
            markets = []
            for market in bookmaker.get("markets", []) or []:
                if market.get("key") != "h2h":
                    continue
                outcomes = [{"name": str(o.get("name", "")), "price": o.get("price")}
                            for o in (market.get("outcomes", []) or [])
                            if o.get("name") and isinstance(o.get("price"), (int, float))]
                if outcomes:
                    markets.append({"key": "h2h", "outcomes": outcomes, "last_update": market.get("last_update")})
            if markets:
                bookmakers.append({"key": bookmaker.get("key"), "title": bookmaker.get("title"),
                                   "last_update": bookmaker.get("last_update"), "markets": markets})
        matches.append({"id": event_id, "sport_key": event.get("sport_key"),
                        "sport_title": event.get("sport_title"), "commence_time": event.get("commence_time"),
                        "home_team": event.get("home_team"), "away_team": event.get("away_team"),
                        "bookmakers": bookmakers})
    return {"matches": matches, "count": len(matches), "source": "The Odds API"}


@router.get("/live-scores")
def get_live_sports_scores():
    """Fetch current score data from The Odds API for configured sport keys."""
    api_key = os.getenv("ODDS_API_KEY")
    if not api_key:
        raise HTTPException(status_code=503, detail="Live sports provider is not configured (ODDS_API_KEY missing).")
    sport_keys = [x.strip() for x in os.getenv(
        "ODDS_LIVE_SPORT_KEYS",
        "soccer_epl,soccer_uefa_champs_league,basketball_nba,tennis_atp_french_open"
    ).split(",") if x.strip()]
    live_matches = []
    failures = []
    for sport_key in sport_keys[:8]:
        try:
            response = requests.get(
                f"https://api.the-odds-api.com/v4/sports/{sport_key}/scores",
                params={"apiKey": api_key, "daysFrom": 1, "dateFormat": "iso"},
                timeout=12,
            )
            if response.status_code == 404:
                continue
            response.raise_for_status()
            payload = response.json()
            for event in payload if isinstance(payload, list) else []:
                scores = event.get("scores") or []
                # Provider scores are only treated as live when not marked completed.
                if event.get("completed") is True or not scores:
                    continue
                score_map = {str(item.get("name", "")): item.get("score") for item in scores}
                live_matches.append({
                    "id": event.get("id"), "sport_key": event.get("sport_key", sport_key),
                    "sport_title": event.get("sport_title", sport_key),
                    "home_team": event.get("home_team"), "away_team": event.get("away_team"),
                    "commence_time": event.get("commence_time"), "scores": scores,
                    "home_score": score_map.get(str(event.get("home_team", ""))),
                    "away_score": score_map.get(str(event.get("away_team", ""))),
                    "completed": bool(event.get("completed", False)),
                    "last_update": event.get("last_update"),
                })
        except requests.RequestException as exc:
            logging.warning("Live scores provider request failed for %s: %s", sport_key, exc)
            failures.append(sport_key)
        except ValueError:
            failures.append(sport_key)
    if failures and not live_matches and len(failures) == min(len(sport_keys), 8):
        raise HTTPException(status_code=502, detail="Unable to fetch live scores from the configured sports provider.")
    return {"matches": live_matches, "count": len(live_matches), "source": "The Odds API"}


bearer_scheme = HTTPBearer(auto_error=False)

# Demo wagering is enabled. All stakes use the platform's demo wallet balance;
# no external payment provider or real-money settlement is connected.


logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger("nexusbet")


# ------------------------------------------------------------------ auth utils
def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))


def get_jwt_secret() -> str:
    return os.environ["JWT_SECRET"]


def create_access_token(user_id: str, email: str) -> str:
    payload = {
        "sub": user_id,
        "email": email,
        "exp": datetime.now(timezone.utc) + timedelta(days=7),
        "type": "access",
    }
    return jwt.encode(payload, get_jwt_secret(), algorithm=JWT_ALGORITHM)


def public_user(doc: dict) -> dict:
    role = doc.get("role", "user")
    return {
        "id": str(doc["_id"]),
        "email": doc["email"],
        "phone": doc.get("phone", ""),
        "name": doc.get("name", ""),
        "role": role,
        "balance": round(doc.get("balance", 0.0), 2),
        "total_deposited": round(doc.get("total_deposited", 0.0), 2),
        "referral_code": doc.get("referral_code", ""),
        "commission_total": round(doc.get("commission_total", 0.0), 2) if role == "sub_admin" else 0.0,
        "demo_balance": round(doc.get("balance", 0.0), 2) if role in STAFF_ROLES else None,
        "permissions": doc.get("permissions", []),
    }


async def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Security(bearer_scheme),
) -> dict:
    token = request.cookies.get("access_token")
    if not token and credentials is not None:
        token = credentials.credentials
    if not token:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header[7:]
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    try:
        payload = jwt.decode(token, get_jwt_secret(), algorithms=[JWT_ALGORITHM])
        if payload.get("type") != "access":
            raise HTTPException(status_code=401, detail="Invalid token type")
        user = await db.users.find_one({"_id": ObjectId(payload["sub"])})
        if not user:
            raise HTTPException(status_code=401, detail="User not found")
        return user
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")


async def require_admin(user: dict = Depends(get_current_user)) -> dict:
    if user.get("role") not in MANAGER_ROLES:
        raise HTTPException(status_code=403, detail="Admin access required")
    return user


async def require_super_admin(user: dict = Depends(get_current_user)) -> dict:
    if user.get("role") != "super_admin":
        raise HTTPException(status_code=403, detail="Super Admin access required")
    return user


async def require_staff(user: dict = Depends(get_current_user)) -> dict:
    if user.get("role") not in STAFF_ROLES:
        raise HTTPException(status_code=403, detail="Staff access required")
    return user

ROLE_PERMISSIONS = {
    "user_management": {"users.view", "users.manage"},
    "sports_odds": {"events.view", "events.manage", "odds.manage"},
    "payments": {"transactions.view", "transactions.review"},
    "reports": {"reports.view", "transactions.view"},
    "promotions": {"promotions.manage"},
}
ALL_SUBADMIN_PERMISSIONS = sorted(set().union(*ROLE_PERMISSIONS.values()))

def default_subadmin_permissions():
    return []

def require_permission(permission: str = ""):
    async def dependency(user: dict = Depends(get_current_user)):
        if user.get("role") in MANAGER_ROLES:
            return user
        if user.get("role") != "sub_admin" or (permission and permission not in user.get("permissions", [])):
            raise HTTPException(status_code=403, detail=f"Permission required: {permission}")
        return user
    return dependency

DEFAULT_PAYMENT_METHODS = {
    "mtn": {"id": "mtn", "label": "MTN MoMo", "provider": "mtn", "active": True},
    "telecel": {"id": "telecel", "label": "Telecel Cash", "provider": "telecel", "active": True},
    "airteltigo": {"id": "airteltigo", "label": "AirtelTigo Money", "provider": "airteltigo", "active": True},
    "gmoney": {"id": "gmoney", "label": "G-Money", "provider": "gmoney", "active": True},
}

DEFAULT_SETTINGS = {
    "min_deposit": 30.0,
    "min_withdrawal": 1000.0,
    "first_deposit_bonus_cap": 100.0,
    "payment_methods": DEFAULT_PAYMENT_METHODS,
}


FIRST_DEPOSIT_BONUS_CAP = 100.0


async def get_settings() -> dict:
    doc = await db.settings.find_one({"_id": "global"})
    if not doc:
        return dict(DEFAULT_SETTINGS)

    # One-time migration: move the previous production defaults to GHS 30.
    # The marker prevents a future administrator choice of GHS 200 (or any
    # other value) from being overwritten on subsequent settings reads.
    # One-time migration: restore the first-deposit bonus cap to GHS 100.
    # Preserve any explicitly configured cap other than the old GHS 50 default.
    if not doc.get("first_deposit_bonus_migrated_to_100", False):
        try:
            stored_bonus_cap = float(doc.get("first_deposit_bonus_cap", 100.0))
            if stored_bonus_cap == 50.0:
                doc["first_deposit_bonus_cap"] = 100.0
                await db.settings.update_one(
                    {"_id": "global", "first_deposit_bonus_migrated_to_100": {"$ne": True}},
                    {"$set": {"first_deposit_bonus_cap": 100.0, "first_deposit_bonus_migrated_to_100": True}},
                )
            else:
                await db.settings.update_one(
                    {"_id": "global", "first_deposit_bonus_migrated_to_100": {"$ne": True}},
                    {"$set": {"first_deposit_bonus_migrated_to_100": True}},
                )
        except (TypeError, ValueError):
            await db.settings.update_one(
                {"_id": "global", "first_deposit_bonus_migrated_to_100": {"$ne": True}},
                {"$set": {"first_deposit_bonus_cap": 100.0, "first_deposit_bonus_migrated_to_100": True}},
            )
            doc["first_deposit_bonus_cap"] = 100.0

    if not doc.get("min_deposit_migrated_to_30", False):
        stored_minimum = doc.get("min_deposit", 200.0)
        try:
            if float(stored_minimum) in (1.0, 5.0, 200.0, 300.0):
                await db.settings.update_one(
                    {"_id": "global", "min_deposit_migrated_to_30": {"$ne": True}},
                    {"$set": {"min_deposit": 30.0, "min_deposit_migrated_to_30": True}},
                )
                doc["min_deposit"] = 30.0
            else:
                await db.settings.update_one(
                    {"_id": "global", "min_deposit_migrated_to_30": {"$ne": True}},
                    {"$set": {"min_deposit_migrated_to_30": True}},
                )
        except (TypeError, ValueError):
            await db.settings.update_one(
                {"_id": "global", "min_deposit_migrated_to_30": {"$ne": True}},
                {"$set": {"min_deposit_migrated_to_30": True}},
            )

    result = {k: doc.get(k, DEFAULT_SETTINGS[k]) for k in DEFAULT_SETTINGS}
    # Be defensive about legacy or malformed database values. A missing/None
    # payment_methods object (or a non-dict entry) must not break settings reads.
    stored_payment_methods = doc.get("payment_methods")
    if not isinstance(stored_payment_methods, dict):
        stored_payment_methods = {}
    result["payment_methods"] = {}
    for key, defaults in DEFAULT_PAYMENT_METHODS.items():
        stored_method = stored_payment_methods.get(key)
        if not isinstance(stored_method, dict):
            stored_method = {}
        result["payment_methods"][key] = {**defaults, **stored_method}
    return result


def public_payment_methods(settings: dict, include_inactive: bool = False) -> list:
    methods = []
    for key in ("mtn", "telecel", "airteltigo", "gmoney"):
        cfg = dict(settings["payment_methods"][key])
        if include_inactive or cfg.get("active", True):
            methods.append({"id": key, "label": cfg["label"], "active": bool(cfg.get("active", True))})
    return methods


def normalize_kickoff_utc(value: Optional[datetime]) -> Optional[str]:
    """Persist Admin-entered kickoff instants as UTC ISO timestamps."""
    if value is None:
        return None
    if value.tzinfo is None:
        # Naive API timestamps are treated as Ghana time (UTC+00:00 year-round).
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


# ------------------------------------------------------------------ models
class RegisterInput(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    email: EmailStr
    phone: str = Field(min_length=7, max_length=25)
    password: str = Field(min_length=6, max_length=128)
    confirm_password: str = Field(min_length=6, max_length=128)
    referral_code: str = Field(min_length=4, max_length=40)

class LoginInput(BaseModel):
    identifier: str = Field(min_length=3, max_length=120)
    password: str

class EventInput(BaseModel):
    sport: str = Field(min_length=2, max_length=40)
    league: str = Field(min_length=2, max_length=80)
    home: str = Field(min_length=1, max_length=80)
    away: str = Field(min_length=1, max_length=80)
    odds_home: float = Field(gt=1.0, le=1000)
    odds_draw: Optional[float] = Field(default=None, gt=1.0, le=1000)
    odds_away: float = Field(gt=1.0, le=1000)
    kickoff_at: datetime
    home_logo_url: Optional[str] = Field(default=None, max_length=2_800_000)
    away_logo_url: Optional[str] = Field(default=None, max_length=2_800_000)
    auto_score_enabled: bool = False
    target_home_score: int = Field(default=0, ge=0, le=10)
    target_away_score: int = Field(default=0, ge=0, le=10)

class EventControlInput(BaseModel):
    status: Optional[Literal["open", "live", "halftime", "paused", "finished", "cancelled"]] = None
    minute: Optional[int] = Field(default=None, ge=0, le=120)
    home_score: Optional[int] = Field(default=None, ge=0, le=99)
    away_score: Optional[int] = Field(default=None, ge=0, le=99)
    halftime_home_score: Optional[int] = Field(default=None, ge=0, le=99)
    halftime_away_score: Optional[int] = Field(default=None, ge=0, le=99)

class VirtualMatchInput(BaseModel):
    home: str = Field(min_length=1, max_length=80)
    away: str = Field(min_length=1, max_length=80)
    league: str = Field(default="Virtual Football", min_length=2, max_length=80)
    kickoff_at: Optional[datetime] = None
    status: Literal["scheduled", "live", "halftime", "finished", "paused", "cancelled"] = "scheduled"
    minute: int = Field(default=0, ge=0, le=94)
    home_score: int = Field(default=0, ge=0, le=99)
    away_score: int = Field(default=0, ge=0, le=99)
    odds_home: float = Field(default=2.0, gt=1.0, le=1000)
    odds_draw: float = Field(default=3.2, gt=1.0, le=1000)
    odds_away: float = Field(default=3.0, gt=1.0, le=1000)
    halftime_home_score: Optional[int] = Field(default=None, ge=0, le=99)
    halftime_away_score: Optional[int] = Field(default=None, ge=0, le=99)

class VirtualBulkInput(BaseModel):
    matches: List[VirtualMatchInput] = Field(min_length=1, max_length=5000)

class VirtualControlInput(BaseModel):
    status: Optional[Literal["scheduled", "live", "halftime", "finished", "paused", "cancelled"]] = None
    minute: Optional[int] = Field(default=None, ge=0, le=94)
    home_score: Optional[int] = Field(default=None, ge=0, le=99)
    away_score: Optional[int] = Field(default=None, ge=0, le=99)
    odds_home: Optional[float] = Field(default=None, gt=1.0, le=1000)
    odds_draw: Optional[float] = Field(default=None, gt=1.0, le=1000)
    odds_away: Optional[float] = Field(default=None, gt=1.0, le=1000)
    halftime_home_score: Optional[int] = Field(default=None, ge=0, le=99)
    halftime_away_score: Optional[int] = Field(default=None, ge=0, le=99)

class DepositInput(BaseModel):
    amount: float = Field(gt=0, le=1000000)
    # Optional network for direct mobile money charge; omitted for hosted checkout.
    method: Optional[Literal["mtn", "telecel", "airteltigo", "gmoney"]] = None
    phone_number: str = Field(min_length=7, max_length=25)
    customer_name: Optional[str] = Field(default=None, min_length=2, max_length=120)



class WithdrawInput(BaseModel):
    amount: float = Field(gt=0, le=1000000)
    method: Literal["mtn", "telecel", "airteltigo", "gmoney"] = "mtn"
    destination: str = Field(min_length=4, max_length=120)
    phone_number: str = Field(min_length=7, max_length=25)

class SettingsInput(BaseModel):
    min_deposit: Optional[float] = Field(default=None, ge=0.01, le=1000000)
    min_withdrawal: Optional[float] = Field(default=None, ge=0.01, le=1000000)

class RoleInput(BaseModel):
    role: str

class PermissionsInput(BaseModel):
    permissions: List[str] = Field(default_factory=list)

class StaffCreateInput(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    email: EmailStr
    phone: str = Field(default="", max_length=40)
    password: str = Field(min_length=6, max_length=128)
    role: Literal["admin", "sub_admin"]

class StaffUpdateInput(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=80)
    email: Optional[EmailStr] = None
    phone: Optional[str] = Field(default=None, max_length=40)
    password: Optional[str] = Field(default=None, min_length=6, max_length=128)

class DemoCreditInput(BaseModel):
    amount: float = Field(gt=0, le=1000000000)

class PayoutAccountsInput(BaseModel):
    mtn_name: str = Field(default="", max_length=100)
    mtn_number: str = Field(default="", max_length=30)
    telecel_name: str = Field(default="", max_length=100)
    telecel_number: str = Field(default="", max_length=30)
    bank_name: str = Field(default="", max_length=120)
    bank_account_name: str = Field(default="", max_length=120)
    bank_account_number: str = Field(default="", max_length=60)
    bank_branch: str = Field(default="", max_length=120)

class DepositCleanupInput(BaseModel):
    before: datetime

class BetInput(BaseModel):
    event_id: str = Field(min_length=1, max_length=100)
    market: Literal["match_result", "double_chance", "correct_score", "ht_draw_ft", "goals_over_under", "both_teams_score", "first_half_result", "team_goals", "odd_even", "win_either_half"] = "match_result"
    selection: str = Field(min_length=1, max_length=80)
    stake: float = Field(gt=0, le=100000)

class TicketSelection(BaseModel):
    event_id: str = Field(min_length=1, max_length=100)
    market: Literal["match_result", "double_chance", "correct_score", "ht_draw_ft", "goals_over_under", "both_teams_score", "first_half_result", "team_goals", "odd_even", "win_either_half"] = "match_result"
    selection: str = Field(min_length=1, max_length=80)

class TicketInput(BaseModel):
    selections: List[TicketSelection] = Field(min_length=1, max_length=30)
    stake: float = Field(default=0, ge=0, le=100000)

class TicketVerifyInput(BaseModel):
    identifier: str = Field(min_length=4, max_length=120)

class BetSettlementInput(BaseModel):
    result: Literal["home", "draw", "away", "void"]

# ------------------------------------------------------------------ virtual football
def virtual_minute(doc: dict) -> int:
    if doc.get("status") in ("finished", "cancelled"):
        return int(doc.get("minute", 94))
    if doc.get("status") in ("halftime", "paused"):
        return int(doc.get("minute", 45))
    if doc.get("status") != "live" or not doc.get("clock_started_at"):
        return int(doc.get("minute", 0))
    started = datetime.fromisoformat(doc["clock_started_at"])
    elapsed = max(0, int((datetime.now(timezone.utc) - started).total_seconds() // 60))
    base = int(doc.get("clock_base_minute", 0))
    if base < 45:
        first_half_elapsed = min(45, base + elapsed)
        if base + elapsed <= 45:
            return first_half_elapsed
        second_half_elapsed = base + elapsed - 45
        if second_half_elapsed <= 15:
            return 45
        return min(94, 46 + second_half_elapsed - 16)
    return min(94, base + elapsed)

def virtual_phase(doc: dict) -> str:
    if doc.get("status") != "live":
        return doc.get("status", "scheduled")
    if not doc.get("clock_started_at"):
        return "live"
    started = datetime.fromisoformat(doc["clock_started_at"])
    elapsed = max(0, int((datetime.now(timezone.utc) - started).total_seconds() // 60))
    base = int(doc.get("clock_base_minute", 0))
    total = base + elapsed
    if base < 45 and total > 45 and total <= 60:
        return "halftime"
    if virtual_minute(doc) >= 94:
        return "finished"
    return "live"

def virtual_public(doc: dict) -> dict:
    minute = virtual_minute(doc)
    status = doc.get("status", "scheduled")
    phase = virtual_phase(doc)
    return {"id": doc["id"], "home": doc["home"], "away": doc["away"], "league": doc.get("league", "Virtual Football"),
            "kickoff_at": doc.get("kickoff_at"), "status": status, "phase": phase, "minute": minute,
            "score": {"home": doc.get("home_score", 0), "away": doc.get("away_score", 0)},
            "halftime_score": {"home": doc.get("halftime_home_score"), "away": doc.get("halftime_away_score")},
            "result": doc.get("result"),
            "booking_code": doc.get("booking_code") or f"NBM-{doc['id'][:8].upper()}",
            "odds": {"home": round(doc.get("odds_home", 2), 2), "draw": round(doc.get("odds_draw", 3.2), 2), "away": round(doc.get("odds_away", 3), 2)}}

@router.get("/virtual-football/matches")
async def list_virtual_matches(status: Optional[str] = None, limit: int = 200, skip: int = 0):
    query = {"sport": "Virtual Football"}
    if status in {"scheduled", "live", "halftime", "finished", "paused", "cancelled"}: query["status"] = status
    docs = await db.events.find(query).sort("kickoff_at", 1).skip(max(0, skip)).limit(min(max(limit, 1), 1000)).to_list(min(max(limit, 1), 1000))
    # Finalize clock-driven matches as soon as the public feed reaches FT.
    for doc in docs:
        # Simulated virtual matches occasionally score while live. The next goal
        # timestamp is persisted so polling frequency cannot cause rapid scoring.
        if doc.get("status") == "live" and not doc.get("score_controlled", False):
            now_dt = datetime.now(timezone.utc)
            next_goal = doc.get("next_virtual_goal_at")
            try:
                due = bool(next_goal and datetime.fromisoformat(next_goal) <= now_dt)
            except (TypeError, ValueError):
                due = False
            if not next_goal:
                due = False
                await db.events.update_one({"id": doc["id"]}, {"$set": {"next_virtual_goal_at": (now_dt + timedelta(seconds=random.randint(18, 55))).isoformat()}})
            elif due and virtual_phase(doc) != "finished":
                # A small number of score events per match keeps the feed believable.
                home_score = int(doc.get("home_score", 0)); away_score = int(doc.get("away_score", 0))
                if random.random() < 0.72 and home_score + away_score < 7:
                    if random.random() < 0.5:
                        home_score += 1
                    else:
                        away_score += 1
                await db.events.update_one({"id": doc["id"], "status": "live"}, {"$set": {
                    "home_score": home_score, "away_score": away_score,
                    "next_virtual_goal_at": (now_dt + timedelta(seconds=random.randint(22, 70))).isoformat()
                }})
                doc["home_score"] = home_score; doc["away_score"] = away_score
                doc["next_virtual_goal_at"] = (now_dt + timedelta(seconds=30)).isoformat()
        if doc.get("status") == "live" and virtual_phase(doc) == "finished":
            home_score = int(doc.get("home_score", 0)); away_score = int(doc.get("away_score", 0))
            result = "home" if home_score > away_score else "away" if away_score > home_score else "draw"
            await db.events.update_one({"id": doc["id"], "status": "live"}, {"$set": {"status": "finished", "minute": 94, "result": result, "clock_started_at": None}})
            await settle_event_bets(doc["id"], result)
            await settle_ticket_event(doc["id"], result)
            doc = await db.events.find_one({"id": doc["id"]}) or doc
        elif doc.get("status") == "live" and virtual_phase(doc) == "halftime":
            # Keep the public phase accurate while preserving the live status.
            pass
    return [virtual_public(d) for d in docs]

@router.post("/admin/virtual-football/matches")
async def create_virtual_match(body: VirtualMatchInput, staff: dict = Depends(require_permission("events.manage"))):
    doc = body.model_dump()
    doc.update({"id": str(uuid.uuid4()), "sport": "Virtual Football", "kickoff_at": (body.kickoff_at or datetime.now(timezone.utc)).isoformat(),
                "clock_base_minute": body.minute, "clock_started_at": datetime.now(timezone.utc).isoformat() if body.status == "live" else None,
                "next_virtual_goal_at": (datetime.now(timezone.utc) + timedelta(seconds=random.randint(18, 55))).isoformat() if body.status == "live" else None, "created_at": datetime.now(timezone.utc).isoformat()})
    await db.events.insert_one(doc)
    return virtual_public(doc)

@router.post("/admin/virtual-football/bulk")
async def bulk_virtual_matches(body: VirtualBulkInput, staff: dict = Depends(require_permission("events.manage"))):
    now = datetime.now(timezone.utc).isoformat(); docs = []
    for item in body.matches:
        d = item.model_dump(); d.update({"id": str(uuid.uuid4()), "sport": "Virtual Football", "kickoff_at": (item.kickoff_at or datetime.now(timezone.utc)).isoformat(),
            "clock_base_minute": item.minute, "clock_started_at": now if item.status == "live" else None, "next_virtual_goal_at": (datetime.now(timezone.utc) + timedelta(seconds=random.randint(18, 55))).isoformat() if item.status == "live" else None, "created_at": now})
        docs.append(d)
    if docs: await db.events.insert_many(docs)
    return {"created": len(docs), "matches": [virtual_public(d) for d in docs]}

@router.post("/admin/virtual-football/bulk-csv")
async def bulk_virtual_csv(file: UploadFile = File(...), staff: dict = Depends(require_permission("events.manage"))):
    raw = await file.read()
    if len(raw) > 5 * 1024 * 1024: raise HTTPException(status_code=413, detail="CSV file is larger than 5MB")
    try: rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
    except Exception as exc: raise HTTPException(status_code=400, detail=f"Invalid CSV: {exc}")
    if not rows or len(rows) > 5000: raise HTTPException(status_code=400, detail="CSV must contain 1 to 5000 matches")
    matches = []
    for i, r in enumerate(rows, 2):
        try:
            matches.append(VirtualMatchInput(home=r["home"], away=r["away"], league=r.get("league") or "Virtual Football",
                kickoff_at=datetime.fromisoformat(r["kickoff_at"]) if r.get("kickoff_at") else None, status=r.get("status") or "scheduled",
                minute=int(r.get("minute") or 0), home_score=int(r.get("home_score") or 0), away_score=int(r.get("away_score") or 0),
                halftime_home_score=int(r["halftime_home_score"]) if r.get("halftime_home_score") not in (None, "") else None,
                halftime_away_score=int(r["halftime_away_score"]) if r.get("halftime_away_score") not in (None, "") else None,
                odds_home=float(r.get("odds_home") or 2), odds_draw=float(r.get("odds_draw") or 3.2), odds_away=float(r.get("odds_away") or 3)))
        except Exception as exc: raise HTTPException(status_code=400, detail=f"Invalid row {i}: {exc}")
    return await bulk_virtual_matches(VirtualBulkInput(matches=matches), staff)

@router.patch("/admin/virtual-football/matches/{match_id}")
async def control_virtual_match(match_id: str, body: VirtualControlInput, staff: dict = Depends(require_permission("events.manage"))):
    current = await db.events.find_one({"id": match_id, "sport": "Virtual Football"})
    if not current: raise HTTPException(status_code=404, detail="Virtual match not found")
    values = {k: v for k, v in body.model_dump(exclude_none=True).items()}
    # Once staff manually changes either score, stop the simulated goal generator
    # so all future score changes are under explicit Admin control.
    if "home_score" in values or "away_score" in values:
        values["score_controlled"] = True
    if values.get("status") == "live" and current.get("status") != "live":
        base_minute = int(values.get("minute", virtual_minute(current) if current.get("status") in ("paused", "halftime") else current.get("minute", 0)))
        values["minute"] = base_minute
        values["clock_started_at"] = datetime.now(timezone.utc).isoformat()
        values["clock_base_minute"] = base_minute
        values["next_virtual_goal_at"] = (datetime.now(timezone.utc) + timedelta(seconds=random.randint(18, 55))).isoformat()
    if values.get("status") in ("paused", "halftime", "finished", "cancelled"):
        values["minute"] = virtual_minute(current)
        values["clock_base_minute"] = values["minute"]
        values["clock_started_at"] = None
    await db.events.update_one({"id": match_id}, {"$set": values})
    updated = await db.events.find_one({"id": match_id})
    if values.get("status") == "finished":
        home_score = int(updated.get("home_score", 0)); away_score = int(updated.get("away_score", 0))
        result = "home" if home_score > away_score else "away" if away_score > home_score else "draw"
        await db.events.update_one({"id": match_id}, {"$set": {"result": result}})
        await settle_event_bets(match_id, result)
        updated = await db.events.find_one({"id": match_id})
    return virtual_public(updated)

# ------------------------------------------------------------------ demo wagering and settlement

def bet_public(doc: dict, event: Optional[dict] = None) -> dict:
    return {
        "id": doc["id"], "event_id": doc["event_id"], "user_id": doc["user_id"],
        "market": doc.get("market", "match_result"), "selection": doc["selection"], "stake": round(doc["stake"], 2),
        "odds": round(doc["odds"], 2), "potential_win": round(doc["potential_win"], 2),
        "status": doc["status"], "result": doc.get("result"),
        "payout": round(doc.get("payout", 0.0), 2), "created_at": doc["created_at"],
        "settled_at": doc.get("settled_at"), "reference": doc.get("reference"),
        "event": ({"id": event.get("id"), "home": event.get("home"), "away": event.get("away"),
                   "sport": event.get("sport"), "status": event.get("status"),
                   "minute": virtual_minute(event) if event.get("sport") == "Virtual Football" else None,
                   "score": {"home": event.get("home_score", 0), "away": event.get("away_score", 0)},
                   "halftime_score": {"home": event.get("halftime_home_score"), "away": event.get("halftime_away_score")},
                   "result": event.get("result")} if event else None),
    }


# Keep the backend Correct Score market aligned with the frontend 0-0 through 6-6 grid.
CORRECT_SCORE_OPTIONS = {f"{home}-{away}" for home in range(7) for away in range(7)}


def _correct_score_prices(event: dict) -> dict:
    """Price every displayed correct score consistently, with only one 250.00 ceiling."""
    lh, la = _goal_lambdas(event)
    margin = 1.08
    rows = []
    for home in range(7):
        for away in range(7):
            probability = _poisson(home, lh) * _poisson(away, la)
            raw_price = margin / max(probability, 1e-12)
            rows.append((home, away, raw_price))

    # When several very unlikely outcomes exceed the market ceiling, rank them
    # deterministically so only the rarest outcome receives exactly 250.00.
    capped = sorted(
        (row for row in rows if row[2] >= 250.0),
        key=lambda row: (-row[2], row[0], row[1]),
    )
    capped_prices = {
        f"{home}-{away}": round(250.0 - index * 0.01, 2)
        for index, (home, away, _raw) in enumerate(capped)
    }
    prices = {}
    for home, away, raw_price in rows:
        selection = f"{home}-{away}"
        prices[selection] = capped_prices.get(
            selection, round(max(2.8, raw_price), 2)
        )
    return prices
def _poisson(n: int, lam: float) -> float:
    import math
    return math.exp(-lam) * (lam ** n) / math.factorial(n)

def _goal_lambdas(event: dict):
    home = max(1.05, float(event.get("odds_home") or 1.9))
    away = max(1.05, float(event.get("odds_away") or 3.6))
    seed = sum(ord(c) for c in str(event.get("id") or f"{event.get('home')}-{event.get('away')}"))
    total = 2.45 + ((seed % 13) - 6) * 0.025
    strength = away / home
    lh = max(0.65, min(2.35, total * (0.5 + 0.5 * strength / (1 + strength))))
    return lh, max(0.45, total - lh)

def _fixture_market_price(event: dict, selection: str) -> float:
    import re
    lh, la = _goal_lambdas(event); margin = 1.08
    if selection in CORRECT_SCORE_OPTIONS:
        return _correct_score_prices(event)[selection]
    if selection.startswith(("over_", "under_")):
        line = float(selection.split("_")[1]); threshold = int(line)
        over = sum(_poisson(h,lh)*_poisson(a,la) for h in range(6) for a in range(6) if h+a > threshold)
        prob = over if selection.startswith("over_") else 1-over
        return round(max(1.12, min(9.0, margin/max(prob,0.02))), 2)
    if selection in {"yes", "no"}:
        both=(1-__import__("math").exp(-lh))*(1-__import__("math").exp(-la))
        return round(max(1.18,min(4.8,margin/max(both if selection=="yes" else 1-both,0.03))),2)
    if selection in {"win1","win2"}:
        seed=sum(ord(c) for c in str(event.get("id") or event.get("home","")))
        return round((6.1+(seed%17)*0.11) if selection=="win1" else (6.4+(seed%19)*0.10),2)
    if selection in {"home", "draw", "away"}:
        # First-half result prices use half of the full-match goal expectation.
        lh, la = _goal_lambdas(event)
        lh, la = lh * 0.48, la * 0.48
        probs = {"home": 0.0, "draw": 0.0, "away": 0.0}
        for h in range(6):
            for a in range(6):
                prob = _poisson(h, lh) * _poisson(a, la)
                probs["home" if h > a else "away" if a > h else "draw"] += prob
        return round(max(1.15, min(20, margin / max(probs[selection], 0.02))), 2)
    if selection in {"odd", "even"}:
        odd = 0.0
        for h in range(7):
            for a in range(7):
                if (h + a) % 2: odd += _poisson(h, lh) * _poisson(a, la)
        return round(max(1.5, min(3.5, margin / max(odd if selection == "odd" else 1-odd, 0.02))), 2)
    if re.fullmatch(r"(?:home|away)_(?:over|under)_\d+(?:\.\d+)?", selection):
        side, direction, raw_line = selection.split("_")
        line = float(raw_line); lam = lh if side == "home" else la
        over = sum(_poisson(g, lam) for g in range(7) if g > line)
        prob = over if direction == "over" else 1-over
        return round(max(1.12, min(9, margin / max(prob, 0.02))), 2)
    raise HTTPException(status_code=400, detail="Unsupported selection")

def selection_odds(event: dict, selection: str) -> float:
    sport = str(event.get("sport", "Football")).strip().lower()
    if selection not in {"home", "draw", "away"}:
        raise HTTPException(status_code=400, detail="Selection must be home, draw, or away")
    if sport in {"basketball", "tennis"} and selection == "draw":
        raise HTTPException(status_code=400, detail=f"Draw odds are not available for {sport.title()}; choose a winner.")
    defaults = {"home": 1.85, "draw": 3.40, "away": 3.75}
    raw = {"home": event.get("odds_home"), "draw": event.get("odds_draw"), "away": event.get("odds_away")}[selection]
    try:
        value = float(raw)
    except (TypeError, ValueError):
        if sport in {"basketball", "tennis"} and selection == "draw":
            raise HTTPException(status_code=400, detail="Draw odds are unavailable for this sport")
        value = defaults[selection]
    return value if value > 0 else defaults[selection]

def market_odds(event: dict, market: str, selection: str) -> float:
    if market == "match_result": return selection_odds(event, selection)
    if market == "double_chance":
        if selection not in {"dc_team_1", "dc_team_2", "1X", "X2"}:
            raise HTTPException(status_code=400, detail="Unsupported double chance selection")
        prices = [selection_odds(event, side) for side in ("home", "draw", "away")]
        implied = [1 / price for price in prices]
        total = sum(implied)
        probability = (implied[0] + implied[1]) / total if selection in {"dc_team_1", "1X"} else (implied[1] + implied[2]) / total
        return round(max(1.01, 1.04 / max(probability, 0.01)), 2)
    if market == "correct_score" and selection not in CORRECT_SCORE_OPTIONS:
        raise HTTPException(status_code=400, detail="Unsupported correct score selection")
    if market == "ht_draw_ft" and selection not in {"home","draw","away","win1","win2","ht_draw_ft_home","ht_draw_ft_draw","ht_draw_ft_away"}:
        raise HTTPException(status_code=400, detail="Unsupported half-time/full-time selection")
    if market == "first_half_result" and selection not in {"home", "draw", "away"}:
        raise HTTPException(status_code=400, detail="Unsupported first-half selection")
    if market == "team_goals" and not re.fullmatch(r"(?:home|away)_(?:over|under)_\d+(?:\.\d+)?", selection):
        raise HTTPException(status_code=400, detail="Unsupported team-goals selection")
    if market == "odd_even" and selection not in {"odd", "even"}:
        raise HTTPException(status_code=400, detail="Unsupported odd/even selection")
    if market == "win_either_half" and selection not in {"home", "away"}:
        raise HTTPException(status_code=400, detail="Unsupported win-either-half selection")
    if market in {"correct_score","goals_over_under","both_teams_score","ht_draw_ft","first_half_result","team_goals","odd_even","win_either_half"}:
        return _fixture_market_price(event, selection)
    raise HTTPException(status_code=400, detail="Unsupported betting market")

def selection_wins(bet: dict, event: dict, result: str) -> bool:
    market = bet.get("market", "match_result")
    selection = bet.get("selection")
    if market == "match_result":
        return selection == result
    if market == "double_chance":
        if selection in {"dc_team_1", "1X"}:
            return result in {"home", "draw"}
        if selection in {"dc_team_2", "X2"}:
            return result in {"away", "draw"}
        return False
    if market == "correct_score":
        final_score = f"{int(event.get('home_score', 0))}-{int(event.get('away_score', 0))}"
        return selection == final_score
    if market == "both_teams_score":
        both = int(event.get("home_score",0)) > 0 and int(event.get("away_score",0)) > 0
        return both if selection == "yes" else not both if selection == "no" else False
    if market == "goals_over_under":
        total = int(event.get("home_score",0)) + int(event.get("away_score",0))
        try: line = float(selection.split("_",1)[1])
        except (ValueError, IndexError): return False
        return total > line if selection.startswith("over_") else total < line if selection.startswith("under_") else False
    if market == "ht_draw_ft":
        ht_home = event.get("halftime_home_score")
        ht_away = event.get("halftime_away_score")
        if ht_home is None or ht_away is None or int(ht_home) != int(ht_away):
            return False
        return selection in {"home", "win1", "ht_draw_ft_home"} and result == "home" or selection in {"draw", "ht_draw_ft_draw"} and result == "draw" or selection in {"away", "win2", "ht_draw_ft_away"} and result == "away"
    if market == "first_half_result":
        h, a = event.get("halftime_home_score"), event.get("halftime_away_score")
        if h is None or a is None: return False
        actual = "home" if int(h) > int(a) else "away" if int(a) > int(h) else "draw"
        return selection == actual
    if market == "team_goals":
        side, direction, raw_line = selection.split("_")
        goals = int(event.get("home_score" if side == "home" else "away_score", 0) or 0)
        line = float(raw_line)
        return goals > line if direction == "over" else goals < line
    if market == "odd_even":
        total = int(event.get("home_score", 0) or 0) + int(event.get("away_score", 0) or 0)
        return ("odd" if total % 2 else "even") == selection
    if market == "win_either_half":
        ht_home, ht_away = event.get("halftime_home_score"), event.get("halftime_away_score")
        if ht_home is None or ht_away is None: return False
        ft_home, ft_away = int(event.get("home_score", 0) or 0), int(event.get("away_score", 0) or 0)
        ht_winner = "home" if int(ht_home) > int(ht_away) else "away" if int(ht_away) > int(ht_home) else None
        ft_winner = "home" if ft_home > ft_away else "away" if ft_away > ft_home else None
        return selection in {ht_winner, ft_winner}
    return False


async def settle_event_bets(event_id: str, result: str):
    """Settle open demo bets exactly once, even if settlement is triggered twice."""
    now = datetime.now(timezone.utc).isoformat()
    while True:
        bet = await db.bets.find_one_and_update(
            {"event_id": event_id, "status": "open"},
            {"$set": {"status": "settling", "settling_at": now}},
            return_document=ReturnDocument.AFTER,
        )
        if not bet:
            break
        if result == "void":
            payout = round(bet["stake"], 2)
            status = "void"
        elif selection_wins(bet, await db.events.find_one({"id": event_id}) or {}, result):
            payout = round(bet["potential_win"], 2)
            status = "won"
        else:
            payout = 0.0
            status = "lost"
        if payout:
            await db.users.update_one(
                {"_id": ObjectId(bet["user_id"])},
                {"$inc": {"balance": payout}},
            )
        await db.transactions.insert_one({
            "id": str(uuid.uuid4()),
            "reference": f"NB-SET-{bet['id'][:10].upper()}",
            "user_id": bet["user_id"],
            "type": "bet_settlement",
            "amount": payout,
            "method": "demo_wallet",
            "status": "completed",
            "bet_id": bet["id"],
            "created_at": now,
        })
        await db.bets.update_one(
            {"_id": bet["_id"], "status": "settling"},
            {"$set": {
                "status": status,
                "result": result,
                "payout": payout,
                "settled_at": now,
            }, "$unset": {"settling_at": ""}},
        )


@router.post("/bets")
async def place_demo_bet(body: BetInput, user: dict = Depends(get_current_user)):
    event = await db.events.find_one({"id": body.event_id})
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    is_virtual = event.get("sport") == "Virtual Football"
    if (is_virtual and event.get("status") not in ("scheduled", "live")) or (not is_virtual and event.get("status") not in ("open", "live")):
        raise HTTPException(status_code=400, detail="Betting is closed for this event")
    odds = market_odds(event, body.market, body.selection)
    stake = round(body.stake, 2)
    updated = await db.users.find_one_and_update(
        {"_id": user["_id"], "balance": {"$gte": stake}},
        {"$inc": {"balance": -stake}}, return_document=ReturnDocument.AFTER,
    )
    if not updated:
        raise HTTPException(status_code=400, detail="Insufficient demo wallet balance")
    now = datetime.now(timezone.utc).isoformat()
    bet = {"id": str(uuid.uuid4()), "reference": f"NB-B-{uuid.uuid4().hex[:10].upper()}",
           "user_id": str(user["_id"]), "event_id": body.event_id, "market": body.market, "selection": body.selection,
           "stake": stake, "odds": odds, "potential_win": round(stake * odds, 2),
           "status": "open", "created_at": now}
    try:
        await db.bets.insert_one(bet)
        await db.transactions.insert_one({"id": str(uuid.uuid4()), "reference": bet["reference"],
            "user_id": str(user["_id"]), "type": "bet_stake", "amount": stake,
            "method": "demo_wallet", "status": "completed", "bet_id": bet["id"], "created_at": now})
    except Exception:
        await db.users.update_one({"_id": user["_id"]}, {"$inc": {"balance": stake}})
        raise HTTPException(status_code=503, detail="Bet could not be recorded; stake restored")
    return {"bet": bet_public(bet, event), "balance": round(updated.get("balance", 0.0), 2), "demo": True}


@router.get("/bets")
async def list_demo_bets(user: dict = Depends(get_current_user)):
    docs = await db.bets.find({"user_id": str(user["_id"])}).sort("created_at", -1).to_list(200)
    result = []
    for d in docs:
        event = await db.events.find_one({"id": d["event_id"]})
        result.append(bet_public(d, event))
    return result


@router.patch("/admin/events/{event_id}/control")
async def control_event(event_id: str, body: EventControlInput, staff: dict = Depends(require_permission("events.manage"))):
    current = await db.events.find_one({"id": event_id, "sport": {"$ne": "Virtual Football"}})
    if not current:
        raise HTTPException(status_code=404, detail="Sports event not found")

    values = {k: v for k, v in body.model_dump(exclude_none=True).items()}
    requested_status = values.get("status")

    # An explicit staff score edit takes precedence over any optional simulated score plan.
    if "home_score" in values or "away_score" in values:
        values["auto_score_enabled"] = False
        values["auto_goal_schedule"] = []

    # Start Live always starts a fresh 95-minute real-time clock. Score changes
    # made by Admin before/while live are preserved.
    if requested_status == "live":
        now_utc = datetime.now(timezone.utc)
        # A newly scheduled fixture must never be manually started ahead of its
        # Admin-selected kickoff. If already due, anchor its clock to that exact
        # instant so a delayed request cannot shift the match's real-time clock.
        if current.get("status") in {"open", "scheduled"} and current.get("kickoff_at"):
            try:
                scheduled_kickoff = datetime.fromisoformat(str(current["kickoff_at"]).replace("Z", "+00:00"))
                if scheduled_kickoff.tzinfo is None:
                    scheduled_kickoff = scheduled_kickoff.replace(tzinfo=timezone.utc)
                scheduled_kickoff = scheduled_kickoff.astimezone(timezone.utc)
            except (TypeError, ValueError):
                raise HTTPException(status_code=409, detail="This fixture has an invalid kickoff time. Edit and save its scheduled time.")
            if now_utc < scheduled_kickoff:
                raise HTTPException(status_code=409, detail="This match will start automatically at its scheduled Ghana kickoff time.")
            start_anchor = scheduled_kickoff
        else:
            start_anchor = now_utc

        resume_minute = int(current.get("minute", 0) or 0) if current.get("status") == "paused" else 0
        half = 2 if resume_minute >= 45 or current.get("status") == "halftime" else 1
        values["minute"] = max(46, resume_minute) if half == 2 else max(0, resume_minute)
        values["clock_half"] = half
        values["clock_base_minute"] = values["minute"]
        values["clock_started_at"] = start_anchor.isoformat()
        values["started_at"] = start_anchor.isoformat()
        values.pop("result", None)

    if requested_status == "halftime":
        # Freeze the live clock and preserve the exact score at the HT whistle.
        ht_minute = live_event_minute(current)
        values["minute"] = ht_minute
        values["clock_base_minute"] = ht_minute
        values["clock_started_at"] = None
        values["halftime_home_score"] = int(current.get("home_score", 0) or 0)
        values["halftime_away_score"] = int(current.get("away_score", 0) or 0)
        values["halftime_started_at"] = datetime.now(timezone.utc).isoformat()

    if requested_status == "paused":
        values["minute"] = live_event_minute(current)
        values["clock_base_minute"] = values["minute"]
        values["clock_half"] = int(current.get("clock_half", 1) or 1)
        values["clock_started_at"] = None

    # Finish Match freezes the event at 94 minutes and settles every ticket
    # leg against the exact score currently stored on the event.
    if requested_status == "finished":
        home_score = int(values.get("home_score", current.get("home_score", 0)) or 0)
        away_score = int(values.get("away_score", current.get("away_score", 0)) or 0)
        values["home_score"] = home_score
        values["away_score"] = away_score
        values["minute"] = 95
        values["clock_base_minute"] = 95
        values["clock_started_at"] = None
        values["result"] = "home" if home_score > away_score else "away" if away_score > home_score else "draw"

    # Score-only updates keep the running clock. An explicit Admin minute override
    # resets the phase anchor to UTC now so the displayed clock remains stable.
    if requested_status is None and current.get("status") == "live":
        if "minute" in values:
            manual_minute = max(0, min(95, int(values["minute"])))
            previous_half = int(current.get("clock_half", 1) or 1)
            next_half = 2 if manual_minute >= 46 else 1
            values["minute"] = manual_minute
            values["clock_half"] = next_half
            values["clock_base_minute"] = manual_minute
            values["clock_started_at"] = datetime.now(timezone.utc).isoformat()
            if previous_half == 1 and next_half == 2:
                values["halftime_home_score"] = int(current.get("home_score", 0) or 0)
                values["halftime_away_score"] = int(current.get("away_score", 0) or 0)
        else:
            values.pop("minute", None)

    await db.events.update_one({"id": event_id}, {"$set": values})
    updated = await db.events.find_one({"id": event_id})

    if requested_status == "finished":
        await settle_event_bets(event_id, values["result"])
        await settle_ticket_event(event_id, values["result"])
        updated = await db.events.find_one({"id": event_id})

    updated = await hydrate_event_team_assets(updated)
    return event_public(updated)


@router.post("/events/{event_id}/booking-code")
async def generate_event_booking_code(event_id: str, user: dict = Depends(get_current_user)):
    event = await db.events.find_one({"id": event_id})
    if not event:
        raise HTTPException(status_code=404, detail="Match not found")
    code = f"NBM-{uuid.uuid4().hex[:10].upper()}"
    await db.events.update_one({"id": event_id}, {"$set": {"booking_code": code}})
    return {"event_id": event_id, "booking_code": code}


@router.post("/admin/events/{event_id}/settle")
async def settle_event(event_id: str, body: BetSettlementInput, staff: dict = Depends(require_permission("events.manage"))):
    event = await db.events.find_one({"id": event_id})
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    await db.events.update_one({"id": event_id}, {"$set": {"status": "finished", "result": body.result}})
    await settle_event_bets(event_id, body.result)
    await settle_ticket_event(event_id, body.result)
    return {"ok": True, "event_id": event_id, "result": body.result}



# ------------------------------------------------------------------ booking tickets / multiples
async def ticket_public(doc: dict):
    # Be defensive with tickets created by older versions. One malformed legacy
    # leg must never make the whole /tickets response fail with HTTP 500.
    ticket_id = doc.get("id") or str(doc.get("_id"))
    raw_legs = doc.get("selections") if isinstance(doc.get("selections"), list) else []
    legs=[]
    for leg in raw_legs:
        if not isinstance(leg, dict):
            continue
        event_id = leg.get("event_id")
        ev = await db.events.find_one({"id": event_id}) if event_id else None
        try:
            minute = virtual_minute(ev) if ev and ev.get("sport")=="Virtual Football" else live_event_minute(ev) if ev else None
        except (TypeError, ValueError):
            minute = 0
        try:
            score_home = int(ev.get("home_score", 0) or 0) if ev else 0
            score_away = int(ev.get("away_score", 0) or 0) if ev else 0
        except (TypeError, ValueError):
            score_home, score_away = 0, 0
        home_name = ev.get("home") if ev else leg.get("home", "Home")
        away_name = ev.get("away") if ev else leg.get("away", "Away")
        legs.append({**leg, "event_id": event_id or "", "home": home_name, "away": away_name,
                     "league": ev.get("league") if ev else leg.get("league"),
                     "status": leg.get("status", "pending"),
                     "event_status": ev.get("status") if ev else "finished",
                     "minute": minute,
                     "home_logo_url": ev.get("home_logo_url") if ev else leg.get("home_logo_url"),
                     "away_logo_url": ev.get("away_logo_url") if ev else leg.get("away_logo_url"),
                     "score": {"home": score_home, "away": score_away}})
    try:
        stake = round(float(doc.get("stake",0) or 0),2)
        total_odds = round(float(doc.get("total_odds",1) or 1),2)
        potential_win = round(float(doc.get("potential_win",0) or 0),2)
        payout = round(float(doc.get("payout",0) or 0),2)
    except (TypeError, ValueError):
        stake, total_odds, potential_win, payout = 0.0, 1.0, 0.0, 0.0
    return {"id":ticket_id, "booking_code":doc.get("booking_code", ""),
            "verify_code":doc.get("verify_code") or doc.get("booking_code", ""),
            "status":doc.get("status","booked"),
            "bet_type":"Multiple" if len(legs)>1 else "Singles", "stake":stake,
            "total_odds":total_odds, "potential_win":potential_win,
            "payout":payout, "created_at":doc.get("created_at"), "settled_at":doc.get("settled_at"), "selections":legs}

async def settle_ticket_event(event_id: str, result: str):
    """Settle ticket legs once; claim a winning ticket before crediting its payout."""
    tickets = await db.tickets.find({"selections.event_id": event_id, "status": {"$in": ["open", "pending"]}}).to_list(1000)
    event = await db.events.find_one({"id": event_id}) or {}
    now = datetime.now(timezone.utc).isoformat()
    for ticket in tickets:
        legs = ticket.get("selections", [])
        changed = False
        for leg in legs:
            if leg.get("event_id") == event_id and leg.get("status", "pending") in ("open", "pending"):
                leg_result = "void" if result == "void" else ("won" if selection_wins(leg, event, result) else "lost")
                leg["status"] = leg_result
                leg["result"] = result
                changed = True
        if not changed:
            continue
        if any(l.get("status") == "lost" for l in legs):
            await db.tickets.update_one(
                {"_id": ticket["_id"], "status": {"$in": ["open", "pending"]}},
                {"$set": {"selections": legs, "status": "lost", "payout": 0.0, "settled_at": now}},
            )
            continue
        all_done = all(l.get("status") in ("won", "void") for l in legs)
        if not all_done:
            await db.tickets.update_one(
                {"_id": ticket["_id"], "status": {"$in": ["open", "pending"]}},
                {"$set": {"selections": legs, "status": "pending"}},
            )
            continue
        void_legs = [l for l in legs if l.get("status") == "void"]
        all_void = all(l.get("status") == "void" for l in legs)
        if void_legs:
            active_odds = [float(l.get("odds", 1) or 1) for l in legs if l.get("status") != "void"]
            adjusted_odds = math.prod(active_odds) if active_odds else 1.0
            payout = round(float(ticket.get("stake", 0) or 0) * adjusted_odds, 2)
        else:
            payout = round(float(ticket.get("potential_win", 0) or 0), 2)
        final_ticket_status = "void" if all_void else "won"
        claimed = await db.tickets.find_one_and_update(
            {"_id": ticket["_id"], "status": {"$in": ["open", "pending"]}, "paid": {"$ne": True}},
            {"$set": {"status": "settling", "selections": legs, "settlement_claimed_at": now}},
            return_document=ReturnDocument.AFTER,
        )
        if not claimed:
            continue
        if payout > 0:
            await db.users.update_one({"_id": ObjectId(ticket["user_id"])}, {"$inc": {"balance": payout}})
            await db.transactions.insert_one({
                "id": str(uuid.uuid4()), "reference": f"NB-SET-{ticket['id'][:10].upper()}",
                "user_id": ticket["user_id"], "type": "bet_settlement", "amount": payout,
                "method": "demo_wallet", "status": "completed", "ticket_id": ticket["id"], "created_at": now,
            })
        await db.tickets.update_one(
            {"_id": ticket["_id"], "status": "settling"},
            {"$set": {"status": final_ticket_status, "payout": payout, "paid": True, "settled_at": now},
             "$unset": {"settlement_claimed_at": ""}},
        )

@router.post("/tickets")
async def create_ticket(body: TicketInput, user: dict = Depends(get_current_user)):
    ids=[x.event_id for x in body.selections]
    if len(ids)!=len(set(ids)): raise HTTPException(status_code=400, detail="A ticket cannot contain the same match twice")
    selections=[]; total=1.0
    supported_markets = {
        "match_result", "double_chance", "correct_score",
        "ht_draw_ft", "goals_over_under", "both_teams_score", "first_half_result",
        "team_goals", "odd_even", "win_either_half",
    }
    for item in body.selections:
        ev = await db.events.find_one({"id": item.event_id})
        if not ev:
            raise HTTPException(status_code=404, detail=f"Match {item.event_id} not found")
        if ev.get("status") not in ("open", "scheduled", "live"):
            raise HTTPException(status_code=400, detail=f"{ev.get('home', 'Selected match')} vs {ev.get('away', '')} is no longer open")
        if item.market not in supported_markets:
            raise HTTPException(status_code=400, detail=f"Unsupported market: {item.market}")
        # Always validate and price the selection on the server. Never trust an
        # odds value supplied by the browser; persist the same price used by the
        # booking code and subsequent placement.
        try:
            odds = round(float(market_odds(ev, item.market, item.selection)), 2)
        except HTTPException:
            raise
        except (TypeError, ValueError, OverflowError):
            raise HTTPException(status_code=400, detail=f"Invalid selection for {item.market}")
        if not math.isfinite(odds) or odds <= 1.0:
            raise HTTPException(status_code=400, detail=f"Odds unavailable for {item.market} selection {item.selection}")
        total *= odds
        selections.append({
            "event_id": item.event_id,
            "market": item.market,
            "selection": item.selection,
            "odds": odds,
            "status": "pending",
            "result": None,
        })
    code=f"NBM-{uuid.uuid4().hex[:10].upper()}"; now=datetime.now(timezone.utc).isoformat()
    doc={"id":str(uuid.uuid4()),"booking_code":code,"user_id":str(user["_id"]),"selections":selections,"total_odds":round(total,2),"stake":0.0,"potential_win":0.0,"payout":0.0,"status":"booked","created_at":now}
    await db.tickets.insert_one(doc)
    return {"ticket":await ticket_public(doc)}

@router.get("/tickets/verify/{booking_code}")
async def verify_ticket(booking_code:str):
    doc=await db.tickets.find_one({"booking_code":booking_code.strip().upper()})
    if not doc: raise HTTPException(status_code=404, detail="Booking code not found")
    return {"ticket":await ticket_public(doc)}

@router.post("/tickets/verify")
async def verify_ticket_status(body: TicketVerifyInput):
    """Public ticket verification endpoint used by the Verify Ticket modal.

    It accepts either the public booking/verify code or the ticket UUID and returns
    a normalized status: Won, Lost, Pending, or Invalid. No wallet/auth data is
    exposed by this endpoint.
    """
    identifier = body.identifier.strip()
    if not identifier:
        return {"verification": {"status": "Invalid", "message": "Enter a Ticket ID or Verify Code.", "ticket": None}}

    doc = await db.tickets.find_one({"$or": [
        {"verify_code": identifier.upper()},
        {"booking_code": identifier.upper(), "status": "booked"},
        {"id": identifier},
    ]})
    if not doc:
        return {"verification": {"status": "Invalid", "message": "We could not find a ticket with that Ticket ID or Verify Code.", "ticket": None}}

    public = await ticket_public(doc)
    raw_status = str(public.get("status", "pending")).lower()
    status = "Won" if raw_status == "won" else "Lost" if raw_status == "lost" else "Pending"
    message = {
        "Won": "Congratulations! This ticket is verified as a winner and the payout shown below is the recorded winning payout.",
        "Lost": "This ticket has been settled and did not win.",
        "Pending": "This ticket is valid but has not reached a final result yet.",
    }[status]
    verified_at = datetime.now(timezone.utc).isoformat()
    ticket = {
        "ticket_id": public["id"],
        "id": public["id"],
        "verify_code": public.get("verify_code") or public.get("booking_code", ""),
        "booking_code": public.get("booking_code", ""),
        "status": public.get("status", "pending"),
        "stake": public.get("stake", 0),
        "total_odds": public.get("total_odds", 0),
        "payout": public.get("payout", 0),
        "potential_win": public.get("potential_win", 0),
        "created_at": public.get("created_at"),
        "settled_at": public.get("settled_at"),
        "verification_timestamp": verified_at,
        "selections": public.get("selections", []),
    }
    return {"verification": {"status": status, "message": message, "verified_at": verified_at, "ticket": ticket}}

@router.post("/tickets/{booking_code}/place")
async def place_ticket(booking_code:str, body:dict, user:dict=Depends(get_current_user)):
    # A booking code is a reusable shareable bet template. Every user who
    # places it gets a separate ticket/verify code, stake, wallet deduction
    # and settlement record. The original booking remains reusable.
    code = booking_code.strip().upper()
    template = await db.tickets.find_one({"booking_code": code, "status": "booked"})
    if not template:
        raise HTTPException(status_code=404, detail="Booking code not found or no longer available")

    try:
        stake = round(float(body.get("stake", 0)), 2)
    except (TypeError, ValueError, OverflowError):
        raise HTTPException(status_code=400, detail="Enter a valid stake amount")
    if not math.isfinite(stake) or stake <= 0:
        raise HTTPException(status_code=400, detail="Enter a valid stake amount")
    # Do not allow a shared booking to be placed after any of its matches
    # have closed/finished. This protects all users using the same code.
    for leg in template.get("selections", []):
        event = await db.events.find_one({"id": leg.get("event_id")})
        if not event or event.get("status") not in ("open", "scheduled", "live"):
            raise HTTPException(status_code=400, detail="One of the matches in this booking is no longer available")

    updated=await db.users.find_one_and_update({"_id":user["_id"],"balance":{"$gte":stake}},{"$inc":{"balance":-stake}},return_document=ReturnDocument.AFTER)
    if not updated: raise HTTPException(status_code=400, detail="Insufficient demo wallet balance. Go to deposit.")

    ticket_id=str(uuid.uuid4())
    verify_code=f"NBV-{uuid.uuid4().hex[:10].upper()}"
    now=datetime.now(timezone.utc).isoformat()
    placed={
        "id":ticket_id,
        "booking_code":code,
        "verify_code":verify_code,
        "user_id":str(user["_id"]),
        "selections":[dict(x) for x in template.get("selections", [])],
        "total_odds":round(float(template.get("total_odds",1) or 1),2),
        "stake":stake,
        "potential_win":round(stake*float(template.get("total_odds",1) or 1),2),
        "payout":0.0,
        "status":"open",
        "created_at":now,
        "source_booking_id":template.get("id"),
    }
    await db.tickets.insert_one(placed)
    await db.transactions.insert_one({"id":str(uuid.uuid4()),"reference":f"NB-T-{ticket_id[:10].upper()}","user_id":str(user["_id"]),"type":"bet_stake","amount":stake,"method":"demo_wallet","status":"completed","ticket_id":ticket_id,"booking_code":code,"created_at":now})
    return {"ticket":await ticket_public(placed),"balance":round(updated.get("balance",0),2)}

@router.get("/tickets")
async def list_tickets(user:dict=Depends(get_current_user)):
    docs=await db.tickets.find({"user_id":str(user["_id"]), "status":{"$ne":"booked"}}).sort("created_at",-1).to_list(200)
    result=[]
    for d in docs:
        try:
            result.append(await ticket_public(d))
        except Exception as exc:
            logger.exception("Skipping malformed ticket %s: %s", d.get("id") or d.get("_id"), exc)
    return result

@router.delete("/tickets/history")
async def clear_ticket_history(user: dict = Depends(get_current_user)):
    """Delete only this user's settled tickets; financial transaction records remain intact."""
    result = await db.tickets.delete_many({
        "user_id": str(user["_id"]),
        "status": {"$in": ["won", "lost", "void", "cancelled"]}
    })
    return {"ok": True, "deleted": result.deleted_count, "note": "Wallet and audit transaction records were not deleted."}


@router.delete("/tickets/{ticket_id}")
async def delete_settled_ticket(ticket_id: str, user: dict = Depends(get_current_user)):
    result = await db.tickets.delete_one({
        "id": ticket_id,
        "user_id": str(user["_id"]),
        "status": {"$in": ["won", "lost", "void", "cancelled"]}
    })
    if result.deleted_count != 1:
        raise HTTPException(status_code=404, detail="Settled ticket not found")
    return {"ok": True}

# ------------------------------------------------------------------ auth routes
@router.post("/auth/register")
async def register(body: RegisterInput):
    if body.password != body.confirm_password:
        raise HTTPException(status_code=400, detail="Passwords do not match")
    email = body.email.lower()
    phone = body.phone.strip()
    referral_code = body.referral_code.strip().upper()
    referrer = await db.users.find_one({"referral_code": referral_code, "role": {"$in": ["admin", "sub_admin"]}})
    if not referrer:
        raise HTTPException(status_code=400, detail="A valid Admin or Sub-Admin referral code is required to create an account")
    if await db.users.find_one({"$or": [{"email": email}, {"phone": phone}]}):
        raise HTTPException(status_code=400, detail="Email or phone number is already registered")
    doc = {"email": email, "phone": phone, "password_hash": hash_password(body.password), "name": body.name,
           "role": "user", "balance": STARTING_BALANCE, "total_deposited": 0.0,
           "referral_code_used": referral_code, "referred_by": str(referrer["_id"]),
           "created_at": datetime.now(timezone.utc).isoformat()}
    res = await db.users.insert_one(doc); doc["_id"] = res.inserted_id
    token = create_access_token(str(res.inserted_id), email)
    return {"token": token, "user": public_user(doc), "referrer": {"name": referrer.get("name", ""), "role": referrer.get("role")}}

@router.post("/auth/login")
async def login(body: LoginInput):
    identifier = body.identifier.strip().lower()
    user = await db.users.find_one({"$or": [{"email": identifier}, {"phone": body.identifier.strip()}]})
    if not user or not verify_password(body.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid email/phone number or password")
    token = create_access_token(str(user["_id"]), user.get("email", ""))
    return {"token": token, "user": public_user(user)}

@router.get("/auth/me")
async def me(user: dict = Depends(get_current_user)):
    return public_user(user)


# ------------------------------------------------------------------ cashier (simulated)
def txn_public(d: dict) -> dict:
    return {
        "id": d["id"], "type": d["type"], "amount": round(d["amount"], 2),
        "method": d.get("method"),
        "status": d["status"], "reference": d.get("reference"), "created_at": d["created_at"],
        "reviewed_at": d.get("reviewed_at"), "reviewed_by": d.get("reviewed_by"),
        "review_reason": d.get("review_reason"), "destination": d.get("destination"),
        "payout_status": d.get("payout_status"), "payout_id": d.get("payout_id"),
        "payout_error": d.get("payout_error"),
        "withdrawal_stages": d.get("withdrawal_stages"),
        "sender_name": d.get("sender_name"), "sender_phone": d.get("sender_phone"),
        "sender_account_name": d.get("sender_account_name"), "transaction_reference": d.get("transaction_reference"),
        "proof_data_url": d.get("proof_data_url"), "audit_history": d.get("audit_history", []),
    }


@router.get("/wallet/status")
async def wallet_status(user: dict = Depends(get_current_user)):
    s = await get_settings()
    fresh = await db.users.find_one({"_id": user["_id"]})
    total_dep = fresh.get("total_deposited", 0.0)
    deposit_count_result = await db.transactions.aggregate([
        {"$match": {"user_id": str(user["_id"]), "type": "deposit", "status": {"$in": ["approved", "credited"]}}},
        {"$count": "count"},
    ]).to_list(1)
    deposit_count = int(deposit_count_result[0]["count"] if deposit_count_result else 0)
    deposits_required = 3
    # Staff accounts are exempt from the three-approved-deposit rule in the
    # withdrawal endpoint too. Keep the real deposit_count for display/audit,
    # but do not block staff in the wallet status response.
    is_staff = user.get("role", "user") in STAFF_ROLES
    deposits_remaining = 0 if is_staff else max(0, deposits_required - deposit_count)
    can_withdraw = fresh.get("balance", 0.0) >= s["min_withdrawal"] and deposits_remaining == 0
    reserved = await db.transactions.aggregate([
        {"$match": {"user_id": str(user["_id"]), "type": "withdrawal", "status": {"$in": ["pending", "processing", "approved"]}}},
        {"$group": {"_id": None, "amount": {"$sum": "$amount"}}},
    ]).to_list(1)
    reserved_balance = round((reserved[0]["amount"] if reserved else 0.0), 2)
    return {
        "balance": round(fresh.get("balance", 0.0), 2),
        "available_balance": round(fresh.get("balance", 0.0), 2),
        "reserved_withdrawals": reserved_balance,
        "total_deposited": round(total_dep, 2),
        "deposit_count": deposit_count,
        "deposits_required": deposits_required,
        "deposits_remaining": deposits_remaining,
        "withdrawal_deposit_requirement_met": deposits_remaining == 0,
        "can_withdraw": can_withdraw,
        "first_deposit_bonus_available": not bool(fresh.get("first_deposit_bonus_awarded", False)),
        "first_deposit_bonus_cap": round(float(s.get("first_deposit_bonus_cap", FIRST_DEPOSIT_BONUS_CAP)), 2),
        "min_deposit": s["min_deposit"],
        "min_withdrawal": s["min_withdrawal"],
    }


@router.get("/wallet/payment-methods")
async def wallet_payment_methods(user: dict = Depends(get_current_user)):
    settings = await get_settings()
    return public_payment_methods(settings)



OPUSTACK_API_BASE = "https://opustack-pay-production.up.railway.app"

async def _opustack_request(method: str, path: str, payload: Optional[dict] = None):
    secret = os.getenv("OPUSTACK_SECRET_KEY", "").strip()
    if not secret.startswith(("sk_test_", "sk_live_")):
        raise HTTPException(status_code=503, detail="OpusTack secret key is not configured.")
    try:
        response = await asyncio.to_thread(requests.request, method, OPUSTACK_API_BASE + path,
            headers={"Authorization": f"Bearer {secret}", "Accept": "application/json"},
            json=payload, timeout=(10, 30))
    except requests.RequestException as exc:
        raise HTTPException(status_code=502, detail="Payment provider unavailable; check the original reference before retrying.") from exc
    try:
        body = response.json()
    except ValueError:
        raise HTTPException(status_code=502, detail="Invalid payment provider response.")
    if not isinstance(body, dict) or not response.ok or body.get("status") is not True:
        raise HTTPException(status_code=502, detail="OpusTack request failed; check payment status before retrying.")
    if not isinstance(body.get("data"), dict):
        raise HTTPException(status_code=502, detail="Invalid payment provider response.")
    return body["data"]


async def _complete_opustack_deposit(payment_id: str, amount_major: float, currency: str = "GHS",
                                     merchant_reference: Optional[str] = None, payment_data: Optional[dict] = None):
    query = {
        "type": "deposit",
        "gateway": "opustack",
        "$or": [
            {"gateway_payment_id": payment_id},
            {"gateway_reference": payment_id},
        ],
    }
    if merchant_reference:
        query["$or"].append({"reference": merchant_reference})
    txn = await db.transactions.find_one(query)
    if not txn:
        logging.getLogger(__name__).warning("OpusTack success event has no matching NexusBet deposit: %s", payment_id)
        return False

    expected_minor = int(round(float(txn.get("amount", 0)) * 100))
    if str(currency).upper() != "GHS" or int(round(float(amount_major) * 100)) != expected_minor:
        logging.getLogger(__name__).error(
            "OpusTack amount/currency mismatch for deposit transaction %s", txn.get("id")
        )
        await db.transactions.update_one(
            {"id": txn["id"], "credited": {"$ne": True}},
            {"$set": {
                "status": "review_required",
                "provider_status": "amount_or_currency_mismatch",
                "provider_amount_minor": int(round(float(amount_major) * 100)),
                "provider_currency": str(currency).upper(),
            }},
        )
        await db.audit_logs.insert_one({
            "type": "deposit", "action": "provider_amount_or_currency_mismatch",
            "deposit_id": txn["id"], "user_id": txn.get("user_id"),
            "gateway": "opustack", "gateway_reference": payment_id,
            "expected_amount_minor": expected_minor, "received_amount_minor": int(round(float(amount_major) * 100)),
            "received_currency": str(currency).upper(),
            "at": datetime.now(timezone.utc).isoformat(),
        })
        return False

    if txn.get("credited") or txn.get("status") == "credited":
        # A fresh provider success is authoritative and can clear a stale
        # review flag left by an earlier inconsistent status response.
        await db.transactions.update_one(
            {"id": txn["id"], "credited": True},
            {"$set": {"status": "credited", "provider_status": "succeeded",
                      "reversal_review_required": False}},
        )
        return True

    # A provider-confirmed success is authoritative, including documented late
    # confirmations that arrive after a prompt_expired failure.
    claimed = await db.transactions.find_one_and_update(
        {"id": txn["id"], "credited": {"$ne": True}, "status": {"$in": ["initiating", "pending", "processing", "failed"]}},
        {"$set": {"status": "processing", "provider_confirmed_at": datetime.now(timezone.utc).isoformat(),
                  "gateway_payment_id": payment_id}},
        return_document=ReturnDocument.AFTER,
    )
    if not claimed:
        fresh = await db.transactions.find_one({"id": txn["id"]})
        return bool(fresh and fresh.get("credited"))

    user_id = ObjectId(txn["user_id"])
    target_user = await db.users.find_one({"_id": user_id})
    if not target_user:
        await db.transactions.update_one({"id": txn["id"], "status": "processing"},
                                         {"$set": {"status": "review_required", "provider_status": "user_not_found"}})
        return False

    bonus_cap = float((await get_settings()).get("first_deposit_bonus_cap", FIRST_DEPOSIT_BONUS_CAP))
    bonus = min(float(txn["amount"]), bonus_cap) if not target_user.get("first_deposit_bonus_awarded", False) else 0.0
    base_update = {
        "$inc": {"balance": float(txn["amount"]), "total_deposited": float(txn["amount"])},
        "$addToSet": {"credited_deposit_ids": txn["id"]},
    }
    if bonus:
        bonus_update = {
            "$inc": {"balance": float(txn["amount"]) + bonus, "total_deposited": float(txn["amount"])},
            "$set": {"first_deposit_bonus_awarded": True},
            "$addToSet": {"credited_deposit_ids": txn["id"]},
        }
        result = await db.users.update_one(
            {"_id": user_id, "credited_deposit_ids": {"$ne": txn["id"]}, "first_deposit_bonus_awarded": {"$ne": True}},
            bonus_update,
        )
        if not result.modified_count:
            bonus = 0.0
            result = await db.users.update_one({"_id": user_id, "credited_deposit_ids": {"$ne": txn["id"]}}, base_update)
    else:
        result = await db.users.update_one({"_id": user_id, "credited_deposit_ids": {"$ne": txn["id"]}}, base_update)

    if not result.modified_count:
        already_credited = await db.users.find_one({"_id": user_id, "credited_deposit_ids": txn["id"]}, {"_id": 1})
        if not already_credited:
            await db.transactions.update_one({"id": txn["id"], "status": "processing"},
                                             {"$set": {"status": "review_required", "provider_status": "credit_conflict"}})
            return False
        bonus = 0.0

    now = datetime.now(timezone.utc).isoformat()
    extra = {}
    if isinstance(payment_data, dict):
        for field in ("fee", "net", "fee_details"):
            if field in payment_data:
                extra[f"gateway_{field}"] = payment_data[field]
    await db.transactions.update_one(
        {"id": txn["id"], "status": "processing"},
        {"$set": {"status": "credited", "credited": True, "credited_at": now,
                  "bonus_amount": round(bonus, 2), "provider_status": "succeeded", **extra}},
    )
    if bonus:
        await db.transactions.insert_one({
            "id": str(uuid.uuid4()), "reference": f"NB-B-{uuid.uuid4().hex[:10].upper()}",
            "user_id": txn["user_id"], "type": "first_deposit_bonus", "amount": round(bonus, 2),
            "method": "promotion", "status": "credited", "deposit_reference": txn.get("reference"),
            "created_at": now, "promotion": "100% first deposit bonus up to GHS 100",
        })
    referred_by = target_user.get("referred_by")
    if referred_by and ObjectId.is_valid(str(referred_by)) and result.modified_count:
        referrer = await db.users.find_one({"_id": ObjectId(str(referred_by)), "role": {"$in": ["admin", "sub_admin"]}})
        if referrer:
            commission = round(float(txn["amount"]) * REFERRAL_COMMISSION_RATE, 2)
            await db.users.update_one({"_id": referrer["_id"]}, {"$inc": {"commission_total": commission}})
            await db.transactions.insert_one({
                "id": str(uuid.uuid4()), "reference": f"NB-C-{uuid.uuid4().hex[:10].upper()}",
                "user_id": str(referrer["_id"]), "type": "referral_commission", "amount": commission,
                "deposit_amount": float(txn["amount"]), "referred_user_id": txn["user_id"],
                "method": "referral", "status": "earned", "commission_rate": REFERRAL_COMMISSION_RATE,
                "created_at": now, "deposit_reference": txn.get("reference"),
            })
    await db.audit_logs.insert_one({
        "type": "deposit", "action": "automatically_credited", "deposit_id": txn["id"],
        "user_id": txn["user_id"], "amount": txn["amount"], "method": txn["method"],
        "gateway": "opustack", "gateway_reference": payment_id, "bonus_amount": round(bonus, 2), "at": now,
    })
    return True




@router.post("/wallet/deposit")
async def deposit(body: DepositInput, user: dict = Depends(get_current_user)):
    if not math.isfinite(body.amount) or body.amount <= 0:
        raise HTTPException(status_code=400, detail="Amount must be a valid positive number")
    amount = round(float(body.amount), 2)
    if amount != body.amount:
        raise HTTPException(status_code=400, detail="Amount must have no more than two decimal places.")
    settings = await get_settings()
    if amount < settings["min_deposit"]:
        raise HTTPException(status_code=400, detail=f"Minimum deposit is GHS {settings['min_deposit']:.2f}")
    opustack_secret = os.getenv("OPUSTACK_SECRET_KEY", "").strip()
    if not opustack_secret.startswith(("sk_test_", "sk_live_")):
        raise HTTPException(status_code=503, detail="OpusTack secret key is not configured.")
    gateway_mode = "live" if opustack_secret.startswith("sk_live_") else "test"
    frontend = os.getenv("FRONTEND_URL", "").rstrip("/")
    if not frontend.startswith("https://"):
        raise HTTPException(status_code=503, detail="Configure HTTPS FRONTEND_URL for payment returns.")
    if not user.get("email"):
        raise HTTPException(status_code=400, detail="A registered email is required for checkout.")
    phone = re.sub(r"[^0-9]", "", body.phone_number)
    if phone.startswith("0") and len(phone) == 10:
        phone_number = phone
    elif phone.startswith("233") and len(phone) == 12:
        phone_number = phone
    else:
        raise HTTPException(status_code=400, detail="Enter a valid Ghana mobile number, e.g. 0241234567 or 233241234567.")
    customer_name = (body.customer_name or user.get("name") or "").strip()
    if len(customer_name) < 2:
        raise HTTPException(status_code=400, detail="Enter your full name for the payment.")
    internal_id = str(uuid.uuid4())
    merchant_reference = f"ORDER-{uuid.uuid4()}"
    now = datetime.now(timezone.utc).isoformat()
    await db.transactions.insert_one({
        "id": internal_id, "reference": merchant_reference, "user_id": str(user["_id"]),
        "type": "deposit", "amount": amount, "currency": "GHS", "method": "mobile_money",
        "phone_number": phone_number, "customer_name": customer_name,
        "status": "initiating", "credited": False, "gateway": "opustack",
        "gateway_mode": gateway_mode, "created_at": now,
    })
    if body.method in ("mtn", "telecel", "airteltigo"):
        network = {"mtn": "MTN", "telecel": "TELECEL", "airteltigo": "AT"}[body.method]
        await db.transactions.update_one({"id": internal_id}, {"$set": {"method": body.method}})
        charge = {"email": user["email"], "amount": int(round(amount * 100)), "currency": "GHS",
                  "reference": merchant_reference, "phone": phone_number, "network": network,
                  "metadata": {"deposit_id": internal_id}}
        try:
            result = await _opustack_request("POST", "/v1/charge", charge)
            if result.get("reference") != merchant_reference:
                raise HTTPException(status_code=502, detail="Unexpected charge reference; check payment status before retrying.")
        except HTTPException:
            await db.transactions.update_one({"id": internal_id}, {"$set": {"status": "pending", "provider_status": "charge_outcome_unknown"}})
            raise
        action = result.get("next_action")
        await db.transactions.update_one({"id": internal_id}, {"$set": {"status": "pending", "gateway_reference": merchant_reference, "next_action": action}})
        return {"id": internal_id, "reference": merchant_reference, "status": "pending", "next_action": action,
                "message": "Enter the SMS verification code to continue." if action == "submit_otp" else "Approve the mobile money prompt on your phone, then check payment."}
    payload = {"email": user["email"], "amount": int(round(amount * 100)), "currency": "GHS",
               "reference": merchant_reference, "callback_url": frontend + "/?payment=opustack&reference=" + quote(merchant_reference, safe=""),
               "metadata": {"deposit_id": internal_id}}
    try:
        data = await _opustack_request("POST", "/v1/transactions/initialize", payload)
        from urllib.parse import urlparse
        checkout_url = str(data.get("authorization_url") or "")
        parsed = urlparse(checkout_url)
        if parsed.scheme != "https" or not parsed.netloc or data.get("reference") != merchant_reference:
            raise HTTPException(status_code=502, detail="Unexpected checkout response; check the original reference before retrying.")
    except HTTPException:
        await db.transactions.update_one({"id": internal_id}, {"$set": {"status": "pending", "provider_status": "initialization_outcome_unknown"}})
        raise
    await db.transactions.update_one({"id": internal_id}, {"$set": {"status": "pending", "gateway_reference": merchant_reference}})
    return {"id": internal_id, "reference": merchant_reference, "status": "pending", "checkout_required": True,
            "checkout_url": checkout_url, "message": "Complete payment on OpusTack checkout, then check payment."}


async def _verify_opustack(reference: str):
    data = await _opustack_request("GET", "/v1/transactions/verify/" + quote(reference, safe=""))
    secret = os.getenv("OPUSTACK_SECRET_KEY", "").strip()
    expected_mode = "live" if secret.startswith("sk_live_") else "test"
    if data.get("reference") != reference or data.get("mode") != expected_mode or data.get("currency") != "GHS":
        raise HTTPException(status_code=409, detail="Payment reference, mode or currency mismatch.")
    return data


async def _apply_opustack_verification(txn, data):
    state = str(data.get("status") or "").lower()
    if state == "success":
        amount = data.get("amount")
        if type(amount) is not int or amount != int(round(float(txn["amount"]) * 100)):
            raise HTTPException(status_code=409, detail="Verified payment amount mismatch; contact support.")
        customer = data.get("customer") or {}
        owner = await db.users.find_one({"_id": ObjectId(txn["user_id"])}, {"email": 1})
        if not owner or str(customer.get("email", "")).lower() != str(owner.get("email", "")).lower():
            raise HTTPException(status_code=409, detail="Verified customer mismatch; contact support.")
        # Test transactions must never create real wallet credit.
        if data.get("mode") != "live":
            return {"status": "test_success", "message": "Test payment confirmed; no wallet credit was made."}
        if await _complete_opustack_deposit(txn["reference"], amount / 100, "GHS", merchant_reference=txn["reference"], payment_data=data):
            return {"status": "credited", "message": "Payment confirmed and wallet credited."}
        raise HTTPException(status_code=409, detail="Payment requires review; contact support.")
    if state == "reversed":
        # A reversal can arrive after the original success was credited. Never
        # silently report that payment as successful, and never blindly debit
        # a wallet that may already have spent the funds. Flag it for admin review.
        now = datetime.now(timezone.utc).isoformat()
        first_reversal_notice = txn.get("provider_status") != "reversed"
        await db.transactions.update_one(
            {"id": txn["id"]},
            {"$set": {
                "status": "review_required" if txn.get("credited") else "reversed",
                "provider_status": "reversed",
                "reversal_review_required": bool(txn.get("credited")),
                "reversed_at": txn.get("reversed_at") or now,
            }},
        )
        if first_reversal_notice:
            await db.audit_logs.insert_one({
                "type": "deposit",
                "action": "provider_reversal_received",
                "deposit_id": txn["id"],
                "user_id": txn.get("user_id"),
                "gateway": "opustack",
                "gateway_reference": txn.get("reference", ""),
                "was_credited": bool(txn.get("credited")),
                "at": now,
            })
        return {
            "status": "reversed",
            "message": "The provider reports this payment was reversed. Contact support; any credited funds are under review.",
        }

    if state == "failed":
        if txn.get("credited"):
            now = datetime.now(timezone.utc).isoformat()
            first_failure_notice = txn.get("provider_status") != "failed_after_credit"
            await db.transactions.update_one(
                {"id": txn["id"], "credited": True},
                {"$set": {"status": "review_required", "provider_status": "failed_after_credit", "reversal_review_required": True}},
            )
            if first_failure_notice:
                await db.audit_logs.insert_one({
                    "type": "deposit", "action": "provider_failed_after_credit",
                    "deposit_id": txn["id"], "user_id": txn.get("user_id"),
                    "gateway": "opustack", "at": now,
                })
            return {"status": "review_required", "message": "The provider returned an inconsistent failed status after wallet credit. Support has to review this payment."}
        await db.transactions.update_one(
            {"id": txn["id"], "credited": {"$ne": True}},
            {"$set": {"status": "failed", "provider_status": "failed"}},
        )
        return {"status": "failed", "message": "Payment failed. Your wallet has not been credited."}

    if txn.get("credited") or txn.get("status") in ("credited", "approved"):
        return {"status": "credited", "message": "Payment was already confirmed and credited."}
    return {"status": "pending", "message": "Payment is still pending. Your wallet has not been credited."}


class OpustackOtpInput(BaseModel):
    reference: str = Field(min_length=1, max_length=120)
    otp: str = Field(min_length=4, max_length=12, pattern=r"^[0-9]+$")


@router.post("/wallet/deposit/submit-otp")
async def submit_opustack_otp(body: OpustackOtpInput, user: dict = Depends(get_current_user)):
    txn = await db.transactions.find_one({"type": "deposit", "gateway": "opustack", "reference": body.reference, "user_id": str(user["_id"])})
    if not txn or txn.get("method") not in ("mtn", "telecel", "airteltigo"):
        raise HTTPException(status_code=404, detail="Mobile money deposit not found.")
    if txn.get("credited"):
        return {"status": "credited", "message": "Payment already credited."}
    result = await _opustack_request("POST", "/v1/charge/submit_otp", {"reference": body.reference, "otp": body.otp})
    # Never credit from an OTP response; verify independently.
    return await _apply_opustack_verification(txn, await _verify_opustack(body.reference))


@router.get("/wallet/deposit/verify/{reference}")
async def verify_wallet_deposit(reference: str, user: dict = Depends(get_current_user)):
    txn = await db.transactions.find_one({"type": "deposit", "gateway": "opustack", "reference": reference, "user_id": str(user["_id"])})
    if not txn:
        raise HTTPException(status_code=404, detail="Deposit reference not found.")
    # Re-check even previously credited deposits so a later provider reversal
    # is not hidden by a local credited flag.
    return await _apply_opustack_verification(txn, await _verify_opustack(reference))


@router.post("/payments/opustack/webhook")
async def opustack_webhook(request: Request):
    secret = os.getenv("OPUSTACK_SECRET_KEY", "").strip()
    if not secret:
        raise HTTPException(status_code=503, detail="Webhook not configured.")
    raw = await request.body()
    expected = hmac.new(secret.encode(), raw, hashlib.sha512).hexdigest()
    signature = request.headers.get("x-opustack-signature", "").strip().lower()
    if not hmac.compare_digest(signature, expected):
        raise HTTPException(status_code=401, detail="Invalid webhook signature.")
    try:
        event = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        raise HTTPException(status_code=400, detail="Invalid webhook payload.")
    if not isinstance(event, dict):
        raise HTTPException(status_code=400, detail="Invalid webhook payload.")
    event_name = str(event.get("event") or "")
    if event_name not in ("charge.success", "charge.failed"):
        # Includes test.ping and refund.processed; acknowledge events this
        # deposit endpoint does not own.
        return {"received": True}
    data = event.get("data") if isinstance(event.get("data"), dict) else {}
    reference = str(data.get("reference") or "").strip()
    if not reference:
        raise HTTPException(status_code=400, detail="Webhook is missing the payment reference.")
    txn = await db.transactions.find_one({
        "type": "deposit", "gateway": "opustack", "reference": reference,
    })
    if not txn:
        logging.getLogger(__name__).warning(
            "OpusTack %s webhook has no matching NexusBet deposit: %s", event_name, reference
        )
        # Acknowledge unknown references to prevent endless provider retries;
        # no wallet operation is performed.
        return {"received": True}
    # Always verify directly with OpusTack. The webhook payload alone is not
    # sufficient authority to credit a wallet, even with a valid signature.
    verified = await _verify_opustack(reference)
    await _apply_opustack_verification(txn, verified)
    return {"received": True}


@router.post("/wallet/deposit/manual")
async def legacy_manual_deposit_rejected(request: Request):
    raise HTTPException(status_code=410, detail="Manual deposits are disabled. Use the automatic mobile money checkout.")


@router.post("/wallet/withdraw")
async def withdraw(body: WithdrawInput, user: dict = Depends(get_current_user)):
    if not math.isfinite(body.amount):
        raise HTTPException(status_code=400, detail="Amount must be a finite number")
    destination = body.destination.strip()
    if len(destination) < 4:
        raise HTTPException(status_code=400, detail="A valid payout destination is required")
    s = await get_settings()
    if body.amount < s["min_withdrawal"]:
        raise HTTPException(status_code=400, detail=f"Minimum withdrawal is GHS {s['min_withdrawal']:.0f}")

    # The three-approved-deposit rule applies only to regular customer accounts.
    # Admin, Super Admin, and Sub-Admin accounts are staff and are exempt.
    if user.get("role", "user") not in STAFF_ROLES:
        deposit_count_result = await db.transactions.aggregate([
            {"$match": {"user_id": str(user["_id"]), "type": "deposit", "status": {"$in": ["approved", "credited"]}}},
            {"$count": "count"},
        ]).to_list(1)
        deposit_count = int(deposit_count_result[0]["count"] if deposit_count_result else 0)
        if deposit_count < 3:
            raise HTTPException(status_code=400, detail="MAKE 3 MORE DEPOSIT BEFORE YOU CAN WITHDRAW YOUR WINNINGS")

    # Reserve the amount atomically so two simultaneous requests cannot
    # spend the same available balance. The amount remains reserved while
    # the demo withdrawal moves through pending -> processing -> paid.
    updated = await db.users.find_one_and_update(
        {"_id": user["_id"], "balance": {"$gte": body.amount}},
        {"$inc": {"balance": -round(body.amount, 2)}},
        return_document=ReturnDocument.AFTER,
    )
    if not updated:
        raise HTTPException(status_code=400, detail="Insufficient balance")
    new_balance = round(updated.get("balance", 0.0), 2)
    txn = {
        "id": str(uuid.uuid4()), "reference": f"NB-W-{uuid.uuid4().hex[:10].upper()}", "user_id": str(user["_id"]), "type": "withdrawal",
        "amount": round(body.amount, 2), "method": body.method,
        "destination": destination, "phone_number": body.phone_number, "status": "pending", "created_at": datetime.now(timezone.utc).isoformat(),
        # Sequential internal review milestones. These are administrative
        # approvals only; customers are never asked to pay a fee to unlock a stage.
        "withdrawal_stages": {
            "1": {"status": "pending", "approved_at": None, "approved_by": None},
            "2": {"status": "locked", "approved_at": None, "approved_by": None},
            "3": {"status": "locked", "approved_at": None, "approved_by": None},
        },
    }
    try:
        await db.transactions.insert_one(txn)
    except Exception:
        # Compensate if the transaction record cannot be created after the
        # balance reservation, so a failed request cannot consume funds.
        await db.users.update_one(
            {"_id": user["_id"]},
            {"$inc": {"balance": round(body.amount, 2)}},
        )
        raise HTTPException(status_code=503, detail="Withdrawal could not be recorded; no funds were taken")
    return {"balance": new_balance, "withdrawn": round(body.amount, 2), "status": "pending", "reference": txn["reference"]}


@router.get("/wallet/transactions")
async def wallet_transactions(user: dict = Depends(get_current_user)):
    docs = await db.transactions.find({"user_id": str(user["_id"])}).sort("created_at", -1).to_list(200)
    return [txn_public(d) for d in docs]


# ------------------------------------------------------------------ referrals, staff wallets & settlement accounts

def role_label(role: str) -> str:
    return {"super_admin": "Super Admin", "admin": "Admin", "sub_admin": "Sub-Admin", "user": "User"}.get(role, role)


def staff_public(doc: dict) -> dict:
    return {
        "id": str(doc["_id"]), "name": doc.get("name", ""), "email": doc.get("email", ""),
        "phone": doc.get("phone", ""), "role": doc.get("role", "user"),
        "role_label": role_label(doc.get("role", "user")),
        "balance": round(doc.get("balance", 0.0), 2),
        "demo_balance": round(doc.get("balance", 0.0), 2) if doc.get("role") in STAFF_ROLES else None,
        "referral_code": doc.get("referral_code", ""),
        "commission_total": round(doc.get("commission_total", 0.0), 2),
        "permissions": doc.get("permissions", []), "created_at": doc.get("created_at"),
    }


@router.get("/referrals/me")
async def referral_profile(user: dict = Depends(require_staff)):
    if user.get("role") not in ("admin", "sub_admin"):
        # Super Admin can also have a referral code, but this endpoint remains useful for the staff UI.
        if user.get("role") != "super_admin":
            raise HTTPException(status_code=403, detail="Referral tools are for staff accounts")
    code = user.get("referral_code")
    if not code:
        code = await unique_code(db.users, "referral_code", 8)
        await db.users.update_one({"_id": user["_id"]}, {"$set": {"referral_code": code}})
    deposits = await db.transactions.count_documents({"type": "deposit", "status": "approved", "user_id": {"$in": [str(x["_id"]) async for x in db.users.find({"referred_by": str(user["_id"])}, {"_id": 1})]}})
    rate = REFERRAL_COMMISSION_RATE if user.get("role") == "sub_admin" else 0.0
    return {"referral_code": code, "role": user.get("role"), "commission_rate": rate, "commission_total": round(user.get("commission_total", 0.0), 2) if user.get("role") == "sub_admin" else 0.0, "referred_deposit_count": deposits}


@router.get("/staff/commissions")
async def staff_commissions(user: dict = Depends(require_staff)):
    if user.get("role") != "sub_admin":
        return {"commission_rate": 0.0, "today": 0.0, "all_time": 0.0, "ledger": []}
    docs = await db.transactions.find({"type": "referral_commission", "user_id": str(user["_id"])}).sort("created_at", -1).to_list(1000)
    referred_ids = [d.get("referred_user_id") for d in docs if d.get("referred_user_id") and ObjectId.is_valid(d.get("referred_user_id"))]
    users = {}
    if referred_ids:
        async for u in db.users.find({"_id": {"$in": [ObjectId(x) for x in referred_ids]}}):
            users[str(u["_id"])] = {"name": u.get("name", ""), "email": u.get("email", ""), "phone": u.get("phone", "")}
    rows = [{"id": d["id"], "created_at": d["created_at"], "deposit_amount": round(d.get("deposit_amount", 0), 2),
             "commission": round(d.get("amount", 0), 2), "user": users.get(d.get("referred_user_id"), {}), "deposit_reference": d.get("deposit_reference")} for d in docs]
    today = datetime.now(timezone.utc).date().isoformat()
    today_total = round(sum(x["commission"] for x in rows if str(x["created_at"]).startswith(today)), 2)
    all_time = round(sum(x["commission"] for x in rows), 2)
    return {"commission_rate": REFERRAL_COMMISSION_RATE, "today": today_total, "all_time": all_time, "ledger": rows}


@router.get("/admin/commission-ledger")
async def admin_commission_ledger(admin: dict = Depends(require_admin)):
    docs = await db.transactions.find({"type": "referral_commission"}).sort("created_at", -1).to_list(2000)
    referred_ids = [d.get("referred_user_id") for d in docs if d.get("referred_user_id") and ObjectId.is_valid(str(d.get("referred_user_id")))]
    staff_ids = [d.get("user_id") for d in docs if d.get("user_id") and ObjectId.is_valid(str(d.get("user_id")))]
    ids = {str(x) for x in referred_ids + staff_ids}
    lookup = {}
    if ids:
        async for u in db.users.find({"_id": {"$in": [ObjectId(x) for x in ids]}}):
            lookup[str(u["_id"])] = {"name": u.get("name", ""), "email": u.get("email", ""), "phone": u.get("phone", ""), "referral_code": u.get("referral_code", ""), "role": u.get("role", "")}
    rows = [{
        "id": d.get("id", str(d.get("_id", ""))), "created_at": d.get("created_at"),
        "deposit_amount": round(float(d.get("deposit_amount", 0) or 0), 2),
        "commission": round(float(d.get("amount", 0) or 0), 2),
        "staff": lookup.get(str(d.get("user_id")), {}),
        "user": lookup.get(str(d.get("referred_user_id")), {}),
        "deposit_reference": d.get("deposit_reference"),
        "commission_rate": d.get("commission_rate", REFERRAL_COMMISSION_RATE)
    } for d in docs]
    today = datetime.now(timezone.utc).date().isoformat()
    return {"today": round(sum(r["commission"] for r in rows if str(r.get("created_at", "")).startswith(today)), 2),
            "all_time": round(sum(r["commission"] for r in rows), 2), "ledger": rows}


@router.post("/staff/demo-credit")
async def demo_credit(body: DemoCreditInput, user: dict = Depends(require_staff)):
    amount = round(float(body.amount), 2)
    updated = await db.users.find_one_and_update({"_id": user["_id"], "role": {"$in": list(STAFF_ROLES)}}, {"$inc": {"balance": amount}}, return_document=ReturnDocument.AFTER)
    if not updated:
        raise HTTPException(status_code=403, detail="Demo credits are only available to staff accounts")
    now = datetime.now(timezone.utc).isoformat()
    await db.transactions.insert_one({"id": str(uuid.uuid4()), "reference": f"NB-DEMO-{uuid.uuid4().hex[:10].upper()}", "user_id": str(user["_id"]), "type": "demo_credit", "amount": amount, "method": "staff_demo", "status": "completed", "created_at": now})
    return {"ok": True, "demo_balance": round(updated.get("balance", 0.0), 2)}


@router.get("/admin/payout-accounts")
async def read_payout_accounts(staff: dict = Depends(require_staff)):
    doc = await db.settings.find_one({"_id": "payout_accounts"}) or {}
    fields = ["mtn_name", "mtn_number", "telecel_name", "telecel_number", "bank_name", "bank_account_name", "bank_account_number", "bank_branch"]
    return {k: doc.get(k, "") for k in fields}


@router.put("/admin/payout-accounts")
async def update_payout_accounts(body: PayoutAccountsInput, admin: dict = Depends(require_admin)):
    values = {k: v.strip() for k, v in body.model_dump().items()}
    values["updated_at"] = datetime.now(timezone.utc).isoformat()
    values["updated_by"] = str(admin["_id"])
    await db.settings.update_one({"_id": "payout_accounts"}, {"$set": values}, upsert=True)
    return await read_payout_accounts(admin)


@router.post("/admin/deposits/cleanup")
async def cleanup_deposit_logs(body: DepositCleanupInput, super_admin: dict = Depends(require_super_admin)):
    cutoff = body.before
    if cutoff.tzinfo is None:
        cutoff = cutoff.replace(tzinfo=timezone.utc)
    cutoff_iso = cutoff.astimezone(timezone.utc).isoformat()
    result = await db.transactions.update_many(
        {"type": "deposit", "created_at": {"$lt": cutoff_iso}, "deposit_log_deleted_at": {"$exists": False}},
        {"$set": {"deposit_log_deleted_at": datetime.now(timezone.utc).isoformat(), "deposit_log_deleted_by": str(super_admin["_id"]), "deposit_log_deleted": True}},
    )
    return {"ok": True, "soft_deleted": result.modified_count, "before": cutoff_iso, "balances_untouched": True}


@router.get("/staff/invite/{token}")
async def inspect_staff_invite(token: str):
    invite = await db.settings.find_one({"_id": f"staff_invite:{token}"})
    if not invite:
        raise HTTPException(status_code=404, detail="Invitation link is invalid or expired")
    expires_at = datetime.fromisoformat(invite["expires_at"])
    if expires_at < datetime.now(timezone.utc):
        raise HTTPException(status_code=410, detail="Invitation link has expired")
    target = await db.users.find_one({"_id": ObjectId(invite["user_id"])}) if ObjectId.is_valid(invite.get("user_id", "")) else None
    if not target:
        raise HTTPException(status_code=404, detail="Invited staff account no longer exists")
    return {"valid": True, "name": target.get("name", ""), "email": target.get("email", ""), "role": target.get("role"), "role_label": role_label(target.get("role", "user")), "expires_at": invite["expires_at"]}


@router.get("/admin/staff")
async def list_staff(manager: dict = Depends(require_admin)):
    docs = await db.users.find({"role": {"$in": ["super_admin", "admin", "sub_admin"]}}).sort("created_at", -1).to_list(500)
    return [staff_public(d) for d in docs]


@router.post("/admin/staff")
async def create_staff(body: StaffCreateInput, manager: dict = Depends(require_admin)):
    if manager.get("role") == "admin" and body.role != "sub_admin":
        raise HTTPException(status_code=403, detail="Admins can only create Sub-Admin accounts")
    email = body.email.lower()
    if await db.users.find_one({"email": email}):
        raise HTTPException(status_code=400, detail="Email is already registered")
    referral_code = await unique_code(db.users, "referral_code", 8)
    now = datetime.now(timezone.utc).isoformat()
    doc = {"email": email, "phone": body.phone.strip(), "password_hash": hash_password(body.password), "name": body.name.strip(),
           "role": body.role, "balance": STAFF_STARTING_DEMO_BALANCE, "demo_balance": STAFF_STARTING_DEMO_BALANCE,
           "commission_total": 0.0, "referral_code": referral_code, "permissions": default_subadmin_permissions() if body.role == "sub_admin" else ALL_SUBADMIN_PERMISSIONS,
           "created_at": now, "created_by": str(manager["_id"])}
    res = await db.users.insert_one(doc); doc["_id"] = res.inserted_id
    return staff_public(doc)


@router.put("/admin/staff/{user_id}")
async def update_staff(user_id: str, body: StaffUpdateInput, manager: dict = Depends(require_admin)):
    if not ObjectId.is_valid(user_id):
        raise HTTPException(status_code=400, detail="Invalid user id")
    target = await db.users.find_one({"_id": ObjectId(user_id)})
    if not target or target.get("role") not in STAFF_ROLES:
        raise HTTPException(status_code=404, detail="Staff account not found")
    if target.get("role") == "super_admin" and manager.get("role") != "super_admin":
        raise HTTPException(status_code=403, detail="Admins cannot modify Super Admin accounts")
    values = {}
    for key in ("name", "email", "phone"):
        value = getattr(body, key, None)
        if value is not None:
            values[key] = str(value).lower() if key == "email" else str(value).strip()
    if body.password:
        values["password_hash"] = hash_password(body.password)
    if values.get("email") and await db.users.find_one({"email": values["email"], "_id": {"$ne": target["_id"]}}):
        raise HTTPException(status_code=400, detail="Email is already registered")
    if values:
        await db.users.update_one({"_id": target["_id"]}, {"$set": values})
    updated = await db.users.find_one({"_id": target["_id"]})
    return staff_public(updated)


@router.delete("/admin/staff/{user_id}")
async def delete_staff(user_id: str, manager: dict = Depends(require_admin)):
    if not ObjectId.is_valid(user_id):
        raise HTTPException(status_code=400, detail="Invalid user id")
    target = await db.users.find_one({"_id": ObjectId(user_id)})
    if not target or target.get("role") not in STAFF_ROLES:
        raise HTTPException(status_code=404, detail="Staff account not found")
    if target.get("role") == "super_admin":
        raise HTTPException(status_code=403, detail="Super Admin accounts cannot be deleted")
    if manager.get("role") == "admin" and target.get("role") != "sub_admin":
        raise HTTPException(status_code=403, detail="Admins can only remove Sub-Admins")
    await db.users.delete_one({"_id": target["_id"]})
    return {"ok": True}


@router.post("/admin/staff/{user_id}/invite")
async def create_staff_invite(user_id: str, expires_hours: int = 24, manager: dict = Depends(require_admin)):
    if not ObjectId.is_valid(user_id):
        raise HTTPException(status_code=400, detail="Invalid user id")
    target = await db.users.find_one({"_id": ObjectId(user_id), "role": {"$in": ["admin", "sub_admin"]}})
    if not target:
        raise HTTPException(status_code=404, detail="Staff account not found")
    if manager.get("role") == "admin" and target.get("role") != "sub_admin":
        raise HTTPException(status_code=403, detail="Admins can only invite Sub-Admins")
    expires_hours = max(1, min(expires_hours, 720))
    token = uuid.uuid4().hex + uuid.uuid4().hex
    expires_at = datetime.now(timezone.utc) + timedelta(hours=expires_hours)
    await db.settings.update_one({"_id": f"staff_invite:{token}"}, {"$set": {"user_id": str(target["_id"]), "expires_at": expires_at.isoformat(), "created_by": str(manager["_id"])}}, upsert=True)
    return {"token": token, "expires_at": expires_at.isoformat(), "role": target.get("role"), "referral_code": target.get("referral_code", "")}


# ------------------------------------------------------------------ settings & staff
@router.get("/settings")
async def read_settings(user: dict = Depends(get_current_user)):
    settings = await get_settings()
    return {k: settings[k] for k in ("min_deposit", "min_withdrawal", "first_deposit_bonus_cap")}


@router.put("/admin/settings")
async def update_settings(body: SettingsInput, admin: dict = Depends(require_admin)):
    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    if "min_deposit" in updates and updates["min_deposit"] < 0.01:
        raise HTTPException(status_code=400, detail="Minimum deposit must be at least GHS 0.01")
    if "min_withdrawal" in updates and updates["min_withdrawal"] < 0.01:
        raise HTTPException(status_code=400, detail="Minimum withdrawal must be at least GHS 0.01")
    if updates:
        if "min_deposit" in updates:
            updates["min_deposit_migrated_to_30"] = True
        await db.settings.update_one({"_id": "global"}, {"$set": updates}, upsert=True)
    return await get_settings()


@router.get("/admin/transactions")
async def admin_transactions(status: Optional[str] = None, transaction_type: Optional[str] = None,
                             staff: dict = Depends(require_permission("transactions.view"))):
    query = {"deposit_log_deleted": {"$ne": True}}
    if status:
        if status == "pending" and transaction_type == "deposit":
            # Include gateway states that require an administrator's emergency
            # override, while excluding anything already credited.
            query["status"] = {"$in": ["pending", "initiating", "review_required", "failed"]}
            query["credited"] = {"$ne": True}
        else:
            query["status"] = status
    if transaction_type:
        query["type"] = transaction_type
    docs = await db.transactions.find(query).sort("created_at", -1).to_list(500)
    user_ids = list({d.get("user_id") for d in docs if d.get("user_id")})
    users = {}
    if user_ids:
        async for u in db.users.find({"_id": {"$in": [ObjectId(uid) for uid in user_ids if ObjectId.is_valid(uid)]}}):
            users[str(u["_id"])] = {"email": u.get("email", ""), "name": u.get("name", "")}
    return [{**txn_public(d), "user": users.get(d.get("user_id"), {})} for d in docs]


@router.post("/admin/transactions/{transaction_id}/review")
async def review_transaction(transaction_id: str, action: Literal["approve", "reject"],
                             reason: str = "", staff: dict = Depends(require_admin)):
    txn = await db.transactions.find_one({"id": transaction_id})
    if not txn:
        raise HTTPException(status_code=404, detail="Transaction not found")
    if txn.get("type") not in ("deposit", "withdrawal"):
        raise HTTPException(status_code=400, detail="This transaction type cannot be reviewed here")
    # Admin review is an emergency override alongside gateway verification.
    # Never re-credit a deposit that the gateway or another admin already credited.
    if txn.get("type") == "deposit":
        if txn.get("gateway") == "opustack" and txn.get("gateway_mode") == "test" and action == "approve":
            raise HTTPException(status_code=409, detail="Test-mode OpusTack payments cannot be manually credited.")
        if txn.get("credited") or txn.get("status") in ("approved", "credited"):
            raise HTTPException(status_code=409, detail="Deposit has already been credited")
        if txn.get("status") not in ("pending", "initiating", "review_required", "failed"):
            raise HTTPException(status_code=409, detail="This deposit is not available for manual review")
    elif txn.get("status") != "pending":
        raise HTTPException(status_code=409, detail="Transaction is already processing or has been reviewed")

    user_id = txn.get("user_id")
    amount = txn.get("amount")
    if not user_id or not ObjectId.is_valid(user_id):
        raise HTTPException(status_code=400, detail="Transaction has an invalid user reference")
    if not isinstance(amount, (int, float)) or not math.isfinite(float(amount)) or float(amount) <= 0:
        raise HTTPException(status_code=400, detail="Transaction has an invalid amount")

    reason = reason.strip()[:500]
    if action == "reject" and not reason:
        raise HTTPException(status_code=400, detail="A rejection reason is required")
    reviewed_at = datetime.now(timezone.utc).isoformat()
    audit_entry = {"action": action, "reason": reason, "reviewed_at": reviewed_at, "reviewed_by": str(staff["_id"])}

    if txn.get("type") == "deposit":
        if action == "reject":
            result = await db.transactions.update_one(
                {"id": transaction_id, "type": "deposit", "status": {"$in": ["pending", "initiating", "review_required", "failed"]}, "credited": {"$ne": True}},
                {"$set": {"status": "rejected", "reviewed_at": reviewed_at, "reviewed_by": str(staff["_id"]), "review_reason": reason},
                 "$push": {"audit_history": audit_entry}},
            )
            if result.modified_count != 1:
                raise HTTPException(status_code=409, detail="Deposit was already reviewed")
            await db.audit_logs.insert_one({"type":"deposit","action":"rejected","deposit_id":transaction_id,"user_id":user_id,"amount":amount,"method":txn.get("method"),"reviewed_by":str(staff["_id"]),"reason":reason,"at":reviewed_at})
            return {"ok": True, "status": "rejected"}

        # Approval and wallet credit happen in one MongoDB transaction. The
        # pending+uncurated filter makes a second approval impossible.
        session = await client.start_session()
        try:
            async with session.start_transaction():
                fresh_txn = await db.transactions.find_one({"id": transaction_id, "type": "deposit", "status": {"$in": ["pending", "initiating", "review_required", "failed"]}, "credited": {"$ne": True}}, session=session)
                if not fresh_txn:
                    raise HTTPException(status_code=409, detail="Deposit was already reviewed or credited")
                target = await db.users.find_one({"_id": ObjectId(user_id)}, session=session)
                if not target:
                    raise HTTPException(status_code=404, detail="Deposit user not found")

                if transaction_id in (target.get("credited_deposit_ids") or []):
                    raise HTTPException(status_code=409, detail="This deposit has already been credited to the wallet")
                bonus_amount = 0.0
                settings = await get_settings()
                bonus_cap = round(float(settings.get("first_deposit_bonus_cap", FIRST_DEPOSIT_BONUS_CAP)), 2)
                bonus_filter = {"_id": target["_id"], "first_deposit_bonus_awarded": {"$ne": True},
                                "credited_deposit_ids": {"$ne": transaction_id}}
                bonus_amount = min(float(amount), bonus_cap)
                bonus_result = await db.users.update_one(
                    bonus_filter,
                    {"$inc": {"balance": float(amount) + bonus_amount, "total_deposited": float(amount)},
                     "$set": {"first_deposit_bonus_awarded": True}, "$addToSet": {"credited_deposit_ids": transaction_id}},
                    session=session,
                )
                first_bonus = bonus_result.modified_count == 1
                if not first_bonus:
                    bonus_amount = 0.0
                    await db.users.update_one({"_id": target["_id"], "credited_deposit_ids": {"$ne": transaction_id}},
                     {"$inc": {"balance": float(amount), "total_deposited": float(amount)},
                      "$addToSet": {"credited_deposit_ids": transaction_id}}, session=session)

                result = await db.transactions.update_one(
                    {"id": transaction_id, "type": "deposit", "status": {"$in": ["pending", "initiating", "review_required", "failed"]}, "credited": {"$ne": True}},
                    {"$set": {"status": "approved", "credited": True, "reviewed_at": reviewed_at, "reviewed_by": str(staff["_id"]), "review_reason": reason, "first_deposit_bonus": first_bonus, "bonus_amount": round(bonus_amount,2)}, "$push": {"audit_history": audit_entry}},
                    session=session,
                )
                if result.modified_count != 1:
                    raise HTTPException(status_code=409, detail="Deposit was already reviewed")

                if first_bonus and bonus_amount > 0:
                    await db.transactions.insert_one({"id":str(uuid.uuid4()),"reference":f"NB-B-{uuid.uuid4().hex[:10].upper()}","user_id":user_id,"type":"first_deposit_bonus","amount":round(bonus_amount,2),"method":"promotion","status":"credited","deposit_reference":fresh_txn["reference"],"created_at":reviewed_at,"promotion":"100% first deposit bonus up to GHS 100"}, session=session)

                referrer_id = target.get("referred_by")
                if referrer_id and ObjectId.is_valid(referrer_id):
                    referrer = await db.users.find_one({"_id": ObjectId(referrer_id), "role": {"$in": ["admin", "sub_admin"]}}, session=session)
                    if referrer:
                        commission = round(float(amount) * REFERRAL_COMMISSION_RATE, 2)
                        await db.users.update_one({"_id": referrer["_id"]}, {"$inc": {"commission_total": commission}}, session=session)
                        await db.transactions.insert_one({"id":str(uuid.uuid4()),"reference":f"NB-C-{uuid.uuid4().hex[:10].upper()}","user_id":str(referrer["_id"]),"type":"referral_commission","amount":commission,"deposit_amount":float(amount),"referred_user_id":user_id,"method":"referral","status":"earned","commission_rate":REFERRAL_COMMISSION_RATE,"created_at":reviewed_at,"deposit_reference":fresh_txn["reference"]}, session=session)

                await db.audit_logs.insert_one({"type":"deposit","action":"approved","deposit_id":transaction_id,"user_id":user_id,"amount":float(amount),"method":fresh_txn.get("method"),"reviewed_by":str(staff["_id"]),"reviewed_at":reviewed_at,"bonus_amount":round(bonus_amount,2),"at":reviewed_at}, session=session)
        finally:
            await session.end_session()
        return {"ok": True, "status": "approved", "credited_amount": round(float(amount) + bonus_amount, 2), "bonus_amount": round(bonus_amount, 2)}

    if action == "approve":
        # Emergency one-click approval bypasses the staged review sequence.
        # It marks every internal stage approved but does not claim funds were
        # sent; staff must still use Mark paid after the actual transfer.
        all_stages = {
            str(n): {"status": "approved", "approved_at": reviewed_at, "approved_by": str(staff["_id"])}
            for n in (1, 2, 3)
        }
        result = await db.transactions.update_one(
            {"id": transaction_id, "type": "withdrawal", "status": "pending"},
            {"$set": {"status": "approved", "payout_status": "manual_settlement_required",
                      "withdrawal_stages": all_stages, "reviewed_at": reviewed_at,
                      "reviewed_by": str(staff["_id"]), "review_reason": reason},
             "$push": {"audit_history": {**audit_entry, "action": "emergency_approved"}}},
        )
        if result.modified_count != 1:
            raise HTTPException(status_code=409, detail="Withdrawal was already reviewed")
        await db.audit_logs.insert_one({"type": "withdrawal", "action": "emergency_approved",
            "transaction_id": transaction_id, "user_id": user_id, "amount": float(amount),
            "reviewed_by": str(staff["_id"]), "at": reviewed_at})
        return {"ok": True, "status": "approved", "payout_status": "manual_settlement_required"}

    result = await db.transactions.update_one(
        {"id": transaction_id, "type": "withdrawal", "status": "pending"},
        {"$set": {"status": "rejected", "reviewed_at": reviewed_at, "reviewed_by": str(staff["_id"]), "review_reason": reason}, "$push": {"audit_history": audit_entry}},
    )
    if result.modified_count != 1:
        raise HTTPException(status_code=409, detail="Transaction was already reviewed")
    # Withdrawal amounts are deducted at request time; return them once on rejection.
    await db.users.update_one({"_id": ObjectId(user_id)}, {"$inc": {"balance": float(amount)}})
    return {"ok": True, "status": "rejected"}


@router.post("/admin/transactions/{transaction_id}/stages/{stage_number}/approve")
async def approve_withdrawal_stage(transaction_id: str, stage_number: int, staff: dict = Depends(require_admin)):
    """Persist one sequential admin approval milestone for a withdrawal.

    Stage approvals are internal controls, not customer-paid charges. A stage
    cannot be approved until the preceding stage is approved. Completing stage
    3 moves the withdrawal to approved/manual-settlement-required.
    """
    if stage_number not in (1, 2, 3):
        raise HTTPException(status_code=400, detail="Stage number must be 1, 2, or 3")

    txn = await db.transactions.find_one({"id": transaction_id, "type": "withdrawal"})
    if not txn:
        raise HTTPException(status_code=404, detail="Withdrawal not found")
    if txn.get("status") != "pending":
        raise HTTPException(status_code=409, detail="Only a pending withdrawal can have its stages approved")

    # Migrate older withdrawal records safely on first stage review.
    if not isinstance(txn.get("withdrawal_stages"), dict):
        initial_stages = {
            "1": {"status": "pending", "approved_at": None, "approved_by": None},
            "2": {"status": "locked", "approved_at": None, "approved_by": None},
            "3": {"status": "locked", "approved_at": None, "approved_by": None},
        }
        await db.transactions.update_one(
            {"id": transaction_id, "type": "withdrawal", "withdrawal_stages": {"$exists": False}},
            {"$set": {"withdrawal_stages": initial_stages}},
        )
        txn = await db.transactions.find_one({"id": transaction_id, "type": "withdrawal"})

    stages = txn.get("withdrawal_stages") or {}
    current = stages.get(str(stage_number)) or {}
    if current.get("status") == "approved":
        raise HTTPException(status_code=409, detail=f"Stage {stage_number} has already been approved")
    if current.get("status") == "locked":
        raise HTTPException(status_code=409, detail=f"Stage {stage_number} is locked until Stage {stage_number - 1} is approved")
    if stage_number > 1 and (stages.get(str(stage_number - 1)) or {}).get("status") != "approved":
        raise HTTPException(status_code=409, detail=f"Stage {stage_number} cannot be approved before Stage {stage_number - 1}")

    now = datetime.now(timezone.utc).isoformat()
    update_fields = {
        f"withdrawal_stages.{stage_number}.status": "approved",
        f"withdrawal_stages.{stage_number}.approved_at": now,
        f"withdrawal_stages.{stage_number}.approved_by": str(staff["_id"]),
    }
    if stage_number < 3:
        update_fields[f"withdrawal_stages.{stage_number + 1}.status"] = "pending"
    else:
        update_fields.update({"status": "approved", "payout_status": "manual_settlement_required", "reviewed_at": now, "reviewed_by": str(staff["_id"])})

    # Conditional write prevents two admins racing to approve the same stage,
    # and verifies the previous stage is still approved at commit time.
    filter_doc = {"id": transaction_id, "type": "withdrawal", "status": "pending",
                  f"withdrawal_stages.{stage_number}.status": "pending"}
    if stage_number > 1:
        filter_doc[f"withdrawal_stages.{stage_number - 1}.status"] = "approved"
    result = await db.transactions.update_one(
        filter_doc,
        {"$set": update_fields,
         "$push": {"audit_history": {"action": f"stage_{stage_number}_approved", "reviewed_at": now, "reviewed_by": str(staff["_id"]), "reason": ""}}},
    )
    if result.modified_count != 1:
        raise HTTPException(status_code=409, detail="Withdrawal stage changed or was already reviewed; refresh and try again")

    await db.audit_logs.insert_one({
        "type": "withdrawal", "action": f"stage_{stage_number}_approved", "transaction_id": transaction_id,
        "user_id": txn.get("user_id"), "amount": txn.get("amount"), "stage": stage_number,
        "reviewed_by": str(staff["_id"]), "at": now,
    })
    next_stage = stage_number + 1 if stage_number < 3 else None
    return {
        "ok": True,
        "stage": stage_number,
        "stage_status": "approved",
        "next_stage": next_stage,
        "next_stage_status": "pending" if next_stage else None,
        "withdrawal_status": "approved" if stage_number == 3 else "pending",
        "payout_status": "manual_settlement_required" if stage_number == 3 else None,
        "message": ("All review stages approved. Complete the payout through the configured settlement account, then mark it paid." if stage_number == 3 else f"Stage {stage_number} approved. Stage {next_stage} is now available for admin review."),
    }


@router.post("/admin/transactions/{transaction_id}/mark-paid")
async def mark_manual_withdrawal_paid(transaction_id: str, staff: dict = Depends(require_admin)):
    now = datetime.now(timezone.utc).isoformat()
    txn = await db.transactions.find_one_and_update(
        {"id": transaction_id, "type": "withdrawal", "status": "approved", "payout_status": "manual_settlement_required"},
        {"$set": {"status": "paid", "payout_status": "manual_settlement_paid", "paid_at": now,
                  "marked_paid_by": str(staff["_id"])}},
        return_document=ReturnDocument.AFTER,
    )
    if not txn:
        raise HTTPException(status_code=409, detail="Only an approved manual-settlement withdrawal can be marked paid.")
    await db.audit_logs.insert_one({"type": "withdrawal", "action": "manual_settlement_marked_paid", "transaction_id": transaction_id,
                                   "user_id": txn.get("user_id"), "amount": txn.get("amount"),
                                   "marked_paid_by": str(staff["_id"]), "at": now})
    return {"ok": True, "status": "paid", "payout_status": "manual_settlement_paid"}


@router.get("/admin/users")
async def list_users(admin: dict = Depends(require_permission("users.view"))):
    docs = await db.users.find().sort("created_at", -1).to_list(500)
    referrer_ids = [d.get("referred_by") for d in docs if d.get("referred_by") and ObjectId.is_valid(str(d.get("referred_by")))]
    referrers = {}
    if referrer_ids:
        async for ref in db.users.find({"_id": {"$in": [ObjectId(x) for x in set(referrer_ids)]}}):
            referrers[str(ref["_id"])] = {"code": ref.get("referral_code", ""), "name": ref.get("name", ""), "role": ref.get("role", "")}
    return [
        {"id": str(d["_id"]), "email": d["email"], "name": d.get("name", ""),
         "role": d.get("role", "user"), "permissions": d.get("permissions", []), "balance": round(d.get("balance", 0.0), 2),
         "referral_code": d.get("referral_code", ""), "referral_used": referrers.get(str(d.get("referred_by")), {}).get("code", d.get("referral_code_used", d.get("referral_used", ""))),
         "referrer_name": referrers.get(str(d.get("referred_by")), {}).get("name", ""),
         "commission_total": round(d.get("commission_total", 0.0), 2),
         "phone": d.get("phone", ""), "created_at": d.get("created_at") }
        for d in docs
    ]


@router.delete("/admin/users/{user_id}")
async def delete_global_user(user_id: str, admin: dict = Depends(require_permission("users.manage"))):
    if not ObjectId.is_valid(user_id):
        raise HTTPException(status_code=400, detail="Invalid user id")
    target = await db.users.find_one({"_id": ObjectId(user_id)})
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    if str(target["_id"]) == str(admin["_id"]):
        raise HTTPException(status_code=400, detail="You cannot delete your own account here")
    if target.get("role") in {"super_admin", "admin", "sub_admin"}:
        raise HTTPException(status_code=403, detail="Global User Profiles can only delete regular user accounts; use Staff & Access Control for staff.")
    await db.users.delete_one({"_id": target["_id"]})
    return {"ok": True}


@router.put("/admin/users/{user_id}/role")
async def set_user_role(user_id: str, body: RoleInput, admin: dict = Depends(require_permission("users.manage"))):
    if body.role not in ("user", "sub_admin", "admin"):
        raise HTTPException(status_code=400, detail="Invalid role")
    if not ObjectId.is_valid(user_id):
        raise HTTPException(status_code=400, detail="Invalid user id")
    target = await db.users.find_one({"_id": ObjectId(user_id)})
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    if target.get("role") == "super_admin":
        raise HTTPException(status_code=403, detail="Super Admin accounts cannot be modified")
    if admin.get("role") == "admin" and target.get("role") == "admin":
        raise HTTPException(status_code=403, detail="Admins cannot modify or demote Admin accounts")
    if admin.get("role") == "admin" and body.role == "admin":
        raise HTTPException(status_code=403, detail="Only Super Admins can create or promote Admin accounts")
    updates = {"role": body.role}
    if body.role in ("admin", "sub_admin") and not target.get("referral_code"):
        updates["referral_code"] = await unique_code(db.users, "referral_code", 8)
    updates["permissions"] = [] if body.role == "sub_admin" else ALL_SUBADMIN_PERMISSIONS
    await db.users.update_one({"_id": target["_id"]}, {"$set": updates})
    return {"ok": True, "role": body.role, "permissions": updates["permissions"], "referral_code": updates.get("referral_code", target.get("referral_code", ""))}


@router.get("/admin/reports/summary")
async def reports_summary(staff: dict = Depends(require_permission("reports.view"))):
    pending = await db.transactions.count_documents({"status": "pending"})
    approved_deposits = await db.transactions.aggregate([
        {"$match": {"type": "deposit", "status": "approved"}},
        {"$group": {"_id": None, "total": {"$sum": "$amount"}, "count": {"$sum": 1}}},
    ]).to_list(1)
    withdrawals = await db.transactions.aggregate([
        {"$match": {"type": "withdrawal", "status": "paid"}},
        {"$group": {"_id": None, "total": {"$sum": "$amount"}, "count": {"$sum": 1}}},
    ]).to_list(1)
    return {
        "pending_transactions": pending,
        "approved_deposits": {"count": approved_deposits[0]["count"] if approved_deposits else 0, "total": round(approved_deposits[0]["total"] if approved_deposits else 0, 2)},
        "paid_withdrawals": {"count": withdrawals[0]["count"] if withdrawals else 0, "total": round(withdrawals[0]["total"] if withdrawals else 0, 2)},
        "users": await db.users.count_documents({}),
        "events": await db.events.count_documents({}),
    }

@router.get("/admin/promotions")
async def read_promotions(admin: dict = Depends(require_permission("promotions.manage"))):
    doc = await db.settings.find_one({"_id": "promotions"}) or {}
    return {"enabled": bool(doc.get("enabled", False)), "message": doc.get("message", "")[:200]}

@router.put("/admin/promotions")
async def update_promotions(enabled: bool, message: str = "", admin: dict = Depends(require_permission("promotions.manage"))):
    message = message.strip()[:200]
    await db.settings.update_one({"_id": "promotions"}, {"$set": {"enabled": enabled, "message": message}}, upsert=True)
    return {"enabled": enabled, "message": message}

# ------------------------------------------------------------------ sports events
def live_event_minute(doc: dict) -> int:
    """Calculate a persisted UTC match clock, including both half boundaries."""
    status = doc.get("status")
    if status == "finished":
        return min(95, max(0, int(doc.get("minute", 95) or 0)))
    if status != "live" or not doc.get("clock_started_at"):
        return min(95, max(0, int(doc.get("minute", 0) or 0)))
    try:
        started = datetime.fromisoformat(str(doc["clock_started_at"]))
        if started.tzinfo is None:
            started = started.replace(tzinfo=timezone.utc)
        elapsed = max(0, int((datetime.now(timezone.utc) - started).total_seconds() // 60))
    except (TypeError, ValueError):
        elapsed = 0
    base = int(doc.get("clock_base_minute", 0) or 0)
    half = int(doc.get("clock_half", 1) or 1)
    if half == 1:
        return min(48, max(0, base + elapsed))
    return min(95, max(46, base + elapsed))


def build_auto_goal_schedule(event_id: str, home_goals: int, away_goals: int) -> list:
    """Create a deterministic goal plan distributed across both match halves."""
    home_count = max(0, min(10, int(home_goals or 0)))
    away_count = max(0, min(10, int(away_goals or 0)))
    labels = ["home"] * home_count + ["away"] * away_count
    if not labels:
        return []

    seed = int(hashlib.sha256(str(event_id).encode("utf-8")).hexdigest()[:8], 16)
    rng = random.Random(seed)
    rng.shuffle(labels)

    total = len(labels)
    # For two or more goals, reserve at least one for each half. A single
    # goal is assigned to either half deterministically, rather than always HT.
    first_count = (1 if rng.random() < 0.5 else 0) if total == 1 else (total + 1) // 2
    first_labels, second_labels = labels[:first_count], labels[first_count:]

    def spread_goals(goal_labels: list, start_minute: int, end_minute: int) -> list:
        if not goal_labels:
            return []
        chosen = sorted(rng.sample(range(start_minute, end_minute + 1), len(goal_labels)))
        return [{"minute": minute, "side": side} for minute, side in zip(chosen, goal_labels)]

    schedule = spread_goals(first_labels, 6, 42)
    schedule.extend(spread_goals(second_labels, 50, 88))
    return sorted(schedule, key=lambda item: (item["minute"], item["side"]))


async def auto_score_scheduler():
    """UTC-driven match lifecycle, clock phases and idempotent ticket settlement."""
    logger = logging.getLogger("nexusbet.auto_score")
    while True:
        try:
            now = datetime.now(timezone.utc)
            docs = await db.events.find({
                "sport": {"$ne": "Virtual Football"},
                "status": {"$in": ["open", "scheduled", "live", "halftime"]},
            }).to_list(1000)
            for event in docs:
                event_id = event.get("id")
                if not event_id:
                    continue
                status = event.get("status")
                if status in {"open", "scheduled"}:
                    raw_kickoff = event.get("kickoff_at")
                    try:
                        kickoff = datetime.fromisoformat(str(raw_kickoff).replace("Z", "+00:00")) if raw_kickoff else None
                        if kickoff and kickoff.tzinfo is None:
                            kickoff = kickoff.replace(tzinfo=timezone.utc)
                    except (TypeError, ValueError):
                        kickoff = None
                    if kickoff and now >= kickoff:
                        started = kickoff
                        await db.events.update_one(
                            {"id": event_id, "status": status},
                            {"$set": {"status": "live", "minute": 0, "clock_half": 1,
                                      "clock_base_minute": 0, "clock_started_at": started.isoformat(),
                                      "started_at": started.isoformat()}},
                        )
                    continue

                if status == "halftime":
                    raw_ht_start = event.get("halftime_started_at")
                    try:
                        ht_start = datetime.fromisoformat(str(raw_ht_start or ""))
                        if ht_start.tzinfo is None:
                            ht_start = ht_start.replace(tzinfo=timezone.utc)
                    except (TypeError, ValueError):
                        # Repair legacy/malformed HT records once. Without persisting
                        # this anchor, resetting it to `now` on every 5s scheduler
                        # pass would keep those matches in HT forever.
                        ht_start = now
                        await db.events.update_one(
                            {"id": event_id, "status": "halftime", "halftime_started_at": raw_ht_start},
                            {"$set": {"halftime_started_at": ht_start.isoformat()}},
                        )
                    if (now - ht_start).total_seconds() >= 15 * 60:
                        await db.events.update_one(
                            {"id": event_id, "status": "halftime"},
                            {"$set": {"status": "live", "minute": 46, "clock_half": 2,
                                      "clock_base_minute": 46, "clock_started_at": (ht_start + timedelta(minutes=15)).isoformat(),
                                      "second_half_started_at": (ht_start + timedelta(minutes=15)).isoformat()},
                             "$unset": {"halftime_started_at": ""}},
                        )
                    continue

                if status != "live":
                    continue
                minute = live_event_minute(event)
                half = int(event.get("clock_half", 1) or 1)
                home_score = int(event.get("home_score", 0) or 0)
                away_score = int(event.get("away_score", 0) or 0)

                # Optional Admin-configured score simulation remains opt-in.
                if event.get("auto_score_enabled"):
                    schedule = event.get("auto_goal_schedule") or build_auto_goal_schedule(
                        event_id, event.get("target_home_score", 0), event.get("target_away_score", 0)
                    )
                    home_score = sum(1 for goal in schedule if goal.get("side") == "home" and int(goal.get("minute", 0)) <= minute)
                    away_score = sum(1 for goal in schedule if goal.get("side") == "away" and int(goal.get("minute", 0)) <= minute)

                if half == 1 and minute >= 48:
                    await db.events.update_one(
                        {"id": event_id, "status": "live", "clock_half": 1},
                        {"$set": {"home_score": home_score, "away_score": away_score,
                                  "status": "halftime", "minute": 45, "clock_base_minute": 45,
                                  "clock_started_at": None, "halftime_home_score": home_score,
                                  "halftime_away_score": away_score, "halftime_started_at": now.isoformat()}},
                    )
                    continue

                if half == 2 and minute >= 95:
                    result = "home" if home_score > away_score else "away" if away_score > home_score else "draw"
                    changed = await db.events.update_one(
                        {"id": event_id, "status": "live", "clock_half": 2},
                        {"$set": {"home_score": home_score, "away_score": away_score,
                                  "minute": 95, "clock_base_minute": 95, "clock_started_at": None,
                                  "status": "finished", "result": result, "finished_at": now.isoformat()}},
                    )
                    if changed.modified_count:
                        await settle_event_bets(event_id, result)
                        await settle_ticket_event(event_id, result)
                    continue

                updates = {"minute": minute}
                if event.get("auto_score_enabled"):
                    updates.update({"home_score": home_score, "away_score": away_score})
                if any(event.get(k) != v for k, v in updates.items()):
                    await db.events.update_one({"id": event_id, "status": "live"}, {"$set": updates})
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Automatic match progression tick failed")
        await asyncio.sleep(1)


def validate_uploaded_crest(value: Optional[str]) -> Optional[str]:
    """Validate and retain small image data URLs in MongoDB (Render disk is ephemeral)."""
    if value in (None, ""):
        return None
    match = re.fullmatch(r"data:(image/png|image/jpeg|image/webp);base64,([A-Za-z0-9+/]+={0,2})", value)
    if not match:
        raise HTTPException(status_code=400, detail="Team crest must be a PNG, JPG or WEBP image.")
    try:
        raw = base64.b64decode(match.group(2), validate=True)
    except Exception:
        raise HTTPException(status_code=400, detail="The uploaded team crest is not a valid image.")
    if not raw or len(raw) > 2 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Each team crest must be 2MB or smaller.")
    mime = match.group(1)
    valid_signature = (
        (mime == "image/png" and raw.startswith(b"\x89PNG\r\n\x1a\n")) or
        (mime == "image/jpeg" and raw.startswith(b"\xff\xd8\xff")) or
        (mime == "image/webp" and len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP")
    )
    if not valid_signature:
        raise HTTPException(status_code=400, detail="The file content does not match its image type.")
    return value


def event_crest_url(event_id: str, side: str) -> str:
    return f"/events/{event_id}/crest/{side}"


async def save_event_crest(event_id: str, side: str, data_url: Optional[str]) -> None:
    key = f"{event_id}:{side}"
    if not data_url:
        await db.event_crests.delete_one({"_id": key})
        return
    header, encoded = data_url.split(",", 1)
    mime = header[5:].split(";", 1)[0]
    raw = base64.b64decode(encoded, validate=True)
    await db.event_crests.update_one(
        {"_id": key},
        {"$set": {"content_type": mime, "data": raw, "updated_at": datetime.now(timezone.utc).isoformat()}},
        upsert=True,
    )


def event_public(doc: dict) -> dict:
    minute = live_event_minute(doc)
    return {
        "id": doc["id"],
        "sport": doc["sport"],
        "league": doc["league"],
        "home": doc["home"],
        "away": doc["away"],
        "odds": {
            "home": round(doc["odds_home"], 2),
            "draw": round(doc["odds_draw"], 2) if doc.get("odds_draw") is not None else None,
            "away": round(doc["odds_away"], 2),
        },
        "status": doc["status"],
        "phase": "halftime" if doc.get("status") == "halftime" else ("live" if doc.get("status") == "live" else ("paused" if doc.get("status") == "paused" else ("finished" if doc.get("status") == "finished" else "scheduled"))),
        "minute": minute,
        "clock_half": int(doc.get("clock_half", 1) or 1),
        "score": {"home": int(doc.get("home_score", 0) or 0), "away": int(doc.get("away_score", 0) or 0)},
        "halftime_score": {"home": doc.get("halftime_home_score"), "away": doc.get("halftime_away_score")},
        "result": doc.get("result"),
        "booking_code": doc.get("booking_code") or f"NBM-{doc['id'][:8].upper()}",
        "kickoff_at": doc.get("kickoff_at"),
        "started_at": doc.get("started_at"),
        "clock_started_at": doc.get("clock_started_at"),
        "halftime_started_at": doc.get("halftime_started_at"),
        "second_half_started_at": doc.get("second_half_started_at"),
        "finished_at": doc.get("finished_at"),
        "created_at": doc.get("created_at"),
        "home_logo_url": doc.get("home_logo_url"),
        "away_logo_url": doc.get("away_logo_url"),
        "auto_score_enabled": bool(doc.get("auto_score_enabled", False)),
        "target_home_score": int(doc.get("target_home_score", 0) or 0),
        "target_away_score": int(doc.get("target_away_score", 0) or 0),
    }

async def hydrate_event_team_assets(doc: dict) -> dict:
    if not doc.get("sport") or str(doc.get("sport")).lower() == "virtual football":
        return doc
    # Event records are hydrated and persisted once. Avoid two team-catalogue
    # reads plus a write for every fixture on every home-page refresh.
    home_missing = not doc.get("home_logo_url") or not doc.get("home_team_id")
    away_missing = not doc.get("away_logo_url") or not doc.get("away_team_id")
    if not home_missing and not away_missing:
        return doc
    home, away = await asyncio.gather(
        team_asset(doc.get("home", ""), doc.get("league")) if home_missing else asyncio.sleep(0, result={}),
        team_asset(doc.get("away", ""), doc.get("league")) if away_missing else asyncio.sleep(0, result={}),
    )
    updates = {}
    if home_missing:
        updates.update({"home_logo_url": doc.get("home_logo_url") or home.get("logo_url"), "home_team_id": home.get("team_id")})
    if away_missing:
        updates.update({"away_logo_url": doc.get("away_logo_url") or away.get("logo_url"), "away_team_id": away.get("team_id")})
    updates = {key: value for key, value in updates.items() if value is not None and doc.get(key) != value}
    if updates:
        await db.events.update_one({"_id": doc["_id"]}, {"$set": updates})
        doc.update(updates)
    return doc

@router.get("/leagues")
async def list_leagues():
    rows=[]
    for slug, league in LEAGUE_CATALOG.items():
        teams = await db.teams.find({"league_slug": slug, "season": league["season"]}).sort("name", 1).to_list(30)
        if not teams:
            teams=[{"name":name, "logo_url":None, "provider_team_id":None} for name in league["teams"]]
        rows.append({"slug":slug,"name":league["name"],"country":league["country"],"season":league["season"],"team_count":len(league["teams"]),"teams":[{"name":t.get("name"),"logo_url":t.get("logo_url"),"team_id":t.get("provider_team_id")} for t in teams]})
    return rows

@router.get("/leagues/{slug}")
async def league_detail(slug: str):
    league=LEAGUE_CATALOG.get(slug)
    if not league:
        raise HTTPException(status_code=404, detail="League not found")
    teams=await db.teams.find({"league_slug":slug,"season":league["season"]}).sort("name",1).to_list(30)
    if not teams:
        teams=[{"name":name,"logo_url":None,"provider_team_id":None} for name in league["teams"]]
    return {"slug":slug,"name":league["name"],"country":league["country"],"season":league["season"],"team_count":len(league["teams"]),"teams":[{"name":t.get("name"),"logo_url":t.get("logo_url"),"team_id":t.get("provider_team_id")} for t in teams]}

@router.get("/events/{event_id}/crest/{side}")
async def get_event_crest(event_id: str, side: str):
    if side not in {"home", "away"}:
        raise HTTPException(status_code=404, detail="Team crest not found")
    crest = await db.event_crests.find_one({"_id": f"{event_id}:{side}"})
    if not crest:
        raise HTTPException(status_code=404, detail="Team crest not found")
    return Response(
        content=bytes(crest["data"]),
        media_type=crest.get("content_type", "application/octet-stream"),
        headers={"Cache-Control": "public, max-age=3600"},
    )


@router.get("/winners/recent")
async def recent_winners(limit: int = 12):
    """Public, privacy-preserving winner ticker sourced only from settled tickets."""
    safe_limit = max(1, min(int(limit), 30))
    docs = await db.tickets.find({"status": "won", "payout": {"$gt": 0}}).sort("settled_at", -1).limit(safe_limit).to_list(safe_limit)
    return [{
        "id": str(doc.get("id") or doc.get("_id")),
        "label": "Verified winner",
        "payout": round(float(doc.get("payout", 0) or 0), 2),
        "settled_at": doc.get("settled_at") or doc.get("created_at"),
    } for doc in docs]


@router.get("/events")
async def list_events(sport: Optional[str] = None, q: Optional[str] = None,
                      status: Optional[str] = "open", limit: int = 40, skip: int = 0):
    # Public fixture feed must include every Admin-created fixture in db.events.
    # Exclude only Virtual Football records case-insensitively because those are
    # served by their dedicated endpoint. Do not whitelist statuses for status=all:
    # legacy/imported records may have additional status values and should not
    # silently disappear from the public feed.
    query = {"$expr": {"$ne": [{"$toLower": {"$ifNull": ["$sport", ""]}}, "virtual football"]}}
    if status in ("open", "scheduled", "live", "halftime", "paused", "finished", "cancelled"):
        query["status"] = status
    elif status == "all":
        pass
    if sport and sport != "all":
        query["sport"] = sport
    if q:
        query["$or"] = [
            {"home": {"$regex": q, "$options": "i"}},
            {"away": {"$regex": q, "$options": "i"}},
            {"league": {"$regex": q, "$options": "i"}},
        ]
    limit = max(1, min(limit, 500))
    docs = await db.events.find(query).sort([("kickoff_at", 1), ("created_at", -1)]).skip(max(0, skip)).limit(limit).to_list(limit)
    # Hydrate independent event assets concurrently; never serialize per-event lookups.
    docs = await asyncio.gather(*(hydrate_event_team_assets(d) for d in docs))
    return [event_public(d) for d in docs]

@router.get("/events/meta")
async def events_meta():
    pipeline = [
        {"$match": {"status": "open"}},
        {"$group": {"_id": "$sport", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
    ]
    rows = await db.events.aggregate(pipeline).to_list(50)
    sports = [{"sport": r["_id"], "count": r["count"]} for r in rows if r["_id"]]
    return {"sports": sports, "total": sum(s["count"] for s in sports)}


@router.get("/admin/events")
async def list_admin_events(limit: int = 100, skip: int = 0,
                            staff: dict = Depends(require_permission("events.manage"))):
    """Admin-only event feed: newest-created first so recently added fixtures
    remain immediately visible and controllable regardless of kickoff date."""
    safe_limit = max(1, min(int(limit), 200))
    safe_skip = max(0, int(skip))
    query = {"sport": {"$ne": "Virtual Football"}}
    docs = await db.events.find(query).sort("created_at", -1).skip(safe_skip).limit(safe_limit).to_list(safe_limit)
    docs = await asyncio.gather(*(hydrate_event_team_assets(d) for d in docs))
    return [event_public(d) for d in docs]


@router.post("/admin/events")
async def create_event(body: EventInput, staff: dict = Depends(require_permission("events.manage"))):
    uuid_event_id = uuid.uuid4()
    home_crest = validate_uploaded_crest(body.home_logo_url)
    away_crest = validate_uploaded_crest(body.away_logo_url)
    doc = {
        "id": str(uuid_event_id),
        "sport": body.sport,
        "league": body.league,
        "home": body.home,
        "away": body.away,
        "home_logo_url": event_crest_url(str(uuid_event_id), "home") if home_crest else None,
        "away_logo_url": event_crest_url(str(uuid_event_id), "away") if away_crest else None,
        "odds_home": body.odds_home,
        "odds_draw": body.odds_draw if body.sport.strip().lower() not in {"basketball", "tennis"} else None,
        "odds_away": body.odds_away,
        "status": "open",
        "minute": 0,
        "clock_half": 1,
        "clock_base_minute": 0,
        "clock_started_at": None,
        "home_score": 0,
        "away_score": 0,
        "auto_score_enabled": bool(body.auto_score_enabled),
        "target_home_score": int(body.target_home_score or 0),
        "target_away_score": int(body.target_away_score or 0),
        "auto_goal_schedule": build_auto_goal_schedule(str(uuid_event_id), body.target_home_score, body.target_away_score) if body.auto_score_enabled else [],
        "halftime_home_score": None,
        "halftime_away_score": None,
        "result": None,
        "booking_code": f"NBM-{uuid.uuid4().hex[:8].upper()}",
        "kickoff_at": normalize_kickoff_utc(body.kickoff_at),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    await db.events.insert_one(doc)
    if home_crest:
        await save_event_crest(doc["id"], "home", home_crest)
    if away_crest:
        await save_event_crest(doc["id"], "away", away_crest)
    doc = await hydrate_event_team_assets(doc)
    return event_public(doc)


@router.put("/admin/events/{event_id}")
async def update_event(event_id: str, body: EventInput, staff: dict = Depends(require_permission("events.manage"))):
    values = {
        "sport": body.sport.strip(), "league": body.league.strip(),
        "home": body.home.strip(), "away": body.away.strip(),
        "odds_home": round(body.odds_home, 2),
        "odds_draw": round(body.odds_draw, 2) if body.odds_draw is not None and body.sport.strip().lower() not in {"basketball", "tennis"} else None,
        "odds_away": round(body.odds_away, 2),
        "kickoff_at": normalize_kickoff_utc(body.kickoff_at),
        "auto_score_enabled": bool(body.auto_score_enabled),
        "target_home_score": int(body.target_home_score or 0),
        "target_away_score": int(body.target_away_score or 0),
        "auto_goal_schedule": build_auto_goal_schedule(event_id, body.target_home_score, body.target_away_score) if body.auto_score_enabled else [],
    }
    if "home_logo_url" in body.model_fields_set:
        home_crest = validate_uploaded_crest(body.home_logo_url)
        await save_event_crest(event_id, "home", home_crest)
        values["home_logo_url"] = event_crest_url(event_id, "home") if home_crest else None
    if "away_logo_url" in body.model_fields_set:
        away_crest = validate_uploaded_crest(body.away_logo_url)
        await save_event_crest(event_id, "away", away_crest)
        values["away_logo_url"] = event_crest_url(event_id, "away") if away_crest else None
    if not all(values[k] for k in ("sport", "league", "home", "away")):
        raise HTTPException(status_code=400, detail="Sport, league and team names are required")
    result = await db.events.update_one({"id": event_id}, {"$set": values})
    if result.matched_count != 1:
        raise HTTPException(status_code=404, detail="Event not found")
    doc = await db.events.find_one({"id": event_id})
    doc = await hydrate_event_team_assets(doc)
    return event_public(doc)


@router.delete("/admin/events/clear")
async def clear_unused_events(staff: dict = Depends(require_permission("events.manage"))):
    """Clear fixture records only when no bet or ticket history references them."""
    docs = await db.events.find({"sport": {"$ne": "Virtual Football"}}).to_list(500)
    deleted = 0
    skipped = 0
    for event in docs:
        event_id = event.get("id")
        if not event_id:
            continue
        bet_count = await db.bets.count_documents({"event_id": event_id})
        ticket_count = await db.tickets.count_documents({"selections.event_id": event_id})
        if bet_count or ticket_count:
            skipped += 1
            continue
        await db.events.delete_one({"id": event_id})
        await db.event_crests.delete_many({"_id": {"$in": [f"{event_id}:home", f"{event_id}:away"]}})
        deleted += 1
    return {"ok": True, "deleted": deleted, "skipped_with_betting_history": skipped}


@router.delete("/admin/events/{event_id}")
async def delete_event(event_id: str, staff: dict = Depends(require_permission("events.manage"))):
    event = await db.events.find_one({"id": event_id})
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    bet_count = await db.bets.count_documents({"event_id": event_id})
    ticket_count = await db.tickets.count_documents({"selections.event_id": event_id})
    if bet_count or ticket_count:
        raise HTTPException(status_code=409, detail="This event has betting records and cannot be deleted. Finish and settle it to preserve ticket history.")
    await db.events.delete_one({"id": event_id})
    await db.event_crests.delete_many({"_id": {"$in": [f"{event_id}:home", f"{event_id}:away"]}})
    return {"ok": True}



@router.get("/admin/permissions")
async def available_permissions(admin: dict = Depends(require_admin)):
    return {"permissions": ALL_SUBADMIN_PERMISSIONS, "groups": ROLE_PERMISSIONS}


@router.put("/admin/users/{user_id}/permissions")
async def set_user_permissions(user_id: str, body: PermissionsInput, admin: dict = Depends(require_admin)):
    if not ObjectId.is_valid(user_id):
        raise HTTPException(status_code=400, detail="Invalid user id")
    target = await db.users.find_one({"_id": ObjectId(user_id)})
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    if target.get("role") != "sub_admin":
        raise HTTPException(status_code=400, detail="Permissions can only be assigned to sub-admins")
    permissions = sorted(set(body.permissions))
    invalid = [p for p in permissions if p not in ALL_SUBADMIN_PERMISSIONS]
    if invalid:
        raise HTTPException(status_code=400, detail={"invalid_permissions": invalid})
    await db.users.update_one({"_id": ObjectId(user_id)}, {"$set": {"permissions": permissions}})
    return {"ok": True, "permissions": permissions}


# ------------------------------------------------------------------ startup and demo data
async def seed_admin():
    admin_email = os.environ["ADMIN_EMAIL"].lower()
    admin_password = os.environ["ADMIN_PASSWORD"]
    existing = await db.users.find_one({"email": admin_email})
    if existing is None:
        referral_code = await unique_code(db.users, "referral_code", 8)
        await db.users.insert_one({
            "email": admin_email,
            "password_hash": hash_password(admin_password),
            "name": "Super Admin",
            "role": "super_admin",
            "balance": STAFF_STARTING_DEMO_BALANCE,
            "total_deposited": 0.0,
            "commission_total": 0.0,
            "referral_code": referral_code,
            "permissions": ALL_SUBADMIN_PERMISSIONS,
            "created_at": datetime.now(timezone.utc).isoformat(),
        })
    else:
        updates = {"role": "super_admin" if existing.get("role") == "admin" else existing.get("role", "super_admin")}
        if not existing.get("referral_code"):
            updates["referral_code"] = await unique_code(db.users, "referral_code", 8)
        updates["commission_total"] = existing.get("commission_total", 0.0)
        if not verify_password(admin_password, existing["password_hash"]):
            updates["password_hash"] = hash_password(admin_password)
        await db.users.update_one({"email": admin_email}, {"$set": updates})


async def normalize_legacy_football_events():
    # Replace the fake football team names shipped by earlier builds while
    # preserving event IDs so existing tickets continue to resolve.
    replacements = {
        "Cyber City FC": "Arsenal", "Neon United": "Manchester United",
        "Real Volt": "FC Barcelona", "Atletico Pulse": "Real Madrid",
        "Inter Circuit": "Inter", "AC Matrix": "AC Milan",
    }
    for old, new in replacements.items():
        await db.events.update_many({"home": old}, {"$set": {"home": new}})
        await db.events.update_many({"away": old}, {"$set": {"away": new}})


async def seed_events():
    if await db.events.count_documents({}) > 0:
        return
    samples = [
        ("Football", "Premier League", "Arsenal", "Manchester United", 2.10, 3.40, 3.25),
        ("Football", "LaLiga", "FC Barcelona", "Real Madrid", 1.85, 3.60, 4.10),
        ("Basketball", "NBA Nexus", "Los Angeles Lakers", "Chicago Bulls", 1.65, 12.0, 2.30),
        ("Tennis", "Grand Circuit", "A. Volkov", "M. Reyes", 1.55, 15.0, 2.55),
        ("eSports", "Valorant Masters", "Team Flux", "Team Cipher", 1.95, 20.0, 1.90),
        ("Football", "Serie A", "Inter", "AC Milan", 2.40, 3.20, 2.95),
    ]
    for sport, league, home, away, oh, od, oa in samples:
        await db.events.insert_one({
            "id": str(uuid.uuid4()),
            "sport": sport, "league": league, "home": home, "away": away,
            "odds_home": oh, "odds_draw": od, "odds_away": oa,
            "status": "open", "result": None,
            "created_at": datetime.now(timezone.utc).isoformat(),
        })





@router.get("/")
async def root():
    return {"message": "NexusBet API"}





