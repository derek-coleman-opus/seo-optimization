from seo_core.content.fetch import parse_html, truncate_words
from seo_core.suggestions.generate import estimate_cost


def test_parse_html_extracts_metadata_and_wordcount():
    html = """
    <html><head><title>AI Video Editor | opus.pro</title>
    <meta name="description" content="Edit videos with AI."></head>
    <body><h1>AI Video Editor</h1><p>Make great clips fast and easy.</p>
    <script>ignore()</script></body></html>
    """
    c = parse_html(html)
    assert c.title == "AI Video Editor | opus.pro"
    assert c.meta_description == "Edit videos with AI."
    assert c.h1 == "AI Video Editor"
    assert "ignore" not in c.body_text  # script stripped
    assert c.word_count > 0


def test_truncate_words():
    assert truncate_words("a b c d", 2).startswith("a b")
    assert truncate_words("a b", 5) == "a b"


def test_estimate_cost_batch_halves_and_cache_discounts():
    full = estimate_cost("claude-opus-4-8", 1_000_000, 0, cache_read_tokens=0, batch=False)
    assert full == 5.0  # $5 / 1M input
    batched = estimate_cost("claude-opus-4-8", 1_000_000, 0, cache_read_tokens=0, batch=True)
    assert batched == 2.5  # 50% off
    cached = estimate_cost(
        "claude-opus-4-8", 1_000_000, 0, cache_read_tokens=1_000_000, batch=False
    )
    assert cached == 0.5  # cached reads ~0.1x
