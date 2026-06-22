"""URL normalization table — every per-source quirk → expected canonical form."""

from seo_core.urls import normalize_url

SITE = "https://opus.pro"
PARKED = {"www.opus.pro", "staging.opus.pro"}


def n(raw, **kw):
    return normalize_url(raw, site_origin=SITE, parked_hosts=PARKED, **kw)


def test_basic_https_and_path():
    r = n("https://opus.pro/blog/foo")
    assert r.canonical_url == "https://opus.pro/blog/foo"
    assert r.path == "/blog/foo"
    assert r.foreign_host is False


def test_strip_www_and_trailing_slash():
    assert n("https://www.opus.pro/blog/foo/").canonical_url == "https://opus.pro/blog/foo"


def test_force_https():
    assert n("http://opus.pro/x").canonical_url == "https://opus.pro/x"


def test_drop_utm_params_but_record_them():
    r = n("https://opus.pro/Blog/Foo?utm_source=x&utm_medium=y")
    assert r.canonical_url == "https://opus.pro/Blog/Foo"  # path case preserved
    assert ("utm_source", "x") in r.dropped_params
    assert ("utm_medium", "y") in r.dropped_params


def test_keep_allowlisted_param_sorted():
    r = n("https://opus.pro/search?utm_source=x&q=ai", keep_params={"q"})
    assert r.canonical_url == "https://opus.pro/search?q=ai"


def test_ga4_bare_path_gets_origin():
    r = n("/blog/foo")
    assert r.canonical_url == "https://opus.pro/blog/foo"
    assert r.path == "/blog/foo"
    assert r.foreign_host is False


def test_collapse_duplicate_slashes():
    assert n("https://opus.pro//blog///foo").path == "/blog/foo"


def test_root_path():
    r = n("https://opus.pro/")
    assert r.canonical_url == "https://opus.pro/"
    assert r.path == "/"


def test_parked_host_maps_to_production():
    r = n("https://staging.opus.pro/x")
    assert r.host == "opus.pro"
    assert r.foreign_host is False


def test_foreign_host_flagged():
    r = n("https://example.com/x")
    assert r.host == "example.com"
    assert r.foreign_host is True


def test_percent_decode_unreserved_only():
    assert n("https://opus.pro/blog/%66oo").path == "/blog/foo"  # %66 == 'f'
    assert n("https://opus.pro/a%2Fb").path == "/a%2Fb"  # %2F reserved → kept, upper hex


def test_fragment_dropped():
    assert n("https://opus.pro/x#section").canonical_url == "https://opus.pro/x"
