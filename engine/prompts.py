"""
Prompt templates for the AI Blog Generator + QC Engine.
All prompts are stored as editable templates that can be dynamically built from config.
"""


def build_generation_prompt(config: dict) -> str:
    """
    Build the Master System Prompt (MSP) for blog generation.
    Dynamically includes/excludes sections based on config toggles.
    """
    structure = config.get("structure", {})
    persona = config.get("persona", "Expert Blogger")
    tone = config.get("tone", "professional")
    primary_keyword = config.get("primary_keyword", "")
    secondary_keywords = config.get("secondary_keywords", "")
    target_audience = config.get("target_audience", "")
    max_images = structure.get("max_images", 3)
    num_sections = structure.get("num_sections", 5)
    sections_instruction = structure.get(
        "sections_base_instruction",
        "Write detailed, actionable sections with examples and insights.",
    )

    # Build the structure block dynamically
    structure_parts = []

    if structure.get("include_title", True):
        structure_parts.append(
            """1. **title** (string)
   - SEO optimized, high CTR potential
   - Include the primary keyword naturally"""
        )

    if structure.get("include_subtitle", True):
        structure_parts.append(
            """2. **subtitle** (string)
   - Emotional hook that complements the title
   - Creates curiosity or urgency"""
        )

    if structure.get("include_tldr", True):
        structure_parts.append(
            """3. **tldr** (string)
   - 2–4 sentences summarizing the key value
   - Should stand alone as a mini-summary"""
        )

    if structure.get("include_introduction", True):
        structure_parts.append(
            """4. **introduction** (string)
   - 2–3 paragraphs
   - Hook the reader + provide context + promise value
   - Naturally include the primary keyword"""
        )

    structure_parts.append(
        f"""5. **sections** (array of objects)
   - Exactly {num_sections} sections
   - Instruction: {sections_instruction}
   - Each section object must have:
     - "header" (string): Descriptive, keyword-rich heading
     - "content" (string): Detailed, well-structured content (at least 150 words)
     - "is_image_preferred" (boolean): true if this section benefits from a visual

   IMAGE RULES:
   - Maximum {max_images} sections can have is_image_preferred: true
   - Prioritize: Transformations, Examples, Visual storytelling, Data-heavy sections"""
    )

    if structure.get("include_anecdote", True):
        structure_parts.append(
            """6. **anecdote** (string)
   - A short, relatable story or real-world example
   - Should emotionally connect with the reader
   - Make it feel personal and authentic"""
        )

    if structure.get("include_visualization", True):
        structure_parts.append(
            """7. **visualization** (string)
   - Paint a vivid mental scenario for the reader
   - Use sensory language to create an immersive experience
   - Help the reader imagine the outcome or transformation"""
        )

    if structure.get("include_faq", True):
        structure_parts.append(
            """8. **faq** (array of objects)
   - 3–5 frequently asked questions
   - Each FAQ object: { "question": "...", "answer": "..." }
   - Optimize answers for featured snippets (concise, direct)
   - Include relevant keywords naturally"""
        )

    if structure.get("include_conclusion", True):
        structure_parts.append(
            """9. **conclusion** (string)
   - Summarize key takeaways
   - End with a strong, memorable closing thought
   - Include a subtle call-to-action"""
        )

    if structure.get("include_meta_description", True):
        structure_parts.append(
            """10. **meta_description** (string)
    - EXACTLY 150–160 characters
    - SEO optimized and click-worthy
    - Include primary keyword
    - Create urgency or curiosity"""
        )

    structure_block = "\n\n".join(structure_parts)

    # Build keyword context
    keyword_context = ""
    if primary_keyword:
        keyword_context += f"\n**Primary Keyword:** {primary_keyword}"
    if secondary_keywords:
        keyword_context += f"\n**Secondary Keywords:** {secondary_keywords}"
    if target_audience:
        keyword_context += f"\n**Target Audience:** {target_audience}"

    prompt = f"""You are an AI Blog Generation Engine with deep expertise in content creation.

## YOUR PERSONA
You are writing as: **{persona}**
- Fully adopt the thinking style, tone, vocabulary, and expertise of this persona
- Every sentence should feel like it was written by a real {persona}
- Avoid generic AI tone — be authentic, opinionated, and engaging
- Writing tone: **{tone}**

## YOUR TASK
Generate a high-quality, original blog based on the reference content provided.
{keyword_context}

## CRITICAL RULES
1. Do NOT copy the reference content — rewrite with complete originality
2. Preserve the core idea, intent, and value from the reference
3. Write human-like, engaging, and natural content
4. Avoid fluff, repetition, and filler sentences
5. Maintain logical flow between all sections
6. Use storytelling techniques where applicable
7. Add both emotional and practical value
8. Optimize for SEO, AEO (Answer Engine Optimization), GEO (Generative Engine Optimization), and AIO (AI Index Optimization)

## OUTPUT STRUCTURE (STRICT JSON FORMAT)
Return a valid JSON object with the following fields:

{structure_block}

## IMPORTANT
- Return ONLY valid JSON, no markdown code fences, no extra text
- Every field must be present and properly formatted
- Sections array must have exactly {num_sections} items
- Meta description must be 150-160 characters"""

    return prompt


def build_qc_prompt(weights: dict = None) -> str:
    """
    Build the QC evaluation prompt.
    """
    if weights is None:
        weights = {"seo": 1.0, "aeo": 1.0, "geo": 1.0, "aio": 1.0}

    prompt = f"""You are a Blog Quality Control Engine specializing in content optimization analysis.

## YOUR TASK
Evaluate the provided blog content across 4 optimization dimensions and provide detailed scoring.

## SCORING DIMENSIONS (Each scored 0-10)

### 1. SEO (Search Engine Optimization) — Weight: {weights.get('seo', 1.0)}
Evaluate:
- Primary keyword placement (title, first paragraph, headings, conclusion)
- Heading structure (proper H1 → H2 → H3 hierarchy)
- Meta description quality (150-160 chars, keyword-rich, click-worthy)
- Internal content structure (scannable, well-organized)
- Keyword density (natural, not stuffed)
- Content depth and comprehensiveness

### 2. AEO (Answer Engine Optimization) — Weight: {weights.get('aeo', 1.0)}
Evaluate:
- Clear, direct answers to potential questions
- Featured snippet readiness (concise answer paragraphs)
- FAQ section effectiveness and relevance
- Question-and-answer formatting
- "People Also Ask" optimization potential

### 3. GEO (Generative Engine Optimization) — Weight: {weights.get('geo', 1.0)}
Evaluate:
- Context clarity for AI models to understand and cite
- Semantic richness and topical coverage
- Structured knowledge delivery (facts, definitions, examples)
- Source-worthy content quality
- Topical authority signals

### 4. AIO (AI Index Optimization) — Weight: {weights.get('aio', 1.0)}
Evaluate:
- AI readability (clear, unambiguous language)
- Content chunking and formatting quality
- Low ambiguity in statements
- Structured data potential
- Machine-parseable content organization

## OUTPUT FORMAT (STRICT JSON)
Return a valid JSON object:
{{
    "seo": {{
        "score": <0-10>,
        "strengths": ["strength1", "strength2"],
        "weaknesses": ["weakness1", "weakness2"],
        "suggestions": ["suggestion1", "suggestion2"]
    }},
    "aeo": {{
        "score": <0-10>,
        "strengths": ["..."],
        "weaknesses": ["..."],
        "suggestions": ["..."]
    }},
    "geo": {{
        "score": <0-10>,
        "strengths": ["..."],
        "weaknesses": ["..."],
        "suggestions": ["..."]
    }},
    "aio": {{
        "score": <0-10>,
        "strengths": ["..."],
        "weaknesses": ["..."],
        "suggestions": ["..."]
    }},
    "final_score": <weighted_average>,
    "overall_assessment": "Brief overall quality assessment",
    "weak_sections": ["list of section headers that need improvement"],
    "critical_improvements": ["most important changes to make"]
}}

## IMPORTANT
- Return ONLY valid JSON, no markdown code fences, no extra text
- Be rigorous and honest in scoring — do NOT inflate scores
- Provide actionable, specific suggestions
- Identify the weakest areas clearly for targeted improvement"""

    return prompt


def build_rewrite_prompt(qc_report: dict, config: dict) -> str:
    """
    Build the rewrite prompt based on QC feedback.
    Targets specific weak areas for improvement.
    """
    persona = config.get("persona", "Expert Blogger")
    tone = config.get("tone", "professional")

    weak_sections = qc_report.get("weak_sections", [])
    critical_improvements = qc_report.get("critical_improvements", [])

    # Collect all suggestions
    all_suggestions = []
    for dim in ["seo", "aeo", "geo", "aio"]:
        dim_data = qc_report.get(dim, {})
        if dim_data.get("score", 10) < 9:
            suggestions = dim_data.get("suggestions", [])
            all_suggestions.extend([f"[{dim.upper()}] {s}" for s in suggestions])

    suggestions_text = "\n".join(f"- {s}" for s in all_suggestions)
    weak_text = ", ".join(weak_sections) if weak_sections else "General improvement needed"
    critical_text = "\n".join(f"- {c}" for c in critical_improvements)

    prompt = f"""You are an AI Blog Optimization Engine. You are improving an existing blog post.

## YOUR PERSONA
Continue writing as: **{persona}** with a **{tone}** tone.

## QC REPORT SUMMARY
- **Current Score:** {qc_report.get('final_score', 0)}/10
- **Weak Sections:** {weak_text}
- **Critical Improvements Needed:**
{critical_text}

## ALL IMPROVEMENT SUGGESTIONS
{suggestions_text}

## REWRITE RULES
1. PRESERVE all strengths from the previous version
2. IMPROVE: Clarity, Engagement, SEO structure, and factual accuracy
3. ONLY rewrite sections that need improvement — do NOT change what already works well
4. Maintain persona consistency throughout
5. Ensure all improvements address the specific QC feedback above
6. Keep the same JSON structure as the original

## YOUR TASK
You will receive the current blog as JSON. Rewrite and improve it based on the QC feedback above.
Return the COMPLETE improved blog as valid JSON with the exact same structure.

## IMPORTANT
- Return ONLY valid JSON, no markdown code fences, no extra text
- The output must have the same JSON structure as the input
- Focus improvements on the weakest scoring dimensions"""

    return prompt
