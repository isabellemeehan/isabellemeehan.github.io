"""News Remix: find news in the categories you care about.

Run with:   streamlit run app.py
"""

from __future__ import annotations

import hashlib
import re
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import altair as alt
import pandas as pd
import streamlit as st

from news_remix import fetcher, follow, sources
from news_remix.categories import CATEGORIES, keyword_category

st.set_page_config(page_title="News Remix", page_icon="\U0001F4F0",
                   layout="wide")

TIER_COLOR = {"A": "green", "B": "blue", "C": "orange", "Unvetted": "gray"}
TIER_ORDER = {"A": 0, "B": 1, "C": 2, "Unvetted": 3}
QUALITY_CHOICES = {
    "Any source": 3,
    "Use with caution or better": 2,
    "Generally reliable or better": 1,
    "High quality only": 0,
}


def md_escape(text: str) -> str:
    """Escape text so headline characters can't become Markdown or HTML."""
    return re.sub(r"([\\`*_{}\[\]()#+\-.!|<>$~:])", r"\\\1", text)


def md_url(url: str) -> str:
    return url.replace("(", "%28").replace(")", "%29")


def paywall_badge(label: str) -> str:
    if label.startswith(sources.PAYWALL_FREE) and "sign-up" not in label:
        color, icon = "green", "\U0001F513"
    elif label.startswith(sources.PAYWALL_UNKNOWN):
        color, icon = "gray", "\u2753"
    elif label.startswith(sources.PAYWALL_HARD):
        color, icon = "red", "\U0001F512"
    else:
        color, icon = "orange", "\U0001F510"
    return f":{color}-badge[{icon} {label}]"


def age(published: datetime | None) -> str:
    if not published:
        return "date unknown"
    delta = datetime.now(timezone.utc) - published
    hours = int(delta.total_seconds() // 3600)
    if hours < 1:
        return "just now"
    if hours < 24:
        return f"{hours}h ago"
    return f"{hours // 24}d ago"


@st.cache_data(ttl=1800, show_spinner=False)
def load(category, days: int, deep_paywall: bool):
    report = fetcher.fetch_category(category, days=days)
    if deep_paywall:
        fetcher.check_paywalls(report.stories)
    return report


# --------------------------------------------------------------------------
# Source preferences (kept in the page address so a bookmark keeps them)
# --------------------------------------------------------------------------

@dataclass
class Prefs:
    favorites: set[str]
    hidden: set[str]
    only_favorites: bool


def _set_param(name: str, value) -> None:
    current = st.query_params.get_all(name)
    wanted = value if isinstance(value, list) else ([value] if value else [])
    if current != wanted:
        if wanted:
            st.query_params[name] = wanted
        elif name in st.query_params:
            del st.query_params[name]


def source_preferences() -> Prefs:
    qp = st.query_params
    fav_saved = qp.get_all("fav")
    hide_saved = qp.get_all("hide")
    known = sorted({s.name for s in sources.all_sources()}
                   | st.session_state.setdefault("seen_sources", set())
                   | set(fav_saved) | set(hide_saved), key=str.lower)
    with st.expander("Source preferences",
                     expanded=bool(fav_saved or hide_saved)):
        favorites = st.multiselect(
            "\u2605 Favorite sources", known, default=fav_saved,
            help="Favorites are listed first and marked with a star.",
            key="pref_fav")
        hidden = st.multiselect(
            "Hide these sources", [k for k in known if k not in favorites],
            default=[h for h in hide_saved if h not in favorites],
            key="pref_hide")
        only = st.toggle("Show only my favorites",
                         value=qp.get("only") == "1" and bool(favorites),
                         disabled=not favorites, key="pref_only")
        st.caption("Sources you've seen in results are added to these lists. "
                   "Your choices are saved in the page address, so bookmark "
                   "the page to keep them.")
    _set_param("fav", favorites)
    _set_param("hide", hidden)
    _set_param("only", "1" if only and favorites else "")
    return Prefs(set(favorites), set(hidden), only and bool(favorites))


# --------------------------------------------------------------------------
# Stories and charts
# --------------------------------------------------------------------------

# --------------------------------------------------------------------------
# Follow Along (saved in the page address, like the other preferences)
# --------------------------------------------------------------------------

def followed_items() -> list[follow.Followed]:
    return follow.decode(st.query_params.get("follow"))


def save_followed(items: list[follow.Followed]) -> None:
    _set_param("follow", follow.encode(items) if items else "")


def _toggle_follow(story: fetcher.Story) -> None:
    items = followed_items()
    if any(i.url == story.url for i in items):
        items = [i for i in items if i.url != story.url]
    else:
        items.insert(0, follow.from_story(story))
    save_followed(items)


def _unfollow(url: str) -> None:
    save_followed([i for i in followed_items() if i.url != url])


def _retune(url: str, widget_key: str) -> None:
    words = [w.strip().lower() for w in
             st.session_state.get(widget_key, "").split(",") if w.strip()]
    items = followed_items()
    for i in items:
        if i.url == url and words:
            i.terms = words[:8]
    save_followed(items)


def _key(*parts: str) -> str:
    return hashlib.sha1("|".join(parts).encode()).hexdigest()[:12]


def show_story(s: fetcher.Story, favorite: bool, followed: set[str],
               context: str) -> None:
    with st.container(border=True):
        star = "\u2605 " if favorite else ""
        st.markdown(f"{star}**[{md_escape(s.title)}]({md_url(s.url)})**")
        tier = sources.TIER_LABELS.get(s.tier, s.tier)
        st.markdown(
            f":{TIER_COLOR.get(s.tier, 'gray')}-badge[{tier}] "
            f"{paywall_badge(s.paywall)} "
            + (":violet-badge[\U0001F4CC Following] " if s.url in followed
               else "")
            + f"\u00a0{md_escape(s.source_name)} \u00b7 {age(s.published)}"
            + (" \u00b7 via Google News" if s.via == "Google News" else "")
        )
        if s.summary and not s.quarantined:
            st.caption(md_escape(s.summary[:280]))
        for w in s.warnings:
            st.warning(md_escape(w), icon="\U0001F6A8")
        if s.flags:
            with st.expander("Source disclaimer", expanded=s.tier in
                             ("C", "Unvetted")):
                for f in s.flags:
                    st.markdown(f"- {md_escape(f)}")
        is_followed = s.url in followed
        st.button("Stop following" if is_followed
                  else "\U0001F4CC Follow Along",
                  key=f"follow_{_key(context, s.url)}",
                  on_click=_toggle_follow, args=(s,),
                  help=None if is_followed else
                  "Track this story and count newer related coverage in "
                  "the Follow Along tab.")


def follow_updates(items):
    """(item, updates) for every followed story."""
    out = []
    for item in items:
        if item.terms:
            report = load(follow.search_category(item),
                          follow.search_days(item), False)
            out.append((item, follow.related_updates(item, report)))
        else:
            out.append((item, []))
    return out


def show_follow_tab(tracked, prefs: Prefs):
    st.subheader("\U0001F4CC Follow Along")
    if not tracked:
        st.info("Press **\U0001F4CC Follow Along** under any story to track "
                "it here. The app then looks for newer stories about the "
                "same thing and shows how many updates there are. Followed "
                "stories are saved in the page address, so bookmark the "
                "page to keep them.")
        return
    total = sum(len(u) for _, u in tracked)
    st.caption(f"Following {len(tracked)} "
               f"{'story' if len(tracked) == 1 else 'stories'}, "
               f"{total} {'update' if total == 1 else 'updates'} found. "
               "An update is a newer story that shares at least two of the "
               "tracked words.")
    followed = {i.url for i, _ in tracked}
    for item, updates in tracked:
        k = _key("tracked", item.url)
        with st.container(border=True):
            st.markdown(f"**[{md_escape(item.title)}]({md_url(item.url)})**")
            n = len(updates)
            badge = (f":violet-badge[{n} {'update' if n == 1 else 'updates'}]"
                     if n else ":gray-badge[No updates yet]")
            source, vetted = follow.display_source(item)
            st.markdown(f"{badge} "
                        + ("" if vetted else ":gray-badge[Not vetted] ")
                        + f"\u00a0{md_escape(source)} \u00b7 "
                        f"published {age(item.published_dt)}")
            if updates:
                with st.expander(f"Show {n} newer related "
                                 f"{'story' if n == 1 else 'stories'}"):
                    for u in updates:
                        show_story(u, u.pref_name in prefs.favorites,
                                   followed, f"upd_{k}")
            left, right = st.columns([4, 1], vertical_alignment="bottom")
            left.text_input(
                "Tracking these words (edit to fine-tune, comma separated)",
                value=", ".join(item.terms), key=f"terms_{k}",
                on_change=_retune, args=(item.url, f"terms_{k}"))
            right.button("Stop following", key=f"unf_{k}",
                         on_click=_unfollow, args=(item.url,),
                         width="stretch")


CHART_BAR = "#257de0"
CHART_INK = "#666666"
CHART_GRID = "#ebebeb"
CHART_TOP = 12


def source_chart(stories: list[fetcher.Story], key: str) -> None:
    """Horizontal bar chart: stories per source over the last 7 days."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=7)
    recent = [s for s in stories if s.published and s.published >= cutoff]
    if not recent:
        st.caption("No dated stories from the last 7 days to chart.")
        return
    counts = Counter(s.pref_name or s.source_name for s in recent)
    tiers = {}
    for s in recent:
        tiers.setdefault(s.pref_name or s.source_name,
                         sources.TIER_LABELS.get(s.tier, s.tier))
    top = counts.most_common(CHART_TOP)
    rows = [{"Source": n, "Stories": c, "Quality": tiers[n]} for n, c in top]
    rest = len(counts) - len(top)
    if rest:
        rows.append({"Source": f"{rest} other sources",
                     "Stories": sum(counts.values()) - sum(c for _, c in top),
                     "Quality": "Mixed"})
    data = pd.DataFrame(rows)
    base = alt.Chart(data).encode(
        x=alt.X("Source:N", sort=None, title=None,
                axis=alt.Axis(labelAngle=-35, labelLimit=150, ticks=False,
                              domainColor=CHART_GRID, labelColor="#191919",
                              labelPadding=6)),
        y=alt.Y("Stories:Q", title="Stories in the last 7 days",
                axis=alt.Axis(tickMinStep=1, format="d", grid=True,
                              gridColor=CHART_GRID, domain=False,
                              ticks=False, labelColor=CHART_INK,
                              titleColor=CHART_INK, titleFontWeight="normal")),
        tooltip=[alt.Tooltip("Source:N"), alt.Tooltip("Stories:Q"),
                 alt.Tooltip("Quality:N", title="Source quality")],
    )
    bars = base.mark_bar(color=CHART_BAR, width={"band": 0.6},
                         cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
    labels = base.mark_text(baseline="bottom", dy=-4, color=CHART_INK,
                            fontSize=12).encode(text="Stories:Q")
    chart = (bars + labels).properties(height=320) \
        .configure_view(strokeWidth=0)
    st.altair_chart(chart, width="stretch", key=f"chart_{key}")
    with st.expander("Show chart as a table"):
        st.dataframe(data, hide_index=True, width="stretch")


def show_category(category, days, min_tier, hide_warned, deep_paywall,
                  prefs: Prefs, followed: set[str] = frozenset()):
    with st.spinner(f"Searching for {category.name.lower()}\u2026"):
        # Always fetch at least 7 days so the chart has a full week.
        report = load(category, max(days, 7), deep_paywall)

    seen = st.session_state.setdefault("seen_sources", set())
    seen.update(s.pref_name for s in report.stories if s.pref_name)

    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    in_window = [s for s in report.stories
                 if not s.published or s.published >= cutoff]
    by_pref = [s for s in report.stories
               if s.pref_name not in prefs.hidden
               and (not prefs.only_favorites or s.pref_name in prefs.favorites)]
    stories = [s for s in by_pref
               if (not s.published or s.published >= cutoff)
               and TIER_ORDER.get(s.tier, 3) <= min_tier
               and not (hide_warned and s.warnings)]
    stories.sort(key=lambda s: s.pref_name not in prefs.favorites)
    hidden = len(in_window) - len(stories)

    st.subheader(category.name)
    st.caption(
        f"{md_escape(category.description)} {len(stories)} "
        f"{'story' if len(stories) == 1 else 'stories'} from the last "
        f"{days} days" + (f" ({hidden} hidden by your filters)." if hidden
                          else "."))
    if report.failed:
        with st.expander(f"{len(report.failed)} source feed(s) unavailable "
                         "right now; all other sources were still searched"):
            for url, reason in report.failed:
                st.text(f"{url}\n  {reason}")

    st.markdown("**Stories by source, last 7 days**")
    source_chart(by_pref, category.key)

    if not stories:
        st.info("No stories matched. Try a longer time window, loosen the "
                "quality filter, or check your source preferences.")
        return
    for s in stories:
        show_story(s, s.pref_name in prefs.favorites, followed,
                   category.key)


def show_keyword_tab(days, min_tier, hide_warned, deep_paywall, prefs,
                     followed):
    qp = st.query_params
    st.subheader("Search your own keywords")
    with st.form("keyword_search", border=True):
        text = st.text_input(
            "Keywords or phrases, separated by commas",
            value=qp.get("kw", ""),
            placeholder="e.g. coral reef, deep sea, octopus")
        left, right = st.columns(2)
        mode = left.radio("Find stories that mention",
                          ["any of these", "all of these"],
                          index=1 if qp.get("mode") == "all" else 0,
                          horizontal=True)
        exclude = right.text_input("Leave out stories mentioning",
                                   value=qp.get("ex", ""),
                                   placeholder="e.g. aquarium, sale")
        if st.form_submit_button("Search", type="primary"):
            _set_param("kw", text.strip())
            _set_param("mode", "all" if mode.startswith("all") else "")
            _set_param("ex", exclude.strip())
    words = [w for w in qp.get("kw", "").split(",") if w.strip()]
    if not words:
        st.info("Type one or more keywords above and press Search. Your "
                "keywords are saved in the page address, so a bookmark "
                "keeps them.")
        return
    category = keyword_category(words, qp.get("mode") == "all",
                                qp.get("ex", "").split(","))
    show_category(category, days, min_tier, hide_warned, deep_paywall, prefs,
                  followed)


def show_source_guide():
    st.subheader("Vetted sources")
    st.caption(
        "Ratings are an editorial starting point compiled for this app from "
        "each outlet's public reputation and corrections record. Edit "
        "news_remix/sources.py to change them, or add a site to "
        "blocklist.txt to flag it everywhere.")
    rows = [{
        "Source": s.name, "Website": s.domain,
        "Quality": sources.TIER_LABELS[s.tier], "Type": s.kind,
        "Paywall": s.paywall, "Red flags": " ".join(s.flags),
    } for s in sources.all_sources()]
    st.dataframe(rows, width="stretch", hide_index=True)


def show_about():
    st.subheader("How stories are checked")
    st.markdown("""
**Where stories come from.** Google News search feeds for each category, plus
RSS feeds from science, health and odd-news outlets. RSS is how publishers
offer headlines to apps, so nothing is scraped from behind a login.

**Source quality.** Every story is matched to its outlet's website. Known
outlets are rated *High quality*, *Generally reliable* or *Use with caution*,
with a short disclaimer for any red flags. Sites the app doesn't know are
marked *Not vetted* and checked for warning signs: names that imitate a real
outlet (for example `bbc-news-today.xyz`), throwaway domain endings, raw IP
addresses, and anything on your blocklist.

**Paywalls.** Each outlet's paywall type comes from the source list. Turn on
*Check article pages for paywalls* to have the app look at direct article
links for a publisher's own "subscriber only" marker.

**AI-generated and tampered content.** Over the past few years, outlets and
fake news sites have published auto-generated articles with chatbot text
still in them, and some pages now hide instructions meant to manipulate AI
tools. The app:
- treats every headline and summary as plain text, never as code or HTML;
- strips invisible characters and hidden page text;
- flags chatbot leftovers such as "As an AI language model" or
  "Regenerate response";
- flags hidden instructions aimed at AI tools and hides that story's summary;
- only opens ordinary web links (no `javascript:` or other tricks).

The app uses no AI model itself, so planted instructions have nothing to
take over.

**Follow Along.** Following a story saves its headline and picks its most
distinctive words (names, places, numbers). The app searches for stories
published after it that share at least two of those words and counts them
as updates. Edit the tracked words if updates look too broad or too narrow.

**Disclaimer.** Ratings and checks reduce risk; they can't guarantee a story
is accurate. For health news, read the original study or ask a clinician
before acting on it.
""")


def main():
    st.title("\U0001F4F0 News Remix")
    st.caption("Fresh news in the topics you choose, with every source vetted.")

    with st.sidebar:
        st.header("Categories")
        chosen = [c for c in CATEGORIES.values()
                  if st.checkbox(c.name, value=True, key=c.key)]

        st.header("Filters")
        days = st.slider("Stories from the last (days)", 1, 30, 7)
        quality = st.selectbox("Minimum source quality",
                               list(QUALITY_CHOICES), index=0)
        hide_warned = st.toggle("Hide stories with AI or tampering warnings",
                                value=False)
        deep_paywall = st.toggle("Check article pages for paywalls (slower)",
                                 value=False)
        prefs = source_preferences()
        if st.button("Refresh now", width="stretch"):
            load.clear()

    min_tier = QUALITY_CHOICES[quality]
    items = followed_items()
    with st.spinner("Checking the stories you follow\u2026"):
        tracked = follow_updates(items)
    followed = {i.url for i in items}
    total = sum(len(u) for _, u in tracked)
    follow_label = "\U0001F4CC Follow Along" + (f" ({total})" if total else "")

    tabs = st.tabs([c.name for c in chosen]
                   + [follow_label, "\U0001F50D My keywords", "Source guide",
                      "How it works"])
    for tab, cat in zip(tabs, chosen):
        with tab:
            show_category(cat, days, min_tier, hide_warned, deep_paywall,
                          prefs, followed)
    with tabs[-4]:
        show_follow_tab(tracked, prefs)
    with tabs[-3]:
        show_keyword_tab(days, min_tier, hide_warned, deep_paywall, prefs,
                         followed)
    with tabs[-2]:
        show_source_guide()
    with tabs[-1]:
        show_about()

main()
