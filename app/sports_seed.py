"""Idempotent demo data. Run: python -m app.sports_seed"""
import asyncio
from dotenv import load_dotenv
load_dotenv()
from datetime import timedelta
from app.routers.internal_sports import db, now, Match, Team, League, indexes

async def seed():
    await indexes()
    for id, name, sport in [
        ("gh-football","Ghana Premier League","football"),
        ("demo-basketball","Demo Basketball League","basketball")]:
        await db.sports_leagues.update_one({"id":id},{"$setOnInsert":League(id=id,name=name,sport=sport).model_dump()},upsert=True)
    for id,name in [("hearts","Hearts of Oak"),("kotoko","Asante Kotoko"),
                    ("stars","Medeama"),("lions","Heart of Lions"),
                    ("accra","Accra Basketball"),("tema","Tema Basketball"),
                    ("kumasi","Kumasi Basketball"),("cape","Cape Coast Basketball")]:
        await db.sports_teams.update_one({"id":id},{"$setOnInsert":Team(id=id,name=name).model_dump()},upsert=True)
    current=now()
    for id,sport,league,home,away,offset in [
        ("demo-football-live","football","gh-football","hearts","kotoko",-1200),
        ("demo-football-next","football","gh-football","stars","lions",7200),
        ("demo-basketball-live","basketball","demo-basketball","accra","tema",-600),
        ("demo-basketball-next","basketball","demo-basketball","kumasi","cape",10800)]:
        live=offset<0
        odds={"1X2":{"home":2.2,"draw":3.1,"away":3.0}} if sport=="football" else {"moneyline":{"home":1.9,"away":1.95}}
        m=Match(id=id,sport=sport,league_id=league,home_id=home,away_id=away,
                kickoff_at=current+timedelta(seconds=offset),status="live" if live else "upcoming",
                clock_seconds=-offset if live else 0,odds=odds,simulation=True)
        await db.sports_matches.update_one({"id":id},{"$setOnInsert":m.model_dump()},upsert=True)

if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv()
    asyncio.run(seed())
