"""
Blog API Routes — handles generation, status, history, and URL scraping.
"""

import json
import uuid
import asyncio
import logging
from datetime import datetime
from typing import Dict, Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sse_starlette.sse import EventSourceResponse

from config import (
    DEFAULT_STRUCTURE,
    DEFAULT_QUALITY_THRESHOLD,
    MAX_ITERATIONS,
    HISTORY_FILE,
    STORAGE_DIR,
)
from engine.scraper import extract_content_from_url
from engine.optimizer import OptimizationLoop

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["blog"])

# In-memory job storage
jobs: Dict[str, Dict[str, Any]] = {}


# ── Request/Response Models ──────────────────────────────────────────

class StructureConfig(BaseModel):
    include_title: bool = True
    include_subtitle: bool = True
    include_tldr: bool = True
    include_introduction: bool = True
    include_anecdote: bool = True
    include_visualization: bool = True
    include_faq: bool = True
    include_conclusion: bool = True
    include_meta_description: bool = True
    num_sections: int = Field(default=5, ge=2, le=15)
    max_images: int = Field(default=3, ge=0, le=10)
    sections_base_instruction: str = "Write detailed, actionable sections with examples and insights."


class QCWeights(BaseModel):
    seo: float = Field(default=1.0, ge=0, le=2)
    aeo: float = Field(default=1.0, ge=0, le=2)
    geo: float = Field(default=1.0, ge=0, le=2)
    aio: float = Field(default=1.0, ge=0, le=2)


class GenerateRequest(BaseModel):
    reference_input: str = Field(..., min_length=10, description="Reference text or content")
    persona: str = Field(default="Expert Blogger", description="Writing persona")
    tone: str = Field(default="professional", description="Writing tone")
    primary_keyword: str = Field(default="", description="Primary SEO keyword")
    secondary_keywords: str = Field(default="", description="Comma-separated secondary keywords")
    target_audience: str = Field(default="", description="Target audience description")
    quality_threshold: int = Field(default=DEFAULT_QUALITY_THRESHOLD, ge=1, le=10)
    max_iterations: int = Field(default=MAX_ITERATIONS, ge=1, le=10)
    structure: StructureConfig = Field(default_factory=StructureConfig)
    qc_weights: QCWeights = Field(default_factory=QCWeights)


class ScrapeRequest(BaseModel):
    url: str = Field(..., description="URL to scrape content from")


# ── Endpoints ────────────────────────────────────────────────────────

@router.post("/generate")
async def start_generation(req: GenerateRequest):
    """Start a blog generation job. Returns a job_id for SSE progress tracking."""
    job_id = str(uuid.uuid4())

    jobs[job_id] = {
        "id": job_id,
        "status": "pending",
        "events": [],
        "result": None,
        "created_at": datetime.now().isoformat(),
        "config": req.model_dump(),
    }

    # Launch the generation in a background task
    asyncio.create_task(_run_generation(job_id, req))

    return {"job_id": job_id, "status": "started"}


@router.get("/status/{job_id}")
async def stream_status(job_id: str):
    """SSE endpoint for real-time generation progress."""
    if job_id not in jobs:
        raise HTTPException(status_code=404, detail="Job not found")

    async def event_generator():
        last_index = 0
        while True:
            job = jobs.get(job_id)
            if not job:
                break

            # Send any new events
            events = job["events"]
            while last_index < len(events):
                evt = events[last_index]
                yield {
                    "event": evt["type"],
                    "data": json.dumps(evt["data"]),
                }
                last_index += 1

            # Check if done
            if job["status"] in ("completed", "failed"):
                yield {
                    "event": "done",
                    "data": json.dumps({
                        "status": job["status"],
                        "job_id": job_id,
                    }),
                }
                break

            await asyncio.sleep(0.5)

    return EventSourceResponse(event_generator())


@router.get("/result/{job_id}")
async def get_result(job_id: str):
    """Get the final result of a completed generation job."""
    if job_id not in jobs:
        raise HTTPException(status_code=404, detail="Job not found")

    job = jobs[job_id]
    if job["status"] == "pending" or job["status"] == "running":
        return {"status": job["status"], "message": "Job still in progress"}

    return {
        "status": job["status"],
        "result": job["result"],
    }


@router.post("/scrape-url")
async def scrape_url(req: ScrapeRequest):
    """Extract content from a given URL."""
    try:
        result = extract_content_from_url(req.url)
        if result:
            return {"success": True, "data": result}
        else:
            return {"success": False, "error": "Could not extract content from this URL"}
    except Exception as e:
        logger.error(f"URL scraping error: {e}")
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/history")
async def get_history():
    """Get past generation history."""
    try:
        if not __import__("os").path.exists(HISTORY_FILE):
            return {"history": []}
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            history = json.load(f)
        # Return most recent first
        return {"history": sorted(history, key=lambda x: x.get("created_at", ""), reverse=True)}
    except Exception as e:
        logger.error(f"Failed to load history: {e}")
        return {"history": []}


# ── Background Task ──────────────────────────────────────────────────

async def _run_generation(job_id: str, req: GenerateRequest):
    """Run the generation loop in the background."""
    job = jobs[job_id]
    job["status"] = "running"

    config = {
        "persona": req.persona,
        "tone": req.tone,
        "primary_keyword": req.primary_keyword,
        "secondary_keywords": req.secondary_keywords,
        "target_audience": req.target_audience,
        "quality_threshold": req.quality_threshold,
        "max_iterations": req.max_iterations,
        "structure": req.structure.model_dump(),
        "qc_weights": req.qc_weights.model_dump(),
    }

    def progress_callback(event_type: str, data: dict):
        job["events"].append({"type": event_type, "data": data})

    try:
        loop = OptimizationLoop()

        # Run the CPU/IO-bound optimization in a thread pool
        result = await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: loop.run(req.reference_input, config, progress_callback),
        )

        job["result"] = result
        job["status"] = "completed"
        job["events"].append({
            "type": "final_result",
            "data": {
                "blog": result.get("blog"),
                "qc_report": result.get("qc_report"),
                "iterations": result.get("iterations"),
                "total_iterations": result.get("total_iterations"),
                "final_score": result.get("final_score"),
                "threshold_met": result.get("threshold_met"),
                "elapsed_seconds": result.get("elapsed_seconds"),
            },
        })

        # Save to history
        _save_to_history(job_id, result, config)

    except Exception as e:
        logger.error(f"Generation job {job_id} failed: {e}")
        job["status"] = "failed"
        job["events"].append({
            "type": "error",
            "data": {"error": str(e), "message": "Generation failed"},
        })


def _save_to_history(job_id: str, result: dict, config: dict):
    """Save a completed generation to history."""
    import os

    history = []
    if os.path.exists(HISTORY_FILE):
        try:
            with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                history = json.load(f)
        except (json.JSONDecodeError, IOError):
            history = []

    entry = {
        "id": job_id,
        "title": (result.get("blog") or {}).get("title", "Untitled"),
        "final_score": result.get("final_score", 0),
        "total_iterations": result.get("total_iterations", 0),
        "threshold_met": result.get("threshold_met", False),
        "elapsed_seconds": result.get("elapsed_seconds", 0),
        "persona": config.get("persona", ""),
        "primary_keyword": config.get("primary_keyword", ""),
        "created_at": datetime.now().isoformat(),
    }
    history.append(entry)

    # Save full blog result as separate file
    blog_file = os.path.join(STORAGE_DIR, f"blog_{job_id}.json")
    with open(blog_file, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)

    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(history, f, indent=2, ensure_ascii=False)
