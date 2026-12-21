"""News categories: what to search for and which feeds to read.

Each category gets stories from two places:

* ``searches`` - Google News search feeds (RSS), which cover thousands of
  outlets.  Use Google's search syntax: quotes, OR, and ``-word``.
* ``feeds``    - RSS feeds from specific outlets.  Stories from these are
  kept only if they match one of the category's ``keywords``, unless the
  feed is already on-topic (``filter=False``).

``exclude`` words drop stories that match the keywords but are off-topic.

To add a category, copy one of the blocks below and change the wording.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Feed:
    url: str
    filter: bool = True  # keep only stories that match the category keywords


@dataclass(frozen=True)
class Category:
    key: str
    name: str
    description: str
    searches: tuple[str, ...]
    feeds: tuple[Feed, ...] = field(default_factory=tuple)
    keywords: tuple[str, ...] = field(default_factory=tuple)
    exclude: tuple[str, ...] = field(default_factory=tuple)


SCIENCE_FEEDS = (
    "https://www.sciencedaily.com/rss/top/science.xml",
    "https://phys.org/rss-feed/",
    "https://feeds.arstechnica.com/arstechnica/science",
    "https://www.newscientist.com/feed/home/",
    "https://www.livescience.com/feeds/all",
)

HEALTH_FEEDS = (
    "https://www.sciencedaily.com/rss/health_medicine.xml",
    "https://medicalxpress.com/rss-feed/",
    "https://www.statnews.com/feed/",
)

WOMENS_HEALTH = Category(
    key="womens_health",
    name="Women's health advancements",
    description="New research, treatments and approvals in women's health.",
    searches=(
        '"women\'s health" (study OR research OR breakthrough OR trial)',
        "(endometriosis OR PCOS OR \"polycystic ovary\") (study OR treatment OR research)",
        "menopause (study OR research OR treatment OR therapy)",
        "(\"maternal health\" OR pregnancy OR preeclampsia) (study OR research OR breakthrough)",
        "(\"ovarian cancer\" OR \"cervical cancer\" OR \"breast cancer\") (breakthrough OR trial OR study)",
        "(fertility OR IVF OR contraception) (research OR study OR breakthrough)",
        # NPR blocks feed requests from cloud servers, so reach it via search.
        "site:npr.org (women OR pregnancy OR menopause OR maternal OR endometriosis)",
    ),
    feeds=(
        Feed("https://medicalxpress.com/rss-feed/obstetrics-gynaecology-news/",
             filter=False),
    ) + tuple(Feed(u) for u in HEALTH_FEEDS),
    keywords=(
        "women's health", "womens health", "woman's health", "female health",
        "endometriosis", "pcos", "polycystic ovary", "menopause",
        "perimenopause", "menstrua", "period pain", "pregnan", "maternal",
        "preeclampsia", "postpartum", "ovarian", "ovary", "uterine", "uterus",
        "cervical cancer", "breast cancer", "hpv vaccine", "fertility", "ivf",
        "contracepti", "birth control", "fibroid", "gynecolog", "gynaecolog",
        "obstetric", "osteoporosis in women", "women's heart", "in women",
    ),
    exclude=(
        "workout", "abs ", "recipe", "celebrity", "outfit", "horoscope",
        "sale", "discount", "deal of the day", "best products",
    ),
)

ODD_NEWS = Category(
    key="odd_news",
    name="Odd and weird news",
    description="Strange, surprising and offbeat true stories.",
    searches=(
        '"odd news"',
        '"bizarre" (police OR town OR man OR woman OR animal)',
        '"strange but true"',
        '"world record" (unusual OR weird OR bizarre)',
        '"weird news"',
        "oddities (police OR animal OR town)",
    ),
    feeds=(
        Feed("https://rss.upi.com/news/odd_news.rss", filter=False),
    ),
    keywords=("odd", "weird", "bizarre", "strange", "unusual", "quirky"),
    exclude=("odds of", "betting odds", "odds-on", "fantasy football"),
)

SCIENCE = Category(
    key="science",
    name="Scientific advancements",
    description="Discoveries and breakthroughs across all of science.",
    searches=(
        "scientists discover",
        "(breakthrough OR discovery) (\"published in Nature\" OR \"published in Science\" OR \"journal\")",
        "researchers (develop OR discover OR find) new",
        "(physics OR astronomy OR chemistry OR biology) breakthrough",
        "site:npr.org (scientists OR researchers OR study)",
    ),
    feeds=tuple(Feed(u, filter=False) for u in SCIENCE_FEEDS),
    keywords=(
        "scientist", "researcher", "study", "discover", "breakthrough",
        "physic", "astronom", "chemis", "biolog", "genet", "quantum",
        "fossil", "telescope", "species", "climate", "journal",
    ),
    exclude=("horoscope", "astrology", "sponsored", "stock price", "shares"),
)

CATEGORIES: dict[str, Category] = {
    c.key: c for c in (WOMENS_HEALTH, ODD_NEWS, SCIENCE)
}


def keyword_category(keywords: list[str], match_all: bool = False,
                     exclude: list[str] | None = None) -> Category:
    """Build a category from keywords the user typed.

    ``match_all`` finds stories that mention every keyword; otherwise any
    one of them is enough.  ``exclude`` words drop stories that mention them.
    """
    words = [k.strip().strip('"') for k in keywords if k.strip().strip('"')]
    exclude = [e.strip().strip('"') for e in (exclude or [])
               if e.strip().strip('"')]
    quoted = [f'"{w}"' if " " in w else w for w in words]
    query = (" " if match_all else " OR ").join(quoted)
    if len(quoted) > 1 and not match_all:
        query = f"({query})"
    query += "".join(f' -"{e}"' if " " in e else f" -{e}" for e in exclude)
    label = ", ".join(words[:4]) + ("\u2026" if len(words) > 4 else "")
    return Category(
        key="keywords",
        name="My keywords",
        description=("Stories mentioning " + ("all of" if match_all
                                              else "any of")
                     + f": {label}."),
        searches=(query,) if words else (),
        keywords=tuple(w.lower() for w in words),
        exclude=tuple(e.lower() for e in exclude),
    )
