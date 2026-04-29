"""
BlogForge AI — Content Analyzer (Streamlit)
Paste blog text or an image → get QC scores across SEO, AEO, GEO, AIO.
"""

import re
import json
import base64
import logging
from typing import Optional, List

import streamlit as st

# ── Page Config (MUST be first Streamlit command) ────────────────────
st.set_page_config(
    page_title="BlogForge AI — Content Analyzer",
    page_icon="🔷",
    layout="wide",
    initial_sidebar_state="collapsed",
)

import google.generativeai as genai

from config import DEFAULT_QC_WEIGHTS, GEMINI_MODEL, GEMINI_API_KEY, PROMPTS_FILE
from engine.qc_engine import QCEngine
from engine.generator import BlogGenerator
from engine.prompts import build_generation_prompt, build_qc_prompt

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# ── Custom CSS ───────────────────────────────────────────────────────
def inject_css():
    st.markdown("""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

    /* ── Global ─────────────────────────────────── */
    .stApp { font-family: 'Inter', sans-serif; }
    .block-container { max-width: 1200px; padding-top: 2rem; }

    /* ── Header ─────────────────────────────────── */
    .bf-header {
        display: flex; align-items: center; gap: 14px;
        padding: 18px 0 10px; margin-bottom: 8px;
    }
    .bf-header-logo {
        width: 36px; height: 36px; border-radius: 10px;
        background: linear-gradient(135deg, #6366f1, #8b5cf6);
        display: flex; align-items: center; justify-content: center;
        font-size: 18px; color: #fff; flex-shrink: 0;
    }
    .bf-header-text h1 {
        font-size: 22px; font-weight: 800; margin: 0; line-height: 1.2;
        background: linear-gradient(135deg, #f1f5f9, #6366f1);
        -webkit-background-clip: text; -webkit-text-fill-color: transparent;
    }
    .bf-header-text p {
        font-size: 12px; color: #64748b; margin: 0; letter-spacing: .04em;
    }

    /* ── Score Gauge ─────────────────────────────── */
    .gauge-container {
        display: flex; flex-direction: column;
        align-items: center; padding: 16px 0;
    }
    .gauge-ring {
        width: 150px; height: 150px; border-radius: 50%;
        display: flex; align-items: center; justify-content: center;
        position: relative;
    }
    .gauge-value {
        font-size: 38px; font-weight: 800; line-height: 1;
    }
    .gauge-label {
        font-size: 13px; color: #64748b; margin-top: 2px;
    }

    /* ── Score Bar ────────────────────────────────── */
    .score-row {
        display: flex; align-items: center; gap: 10px;
        margin-bottom: 10px;
    }
    .score-dim {
        width: 40px; font-size: 12px; font-weight: 700;
        color: #94a3b8;
    }
    .score-track {
        flex: 1; height: 10px; border-radius: 5px;
        background: #1e293b; overflow: hidden;
    }
    .score-fill {
        height: 100%; border-radius: 5px;
        transition: width .6s ease;
    }
    .score-val {
        width: 44px; text-align: right; font-size: 13px;
        font-weight: 600; color: #e2e8f0;
    }

    /* ── Detail Card ─────────────────────────────── */
    .detail-card {
        background: #161b27; border: 1px solid #2a3449;
        border-radius: 14px; padding: 18px 22px;
        margin-bottom: 14px;
    }
    .detail-card:hover { border-color: #3b4968; }
    .detail-header {
        display: flex; align-items: center;
        justify-content: space-between;
        font-weight: 700; font-size: 15px;
    }
    .detail-badge {
        font-size: 13px; font-weight: 700;
        padding: 3px 12px; border-radius: 20px;
    }
    .detail-section-title {
        font-size: 11px; font-weight: 700;
        text-transform: uppercase; letter-spacing: .06em;
        margin: 12px 0 6px;
    }
    .detail-list {
        list-style: none; padding: 0; margin: 0;
    }
    .detail-list li {
        font-size: 13px; color: #94a3b8;
        padding: 3px 0 3px 18px; position: relative;
        line-height: 1.6;
    }
    .detail-list li::before {
        content: ''; position: absolute; left: 0; top: 10px;
        width: 7px; height: 7px; border-radius: 50%;
    }
    .list-green li::before { background: #10b981; }
    .list-red li::before { background: #f43f5e; }
    .list-blue li::before { background: #3b82f6; }
    .str-title { color: #10b981; }
    .wk-title { color: #f43f5e; }
    .sg-title { color: #3b82f6; }

    /* ── Critical Card ───────────────────────────── */
    .critical-card {
        background: rgba(244,63,94,.08);
        border: 1px solid rgba(244,63,94,.25);
        border-radius: 14px; padding: 18px 22px;
    }
    .critical-card h3 {
        font-size: 15px; margin: 0 0 10px; color: #f43f5e;
    }
    .critical-card li {
        font-size: 13px; color: #fda4af;
        margin-bottom: 6px;
    }

    /* ── Blog Preview ────────────────────────────── */
    .blog-preview h1 { font-size: 20px; font-weight: 700; margin-bottom: 10px; }
    .blog-preview h2 { font-size: 16px; font-weight: 600; margin: 18px 0 8px; color: #6366f1; }
    .blog-preview p  { font-size: 13px; line-height: 1.8; color: #94a3b8; margin-bottom: 10px; }

    /* ── Misc ─────────────────────────────────────── */
    div[data-testid="stExpander"] details {
        border: 1px solid #2a3449 !important;
        border-radius: 14px !important;
        background: #161b27 !important;
    }
    </style>
    """, unsafe_allow_html=True)


# ── Blog Text Parser ─────────────────────────────────────────────────
def parse_blog_text(raw: str) -> dict:
    lines = raw.strip().splitlines()
    blog = {
        "title": "", "subtitle": "", "tldr": "", "introduction": "",
        "sections": [], "anecdote": "", "visualization": "",
        "faq": [], "conclusion": "", "meta_description": "",
    }
    current_header = None
    current_lines: List[str] = []
    intro_lines: List[str] = []
    found_title = False
    in_intro = False

    def flush():
        nonlocal current_header, current_lines
        if current_header is None:
            return
        content = "\n".join(current_lines).strip()
        h = current_header.lower().strip()
        if h in ("introduction", "intro"):
            blog["introduction"] = content
        elif h in ("conclusion", "final thoughts", "wrapping up"):
            blog["conclusion"] = content
        elif h in ("anecdote",):
            blog["anecdote"] = content
        elif h in ("visualization",):
            blog["visualization"] = content
        elif h in ("tl;dr", "tldr"):
            blog["tldr"] = content
        else:
            blog["sections"].append({
                "header": current_header,
                "content": content,
                "is_image_preferred": False,
            })
        current_header = None
        current_lines = []

    for line in lines:
        s = line.strip()
        if s.startswith("# ") and not s.startswith("##"):
            flush()
            if not found_title:
                blog["title"] = s[2:].strip()
                found_title = True
                in_intro = True
            continue
        if s.startswith("## "):
            flush()
            if in_intro and intro_lines:
                blog["introduction"] = "\n".join(intro_lines).strip()
                intro_lines = []
                in_intro = False
            current_header = s[3:].strip()
            current_lines = []
            continue
        if current_header is not None:
            current_lines.append(line)
        elif in_intro:
            intro_lines.append(line)

    flush()
    if in_intro and intro_lines:
        blog["introduction"] = "\n".join(intro_lines).strip()

    if not blog["sections"] and not blog["title"]:
        blog["title"] = "Uploaded Blog"
        blog["sections"] = [{"header": "Content", "content": raw.strip(), "is_image_preferred": False}]

    return blog


# ── Helpers ───────────────────────────────────────────────────────────
def score_color(s):
    if s >= 9: return "#10b981"
    if s >= 7: return "#3b82f6"
    if s >= 5: return "#f59e0b"
    return "#f43f5e"

def score_gradient(s):
    if s >= 9: return "linear-gradient(90deg,#10b981,#34d399)"
    if s >= 7: return "linear-gradient(90deg,#3b82f6,#8b5cf6)"
    if s >= 5: return "linear-gradient(90deg,#f59e0b,#fbbf24)"
    return "linear-gradient(90deg,#f43f5e,#fb7185)"

def extract_text_from_image(b64: str) -> str:
    genai.configure(api_key=GEMINI_API_KEY)
    model = genai.GenerativeModel(GEMINI_MODEL)
    if "base64," in b64:
        b64 = b64.split("base64,")[1]
    img_bytes = base64.b64decode(b64)
    resp = model.generate_content([
        "Extract all text from this blog image accurately. Maintain structure (headings, paragraphs). Return only the extracted text.",
        {"mime_type": "image/jpeg", "data": img_bytes},
    ])
    return resp.text

def blog_to_markdown(blog: dict) -> str:
    md = ""
    if blog.get("title"):
        md += f"# {blog['title']}\n\n"
    if blog.get("subtitle"):
        md += f"*{blog['subtitle']}*\n\n"
    if blog.get("tldr"):
        md += f"> **TL;DR:** {blog['tldr']}\n\n"
    if blog.get("introduction"):
        md += f"## Introduction\n\n{blog['introduction']}\n\n"
    for sec in blog.get("sections", []):
        md += f"## {sec.get('header','')}\n\n{sec.get('content','')}\n\n"
    if blog.get("conclusion"):
        md += f"## Conclusion\n\n{blog['conclusion']}\n\n"
    return md


# ── Render Helpers ────────────────────────────────────────────────────
def render_gauge(score):
    color = score_color(score)
    conic = f"conic-gradient({color} {score*36}deg, #1e293b {score*36}deg)"
    st.markdown(f"""
    <div class="gauge-container">
        <div class="gauge-ring" style="background:{conic};">
            <div style="width:120px;height:120px;border-radius:50%;background:#0d1117;
                 display:flex;flex-direction:column;align-items:center;justify-content:center;">
                <div class="gauge-value" style="color:{color}">{score:.1f}</div>
                <div class="gauge-label">/ 10</div>
            </div>
        </div>
    </div>
    """, unsafe_allow_html=True)

def render_score_bars(report):
    for dim in ["seo", "aeo", "geo", "aio"]:
        s = report.get(dim, {}).get("score", 0)
        grad = score_gradient(s)
        st.markdown(f"""
        <div class="score-row">
            <div class="score-dim">{dim.upper()}</div>
            <div class="score-track"><div class="score-fill" style="width:{s*10}%;background:{grad}"></div></div>
            <div class="score-val">{s}/10</div>
        </div>""", unsafe_allow_html=True)

def render_dim_details(report):
    dims = [("seo","SEO","🔎"),("aeo","AEO","🗣️"),("geo","GEO","🌍"),("aio","AIO","🤖")]
    for key, label, icon in dims:
        data = report.get(key, {})
        s = data.get("score", 0)
        color = score_color(s)
        bg = "rgba(16,185,129,.1)" if s >= 7 else "rgba(245,158,11,.1)" if s >= 5 else "rgba(244,63,94,.1)"

        strengths = data.get("strengths", [])
        weaknesses = data.get("weaknesses", [])
        suggestions = data.get("suggestions", [])

        with st.expander(f"{icon} {label} — {s}/10"):
            if strengths:
                st.markdown('<div class="detail-section-title str-title">✅ STRENGTHS</div>', unsafe_allow_html=True)
                for item in strengths:
                    st.markdown(f"- {item}")
            if weaknesses:
                st.markdown('<div class="detail-section-title wk-title">⚠️ WEAKNESSES</div>', unsafe_allow_html=True)
                for item in weaknesses:
                    st.markdown(f"- {item}")
            if suggestions:
                st.markdown('<div class="detail-section-title sg-title">💡 SUGGESTIONS</div>', unsafe_allow_html=True)
                for item in suggestions:
                    st.markdown(f"- {item}")


# ── Main App ─────────────────────────────────────────────────────────
def main():
    inject_css()

    # Header
    st.markdown("""
    <div class="bf-header">
        <div class="bf-header-logo">🔷</div>
        <div class="bf-header-text">
            <h1>BlogForge AI</h1>
            <p>Content Analyzer</p>
        </div>
    </div>
    """, unsafe_allow_html=True)

    st.markdown("Paste blog text or upload an image below to score it across **SEO**, **AEO**, **GEO**, and **AIO** dimensions.")

    # Init session state
    if "qc_report" not in st.session_state:
        st.session_state.qc_report = None
    if "last_content" not in st.session_state:
        st.session_state.last_content = ""
    if "regen_blog" not in st.session_state:
        st.session_state.regen_blog = None

    # ── Layout ───────────────────────────────────────────────────
    left, right = st.columns([1, 1], gap="large")

    with left:
        # Image upload
        st.markdown("##### 📷 Upload Blog Image")
        uploaded = st.file_uploader(
            "Upload a screenshot of your blog", type=["png","jpg","jpeg","webp"],
            label_visibility="collapsed",
        )
        if uploaded:
            b64 = base64.b64encode(uploaded.read()).decode()
            st.image(f"data:image/jpeg;base64,{b64}", use_container_width=True)
            if st.button("🔄 Extract Text from Image", use_container_width=True):
                with st.spinner("Extracting text..."):
                    try:
                        text = extract_text_from_image(b64)
                        st.session_state.extracted_text = text
                        st.success("Text extracted!")
                    except Exception as e:
                        st.error(f"Extraction failed: {e}")

        # Blog content input
        st.markdown("##### 📝 Blog Content")
        default_text = st.session_state.get("extracted_text", "")
        content = st.text_area(
            "Paste your blog content here",
            value=default_text,
            height=320,
            placeholder="# My Blog Title\n\n## Introduction\nPaste the full blog content here...",
            label_visibility="collapsed",
        )
        st.caption(f"{len(content):,} characters")

        # Evaluation context
        st.markdown("##### 🔑 Evaluation Context")
        keyword = st.text_input("Primary Keyword (optional)", placeholder="e.g. content marketing strategy")

        st.markdown("**QC Dimension Weights**")
        w1, w2, w3, w4 = st.columns(4)
        with w1:
            seo_w = st.number_input("SEO", 0.0, 2.0, 1.0, 0.1)
        with w2:
            aeo_w = st.number_input("AEO", 0.0, 2.0, 1.0, 0.1)
        with w3:
            geo_w = st.number_input("GEO", 0.0, 2.0, 1.0, 0.1)
        with w4:
            aio_w = st.number_input("AIO", 0.0, 2.0, 1.0, 0.1)

        # Analyze button
        if st.button("🔍 Analyze Content", type="primary", use_container_width=True):
            if not content or len(content.strip()) < 50:
                st.error("Please provide at least 50 characters of blog content.")
            else:
                with st.spinner("Analyzing content with Gemini..."):
                    try:
                        blog_data = parse_blog_text(content.strip())
                        weights = {"seo": seo_w, "aeo": aeo_w, "geo": geo_w, "aio": aio_w}
                        qc = QCEngine()
                        report = qc.evaluate(blog_data, weights=weights, primary_keyword=keyword)
                        if report:
                            st.session_state.qc_report = report
                            st.session_state.last_content = content.strip()
                            st.session_state.parsed_title = blog_data.get("title", "")
                            st.session_state.section_count = len(blog_data.get("sections", []))
                            st.session_state.regen_blog = None
                            st.success(f"Analysis complete — Score: {report.get('final_score', 0)}/10")
                            st.rerun()
                        else:
                            st.error("QC evaluation returned empty result.")
                    except Exception as e:
                        st.error(f"Analysis failed: {e}")

    # ── Right Column: Results ─────────────────────────────────────
    with right:
        report = st.session_state.qc_report
        if report is None:
            # Placeholder
            st.markdown("""
            <div style="display:flex;flex-direction:column;align-items:center;
                 justify-content:center;text-align:center;padding:80px 30px;
                 background:#161b27;border:1px solid #2a3449;border-radius:16px;min-height:400px;">
                <div style="font-size:52px;margin-bottom:18px;opacity:.6;">🔍</div>
                <h3 style="font-size:18px;font-weight:700;margin-bottom:8px;">Ready to Analyze</h3>
                <p style="font-size:13px;color:#94a3b8;max-width:340px;line-height:1.7;">
                    Paste your blog content on the left and click <strong>Analyze Content</strong>
                    to get a full QC score breakdown.
                </p>
            </div>
            """, unsafe_allow_html=True)
        else:
            final_score = report.get("final_score", 0)

            # Regenerate button
            if st.button("✨ Re-generate for Perfect Score", type="secondary", use_container_width=True):
                with st.spinner("Re-generating blog with Gemini..."):
                    try:
                        blog_data = parse_blog_text(st.session_state.last_content)
                        critical = report.get("critical_improvements", [])
                        suggestions = []
                        for dim in ["seo","aeo","geo","aio"]:
                            if dim in report and isinstance(report[dim], dict):
                                suggestions.extend(report[dim].get("suggestions", []))
                        all_fb = "\n- ".join(critical + suggestions)
                        gen = BlogGenerator()
                        prompt = (
                            f"You are an expert blog writer. Improve the provided blog to attain a "
                            f"perfect 10/10 score based on the following QC feedback:\n"
                            f"- {all_fb}\n\n"
                            f"Maintain the exact same structure and topics, but enhance the content. "
                            f"Primary keyword: {keyword or 'N/A'}"
                        )
                        improved = gen.rewrite(
                            current_blog=blog_data,
                            rewrite_prompt=prompt,
                            config={"primary_keyword": keyword},
                        )
                        if improved:
                            st.session_state.regen_blog = improved
                            st.success("Blog re-generated!")
                            st.rerun()
                        else:
                            st.error("Regeneration returned empty result.")
                    except Exception as e:
                        st.error(f"Regeneration failed: {e}")

            # Show regenerated blog if available
            if st.session_state.regen_blog:
                blog = st.session_state.regen_blog
                md = blog_to_markdown(blog)
                with st.expander("✨ Re-generated Blog", expanded=True):
                    st.markdown(md)
                    st.code(md, language="markdown")

            # Overall score
            st.markdown("#### 🏆 Overall QC Score")
            render_gauge(final_score)

            assessment = report.get("overall_assessment", "")
            title = st.session_state.get("parsed_title", "")
            sec_count = st.session_state.get("section_count", 0)
            if title:
                st.info(f'📝 "{title}" — {sec_count} section(s) detected.')
            if assessment:
                st.caption(assessment)

            # Score bars
            st.markdown("#### 📊 Dimension Scores")
            render_score_bars(report)

            # Dimension details
            st.markdown("#### 📋 Detailed Breakdown")
            render_dim_details(report)

            # Critical improvements
            criticals = report.get("critical_improvements", [])
            if criticals:
                st.markdown("#### 🚨 Critical Improvements")
                html = "<div class='critical-card'><ul>"
                for c in criticals:
                    html += f"<li>{c}</li>"
                html += "</ul></div>"
                st.markdown(html, unsafe_allow_html=True)

    # ── Sidebar: Prompt Editor ────────────────────────────────────
    with st.sidebar:
        st.markdown("### ✏️ Edit Prompts")
        import os
        custom = {}
        if os.path.exists(PROMPTS_FILE):
            try:
                with open(PROMPTS_FILE, "r") as f:
                    custom = json.load(f)
            except Exception:
                pass

        default_msp = build_generation_prompt({
            "persona": "Expert Blogger", "tone": "professional",
            "structure": {"include_title": True, "include_subtitle": True,
                "include_tldr": True, "include_introduction": True,
                "include_anecdote": True, "include_visualization": True,
                "include_faq": True, "include_conclusion": True,
                "include_meta_description": True, "num_sections": 5,
                "max_images": 3,
                "sections_base_instruction": "Write detailed, actionable sections with examples and insights."},
        })
        default_qc = build_qc_prompt()

        tab1, tab2 = st.tabs(["Master System Prompt", "QC Evaluation Prompt"])
        with tab1:
            msp_val = st.text_area("MSP", value=custom.get("msp", default_msp), height=400, label_visibility="collapsed")
        with tab2:
            qc_val = st.text_area("QC", value=custom.get("qc", default_qc), height=400, label_visibility="collapsed")

        c1, c2 = st.columns(2)
        with c1:
            if st.button("💾 Save", use_container_width=True):
                custom["msp"] = msp_val
                custom["qc"] = qc_val
                with open(PROMPTS_FILE, "w") as f:
                    json.dump(custom, f, indent=2)
                st.success("Saved!")
        with c2:
            if st.button("↩️ Reset", use_container_width=True):
                if os.path.exists(PROMPTS_FILE):
                    os.remove(PROMPTS_FILE)
                st.success("Reset!")
                st.rerun()


if __name__ == "__main__":
    main()
