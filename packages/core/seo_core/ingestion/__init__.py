"""Ingestion: source-agnostic records, client Protocols, and idempotent upserts.

Adapters (GSC/GA4/Webflow/Semrush) yield the records in ``records.py``; ``upserts.py``
is the *only* writer to the metric tables and the single place URL→page resolution and
idempotency are enforced.
"""
