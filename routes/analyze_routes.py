"""
Analyze API Route — evaluates uploaded blog content without regeneration.
"""

import re
import logging
import base64
from typing import Optional, List, Dict, Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
import google.generativeai as genai

from config import DEFAULT_QC_WEIGHTS, GEMINI_MODEL, GEMINI_API_KEY
from engine.qc_engine import QCEngine
from engine.generator import BlogGenerator

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["analyze"])


# ── Request / Response Models ────────────────────────────────────────

class AnalyzeQCWeights(BaseModel):
    seo: float = Field(default=1.0, ge=0, le=2)
    aeo: float = Field(default=1.0, ge=0, le=2)
    geo: float = Field(default=1.0, ge=0, le=2)
    aio: float = Field(default=1.0, ge=0, le=2)


class AnalyzeRequest(BaseModel):
    blog_content: str = Field(..., min_length=50, description="Raw blog text to analyze")
    primary_keyword: str = Field(default="", description="Primary SEO keyword for evaluation context")
    qc_weights: AnalyzeQCWeights = Field(default_factory=AnalyzeQCWeights)


class ExtractImageRequest(BaseModel):
    image_base64: str = Field(..., description="Base64 encoded image string")


class RegenerateRequest(BaseModel):
    blog_content: str = Field(..., description="Original raw blog text")
    qc_report: Dict[str, Any] = Field(..., description="QC report containing suggestions")
    primary_keyword: str = Field(default="")


# ── Blog Text Parser ────────────────────────────────────────────────

def _parse_blog_text(raw: str) -> dict:
    """
    Parse raw blog text (Markdown-style or plain text) into the blog_data
    dict expected by QCEngine.evaluate().

    Heuristics:
    - Lines starting with `# ` → title
    - Lines starting with `## ` → section headers
    - `**Q:` / `**Q.` patterns → FAQ items
    - First non-heading paragraph after title → introduction
    - Last section named "Conclusion" (case-insensitive) → conclusion
    """
    lines = raw.strip().splitlines()
    blog: dict = {
        "title": "",
        "subtitle": "",
        "tldr": "",
        "introduction": "",
        "sections": [],
        "anecdote": "",
        "visualization": "",
        "faq": [],
        "conclusion": "",
        "meta_description": "",
    }

    current_section_header: Optional[str] = None
    current_section_lines: List[str] = []
    intro_lines: List[str] = []
    faq_items: List[dict] = []
    found_title = False
    in_intro = False

    def _flush_section():
        """Flush accumulated lines into the appropriate blog field."""
        nonlocal current_section_header, current_section_lines
        if current_section_header is None:
            return
        content = "\n".join(current_section_lines).strip()
        header_lower = current_section_header.lower().strip()

        if header_lower in ("introduction", "intro"):
            blog["introduction"] = content
        elif header_lower in ("conclusion", "final thoughts", "wrapping up"):
            blog["conclusion"] = content
        elif header_lower in ("anecdote",):
            blog["anecdote"] = content
        elif header_lower in ("visualization",):
            blog["visualization"] = content
        elif header_lower in ("tl;dr", "tldr"):
            blog["tldr"] = content
        elif header_lower in ("faq", "frequently asked questions"):
            # Try to extract Q&A pairs from content
            _extract_faq(content)
        else:
            blog["sections"].append({
                "header": current_section_header,
                "content": content,
                "is_image_preferred": False,
            })

        current_section_header = None
        current_section_lines = []

    def _extract_faq(text: str):
        """Extract FAQ items from text with Q:/A: or **Q:** patterns."""
        q_pattern = re.compile(
            r"(?:\*{0,2}Q[:\.]?\*{0,2})\s*(.*?)(?:\n+(?:\*{0,2}A[:\.]?\*{0,2})\s*(.*?))?(?=\n*(?:\*{0,2}Q[:\.]?\*{0,2})|\Z)",
            re.IGNORECASE | re.DOTALL,
        )
        matches = q_pattern.findall(text)
        for q, a in matches:
            if q.strip():
                faq_items.append({"question": q.strip(), "answer": a.strip()})
        if faq_items:
            blog["faq"] = faq_items

    for line in lines:
        stripped = line.strip()

        # H1 → title (only the first one)
        if stripped.startswith("# ") and not stripped.startswith("##"):
            _flush_section()
            if not found_title:
                blog["title"] = stripped[2:].strip()
                found_title = True
                in_intro = True  # text after title is intro until next heading
            continue

        # H2 → section header
        if stripped.startswith("## "):
            _flush_section()
            # If we were collecting intro lines, flush them
            if in_intro and intro_lines:
                blog["introduction"] = "\n".join(intro_lines).strip()
                intro_lines = []
                in_intro = False
            current_section_header = stripped[3:].strip()
            current_section_lines = []
            continue

        # Collecting content
        if current_section_header is not None:
            current_section_lines.append(line)
        elif in_intro:
            intro_lines.append(line)

    # Flush last section
    _flush_section()

    # Flush any remaining intro lines
    if in_intro and intro_lines:
        blog["introduction"] = "\n".join(intro_lines).strip()

    # If no structured sections were found, treat the entire content as one section
    if not blog["sections"] and not blog["title"]:
        blog["title"] = "Uploaded Blog"
        blog["sections"] = [{
            "header": "Content",
            "content": raw.strip(),
            "is_image_preferred": False,
        }]

    return blog


# ── Endpoint ─────────────────────────────────────────────────────────

@router.post("/analyze")
async def analyze_blog(req: AnalyzeRequest):
    """
    Analyze a pasted/uploaded blog for quality scores.
    Runs QC evaluation only — no generation or rewriting.
    """
    try:
        # Parse the raw text into structured blog_data
        blog_data = _parse_blog_text(req.blog_content)

        # Build weights dict
        weights = req.qc_weights.model_dump()

        # Run the QC engine
        qc = QCEngine()
        qc_report = qc.evaluate(
            blog_data,
            weights=weights,
            primary_keyword=req.primary_keyword,
        )

        if not qc_report:
            raise HTTPException(
                status_code=500,
                detail="QC evaluation returned empty result",
            )

        return {
            "success": True,
            "parsed_title": blog_data.get("title", ""),
            "section_count": len(blog_data.get("sections", [])),
            "qc_report": qc_report,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Analyze failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/extract-image")
async def extract_image(req: ExtractImageRequest):
    """Extract text from an image using Gemini Multimodal."""
    try:
        genai.configure(api_key=GEMINI_API_KEY)
        model = genai.GenerativeModel(GEMINI_MODEL)
        
        # Remove data URI prefix if present
        b64_data = req.image_base64
        if "base64," in b64_data:
            b64_data = b64_data.split("base64,")[1]
            
        img_bytes = base64.b64decode(b64_data)
        
        prompt = "Extract all the text from this blog image accurately. Maintain the structure (headings, paragraphs, etc.). Return only the extracted text."
        
        # We pass the image as a blob
        response = model.generate_content([
            prompt,
            {"mime_type": "image/jpeg", "data": img_bytes}
        ])
        
        return {"success": True, "text": response.text}
    except Exception as e:
        logger.error(f"Image extraction failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/regenerate")
async def regenerate_blog(req: RegenerateRequest):
    """Regenerate blog content based on QC feedback."""
    try:
        blog_data = _parse_blog_text(req.blog_content)
        
        # Extract improvements from the report
        critical = req.qc_report.get("critical_improvements", [])
        suggestions = []
        for dim in ["seo", "aeo", "geo", "aio"]:
            if dim in req.qc_report and isinstance(req.qc_report[dim], dict) and "suggestions" in req.qc_report[dim]:
                suggestions.extend(req.qc_report[dim]["suggestions"])
                
        all_feedback = "\n- ".join(critical + suggestions)
        
        generator = BlogGenerator()
        rewrite_prompt = (
            f"You are an expert blog writer. Improve the provided blog to attain a "
            f"perfect 10/10 score based on the following QC feedback:\n"
            f"- {all_feedback}\n\n"
            f"Maintain the exact same structure and topics, but enhance the content. "
            f"Primary keyword: {req.primary_keyword or 'N/A'}"
        )
        
        logger.info(f"Regenerating blog with {len(critical)} critical + {len(suggestions)} suggestions")
        
        # Use generator.rewrite
        improved_blog = generator.rewrite(
            current_blog=blog_data,
            rewrite_prompt=rewrite_prompt,
            config={"primary_keyword": req.primary_keyword}
        )
        
        if not improved_blog:
            raise HTTPException(status_code=500, detail="Failed to regenerate blog — empty response from model")
            
        return {"success": True, "blog": improved_blog}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Regeneration failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))
