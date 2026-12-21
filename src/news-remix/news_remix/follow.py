"""Follow Along: keep track of a story and spot newer coverage of it.

When you follow a story the app picks the most distinctive words from its
headline (names, places, numbers, longer words).  It then searches for
stories published *after* the original that share at least two of those
words, and counts them as updates.  You can edit the tracked words if the
automatic choice is too broad or too narrow.

Followed stories are saved in the page address (compressed), the same way
as source preferences, so bookmarking the page keeps them.
"""

from __future__ import annotations

import base64
import json
import re
import zlib
from dataclasses import dataclass, field
from datetime import datetime, timezone

from . import fetcher, safety, sources
from .categories import Category

MAX_FOLLOWED = 25
MAX_TERMS = 5
MIN_SHARED = 2

STOPWORDS = set("""
a about above after again against all also am an and any are as at be because
been before being below between both but by can could did do does doing down
during each few for from further had has have having he her here hers him his
how i if in into is it its just me more most my new news no nor not now of off
on once only or other our out over own same says said she should so some such
than that the their them then there these they this those through to too under
until up very was we were what when where which while who whom why will with
would you your yours study finds found shows show reveal reveals revealed may
might could first last year years day days week today report reports update
updates latest how why what here's heres it's its one two three get gets got
make makes made big small way ways like just people man woman men women
cut cuts approve approves approved spot spots spotted shape shapes change
changes changed track tracks help helps boost boosts lower lowers raise
raises link links linked tied warn warns unveil unveils launch launches
could take takes see sees seen look looks set sets back via amid ahead
""".split())


@dataclass
class Followed:
    title: str
    url: str
    source: str
    published: float  # unix time of the original story
    terms: list[str] = field(default_factory=list)

    @property
    def published_dt(self) -> datetime:
        return datetime.fromtimestamp(self.published, tz=timezone.utc)


# --------------------------------------------------------------------------
# Choosing the words to track
# --------------------------------------------------------------------------

def _tokens(text: str) -> list[str]:
    return re.findall(r"[A-Za-z0-9][A-Za-z0-9'\-]*[A-Za-z0-9]|[A-Za-z0-9]",
                      text)


def key_terms(title: str, limit: int = MAX_TERMS) -> list[str]:
    """Pick the most distinctive words of a headline, in headline order."""
    words = _tokens(title)
    scored = []
    seen = set()
    for i, w in enumerate(words):
        low = w.lower().strip("'")
        if low.endswith("'s"):
            low = low[:-2]
        if low in STOPWORDS or len(low) < 3 or low in seen:
            continue
        seen.add(low)
        score = 1.0
        if w[0].isupper() and i > 0:
            score += 2          # a name or place in the middle of a headline
        if any(c.isdigit() for c in w):
            score += 1.5        # numbers, years, doses
        if len(low) >= 7:
            score += 1
        if w.isupper() and len(w) > 1:
            score += 1          # acronyms such as FDA, NASA, IVF
        scored.append((score, i, low))
    best = sorted(scored, key=lambda x: (-x[0], x[1]))[:limit]
    return [w for _, _, w in sorted(best, key=lambda x: x[1])]


def _stem(word: str) -> str:
    word = word.lower()
    for suffix in ("ing", "ies", "es", "ed", "s"):
        if len(word) > len(suffix) + 3 and word.endswith(suffix):
            return word[: -len(suffix)]
    return word


def shared_terms(terms: list[str], text: str) -> int:
    stems = {_stem(t) for t in _tokens(text)}
    return sum(1 for t in terms if _stem(t) in stems)


# --------------------------------------------------------------------------
# Saving in the page address
# --------------------------------------------------------------------------

def encode(items: list[Followed]) -> str:
    raw = json.dumps([[f.title, f.url, f.source, int(f.published), f.terms]
                      for f in items[:MAX_FOLLOWED]],
                     separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(zlib.compress(raw, 9)).decode().rstrip("=")


def decode(value: str | None) -> list[Followed]:
    if not value:
        return []
    try:
        raw = zlib.decompress(base64.urlsafe_b64decode(
            value + "=" * (-len(value) % 4)), bufsize=65536)
        data = json.loads(raw)
        out = []
        for row in data[:MAX_FOLLOWED]:
            title, url, source, published, terms = row
            # The page address can be written by anyone who shares a link,
            # so check it like any other untrusted input.
            url = safety.safe_url(str(url)[:2000])
            title = safety.clean_text(str(title), 300)
            if not url or not title:
                continue
            out.append(Followed(title, url,
                                safety.clean_text(str(source), 80),
                                float(published),
                                [safety.clean_text(str(t), 40)
                                 for t in terms][:8]))
        return out
    except Exception:
        return []  # a damaged or hand-edited address just means "nothing"


def display_source(item: Followed) -> tuple[str, bool]:
    """(name to show, vetted?) for a followed story.

    The saved source name comes from the page address, which anyone can
    edit, so it is only trusted when the link really goes to that outlet
    (or through Google News).  Otherwise the link's own website is shown.
    """
    domain = sources.domain_of(item.url)
    if domain == "news.google.com":
        return item.source or domain, False
    src = sources.lookup(domain)
    if src:
        name = item.source if src.kind in ("Government", "Institution") \
            else src.name
        return name or domain, True
    return domain, False


def from_story(story: fetcher.Story) -> Followed:
    when = story.published or datetime.now(timezone.utc)
    return Followed(story.title, story.url, story.source_name,
                    when.timestamp(), key_terms(story.title))


# --------------------------------------------------------------------------
# Finding updates
# --------------------------------------------------------------------------

def search_category(item: Followed) -> Category:
    query = " ".join(f'"{t}"' if " " in t else t for t in item.terms[:4])
    return Category(key="follow", name="Follow Along",
                    description="", searches=(query,) if query else ())


def search_days(item: Followed) -> int:
    age = datetime.now(timezone.utc) - item.published_dt
    return max(1, min(30, age.days + 1))


def related_updates(item: Followed,
                    report: fetcher.FetchReport) -> list[fetcher.Story]:
    """Stories newer than the followed one that cover the same thing."""
    need = min(MIN_SHARED, len(item.terms))
    same = re.sub(r"\W+", "", item.title.lower())[:80]
    out = []
    for s in report.stories:
        if s.url == item.url or re.sub(r"\W+", "", s.title.lower())[:80] == same:
            continue
        if not s.published or s.published <= item.published_dt:
            continue
        if need and shared_terms(item.terms, f"{s.title} {s.summary}") < need:
            continue
        out.append(s)
    return out
