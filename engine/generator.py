"""
Blog Generation Engine — calls Google Gemini to generate blog content.
"""

import json
import logging
from typing import Optional
import google.generativeai as genai

from config import GEMINI_API_KEY, GEMINI_MODEL
from engine.prompts import build_generation_prompt

logger = logging.getLogger(__name__)


class BlogGenerator:
    """Generates blog content using Google Gemini API."""

    def __init__(self):
        genai.configure(api_key=GEMINI_API_KEY)
        self.model = genai.GenerativeModel(
            GEMINI_MODEL,
            generation_config=genai.GenerationConfig(
                response_mime_type="application/json",
            ),
        )

    def generate(self, reference_content: str, config: dict) -> Optional[dict]:
        """
        Generate a blog post based on reference content and configuration.

        Args:
            reference_content: The reference text/content to base the blog on.
            config: Generation configuration (persona, structure, keywords, etc.)

        Returns:
            Parsed blog JSON dict or None on failure.
        """
        system_prompt = build_generation_prompt(config)

        user_message = f"""## REFERENCE CONTENT
{reference_content}

---

Now generate the blog as specified. Return ONLY valid JSON."""

        try:
            logger.info(f"Generating blog with model={GEMINI_MODEL}")
            response = self.model.generate_content(
                [
                    {"role": "user", "parts": [f"{system_prompt}\n\n{user_message}"]},
                ],
                generation_config=genai.GenerationConfig(
                    temperature=0.7,
                    max_output_tokens=8000,
                    response_mime_type="application/json",
                ),
            )

            content = response.text
            blog_data = json.loads(content)
            logger.info("Blog generated successfully")
            return blog_data

        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse blog JSON: {e}")
            # Try to extract JSON from the response
            return self._try_extract_json(content)
        except Exception as e:
            logger.error(f"Blog generation failed: {e}")
            raise

    def rewrite(
        self, current_blog: dict, rewrite_prompt: str, config: dict
    ) -> Optional[dict]:
        """
        Rewrite/improve an existing blog based on QC feedback.

        Args:
            current_blog: The current blog content as dict.
            rewrite_prompt: The rewrite system prompt with QC feedback.
            config: Generation configuration.

        Returns:
            Improved blog JSON dict or None on failure.
        """
        user_message = f"""## CURRENT BLOG (JSON)
{json.dumps(current_blog, indent=2)}

---

Improve this blog based on the QC feedback in your instructions. Return the COMPLETE improved blog as valid JSON."""

        try:
            logger.info("Rewriting blog based on QC feedback")
            response = self.model.generate_content(
                [
                    {"role": "user", "parts": [f"{rewrite_prompt}\n\n{user_message}"]},
                ],
                generation_config=genai.GenerationConfig(
                    temperature=0.6,
                    max_output_tokens=8000,
                    response_mime_type="application/json",
                ),
            )

            content = response.text
            blog_data = json.loads(content)
            logger.info("Blog rewrite completed successfully")
            return blog_data

        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse rewritten blog JSON: {e}")
            return self._try_extract_json(content)
        except Exception as e:
            logger.error(f"Blog rewrite failed: {e}")
            raise

    @staticmethod
    def _try_extract_json(text: str) -> Optional[dict]:
        """Attempt to extract JSON from text that may have extra content."""
        if not text:
            return None

        # Try to find JSON between braces
        start = text.find("{")
        end = text.rfind("}") + 1
        if start != -1 and end > start:
            try:
                return json.loads(text[start:end])
            except json.JSONDecodeError:
                pass
        return None
