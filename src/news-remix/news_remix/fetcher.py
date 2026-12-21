"""Collect stories for a category from RSS feeds and Google News search.

RSS feeds are used instead of scraping article pages: they are the way
publishers intend their headlines to be read by apps, they are fast, and
they don't break every time a site changes its layout.
"""

from __future__ import annotations

import calendar
import ipaddress
import json
import re
import socket
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from urllib.parse import quote_plus, urljoin, urlparse

import feedparser
import requests

from . import safety, sources
from .categories import Category

USER_AGENT = ("Mozilla/5.0 (compatible; NewsRemix/1.0; personal RSS reader; "
              "+https://github.com/isabellemeehan/news-remix)")
FEED_ACCEPT = ("application/rss+xml, application/atom+xml, application/xml;"
               "q=0.9, text/xml;q=0.9, */*;q=0.5")
TIMEOUT = 15
MAX_FEED_BYTES = 5_000_000
MAX_PAGE_BYTES = 1_500_000
GOOGLE_NEWS = "https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"


@dataclass
class Story:
    title: str
    url: str
    source_name: str
    domain: str
    published: datetime | None
    summary: str
    category: str
    via: str
    tier: str = "Unvetted"
    paywall: str = sources.PAYWALL_UNKNOWN
    source_kind: str = "Unknown"
    pref_name: str = ""  # the name used for favorites / hidden sources
    flags: list[str] = field(default_factory=list)       # source red flags
    warnings: list[str] = field(default_factory=list)    # content red flags
    quarantined: bool = False  # hidden instructions found: summary hidden

    @property
    def flagged(self) -> bool:
        return bool(self.warnings) or self.tier in ("C", "Unvetted")


@dataclass
class FetchReport:
    stories: list[Story]
    failed: list[tuple[str, str]]  # (feed url, reason)
    dropped_unsafe: int = 0


# --------------------------------------------------------------------------
# Downloading
# --------------------------------------------------------------------------

def _session() -> requests.Session:
    s = requests.Session()
    s.headers.update({"User-Agent": USER_AGENT, "Accept": FEED_ACCEPT,
                      "Accept-Language": "en-US,en;q=0.8"})
    return s


def _download(session: requests.Session, url: str, limit: int) -> bytes:
    with session.get(url, timeout=TIMEOUT, stream=True,
                     allow_redirects=True) as r:
        r.raise_for_status()
        chunks, size = [], 0
        for chunk in r.iter_content(65536):
            size += len(chunk)
            if size > limit:
                break
            chunks.append(chunk)
        return b"".join(chunks)


def google_news_url(query: str, days: int) -> str:
    return GOOGLE_NEWS.format(q=quote_plus(f"{query} when:{days}d"))


# --------------------------------------------------------------------------
# Turning feed entries into checked stories
# --------------------------------------------------------------------------

def _entry_time(entry) -> datetime | None:
    for key in ("published_parsed", "updated_parsed"):
        t = entry.get(key)
        if t:
            return datetime.fromtimestamp(calendar.timegm(t), tz=timezone.utc)
    return None


def _matches(text: str, words) -> bool:
    text = text.lower()
    return any(re.search(r"(?<![a-z])" + re.escape(w.lower()), text)
               for w in words)


def _vet(story: Story, raw_summary: str, blocklist: set[str]) -> None:
    """Attach the source rating, paywall status and red flags."""
    src = sources.lookup(story.domain)
    if src:
        story.tier, story.paywall = src.tier, src.paywall
        story.source_kind = src.kind
        story.flags.extend(src.flags)
        if not story.source_name or story.source_name == story.domain:
            story.source_name = src.name
        story.pref_name = (story.source_name
                           if src.kind in ("Government", "Institution")
                           else src.name)
        # A vetted outlet can still be on the user's own blocklist.
        story.flags.extend(
            f for f in safety.domain_red_flags(story.domain, blocklist)
            if "blocklist" in f)
    else:
        story.pref_name = story.source_name or story.domain
        story.flags.append(
            "This source has not been vetted. Check who runs it before "
            "trusting or sharing the story.")
        story.flags.extend(safety.domain_red_flags(story.domain, blocklist))

    visible = f"{story.title} {story.summary}"
    hidden = safety.clean_text(safety.hidden_text(raw_summary), 2000)
    if hits := safety.find_ai_leftovers(visible + " " + hidden):
        story.warnings.append(
            "Contains chatbot leftovers (\u201c" + hits[0] + "\u201d), a sign "
            "the text was AI-generated and published without a human check.")
    if hits := safety.find_injection(visible + " " + hidden):
        story.warnings.append(
            "Contains hidden instructions aimed at AI tools (\u201c"
            + hits[0][:60] + "\u201d). The summary is hidden; treat this "
            "source as untrustworthy.")
        story.quarantined = True
        story.summary = ""
    elif hidden.strip():
        story.warnings.append(
            "The feed contained text hidden from readers.")


def _parse(data: bytes, category: Category, via: str, is_search: bool,
           filter_keywords: bool, cutoff: datetime,
           blocklist: set[str]) -> tuple[list[Story], int]:
    feed = feedparser.parse(data)
    if feed.bozo and not feed.entries:
        raise ValueError("not a readable RSS/Atom feed")
    feed_link = safety.safe_url(feed.feed.get("link")) or ""
    feed_title = safety.clean_text(feed.feed.get("title"), 80)

    stories, dropped = [], 0
    for e in feed.entries:
        url = safety.safe_url(e.get("link"))
        title = safety.clean_text(e.get("title"), 300)
        if not url or not title:
            dropped += 1
            continue
        published = _entry_time(e)
        if published and published < cutoff:
            continue
        raw_summary = e.get("summary") or e.get("description") or ""
        summary = safety.clean_text(raw_summary)

        if is_search:
            # Google News: the real outlet is in <source>, the link is a
            # Google redirect, and the summary just repeats the headline.
            src = e.get("source") or {}
            home = safety.safe_url(src.get("href")) or ""
            domain = sources.domain_of(home)
            source_name = safety.clean_text(src.get("title"), 80) or domain
            suffix = f" - {source_name}"
            if title.endswith(suffix):
                title = title[: -len(suffix)].strip()
            summary = ""
            raw_summary = ""
        else:
            domain = sources.domain_of(url) or sources.domain_of(feed_link)
            source_name = feed_title or domain

        text = f"{title} {summary}"
        if filter_keywords and category.keywords and not _matches(
                text, category.keywords):
            continue
        if category.exclude and _matches(text, category.exclude):
            continue

        story = Story(title=title, url=url, source_name=source_name,
                      domain=domain, published=published, summary=summary,
                      category=category.key, via=via)
        _vet(story, raw_summary, blocklist)
        stories.append(story)
    return stories, dropped


def _norm_title(t: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", t.lower())[:90]


def fetch_category(category: Category, days: int = 7,
                   max_workers: int = 8) -> FetchReport:
    """Fetch, filter, vet and de-duplicate all stories for one category."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    blocklist = safety.load_blocklist()
    jobs = [(google_news_url(q, days), "Google News", True, False)
            for q in category.searches]
    jobs += [(f.url, sources.domain_of(f.url), False, f.filter)
             for f in category.feeds]

    session = _session()

    def get(url: str) -> bytes:
        try:
            return _download(session, url, MAX_FEED_BYTES)
        except requests.RequestException:
            time.sleep(1.5)  # brief pause, then one retry
            return _download(session, url, MAX_FEED_BYTES)

    def run(job):
        url, via, is_search, filt = job
        try:
            return _parse(get(url), category, via, is_search, filt, cutoff,
                          blocklist), None
        except Exception as exc:  # network errors, bad feeds
            error = (url, f"{type(exc).__name__}: {exc}"[:200])
        if is_search:
            return None, error
        # Some publishers refuse feed requests from cloud servers.  Fall
        # back to a Google News search limited to that publisher's site.
        site = sources.domain_of(url)
        for prefix in ("feeds.", "rss.", "feed."):
            if site.startswith(prefix):
                site = site[len(prefix):]
        try:
            fallback = google_news_url(f"site:{site}", days)
            return _parse(get(fallback), category, "Google News", True, filt,
                          cutoff, blocklist), None
        except Exception:
            return None, error

    stories: list[Story] = []
    failed: list[tuple[str, str]] = []
    dropped = 0
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        for result, error in pool.map(run, jobs):
            if error:
                failed.append(error)
            else:
                stories.extend(result[0])
                dropped += result[1]

    # De-duplicate by headline, preferring better-rated, direct links.
    rank = {"A": 0, "B": 1, "C": 2, "Unvetted": 3}
    stories.sort(key=lambda s: (rank.get(s.tier, 3), s.via == "Google News"))
    seen, unique = set(), []
    for s in stories:
        key = _norm_title(s.title)
        if key in seen:
            continue
        seen.add(key)
        unique.append(s)
    epoch = datetime.min.replace(tzinfo=timezone.utc)
    unique.sort(key=lambda s: s.published or epoch, reverse=True)
    return FetchReport(unique, failed, dropped)


# --------------------------------------------------------------------------
# Optional: look at the article page itself for a paywall
# --------------------------------------------------------------------------

_PAYWALL_MARKERS = re.compile(
    r'class="[^"]*\b(paywall|piano-paywall|subscriber-only|premium-content|'
    r'meteredContent|regwall)\b', re.I)


def detect_paywall(html_text: str) -> bool | None:
    """True = paywalled, False = free, None = can't tell."""
    for block in re.findall(
            r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>',
            html_text, re.S | re.I):
        try:
            data = json.loads(block)
        except ValueError:
            continue
        items = data if isinstance(data, list) else [data]
        items += [g for d in items if isinstance(d, dict)
                  for g in d.get("@graph", []) if isinstance(g, dict)]
        for d in items:
            if not isinstance(d, dict) or "isAccessibleForFree" not in d:
                continue
            v = d["isAccessibleForFree"]
            return str(v).strip().lower() in ("false", "0", "no")
    if _PAYWALL_MARKERS.search(html_text):
        return True
    return None


MAX_REDIRECTS = 3


def _is_public_host(host: str) -> bool:
    """True only if every address the host resolves to is on the internet.

    Stops a feed link (or a redirect) from pointing the app at the server
    it runs on, a private network, or a cloud metadata address.
    """
    try:
        infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    except (socket.gaierror, UnicodeError):
        return False
    addresses = {info[4][0] for info in infos}
    return bool(addresses) and all(
        ipaddress.ip_address(a.split("%", 1)[0]).is_global for a in addresses)


def _download_page(session: requests.Session, url: str, limit: int) -> bytes:
    """Download an article page, checking every hop of every redirect."""
    for _ in range(MAX_REDIRECTS + 1):
        if not safety.safe_url(url):
            raise ValueError("not a plain web link")
        parsed = urlparse(url)
        if parsed.port not in (None, 80, 443):
            raise ValueError("unusual port")
        if not _is_public_host(parsed.hostname or ""):
            raise ValueError("address is not on the public internet")
        with session.get(url, timeout=TIMEOUT, stream=True,
                         allow_redirects=False) as r:
            if r.is_redirect:
                url = urljoin(url, r.headers.get("Location", ""))
                continue
            r.raise_for_status()
            chunks, size = [], 0
            for chunk in r.iter_content(65536):
                size += len(chunk)
                if size > limit:
                    break
                chunks.append(chunk)
            return b"".join(chunks)
    raise ValueError("too many redirects")


def check_paywalls(stories: list[Story], limit: int = 25) -> None:
    """Visit direct article links whose paywall status is uncertain.

    Only pages on outlets in the source list (or .gov / .edu sites) are
    visited, and only at public internet addresses.
    """
    targets = [s for s in stories
               if s.via != "Google News"
               and sources.lookup(sources.domain_of(s.url))
               and s.paywall in (sources.PAYWALL_UNKNOWN,
                                 sources.PAYWALL_METERED,
                                 sources.PAYWALL_PARTIAL)][:limit]
    session = _session()

    def check(story: Story):
        try:
            page = _download_page(session, story.url, MAX_PAGE_BYTES)
            result = detect_paywall(page.decode("utf-8", "replace"))
        except Exception:
            return
        if result is True:
            story.paywall = sources.PAYWALL_HARD + " (checked)"
        elif result is False:
            story.paywall = sources.PAYWALL_FREE + " (checked)"

    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(check, targets))
