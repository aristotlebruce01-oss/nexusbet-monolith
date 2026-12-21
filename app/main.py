from dotenv import load_dotenv
load_dotenv()  # Load environment variables first!

import asyncio
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.routers import nexusbet, aviator, internal_sports
import os

app = FastAPI(title="NexusBet Monolith API")
app.include_router(internal_sports.router)
_sports_task = None

import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# CORS setup for your Vercel frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=[x.strip() for x in os.getenv("CORS_ORIGINS", "http://localhost:3000,http://localhost:5173").split(",") if x.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Startup hooks for database tables/seeds
_auto_score_task = None

@app.on_event("startup")
def startup_event():
    if hasattr(aviator, "startup_initialize_super_admin"):
        aviator.startup_initialize_super_admin()
    
        

# Health check route for your keep-alive ping
@app.get("/health")
def health_check():
    return {"status": "ok"}

# Mount the two apps under their new URL prefixes
app.include_router(nexusbet.router, prefix="/api", tags=["NexusBet"])
app.include_router(aviator.router, prefix="", tags=["Aviator"])


@app.on_event("startup")
async def on_startup():
    global _sports_task
    await internal_sports.indexes()
    if os.getenv("SPORTS_DEMO_SEED", "true").lower() == "true":
        from app.sports_seed import seed
        await seed()
    _sports_task = asyncio.create_task(internal_sports.scheduler(), name="internal-sports")
    await nexusbet.db.users.create_index("email", unique=True)
    await nexusbet.db.users.create_index("referral_code", unique=True, sparse=True)
    await nexusbet.db.events.create_index("id", unique=True)
    await nexusbet.db.events.create_index("kickoff_at")
    await nexusbet.db.transactions.create_index("transaction_reference", unique=True, sparse=True)
    await nexusbet.db.audit_logs.create_index("at")

    await nexusbet.seed_admin()
    await nexusbet.normalize_legacy_football_events()
    await nexusbet.seed_events()
    await nexusbet.sync_league_catalog()
    await nexusbet.db.settings.update_one({"_id": "global"}, {"$setOnInsert": nexusbet.DEFAULT_SETTINGS}, upsert=True)
    global _auto_score_task
    if _auto_score_task is None or _auto_score_task.done():
        _auto_score_task = asyncio.create_task(nexusbet.auto_score_scheduler(), name="nexusbet-auto-score-scheduler")
    logger.info("NexusBet backend ready")



@app.on_event("shutdown")
async def shutdown_db_client():
   global _auto_score_task, _sports_task
   if _sports_task:
       _sports_task.cancel()
       try:
           await _sports_task
       except asyncio.CancelledError:
           pass
       _sports_task = None
   if _auto_score_task and not _auto_score_task.done():
       _auto_score_task.cancel()
       try:
           await _auto_score_task
       except asyncio.CancelledError:
           pass
   _auto_score_task = None

# Include your modular router correctly at the app level
app.include_router(nexusbet.router, prefix="/api/v1/nexusbet", tags=["NexusBet"])

