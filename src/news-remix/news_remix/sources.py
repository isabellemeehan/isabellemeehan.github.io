"""Vetted news source registry.

Every story the app shows is matched to an entry here by its web domain.
Each entry carries:

* ``tier``     - "A" (high quality), "B" (generally reliable, with caveats),
                 "C" (use with caution).  Unknown domains are "Unvetted".
* ``paywall``  - one of the PAYWALL_* constants below.
* ``flags``    - short red-flag notes shown as a disclaimer next to stories.

These ratings are an editorial judgement compiled for this app from each
outlet's public reputation, corrections practice and published media
reliability reviews. They are a starting point, not an official rating:
edit this file (or add domains to ``blocklist.txt``) to suit yourself.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from urllib.parse import urlparse

PAYWALL_FREE = "Free"
PAYWALL_REGISTER = "Free with sign-up"
PAYWALL_PARTIAL = "Some stories paywalled"
PAYWALL_METERED = "Metered paywall"
PAYWALL_HARD = "Paywall"
PAYWALL_UNKNOWN = "Paywall unknown"

TIER_LABELS = {
    "A": "High quality",
    "B": "Generally reliable",
    "C": "Use with caution",
    "Unvetted": "Not vetted",
}


@dataclass(frozen=True)
class Source:
    name: str
    domain: str
    tier: str
    paywall: str
    flags: tuple[str, ...] = field(default_factory=tuple)
    kind: str = "News outlet"


# Reusable red-flag wording -------------------------------------------------
PRESS_RELEASE = (
    "Mostly republishes university and company press releases, which can "
    "overstate early or small studies. Check the original paper."
)
TABLOID = (
    "Tabloid style: sensational headlines and thin sourcing are common. "
    "Confirm with a second outlet before sharing."
)
AGGREGATOR = (
    "Aggregator: shows stories from many partner sites of varying quality. "
    "Check who actually wrote the story."
)
HEALTH_COMMERCIAL = (
    "Ad-supported consumer health site. Fine for background, but look for "
    "links to the underlying study."
)
VIRAL = (
    "Odd-news stories here are often picked up from social media or other "
    "outlets. Look for the original reporting."
)

_SOURCES: list[Source] = [
    # --- Wire services and broadcasters -----------------------------------
    Source("Associated Press", "apnews.com", "A", PAYWALL_FREE),
    Source("Reuters", "reuters.com", "A", PAYWALL_REGISTER),
    Source("BBC", "bbc.com", "A", PAYWALL_FREE),
    Source("BBC", "bbc.co.uk", "A", PAYWALL_FREE),
    Source("NPR", "npr.org", "A", PAYWALL_FREE),
    Source("PBS NewsHour", "pbs.org", "A", PAYWALL_FREE),
    Source("UPI", "upi.com", "B", PAYWALL_FREE,
           ("Odd News section is light on original reporting; much is "
            "rewritten from local outlets.",)),
    Source("CBS News", "cbsnews.com", "B", PAYWALL_FREE),
    Source("NBC News", "nbcnews.com", "B", PAYWALL_FREE),
    Source("ABC News", "abcnews.go.com", "B", PAYWALL_FREE),
    Source("CNN", "cnn.com", "B", PAYWALL_PARTIAL,
           ("Some articles sit behind a sign-in or subscription wall.",)),
    Source("Fox News", "foxnews.com", "B", PAYWALL_FREE,
           ("Strong editorial slant on political and health-policy topics.",)),
    Source("Sky News", "news.sky.com", "B", PAYWALL_FREE),
    Source("Al Jazeera", "aljazeera.com", "B", PAYWALL_FREE),
    Source("Axios", "axios.com", "B", PAYWALL_PARTIAL,
           ("Very short items; Axios Pro stories are paywalled.",)),

    # --- Newspapers and magazines ------------------------------------------
    Source("The New York Times", "nytimes.com", "A", PAYWALL_METERED),
    Source("The Washington Post", "washingtonpost.com", "A", PAYWALL_METERED),
    Source("The Wall Street Journal", "wsj.com", "A", PAYWALL_HARD),
    Source("Financial Times", "ft.com", "A", PAYWALL_HARD),
    Source("The Economist", "economist.com", "A", PAYWALL_HARD),
    Source("Bloomberg", "bloomberg.com", "A", PAYWALL_METERED),
    Source("The Guardian", "theguardian.com", "A", PAYWALL_FREE),
    Source("The Atlantic", "theatlantic.com", "A", PAYWALL_METERED),
    Source("The Times (UK)", "thetimes.com", "A", PAYWALL_HARD),
    Source("The Times (UK)", "thetimes.co.uk", "A", PAYWALL_HARD),
    Source("The Telegraph", "telegraph.co.uk", "B", PAYWALL_METERED),
    Source("The Independent", "independent.co.uk", "B", PAYWALL_FREE),
    Source("Los Angeles Times", "latimes.com", "A", PAYWALL_METERED),
    Source("USA Today", "usatoday.com", "B", PAYWALL_PARTIAL),
    Source("Time", "time.com", "B", PAYWALL_METERED),
    Source("Newsweek", "newsweek.com", "C", PAYWALL_PARTIAL,
           ("Mixed reliability record: high volume of quickly written and "
            "aggregated stories. Check the original source.",)),
    Source("Business Insider", "businessinsider.com", "B", PAYWALL_METERED),
    Source("HuffPost", "huffpost.com", "B", PAYWALL_FREE,
           ("Mixes news with opinion and first-person pieces.",)),
    Source("Vox", "vox.com", "B", PAYWALL_FREE,
           ("Explanatory journalism with a stated point of view.",)),
    Source("People", "people.com", "C", PAYWALL_FREE,
           ("Celebrity and human-interest focus; health stories are often "
            "personal accounts rather than research.",)),
    Source("New York Post", "nypost.com", "C", PAYWALL_FREE, (TABLOID,)),
    Source("Daily Mail", "dailymail.co.uk", "C", PAYWALL_FREE, (TABLOID,)),
    Source("The Sun", "thesun.co.uk", "C", PAYWALL_FREE, (TABLOID,)),
    Source("The Mirror", "mirror.co.uk", "C", PAYWALL_FREE, (TABLOID,)),
    Source("Daily Star", "dailystar.co.uk", "C", PAYWALL_FREE, (TABLOID,)),
    Source("Metro", "metro.co.uk", "C", PAYWALL_FREE, (TABLOID,)),

    Source("San Francisco Chronicle", "sfchronicle.com", "A", PAYWALL_METERED),
    Source("The Boston Globe", "bostonglobe.com", "A", PAYWALL_METERED),
    Source("Chicago Tribune", "chicagotribune.com", "B", PAYWALL_METERED),
    Source("The Irish Times", "irishtimes.com", "A", PAYWALL_METERED),
    Source("ABC (Australia)", "abc.net.au", "A", PAYWALL_FREE),
    Source("CBC", "cbc.ca", "A", PAYWALL_FREE),

    # --- Newsletters and blogging platforms ------------------------------
    Source("Substack newsletter", "substack.com", "C", PAYWALL_PARTIAL,
           ("Individual writer's newsletter with no editorial oversight; "
            "quality depends entirely on the author.",), kind="Newsletter"),
    Source("Medium post", "medium.com", "C", PAYWALL_METERED,
           ("Self-published blog post; anyone can publish on Medium.",),
           kind="Blog"),
    Source("Blogspot blog", "blogspot.com", "C", PAYWALL_FREE,
           ("Self-published blog; no editorial oversight.",), kind="Blog"),

    # --- Aggregators -------------------------------------------------------
    Source("MSN", "msn.com", "C", PAYWALL_FREE,
           (AGGREGATOR,
            "MSN has republished AI-generated and false stories from partner "
            "sites (for example a garbled AI-written obituary in 2023)."),
           kind="Aggregator"),
    Source("Yahoo News", "yahoo.com", "B", PAYWALL_FREE, (AGGREGATOR,),
           kind="Aggregator"),

    # --- Science -----------------------------------------------------------
    Source("Nature", "nature.com", "A", PAYWALL_PARTIAL,
           ("News is often free; many research papers are paywalled.",),
           kind="Journal"),
    Source("Science", "science.org", "A", PAYWALL_PARTIAL,
           ("News is free; many research papers are paywalled.",),
           kind="Journal"),
    Source("Scientific American", "scientificamerican.com", "A",
           PAYWALL_METERED),
    Source("New Scientist", "newscientist.com", "A", PAYWALL_METERED),
    Source("Science News", "sciencenews.org", "A", PAYWALL_FREE),
    Source("Quanta Magazine", "quantamagazine.org", "A", PAYWALL_FREE),
    Source("The Conversation", "theconversation.com", "A", PAYWALL_FREE,
           ("Written by academics about their field; some pieces are "
            "analysis or opinion.",)),
    Source("Ars Technica", "arstechnica.com", "A", PAYWALL_FREE),
    Source("Smithsonian Magazine", "smithsonianmag.com", "A", PAYWALL_FREE),
    Source("National Geographic", "nationalgeographic.com", "A",
           PAYWALL_METERED),
    Source("Wired", "wired.com", "A", PAYWALL_METERED),
    Source("MIT Technology Review", "technologyreview.com", "A",
           PAYWALL_METERED),
    Source("Live Science", "livescience.com", "B", PAYWALL_FREE),
    Source("Space.com", "space.com", "B", PAYWALL_FREE),
    Source("Popular Science", "popsci.com", "B", PAYWALL_FREE),
    Source("Popular Mechanics", "popularmechanics.com", "B", PAYWALL_METERED),
    Source("ScienceAlert", "sciencealert.com", "B", PAYWALL_FREE,
           ("Headlines can be more dramatic than the findings.",)),
    Source("IFLScience", "iflscience.com", "C", PAYWALL_FREE,
           ("Clickbait-style headlines; read past the headline.",)),
    Source("Interesting Engineering", "interestingengineering.com", "C",
           PAYWALL_PARTIAL,
           ("Frequently sensational headlines about early-stage technology.",)),
    Source("ScienceDaily", "sciencedaily.com", "B", PAYWALL_FREE,
           (PRESS_RELEASE,), kind="Press-release hub"),
    Source("Phys.org", "phys.org", "B", PAYWALL_FREE, (PRESS_RELEASE,),
           kind="Press-release hub"),
    Source("Medical Xpress", "medicalxpress.com", "B", PAYWALL_FREE,
           (PRESS_RELEASE,), kind="Press-release hub"),
    Source("EurekAlert! (AAAS)", "eurekalert.org", "B", PAYWALL_FREE,
           (PRESS_RELEASE,), kind="Press-release hub"),
    Source("Futurity", "futurity.org", "B", PAYWALL_FREE, (PRESS_RELEASE,),
           kind="Press-release hub"),
    Source("The Verge", "theverge.com", "B", PAYWALL_PARTIAL),
    Source("Engadget", "engadget.com", "B", PAYWALL_FREE),
    Source("CNET", "cnet.com", "B", PAYWALL_FREE,
           ("In 2023 CNET published AI-written explainers that needed many "
            "corrections; check bylines and dates.",)),
    Source("Gizmodo", "gizmodo.com", "B", PAYWALL_FREE,
           ("In 2023 Gizmodo published an AI-written article with factual "
            "errors; treat unsigned or 'staff' pieces with care.",)),

    # --- Health and medicine -------------------------------------------------
    Source("STAT", "statnews.com", "A", PAYWALL_PARTIAL,
           ("STAT+ stories need a subscription.",)),
    Source("KFF Health News", "kffhealthnews.org", "A", PAYWALL_FREE),
    Source("The Lancet", "thelancet.com", "A", PAYWALL_PARTIAL,
           kind="Journal"),
    Source("BMJ", "bmj.com", "A", PAYWALL_PARTIAL, kind="Journal"),
    Source("JAMA Network", "jamanetwork.com", "A", PAYWALL_PARTIAL,
           kind="Journal"),
    Source("New England Journal of Medicine", "nejm.org", "A",
           PAYWALL_PARTIAL, kind="Journal"),
    Source("MedPage Today", "medpagetoday.com", "B", PAYWALL_REGISTER),
    Source("Fierce Healthcare", "fiercehealthcare.com", "B", PAYWALL_FREE,
           ("Industry trade press; covers business more than science.",)),
    Source("Harvard Health", "health.harvard.edu", "B", PAYWALL_PARTIAL,
           kind="Institution"),
    Source("Healthline", "healthline.com", "B", PAYWALL_FREE,
           (HEALTH_COMMERCIAL,)),
    Source("Medical News Today", "medicalnewstoday.com", "B", PAYWALL_FREE,
           (HEALTH_COMMERCIAL,)),
    Source("WebMD", "webmd.com", "B", PAYWALL_FREE, (HEALTH_COMMERCIAL,)),
    Source("Verywell Health", "verywellhealth.com", "B", PAYWALL_FREE,
           (HEALTH_COMMERCIAL,)),
    Source("Women's Health (magazine)", "womenshealthmag.com", "C",
           PAYWALL_PARTIAL,
           ("Lifestyle magazine: fitness and wellness tips, not research "
            "news. Product links are often affiliate ads.",)),

    # --- Odd news specialists ------------------------------------------------
    Source("Oddity Central", "odditycentral.com", "C", PAYWALL_FREE,
           ("Small blog that rewrites viral stories from other outlets.",
            VIRAL), kind="Blog"),
    Source("Atlas Obscura", "atlasobscura.com", "B", PAYWALL_FREE),
    Source("Mental Floss", "mentalfloss.com", "B", PAYWALL_FREE),
    Source("Unilad", "unilad.com", "C", PAYWALL_FREE, (VIRAL, TABLOID)),
    Source("LADbible", "ladbible.com", "C", PAYWALL_FREE, (VIRAL, TABLOID)),
]

REGISTRY: dict[str, Source] = {s.domain: s for s in _SOURCES}

# Whole classes of domain we can rate without listing each one.
_INSTITUTION_SUFFIXES = {
    ".gov": Source("Government agency", "", "A", PAYWALL_FREE,
                   ("Official government source.",), kind="Government"),
    ".edu": Source("University", "", "B", PAYWALL_FREE,
                   ("University news office: a press release about its own "
                    "research, which can overstate results.",),
                   kind="Institution"),
    ".ac.uk": Source("University", "", "B", PAYWALL_FREE,
                     ("University news office: a press release about its own "
                      "research, which can overstate results.",),
                     kind="Institution"),
}


def domain_of(url: str) -> str:
    """Return the bare host of a URL, lower-case, without ``www.``."""
    host = (urlparse(url).hostname or "").lower().rstrip(".")
    return host[4:] if host.startswith("www.") else host


def lookup(domain: str) -> Source | None:
    """Find the registry entry for a domain, matching parent domains too.

    ``edition.cnn.com`` matches ``cnn.com``; ``news.harvard.edu`` matches
    the ``.edu`` institution rule.
    """
    domain = domain.lower()
    parts = domain.split(".")
    for i in range(len(parts) - 1):
        candidate = ".".join(parts[i:])
        if candidate in REGISTRY:
            return REGISTRY[candidate]
    for suffix, template in _INSTITUTION_SUFFIXES.items():
        if domain.endswith(suffix):
            return Source(template.name, domain, template.tier,
                          template.paywall, template.flags, template.kind)
    return None


def all_sources() -> list[Source]:
    return sorted(_SOURCES, key=lambda s: (s.tier, s.name))
