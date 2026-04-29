"""
URL Content Extractor for the AI Blog Generator.
Extracts clean text content from blog URLs using trafilatura with fallback.
"""

import logging
import requests
from typing import Optional

logger = logging.getLogger(__name__)


def extract_content_from_url(url: str) -> Optional[dict]:
    """
    Extract the main content from a given URL.
    Uses trafilatura as the primary extractor with BeautifulSoup fallback.
    
    Returns:
        dict with 'title', 'content', 'url' or None on failure
    """
    try:
        return _extract_with_trafilatura(url)
    except Exception as e:
        logger.warning(f"Trafilatura extraction failed: {e}")
        try:
            return _extract_with_bs4(url)
        except Exception as e2:
            logger.error(f"All extraction methods failed for {url}: {e2}")
            return None


def _extract_with_trafilatura(url: str) -> Optional[dict]:
    """Primary extraction using trafilatura."""
    import trafilatura

    downloaded = trafilatura.fetch_url(url)
    if not downloaded:
        raise ValueError(f"Could not fetch URL: {url}")

    content = trafilatura.extract(
        downloaded,
        include_comments=False,
        include_tables=True,
        favor_recall=True,
    )

    if not content or len(content.strip()) < 100:
        raise ValueError("Extracted content too short or empty")

    # Try to get the title
    metadata = trafilatura.extract(
        downloaded,
        include_comments=False,
        output_format="json",
    )

    title = ""
    if metadata:
        import json
        try:
            meta_dict = json.loads(metadata)
            title = meta_dict.get("title", "")
        except (json.JSONDecodeError, TypeError):
            pass

    return {
        "title": title,
        "content": content.strip(),
        "url": url,
        "char_count": len(content.strip()),
    }


def _extract_with_bs4(url: str) -> Optional[dict]:
    """Fallback extraction using BeautifulSoup."""
    from bs4 import BeautifulSoup

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                       "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }

    response = requests.get(url, headers=headers, timeout=15)
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")

    # Remove script and style elements
    for tag in soup(["script", "style", "nav", "footer", "header", "aside"]):
        tag.decompose()

    # Try to find the title
    title = ""
    title_tag = soup.find("title")
    if title_tag:
        title = title_tag.get_text(strip=True)

    # Try to find the main content
    main_content = None
    for selector in ["article", "main", '[role="main"]', ".post-content", ".entry-content", ".article-body"]:
        main_content = soup.select_one(selector)
        if main_content:
            break

    if not main_content:
        main_content = soup.find("body")

    if not main_content:
        raise ValueError("Could not find main content on page")

    # Get text
    text = main_content.get_text(separator="\n", strip=True)

    if len(text) < 100:
        raise ValueError("Extracted content too short")

    return {
        "title": title,
        "content": text,
        "url": url,
        "char_count": len(text),
    }
