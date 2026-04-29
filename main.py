"""
AI Blog Generator + QC Engine — FastAPI Application Entry Point.
"""

import logging
import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from routes.blog_routes import router as blog_router
from routes.prompt_routes import router as prompt_router
from routes.analyze_routes import router as analyze_router

# ── Logging Setup ────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s │ %(levelname)-7s │ %(name)s │ %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

# ── FastAPI App ──────────────────────────────────────────────────────
app = FastAPI(
    title="AI Blog Generator + QC Engine",
    description="Generate high-quality, SEO-optimized blogs with automated quality control",
    version="1.0.0",
)

# ── CORS ─────────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Routers ──────────────────────────────────────────────────────────
app.include_router(blog_router)
app.include_router(prompt_router)
app.include_router(analyze_router)

# ── Static Files (Frontend) ─────────────────────────────────────────
app.mount("/", StaticFiles(directory="frontend", html=True), name="frontend")

# ── Entry Point ──────────────────────────────────────────────────────
if __name__ == "__main__":
    logger.info("🚀 Starting AI Blog Generator + QC Engine...")
    uvicorn.run(
        "main:app",
        host="127.0.0.1",
        port=8000,
        reload=True,
    )
