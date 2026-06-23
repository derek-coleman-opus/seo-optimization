from seo_core.publish.webflow import build_field_data, render_aeo_html

FIELD_MAP = {"title": "name", "meta": "meta-description", "body": "post-body"}
AEO = {
    "key_takeaways": ["Takeaway one", "Takeaway two"],
    "faqs": [{"question": "What is it?", "answer": "It is a thing."}],
    "data_points": [{"claim": "70% of users prefer X", "source_url": "https://src.example"}],
}


def test_render_aeo_html_includes_sections_and_escapes():
    html = render_aeo_html(AEO)
    assert "<h2>Key takeaways</h2>" in html
    assert "Frequently asked questions" in html
    assert "By the numbers" in html
    assert 'href="https://src.example"' in html
    assert 'data-source="opus-seo-optimizer"' in html


def test_build_field_data_maps_and_appends_body():
    fd = build_field_data(
        FIELD_MAP,
        title="New Title",
        meta="New meta",
        aeo=AEO,
        current_field_data={"post-body": "<p>Original.</p>"},
    )
    assert fd["name"] == "New Title"
    assert fd["meta-description"] == "New meta"
    assert fd["post-body"].startswith("<p>Original.</p>")  # existing preserved
    assert "Key takeaways" in fd["post-body"]  # AEO appended


def test_build_field_data_is_idempotent_on_body():
    once = build_field_data(
        FIELD_MAP, title=None, meta=None, aeo=AEO, current_field_data={"post-body": "<p>O.</p>"}
    )
    twice = build_field_data(
        FIELD_MAP, title=None, meta=None, aeo=AEO, current_field_data=once
    )
    assert once["post-body"] == twice["post-body"]  # not appended a second time
