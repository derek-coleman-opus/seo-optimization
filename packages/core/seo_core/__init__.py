"""Framework-free domain library for the SEO content-optimization system.

Import-light by design: pure-logic modules (``urls``, ``flagging``,
``suggestions.schema``) have no heavy third-party imports at module load, so they
can be unit-tested without a database or network. Adapters that need Google /
Anthropic / Semrush clients import those lazily.
"""

__version__ = "0.1.0"
