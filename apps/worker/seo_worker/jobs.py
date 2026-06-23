"""Worker job entrypoints — re-exported from the shared core pipeline so the CLI and
scheduler stay decoupled from where the orchestration lives."""

from seo_core.pipeline import (
    generate_suggestions,
    ingest_all,
    ingest_inventory,
    ingest_metrics,
    ingest_rankings,
    run_flagging,
)

__all__ = [
    "ingest_all",
    "ingest_inventory",
    "ingest_metrics",
    "ingest_rankings",
    "generate_suggestions",
    "run_flagging",
]
