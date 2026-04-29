"""
Prompt Routes — CRUD for editable prompt templates.
"""

import json
import logging
import os

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from config import PROMPTS_FILE
from engine.prompts import build_generation_prompt, build_qc_prompt

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/prompts", tags=["prompts"])


class PromptUpdate(BaseModel):
    template: str


def _load_custom_prompts() -> dict:
    """Load custom prompt overrides from storage."""
    if os.path.exists(PROMPTS_FILE):
        try:
            with open(PROMPTS_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError):
            pass
    return {}


def _save_custom_prompts(prompts: dict):
    """Save custom prompt overrides to storage."""
    with open(PROMPTS_FILE, "w", encoding="utf-8") as f:
        json.dump(prompts, f, indent=2, ensure_ascii=False)


@router.get("")
async def get_prompts():
    """Get current prompt templates (defaults + any custom overrides)."""
    custom = _load_custom_prompts()

    # Generate default prompts for preview
    default_msp = build_generation_prompt({
        "persona": "Expert Blogger",
        "tone": "professional",
        "structure": {
            "include_title": True,
            "include_subtitle": True,
            "include_tldr": True,
            "include_introduction": True,
            "include_anecdote": True,
            "include_visualization": True,
            "include_faq": True,
            "include_conclusion": True,
            "include_meta_description": True,
            "num_sections": 5,
            "max_images": 3,
            "sections_base_instruction": "Write detailed, actionable sections with examples and insights.",
        },
    })
    default_qc = build_qc_prompt()

    return {
        "msp": {
            "default": default_msp,
            "custom": custom.get("msp", None),
            "is_custom": "msp" in custom,
        },
        "qc": {
            "default": default_qc,
            "custom": custom.get("qc", None),
            "is_custom": "qc" in custom,
        },
    }


@router.put("/msp")
async def update_msp(req: PromptUpdate):
    """Update the MSP (Master System Prompt) template."""
    if len(req.template.strip()) < 50:
        raise HTTPException(status_code=400, detail="Prompt template is too short")

    custom = _load_custom_prompts()
    custom["msp"] = req.template
    _save_custom_prompts(custom)
    return {"success": True, "message": "MSP template updated"}


@router.put("/qc")
async def update_qc(req: PromptUpdate):
    """Update the QC evaluation prompt template."""
    if len(req.template.strip()) < 50:
        raise HTTPException(status_code=400, detail="Prompt template is too short")

    custom = _load_custom_prompts()
    custom["qc"] = req.template
    _save_custom_prompts(custom)
    return {"success": True, "message": "QC template updated"}


@router.post("/reset")
async def reset_prompts():
    """Reset all prompts to defaults."""
    if os.path.exists(PROMPTS_FILE):
        os.remove(PROMPTS_FILE)
    return {"success": True, "message": "Prompts reset to defaults"}
