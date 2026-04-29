"""
Optimization Loop Controller — orchestrates the generate → QC → rewrite cycle.
"""

import logging
import time
from typing import Callable, Optional
from datetime import datetime

from config import DEFAULT_QUALITY_THRESHOLD, MAX_ITERATIONS
from engine.generator import BlogGenerator
from engine.qc_engine import QCEngine
from engine.prompts import build_rewrite_prompt

logger = logging.getLogger(__name__)


class OptimizationLoop:
    """
    Orchestrates the blog generation → QC → rewrite iteration loop.
    Tracks all iterations and stops when the quality threshold is met.
    """

    def __init__(self):
        self.generator = BlogGenerator()
        self.qc_engine = QCEngine()

    def run(
        self,
        reference_content: str,
        config: dict,
        progress_callback: Optional[Callable] = None,
    ) -> dict:
        """
        Run the full optimization loop.

        Args:
            reference_content: Reference text to base the blog on.
            config: Full generation + QC configuration.
            progress_callback: Optional callback(event_type, data) for progress updates.

        Returns:
            Final result dict with blog, QC report, and iteration history.
        """
        threshold = config.get("quality_threshold", DEFAULT_QUALITY_THRESHOLD)
        max_iters = config.get("max_iterations", MAX_ITERATIONS)
        qc_weights = config.get("qc_weights", None)
        primary_keyword = config.get("primary_keyword", "")

        iterations = []
        current_blog = None
        final_qc = None
        start_time = time.time()

        def emit(event_type: str, data: dict):
            if progress_callback:
                try:
                    progress_callback(event_type, data)
                except Exception as e:
                    logger.warning(f"Progress callback error: {e}")

        for iteration in range(1, max_iters + 1):
            logger.info(f"=== Iteration {iteration}/{max_iters} ===")
            emit("iteration_start", {
                "iteration": iteration,
                "max_iterations": max_iters,
                "threshold": threshold,
            })

            # ── STEP 1: Generate or Rewrite ──────────────────────────
            emit("step", {"iteration": iteration, "step": "generating", "message": "Generating blog content..."})

            try:
                if iteration == 1:
                    current_blog = self.generator.generate(reference_content, config)
                else:
                    rewrite_prompt = build_rewrite_prompt(final_qc, config)
                    current_blog = self.generator.rewrite(current_blog, rewrite_prompt, config)
            except Exception as e:
                logger.error(f"Generation failed at iteration {iteration}: {e}")
                emit("error", {"iteration": iteration, "step": "generating", "error": str(e)})
                break

            if not current_blog:
                logger.error("Generation returned empty result")
                emit("error", {"iteration": iteration, "step": "generating", "error": "Empty generation result"})
                break

            emit("step", {"iteration": iteration, "step": "generated", "message": "Blog content generated"})

            # ── STEP 2: Run QC ───────────────────────────────────────
            emit("step", {"iteration": iteration, "step": "evaluating", "message": "Running QC evaluation..."})

            try:
                final_qc = self.qc_engine.evaluate(
                    current_blog, weights=qc_weights, primary_keyword=primary_keyword
                )
            except Exception as e:
                logger.error(f"QC evaluation failed at iteration {iteration}: {e}")
                emit("error", {"iteration": iteration, "step": "evaluating", "error": str(e)})
                break

            if not final_qc:
                logger.error("QC returned empty result")
                break

            score = final_qc.get("final_score", 0)

            # Track iteration
            iter_record = {
                "iteration": iteration,
                "score": score,
                "seo_score": final_qc.get("seo", {}).get("score", 0),
                "aeo_score": final_qc.get("aeo", {}).get("score", 0),
                "geo_score": final_qc.get("geo", {}).get("score", 0),
                "aio_score": final_qc.get("aio", {}).get("score", 0),
                "improvements": final_qc.get("critical_improvements", []),
                "timestamp": datetime.now().isoformat(),
            }
            iterations.append(iter_record)

            emit("qc_complete", {
                "iteration": iteration,
                "score": score,
                "threshold": threshold,
                "scores": {
                    "seo": iter_record["seo_score"],
                    "aeo": iter_record["aeo_score"],
                    "geo": iter_record["geo_score"],
                    "aio": iter_record["aio_score"],
                },
                "passed": score >= threshold,
            })

            logger.info(f"Iteration {iteration}: Score = {score}/{threshold}")

            # ── STEP 3: Check Threshold ──────────────────────────────
            if score >= threshold:
                logger.info(f"✅ Quality threshold met at iteration {iteration}!")
                emit("complete", {
                    "iteration": iteration,
                    "score": score,
                    "message": f"Quality threshold ({threshold}) met!",
                })
                break
            else:
                logger.info(f"Score {score} < {threshold}. Continuing optimization...")
                emit("step", {
                    "iteration": iteration,
                    "step": "below_threshold",
                    "message": f"Score {score} < {threshold}. Rewriting...",
                })
        else:
            # Max iterations reached
            emit("max_iterations", {
                "iterations": max_iters,
                "final_score": final_qc.get("final_score", 0) if final_qc else 0,
                "message": f"Max iterations ({max_iters}) reached.",
            })

        elapsed = round(time.time() - start_time, 2)

        return {
            "blog": current_blog,
            "qc_report": final_qc,
            "iterations": iterations,
            "total_iterations": len(iterations),
            "final_score": final_qc.get("final_score", 0) if final_qc else 0,
            "threshold_met": (final_qc.get("final_score", 0) >= threshold) if final_qc else False,
            "elapsed_seconds": elapsed,
            "config_used": {
                "persona": config.get("persona", ""),
                "tone": config.get("tone", ""),
                "primary_keyword": primary_keyword,
                "threshold": threshold,
                "max_iterations": max_iters,
            },
        }
