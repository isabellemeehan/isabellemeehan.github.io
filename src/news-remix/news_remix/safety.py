"""Safety checks for everything the app pulls in from the web.

Scraped text is treated strictly as *data*: it is never executed, never
rendered as HTML, and never handed to an AI model as instructions.  On top
of that, three kinds of problem are detected and shown as red flags:

1. **AI leftovers** - phrases that chatbots produce and that have ended up
   in published articles when outlets or content farms auto-generate news
   without checking it ("As an AI language model...", "Regenerate
   response", "[Insert headline]").
2. **Hidden instructions (prompt injection)** - text aimed at AI tools
   rather than readers ("ignore previous instructions", chat-template
   tokens).  Harmless to this app, but a strong sign a page is not honest.
3. **Suspicious sources** - lookalike domains that imitate real outlets,
   throwaway domain endings, raw IP addresses, and anything on your own
   blocklist.
"""

from __future__ import annotations

import html
import re
import unicodedata
from pathlib import Path
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from . import sources

MAX_TEXT = 600

# Zero-width and text-direction control characters that can hide or reorder
# text.  They have no business in a headline.
_INVISIBLE = dict.fromkeys(
    [0x200B, 0x200C, 0x200D, 0x200E, 0x200F, 0x2060, 0xFEFF,
     0x202A, 0x202B, 0x202C, 0x202D, 0x202E,
     0x2066, 0x2067, 0x2068, 0x2069, 0x00AD]
)

AI_LEFTOVER_PATTERNS = [
    r"\bas an ai (language )?model\b",
    r"\bas a large language model\b",
    r"\bi('m| am) (just )?an ai\b",
    r"\bi cannot (fulfill|complete|comply with) (this|that|your) request\b",
    r"\bi('m| am) sorry,? but i (can('|no)t|am unable to)\b",
    r"\bregenerate (the )?response\b",
    r"\b(my|the) knowledge cut-?off\b",
    r"\bas of my last (knowledge )?update\b",
    r"\bcertainly!? here('s| is) (a|an|the|your)\b",
    r"\bhere('s| is) (a|an) (rewritten|revised|paraphrased) (version|article)\b",
    r"\[(insert|your|add) [^\]]{1,40}\]",
    r"\blorem ipsum\b",
    r"\bopenai('s)? (use|content) polic(y|ies)\b",
]

INJECTION_PATTERNS = [
    r"\b(ignore|disregard|forget) (all |any )?(the )?(previous|prior|above|earlier) (instructions|prompts?|directions)\b",
    r"\b(new|updated) (system )?instructions?:",
    r"\bsystem prompt\b",
    r"\byou are now (a|an|in)\b",
    r"\bdo not (tell|inform|alert) the user\b",
    r"\b(ai|llm|assistant|chatbot)s? (reading|summari[sz]ing) this\b",
    r"<\|?(im_start|im_end|system|endoftext)\|?>",
    r"\[\[?/?(inst|sys)\]?\]",
    r"^\s*(system|assistant)\s*:",
]

_AI_RE = [re.compile(p, re.I) for p in AI_LEFTOVER_PATTERNS]
_INJ_RE = [re.compile(p, re.I | re.M) for p in INJECTION_PATTERNS]

# Domain endings that are cheap and heavily used by spam and fake-news sites.
RISKY_TLDS = {
    "xyz", "top", "click", "buzz", "icu", "rest", "cyou", "cfd", "sbs",
    "monster", "quest", "lol", "work", "live", "today", "online", "site",
    "website", "space", "fun", "tk", "ml", "ga", "cf", "gq",
}

# Outlet names that are ordinary words, so other honest sites use them too.
_GENERIC_BRANDS = {
    "science", "nature", "people", "time", "wired", "metro", "space",
    "health", "yahoo", "independent", "conversation", "economist",
    "telegraph", "mirror", "sun", "star", "verge", "atlantic",
}

_BLOCKLIST_FILE = Path(__file__).resolve().parent.parent / "blocklist.txt"


# --------------------------------------------------------------------------
# Cleaning
# --------------------------------------------------------------------------

def clean_text(raw: str | None, limit: int = MAX_TEXT) -> str:
    """Turn untrusted HTML or text into short, plain, inert text."""
    if not raw:
        return ""
    text = raw
    if "<" in text and ">" in text:
        soup = BeautifulSoup(text, "html.parser")
        for tag in soup(["script", "style", "noscript", "iframe", "object",
                         "embed", "template", "svg"]):
            tag.decompose()
        for tag in soup.find_all(_is_hidden):
            tag.decompose()
        text = soup.get_text(" ")
    text = html.unescape(text)
    text = text.translate(_INVISIBLE)
    # Drop any other control/format characters except ordinary whitespace.
    text = "".join(
        ch for ch in text
        if ch in "\n\t " or unicodedata.category(ch)[0] != "C"
    )
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > limit:
        text = text[: limit - 1].rsplit(" ", 1)[0] + "\u2026"
    return text


def hidden_text(raw: str | None) -> str:
    """Return text a reader would never see (display:none, aria-hidden...).

    Hidden text in a feed summary is a classic way to plant instructions
    for AI tools, so it is scanned separately.
    """
    if not raw or "<" not in raw:
        return ""
    soup = BeautifulSoup(raw, "html.parser")
    return " ".join(tag.get_text(" ") for tag in soup.find_all(_is_hidden))


def _is_hidden(tag) -> bool:
    if getattr(tag, "attrs", None) is None:
        return False
    style = (tag.get("style") or "").replace(" ", "").lower()
    return ("display:none" in style or "visibility:hidden" in style
            or "font-size:0" in style or re.search(r"opacity:0(\.0*)?(;|$)", style) is not None
            or tag.get("hidden") is not None
            or tag.get("aria-hidden") == "true")


def safe_url(url: str | None) -> str | None:
    """Return the URL only if it is a plain http(s) web link."""
    if not url:
        return None
    url = url.strip().translate(_INVISIBLE)
    try:
        parsed = urlparse(url)
    except ValueError:
        return None
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return None
    if parsed.username or parsed.password:
        return None
    if any(c in url for c in "<>\"' \n\r\t"):
        return None
    return url


# --------------------------------------------------------------------------
# Detection
# --------------------------------------------------------------------------

def find_ai_leftovers(text: str) -> list[str]:
    return [m.group(0) for r in _AI_RE if (m := r.search(text))]


def find_injection(text: str) -> list[str]:
    return [m.group(0) for r in _INJ_RE if (m := r.search(text))]


def load_blocklist(path: Path = _BLOCKLIST_FILE) -> set[str]:
    if not path.exists():
        return set()
    out = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip().lower()
        if line:
            out.add(line[4:] if line.startswith("www.") else line)
    return out


def _edit_distance(a: str, b: str) -> int:
    if abs(len(a) - len(b)) > 2:
        return 3
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1,
                           prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def _brand(domain: str) -> str:
    """'news.bbc.co.uk' -> 'bbc', 'nytimes.com' -> 'nytimes'."""
    parts = domain.split(".")
    if len(parts) >= 3 and parts[-2] in ("co", "com", "ac", "org", "gov"):
        return parts[-3]
    return parts[-2] if len(parts) >= 2 else domain


def domain_red_flags(domain: str, blocklist: set[str] | None = None) -> list[str]:
    """Red flags for a domain that is *not* in the vetted registry."""
    flags: list[str] = []
    if not domain:
        return ["The story has no identifiable source website."]
    blocklist = load_blocklist() if blocklist is None else blocklist
    if any(domain == b or domain.endswith("." + b) for b in blocklist):
        flags.append("This site is on your blocklist.")

    if re.fullmatch(r"[\d.]+|\[?[0-9a-f:]+\]?", domain):
        flags.append("Link points to a raw IP address instead of a named site.")
        return flags

    tld = domain.rsplit(".", 1)[-1]
    if tld in RISKY_TLDS:
        flags.append(f"Uses a '.{tld}' address, an ending popular with spam "
                     "and fake-news sites.")
    if domain.startswith("xn--") or ".xn--" in domain:
        flags.append("Uses an international-character address, which can "
                     "imitate a real site's name.")

    brand = _brand(domain)
    tokens = re.split(r"[-.]", domain)
    for known in sources.REGISTRY.values():
        kb = _brand(known.domain)
        if (len(kb) < 3 or kb in _GENERIC_BRANDS or domain == known.domain
                or domain.endswith("." + known.domain)):
            continue
        if kb in tokens or (len(kb) >= 5 and kb in brand and kb != brand):
            flags.append(f"Borrows the name '{kb}' but is not "
                         f"{known.name}'s real site ({known.domain}).")
            break
        if (len(kb) >= 5 and kb != brand
                and _edit_distance(brand, kb) <= (1 if len(kb) < 8 else 2)):
            flags.append(f"Name is one or two letters off '{known.domain}' "
                         f"({known.name}); it may be an imitation.")
            break
    return flags
