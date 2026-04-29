/**
 * ═══════════════════════════════════════════════════════════════════
 * BlogForge AI — Content Analyzer
 * Single-page app: paste content → analyze → view QC scores
 * ═══════════════════════════════════════════════════════════════════
 */

(() => {
    'use strict';

    // ── Constants ─────────────────────────────────────────────────
    const GAUGE_CIRC_LG = 2 * Math.PI * 70;   // r=70 for large gauge

    // Store last analysis for regeneration
    let lastAnalysisContent = '';
    let lastQcReport = null;

    // ═════════════════════════════════════════════════════════════════
    // IMAGE PASTE HANDLING
    // ═════════════════════════════════════════════════════════════════

    function initImagePaste() {
        const pasteArea = document.getElementById('image-paste-area');
        const preview = document.getElementById('pasted-image-preview');
        const clearBtn = document.getElementById('btn-clear-image');
        const fileInput = document.getElementById('image-file-input');

        // Click to upload: open file picker
        pasteArea.addEventListener('click', (e) => {
            // Don't trigger if clicking the clear button
            if (e.target === clearBtn || clearBtn.contains(e.target)) return;
            fileInput.click();
        });

        // Handle file selection from picker
        fileInput.addEventListener('change', () => {
            if (fileInput.files && fileInput.files[0]) {
                processImageFile(fileInput.files[0]);
                fileInput.value = ''; // reset so same file can be re-selected
            }
        });

        // Handle drag & drop
        pasteArea.addEventListener('dragover', (e) => {
            e.preventDefault();
            pasteArea.classList.add('image-paste-area--dragover');
        });
        pasteArea.addEventListener('dragleave', () => {
            pasteArea.classList.remove('image-paste-area--dragover');
        });
        pasteArea.addEventListener('drop', (e) => {
            e.preventDefault();
            pasteArea.classList.remove('image-paste-area--dragover');
            if (e.dataTransfer.files && e.dataTransfer.files[0]) {
                const file = e.dataTransfer.files[0];
                if (file.type.startsWith('image/')) {
                    processImageFile(file);
                }
            }
        });

        // Listen for paste events on the paste area
        pasteArea.addEventListener('paste', handleImagePaste);

        // Also listen globally for convenience (user might Ctrl+V anywhere)
        document.addEventListener('paste', (e) => {
            const active = document.activeElement;
            if (active === pasteArea || (active.tagName !== 'TEXTAREA' && active.tagName !== 'INPUT')) {
                handleImagePaste(e);
            }
        });

        // Clear button
        clearBtn.addEventListener('click', (e) => {
            e.stopPropagation();
            preview.src = '';
            pasteArea.classList.remove('image-paste-area--has-image');
        });
    }

    function handleImagePaste(e) {
        const items = (e.clipboardData || e.originalEvent?.clipboardData)?.items;
        if (!items) return;

        for (const item of items) {
            if (item.type.indexOf('image') !== -1) {
                e.preventDefault();
                processImageFile(item.getAsFile());
                break;
            }
        }
    }

    function processImageFile(file) {
        const reader = new FileReader();

        reader.onload = async (event) => {
            const base64 = event.target.result;
            const pasteArea = document.getElementById('image-paste-area');
            const preview = document.getElementById('pasted-image-preview');

            preview.src = base64;
            pasteArea.classList.add('image-paste-area--has-image');

            // Extract text from image
            showToast('🔄 Extracting text from image...', 'info');
            try {
                const res = await fetch('/api/extract-image', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ image_base64: base64 }),
                });
                const data = await res.json();

                if (data.success && data.text) {
                    const textarea = document.getElementById('analyze-content');
                    textarea.value = data.text;
                    textarea.dispatchEvent(new Event('input'));
                    showToast('✅ Text extracted from image!', 'success');
                } else {
                    showToast('⚠️ Could not extract text from image', 'error');
                }
            } catch (err) {
                showToast(`❌ Extraction failed: ${err.message}`, 'error');
            }
        };

        reader.readAsDataURL(file);
    }

    // ═════════════════════════════════════════════════════════════════
    // ANALYZE
    // ═════════════════════════════════════════════════════════════════

    function initAnalyze() {
        // Character counter
        const analyzeContent = document.getElementById('analyze-content');
        const analyzeCharCount = document.getElementById('analyze-char-count');
        analyzeContent.addEventListener('input', () => {
            analyzeCharCount.textContent = `${analyzeContent.value.length.toLocaleString()} characters`;
        });

        // Analyze button
        document.getElementById('btn-analyze').addEventListener('click', handleAnalyze);

        // Regenerate button
        document.getElementById('btn-regenerate').addEventListener('click', handleRegenerate);

        // Copy markdown button
        document.getElementById('btn-analyze-copy-md').addEventListener('click', () => {
            const preview = document.getElementById('analyze-regenerated-preview');
            if (preview.textContent.trim()) {
                navigator.clipboard.writeText(preview.dataset.markdown || preview.textContent);
                showToast('Markdown copied to clipboard!', 'success');
            }
        });
    }

    async function handleAnalyze() {
        const content = document.getElementById('analyze-content').value.trim();

        if (!content) {
            showToast('Please paste blog content to analyze.', 'error');
            return;
        }
        if (content.length < 50) {
            showToast('Content is too short. Please provide at least 50 characters.', 'error');
            return;
        }

        const btn = document.getElementById('btn-analyze');
        const originalText = btn.innerHTML;
        btn.innerHTML = '⏳ Analyzing...';
        btn.classList.add('btn--loading');

        const payload = {
            blog_content: content,
            primary_keyword: document.getElementById('analyze-keyword').value.trim(),
            qc_weights: {
                seo: parseFloat(document.getElementById('analyze-weight-seo').value) || 1.0,
                aeo: parseFloat(document.getElementById('analyze-weight-aeo').value) || 1.0,
                geo: parseFloat(document.getElementById('analyze-weight-geo').value) || 1.0,
                aio: parseFloat(document.getElementById('analyze-weight-aio').value) || 1.0,
            },
        };

        try {
            const res = await fetch('/api/analyze', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload),
            });

            if (!res.ok) {
                const err = await res.json().catch(() => ({}));
                throw new Error(err.detail || `Server error (${res.status})`);
            }

            const data = await res.json();

            if (data.success && data.qc_report) {
                lastAnalysisContent = content;
                lastQcReport = data.qc_report;
                renderAnalyzeResults(data.qc_report, data.parsed_title, data.section_count);
                showToast(`Analysis complete — Score: ${data.qc_report.final_score}/10`, 'success');
            } else {
                throw new Error('Analysis returned no QC report');
            }
        } catch (err) {
            showToast(`Analysis failed: ${err.message}`, 'error');
        } finally {
            btn.innerHTML = originalText;
            btn.classList.remove('btn--loading');
        }
    }

    function renderAnalyzeResults(qcReport, parsedTitle, sectionCount) {
        // Show results panel, hide placeholder
        document.getElementById('analyze-results-panel').style.display = 'flex';
        document.getElementById('analyze-placeholder-panel').style.display = 'none';

        const finalScore = qcReport.final_score || 0;

        // Overall gauge
        const gauge = document.getElementById('analyze-gauge-fill');
        const scoreValue = document.getElementById('analyze-score-value');
        const offset = GAUGE_CIRC_LG - (finalScore / 10) * GAUGE_CIRC_LG;
        gauge.style.strokeDashoffset = offset;
        gauge.style.stroke = getScoreColor(finalScore);
        scoreValue.textContent = finalScore.toFixed(1);

        // Assessment text
        const assessEl = document.getElementById('analyze-overall-assessment');
        let assessText = qcReport.overall_assessment || '';
        if (parsedTitle) {
            assessText = `📝 "${parsedTitle}" — ${sectionCount} section(s) detected.\n${assessText}`;
        }
        assessEl.textContent = assessText;

        // Score bars
        ['seo', 'aeo', 'geo', 'aio'].forEach(dim => {
            const bar = document.getElementById(`analyze-bar-${dim}`);
            const score = qcReport[dim]?.score || 0;
            bar.querySelector('.score-bar__val').textContent = `${score}/10`;
            bar.querySelector('.score-bar__fill').style.width = `${score * 10}%`;
            bar.querySelector('.score-bar__fill').style.background = getScoreGradient(score);
        });

        // Dimension detail cards
        renderAnalyzeDimDetails(qcReport);

        // Critical improvements
        const criticals = qcReport.critical_improvements || [];
        const critCard = document.getElementById('analyze-critical-card');
        const critList = document.getElementById('analyze-critical-list');
        if (criticals.length) {
            critCard.style.display = 'block';
            critList.innerHTML = criticals.map(c => `<li>${escapeHtml(c)}</li>`).join('');
        } else {
            critCard.style.display = 'none';
        }
    }

    function renderAnalyzeDimDetails(qcReport) {
        const container = document.getElementById('analyze-dim-details');
        const dims = [
            { key: 'seo', label: 'SEO', icon: '🔎' },
            { key: 'aeo', label: 'AEO', icon: '🗣️' },
            { key: 'geo', label: 'GEO', icon: '🌍' },
            { key: 'aio', label: 'AIO', icon: '🤖' },
        ];

        container.innerHTML = dims.map(dim => {
            const data = qcReport[dim.key] || {};
            const score = data.score || 0;
            const strengths = data.strengths || [];
            const weaknesses = data.weaknesses || [];
            const suggestions = data.suggestions || [];
            const color = getScoreColor(score);
            const bgColor = score >= 7 ? 'rgba(16,185,129,.1)' : score >= 5 ? 'rgba(245,158,11,.1)' : 'rgba(244,63,94,.1)';

            return `
                <div class="dim-detail-card">
                    <div class="dim-detail-card__header" onclick="this.parentElement.classList.toggle('dim-detail-card--open')">
                        <div class="dim-detail-card__label">
                            <span>${dim.icon}</span> ${dim.label}
                        </div>
                        <div style="display:flex;align-items:center;gap:10px;">
                            <span class="dim-detail-card__badge" style="background:${bgColor};color:${color}">${score}/10</span>
                            <span class="dim-detail-card__toggle">▼</span>
                        </div>
                    </div>
                    <div class="dim-detail-card__body">
                        ${strengths.length ? `
                            <div class="dim-list-section">
                                <div class="dim-list-section__title dim-list-section__title--strengths">✅ Strengths</div>
                                <ul class="dim-list dim-list--strengths">
                                    ${strengths.map(s => `<li>${escapeHtml(s)}</li>`).join('')}
                                </ul>
                            </div>` : ''}
                        ${weaknesses.length ? `
                            <div class="dim-list-section">
                                <div class="dim-list-section__title dim-list-section__title--weaknesses">⚠️ Weaknesses</div>
                                <ul class="dim-list dim-list--weaknesses">
                                    ${weaknesses.map(w => `<li>${escapeHtml(w)}</li>`).join('')}
                                </ul>
                            </div>` : ''}
                        ${suggestions.length ? `
                            <div class="dim-list-section">
                                <div class="dim-list-section__title dim-list-section__title--suggestions">💡 Suggestions</div>
                                <ul class="dim-list dim-list--suggestions">
                                    ${suggestions.map(s => `<li>${escapeHtml(s)}</li>`).join('')}
                                </ul>
                            </div>` : ''}
                    </div>
                </div>
            `;
        }).join('');
    }

    // ═════════════════════════════════════════════════════════════════
    // REGENERATE
    // ═════════════════════════════════════════════════════════════════

    async function handleRegenerate() {
        if (!lastAnalysisContent || !lastQcReport) {
            showToast('Please analyze content first.', 'error');
            return;
        }

        const btn = document.getElementById('btn-regenerate');
        const originalText = btn.innerHTML;
        btn.innerHTML = '⏳ Re-generating...';
        btn.classList.add('btn--loading');

        try {
            const res = await fetch('/api/regenerate', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    blog_content: lastAnalysisContent,
                    qc_report: lastQcReport,
                    primary_keyword: document.getElementById('analyze-keyword').value.trim(),
                }),
            });

            if (!res.ok) {
                const err = await res.json().catch(() => ({}));
                throw new Error(err.detail || `Server error (${res.status})`);
            }

            const data = await res.json();
            if (data.success && data.blog) {
                renderRegeneratedBlog(data.blog);
                showToast('✨ Blog re-generated!', 'success');
            } else {
                throw new Error('Regeneration returned no blog data');
            }
        } catch (err) {
            showToast(`Regeneration failed: ${err.message}`, 'error');
        } finally {
            btn.innerHTML = originalText;
            btn.classList.remove('btn--loading');
        }
    }

    function renderRegeneratedBlog(blog) {
        const card = document.getElementById('analyze-regenerated-card');
        const preview = document.getElementById('analyze-regenerated-preview');
        card.style.display = 'block';

        let html = '';
        let md = '';

        if (blog.title) {
            html += `<h1>${escapeHtml(blog.title)}</h1>`;
            md += `# ${blog.title}\n\n`;
        }
        if (blog.subtitle) {
            html += `<div style="font-style:italic;color:var(--text-2);margin-bottom:14px">${escapeHtml(blog.subtitle)}</div>`;
            md += `*${blog.subtitle}*\n\n`;
        }
        if (blog.tldr) {
            html += `<div class="blog-tldr"><strong>TL;DR — </strong>${escapeHtml(blog.tldr)}</div>`;
            md += `> **TL;DR:** ${blog.tldr}\n\n`;
        }
        if (blog.introduction) {
            html += `<h2>Introduction</h2>`;
            md += `## Introduction\n\n`;
            blog.introduction.split('\n').filter(p => p.trim()).forEach(para => {
                html += `<p>${escapeHtml(para)}</p>`;
                md += `${para}\n\n`;
            });
        }
        if (blog.sections && blog.sections.length) {
            blog.sections.forEach(section => {
                html += `<h2>${escapeHtml(section.header)}</h2>`;
                md += `## ${section.header}\n\n`;
                section.content.split('\n').filter(p => p.trim()).forEach(para => {
                    html += `<p>${escapeHtml(para)}</p>`;
                    md += `${para}\n\n`;
                });
            });
        }
        if (blog.conclusion) {
            html += `<h2>Conclusion</h2>`;
            md += `## Conclusion\n\n`;
            blog.conclusion.split('\n').filter(p => p.trim()).forEach(para => {
                html += `<p>${escapeHtml(para)}</p>`;
                md += `${para}\n\n`;
            });
        }

        preview.innerHTML = html;
        preview.dataset.markdown = md;

        // Scroll to the regenerated card
        card.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }

    // ═════════════════════════════════════════════════════════════════
    // PROMPT EDITOR MODAL
    // ═════════════════════════════════════════════════════════════════

    function initModal() {
        const overlay = document.getElementById('modal-overlay');
        const closeBtn = document.getElementById('modal-close');

        document.getElementById('btn-edit-prompts').addEventListener('click', () => {
            openPromptEditor();
        });

        closeBtn.addEventListener('click', () => {
            overlay.classList.remove('modal-overlay--open');
        });

        overlay.addEventListener('click', (e) => {
            if (e.target === overlay) overlay.classList.remove('modal-overlay--open');
        });

        // Tabs
        document.querySelectorAll('.modal-tab').forEach(tab => {
            tab.addEventListener('click', () => {
                document.querySelectorAll('.modal-tab').forEach(t => t.classList.remove('modal-tab--active'));
                tab.classList.add('modal-tab--active');
                document.getElementById('modal-tab-msp').style.display = tab.dataset.tab === 'msp' ? 'block' : 'none';
                document.getElementById('modal-tab-qc').style.display = tab.dataset.tab === 'qc' ? 'block' : 'none';
            });
        });

        // Save
        document.getElementById('btn-save-prompts').addEventListener('click', savePrompts);
        document.getElementById('btn-reset-prompts').addEventListener('click', resetPrompts);
    }

    async function openPromptEditor() {
        const overlay = document.getElementById('modal-overlay');
        overlay.classList.add('modal-overlay--open');

        try {
            const res = await fetch('/api/prompts');
            const data = await res.json();

            document.getElementById('prompt-msp').value = data.msp.custom || data.msp.default;
            document.getElementById('prompt-qc').value = data.qc.custom || data.qc.default;
        } catch (err) {
            console.error('Failed to load prompts:', err);
        }
    }

    async function savePrompts() {
        const msp = document.getElementById('prompt-msp').value;
        const qc = document.getElementById('prompt-qc').value;

        try {
            await fetch('/api/prompts/msp', {
                method: 'PUT',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ template: msp }),
            });
            await fetch('/api/prompts/qc', {
                method: 'PUT',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ template: qc }),
            });
            showToast('Prompts saved successfully!', 'success');
            document.getElementById('modal-overlay').classList.remove('modal-overlay--open');
        } catch (err) {
            showToast('Failed to save prompts', 'error');
        }
    }

    async function resetPrompts() {
        try {
            await fetch('/api/prompts/reset', { method: 'POST' });
            showToast('Prompts reset to defaults', 'success');
            openPromptEditor();
        } catch (err) {
            showToast('Failed to reset prompts', 'error');
        }
    }

    // ═════════════════════════════════════════════════════════════════
    // TOAST NOTIFICATIONS
    // ═════════════════════════════════════════════════════════════════

    function showToast(message, type = 'info') {
        const existing = document.querySelector('.toast');
        if (existing) existing.remove();

        const toast = document.createElement('div');
        toast.className = `toast toast--${type}`;
        toast.textContent = message;
        toast.style.cssText = `
            position: fixed;
            bottom: 2rem;
            right: 2rem;
            padding: 0.75rem 1.5rem;
            border-radius: 10px;
            font-size: 0.85rem;
            font-weight: 500;
            font-family: 'Inter', sans-serif;
            z-index: 9999;
            animation: toastIn 0.3s cubic-bezier(0.16, 1, 0.3, 1);
            backdrop-filter: blur(20px);
            border: 1px solid rgba(255,255,255,0.08);
            color: #fff;
            background: ${type === 'success' ? 'rgba(16, 185, 129, 0.2)' :
                          type === 'error' ? 'rgba(244, 63, 94, 0.2)' :
                          'rgba(59, 130, 246, 0.2)'};
            box-shadow: 0 8px 32px rgba(0,0,0,0.3);
        `;

        document.body.appendChild(toast);
        setTimeout(() => {
            toast.style.animation = 'toastOut 0.3s ease forwards';
            setTimeout(() => toast.remove(), 300);
        }, 3000);
    }

    // Toast animations
    const toastStyle = document.createElement('style');
    toastStyle.textContent = `
        @keyframes toastIn { from { opacity:0; transform:translateY(20px) scale(0.95); } to { opacity:1; transform:translateY(0) scale(1); } }
        @keyframes toastOut { from { opacity:1; transform:translateY(0); } to { opacity:0; transform:translateY(20px); } }
    `;
    document.head.appendChild(toastStyle);

    // ═════════════════════════════════════════════════════════════════
    // HELPERS
    // ═════════════════════════════════════════════════════════════════

    function escapeHtml(text) {
        if (!text) return '';
        const el = document.createElement('div');
        el.textContent = text;
        return el.innerHTML;
    }

    function getScoreColor(score) {
        if (score >= 9) return '#10b981';
        if (score >= 7) return '#3b82f6';
        if (score >= 5) return '#f59e0b';
        return '#f43f5e';
    }

    function getScoreGradient(score) {
        if (score >= 9) return 'linear-gradient(90deg, #10b981, #34d399)';
        if (score >= 7) return 'linear-gradient(90deg, #3b82f6, #8b5cf6)';
        if (score >= 5) return 'linear-gradient(90deg, #f59e0b, #fbbf24)';
        return 'linear-gradient(90deg, #f43f5e, #fb7185)';
    }

    // ═════════════════════════════════════════════════════════════════
    // INITIALIZATION
    // ═════════════════════════════════════════════════════════════════

    function init() {
        initImagePaste();
        initAnalyze();
        initModal();
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
