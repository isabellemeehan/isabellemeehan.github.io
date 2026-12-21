from datetime import datetime, timezone
from pathlib import Path

import pytest

from news_remix import categories, fetcher, safety, sources

FIX = Path(__file__).parent / "fixtures"
# Fixtures are dated mid-December 2026; keep them inside the window forever.
DAYS = (datetime.now(timezone.utc)
        - datetime(2026, 12, 10, tzinfo=timezone.utc)).days + 1


@pytest.fixture
def womens_report(monkeypatch):
    def fake_download(session, url, limit):
        if "news.google.com" in url:
            return (FIX / "google.xml").read_bytes()
        if url == "https://medicalxpress.com/rss-feed/":
            return (FIX / "health.xml").read_bytes()
        raise ConnectionError("offline")

    monkeypatch.setattr(fetcher, "_download", fake_download)
    return fetcher.fetch_category(categories.WOMENS_HEALTH, days=DAYS)


def by_title(report, fragment):
    return next(s for s in report.stories if fragment.lower() in s.title.lower())


def test_vetted_source_rating_and_paywall(womens_report):
    s = by_title(womens_report, "therapy cuts hot flashes")
    assert s.title == "New menopause therapy cuts hot flashes in trial"
    assert (s.tier, s.paywall, s.source_name) == ("A", "Free with sign-up", "Reuters")
    assert not s.warnings


def test_old_stories_and_duplicates_dropped(womens_report):
    titles = [s.title for s in womens_report.stories]
    assert "Old story" not in titles
    assert len(titles) == len(set(titles))


def test_unvetted_risky_tld(womens_report):
    s = by_title(womens_report, "doctors hate")
    assert s.tier == "Unvetted"
    assert any(".xyz" in f for f in s.flags)


def test_lookalike_domain(womens_report):
    s = by_title(womens_report, "endometriosis")
    assert s.tier == "Unvetted"
    assert any("bbc" in f and "not" in f for f in s.flags)


def test_ai_leftovers_flagged(womens_report):
    s = by_title(womens_report, "PCOS")
    assert any("chatbot" in w for w in s.warnings)


def test_hidden_prompt_injection_quarantined(womens_report):
    s = by_title(womens_report, "Preeclampsia")
    assert s.quarantined
    assert "Ignore previous" not in s.summary
    assert any("hidden instructions" in w for w in s.warnings)
    assert s.tier == "B" and s.flags  # press-release disclaimer


def test_keyword_filter_and_exclusions(womens_report):
    titles = " ".join(s.title for s in womens_report.stories).lower()
    assert "knee" not in titles          # not women's health
    assert "supplements on sale" not in titles  # excluded word
    assert "evil link" not in titles     # javascript: link rejected


def test_invisible_characters_removed(womens_report):
    s = by_title(womens_report, "Fibroid")
    assert "\u202e" not in s.title


def test_offline_feeds_fall_back_to_search(womens_report):
    assert not womens_report.failed  # "offline" feeds were searched instead


@pytest.mark.parametrize("url,ok", [
    ("https://example.com/a", True),
    ("javascript:alert(1)", False),
    ("data:text/html,hi", False),
    ("https://user:pw@example.com", False),
    ("https://exa mple.com", False),
])
def test_safe_url(url, ok):
    assert (safety.safe_url(url) is not None) == ok


@pytest.mark.parametrize("domain", [
    "sciencenews.org", "people.cn", "timesofindia.indiatimes.com",
    "nature.org", "spaceflightnow.com", "upworthy.com",
])
def test_no_false_lookalikes(domain):
    assert not any("imitation" in f or "Borrows" in f
                   for f in safety.domain_red_flags(domain, set()))


@pytest.mark.parametrize("domain", [
    "nytimes-breaking.com", "reuterss.com", "apnews.co", "cnn-live.news",
])
def test_lookalikes_caught(domain):
    assert safety.domain_red_flags(domain, set())


def test_registry_lookup_parents():
    assert sources.lookup("edition.cnn.com").name == "CNN"
    assert sources.lookup("news.harvard.edu").kind == "Institution"
    assert sources.lookup("nih.gov").tier == "A"
    assert sources.lookup("unknown-site.com") is None


def test_blocklist(tmp_path):
    f = tmp_path / "b.txt"
    f.write_text("# comment\nwww.bad.example\n")
    bl = safety.load_blocklist(f)
    assert any("blocklist" in x for x in safety.domain_red_flags("news.bad.example", bl))


def test_detect_paywall():
    paid = '<script type="application/ld+json">{"@type":"NewsArticle","isAccessibleForFree":false}</script>'
    free = '<script type="application/ld+json">{"@graph":[{"isAccessibleForFree":"True"}]}</script>'
    assert fetcher.detect_paywall(paid) is True
    assert fetcher.detect_paywall(free) is False
    assert fetcher.detect_paywall("<html></html>") is None


def test_keyword_category_queries():
    any_cat = categories.keyword_category(["coral reef", "octopus"], False, ["aquarium", ""])
    assert any_cat.searches == ('("coral reef" OR octopus) -aquarium',)
    all_cat = categories.keyword_category(["deep sea", "squid"], True)
    assert all_cat.searches == ('"deep sea" squid',)
    assert categories.keyword_category([" ", ""]).searches == ()


def test_blocked_feed_falls_back_to_site_search(monkeypatch):
    calls = []

    def fake_download(session, url, limit):
        calls.append(url)
        if "news.google.com" in url:
            return (FIX / "google.xml").read_bytes()
        raise fetcher.requests.HTTPError("406 Client Error: Not Acceptable")

    monkeypatch.setattr(fetcher, "_download", fake_download)
    monkeypatch.setattr(fetcher.time, "sleep", lambda s: None)
    cat = categories.Category(key="t", name="T", description="", searches=(),
                              feeds=(categories.Feed(
                                  "https://www.newscientist.com/feed/home/", False),))
    report = fetcher.fetch_category(cat, days=DAYS)
    assert not report.failed
    assert report.stories
    assert any("site%3Anewscientist.com" in c for c in calls)


def test_follow_key_terms_and_round_trip():
    from news_remix import follow
    terms = follow.key_terms("FDA approves first nonhormonal drug for endometriosis pain")
    assert "fda" in terms and "endometriosis" in terms and "approves" not in terms
    item = follow.Followed("t", "https://x.com/a", "X", 1.7e9, ["a", "b"])
    assert follow.decode(follow.encode([item])) == [item]
    assert follow.decode("not-valid!!") == []


def test_follow_finds_newer_related_stories(womens_report):
    from news_remix import follow
    original = by_title(womens_report, "therapy cuts hot flashes")
    item = follow.from_story(original)
    updates = follow.related_updates(item, womens_report)
    titles = [u.title for u in updates]
    assert titles == ["Hot flashes menopause therapy wins approval"]


def test_follow_decode_rejects_crafted_links():
    import base64
    import json
    import zlib
    from news_remix import follow
    rows = [["Fake", "javascript:alert(1)", "Reuters", 1.7e9, []],
            ["Phish", "https://evil.example/login", "BBC News", 1.7e9, []],
            ["Real", "https://www.bbc.com/news/x", "Anything", 1.7e9, []]]
    value = base64.urlsafe_b64encode(
        zlib.compress(json.dumps(rows).encode())).decode()
    items = follow.decode(value)
    assert [i.title for i in items] == ["Phish", "Real"]
    # A saved source name is only shown when the link really goes there.
    assert follow.display_source(items[0]) == ("evil.example", False)
    name, vetted = follow.display_source(items[1])
    assert vetted and name != "Anything"


def test_keyword_description_is_escaped_in_app():
    app = (Path(__file__).resolve().parent.parent / "app.py").read_text()
    assert "md_escape(category.description)" in app


@pytest.mark.parametrize("host,ok", [
    ("127.0.0.1", False), ("10.0.0.5", False), ("169.254.169.254", False),
    ("192.168.1.1", False), ("::1", False), ("8.8.8.8", True)])
def test_public_host_check(host, ok):
    assert fetcher._is_public_host(host) is ok


def test_paywall_check_skips_unknown_and_internal_sites(monkeypatch):
    visited = []

    class FakeResponse:
        is_redirect = True
        headers = {"Location": "http://169.254.169.254/latest/meta-data/"}

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_get(self, url, **kw):
        visited.append(url)
        assert kw.get("allow_redirects") is False
        return FakeResponse()

    monkeypatch.setattr(fetcher, "_is_public_host",
                        lambda h: h != "169.254.169.254")
    monkeypatch.setattr(fetcher.requests.Session, "get", fake_get)

    def story(url):
        return fetcher.Story(title="t", url=url, source_name="s",
                             domain=sources.domain_of(url), published=None,
                             summary="", category="c", via="feed")
    unknown = story("https://unknown-site.example/a")
    known = story("https://www.statnews.com/a")
    fetcher.check_paywalls([unknown, known])
    # The unknown site is never visited; the known one is, but its redirect
    # to a cloud metadata address is refused.
    assert visited == ["https://www.statnews.com/a"]
    assert known.paywall == sources.PAYWALL_UNKNOWN
