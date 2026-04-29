"""
QC (Quality Control) Scoring Engine — evaluates blogs across SEO, AEO, GEO, AIO.
"""

import json
import logging
from typing import Optional
import google.generativeai as genai

from config import GEMINI_API_KEY, GEMINI_MODEL, DEFAULT_QC_WEIGHTS
from engine.prompts import build_qc_prompt

logger = logging.getLogger(__name__)


class QCEngine:
    """Evaluates blog quality across multiple optimization dimensions."""

    def __init__(self):
        genai.configure(api_key=GEMINI_API_KEY)
        self.model = genai.GenerativeModel(
            GEMINI_MODEL,
            generation_config=genai.GenerationConfig(
                response_mime_type="application/json",
            ),
        )

    def evaluate(
        self, blog_data: dict, weights: dict = None, primary_keyword: str = ""
    ) -> Optional[dict]:
        """
        Evaluate a blog post across SEO, AEO, GEO, AIO dimensions.

        Args:
            blog_data: The blog content as dict.
            weights: Optional scoring weights per dimension.
            primary_keyword: The primary SEO keyword for evaluation context.

        Returns:
            QC report dict with scores, strengths, weaknesses, suggestions.
        """
        if weights is None:
            weights = DEFAULT_QC_WEIGHTS

        system_prompt = build_qc_prompt(weights)

        # Build blog text representation for evaluation
        blog_text = self._blog_to_text(blog_data)

        user_message = f"""## BLOG CONTENT TO EVALUATE

**Primary Keyword:** {primary_keyword or 'Not specified'}

{blog_text}

---

Evaluate this blog now. Return ONLY valid JSON with your scoring."""

        try:
            logger.info("Running QC evaluation")
            response = self.model.generate_content(
                [
                    {"role": "user", "parts": [f"{system_prompt}\n\n{user_message}"]},
                ],
                generation_config=genai.GenerationConfig(
                    temperature=0.3,
                    max_output_tokens=4000,
                    response_mime_type="application/json",
                ),
            )

            content = response.text
            qc_report = json.loads(content)

            # Ensure final_score is computed correctly
            qc_report = self._validate_and_fix_scores(qc_report, weights)

            logger.info(f"QC evaluation complete. Final score: {qc_report.get('final_score', 'N/A')}")
            return qc_report

        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse QC JSON: {e}")
            return self._fallback_report()
        except Exception as e:
            logger.error(f"QC evaluation failed: {e}")
            raise

    def _validate_and_fix_scores(self, report: dict, weights: dict) -> dict:
        """Ensure all scores are present and final_score is correctly calculated."""
        dimensions = ["seo", "aeo", "geo", "aio"]

        for dim in dimensions:
            if dim not in report:
                report[dim] = {
                    "score": 5,
                    "strengths": [],
                    "weaknesses": ["Could not evaluate"],
                    "suggestions": ["Manual review needed"],
                }
            elif "score" not in report[dim]:
                report[dim]["score"] = 5

        # Recalculate weighted average
        total_weight = sum(weights.get(d, 1.0) for d in dimensions)
        weighted_sum = sum(
            report[d]["score"] * weights.get(d, 1.0) for d in dimensions
        )
        report["final_score"] = round(weighted_sum / total_weight, 2)

        # Ensure other fields exist
        report.setdefault("overall_assessment", "")
        report.setdefault("weak_sections", [])
        report.setdefault("critical_improvements", [])

        return report

    @staticmethod
    def _blog_to_text(blog_data: dict) -> str:
        """Convert blog JSON to readable text for evaluation."""
        parts = []

        if blog_data.get("title"):
            parts.append(f"# {blog_data['title']}")
        if blog_data.get("subtitle"):
            parts.append(f"*{blog_data['subtitle']}*")
        if blog_data.get("tldr"):
            parts.append(f"\n**TL;DR:** {blog_data['tldr']}")
        if blog_data.get("introduction"):
            parts.append(f"\n## Introduction\n{blog_data['introduction']}")

        sections = blog_data.get("sections", [])
        for i, section in enumerate(sections, 1):
            header = section.get("header", f"Section {i}")
            content = section.get("content", "")
            img = " 🖼️" if section.get("is_image_preferred") else ""
            parts.append(f"\n## {header}{img}\n{content}")

        if blog_data.get("anecdote"):
            parts.append(f"\n## Anecdote\n{blog_data['anecdote']}")
        if blog_data.get("visualization"):
            parts.append(f"\n## Visualization\n{blog_data['visualization']}")

        faqs = blog_data.get("faq", [])
        if faqs:
            parts.append("\n## FAQ")
            for faq in faqs:
                parts.append(f"\n**Q: {faq.get('question', '')}**")
                parts.append(f"A: {faq.get('answer', '')}")

        if blog_data.get("conclusion"):
            parts.append(f"\n## Conclusion\n{blog_data['conclusion']}")
        if blog_data.get("meta_description"):
            parts.append(
                f"\n**Meta Description ({len(blog_data['meta_description'])} chars):** "
                f"{blog_data['meta_description']}"
            )

        return "\n".join(parts)

    @staticmethod
    def _fallback_report() -> dict:
        """Return a default report when evaluation fails."""
        return {
            "seo": {"score": 5, "strengths": [], "weaknesses": ["Evaluation failed"], "suggestions": []},
            "aeo": {"score": 5, "strengths": [], "weaknesses": ["Evaluation failed"], "suggestions": []},
            "geo": {"score": 5, "strengths": [], "weaknesses": ["Evaluation failed"], "suggestions": []},
            "aio": {"score": 5, "strengths": [], "weaknesses": ["Evaluation failed"], "suggestions": []},
            "final_score": 5.0,
            "overall_assessment": "QC evaluation encountered an error. Manual review required.",
            "weak_sections": [],
            "critical_improvements": ["Re-run QC evaluation"],
        }
