# News Remix

A small Python app that finds fresh news in the categories you pick, links
to every story, shows whether it is behind a paywall, and rates each source
with a short disclaimer about any red flags.

Starting categories:

- **Women's health advancements**: research, treatments and approvals
- **Odd and weird news**: strange but true stories
- **Scientific advancements**: discoveries across all of science

Also included:

- **Stories by source chart**: each category shows a bar chart of how many
  stories each outlet published in the last 7 days (hover for details, or
  open it as a table).
- **My keywords tab**: search any keywords or phrases, matching any or all
  of them, and leave out stories that mention words you don't want.
- **Source preferences** (sidebar): star favorite sources so they're listed
  first, hide sources you don't want, or show only your favorites.

- **📌 Follow Along**: press *Follow Along* under any story to track it.
  The Follow Along tab lists everything you follow with an update count:
  newer stories that share at least two of the story's key words (you can
  edit the tracked words). The tab name shows the total number of updates.

Your keywords, source preferences and followed stories are saved in the page address, so
bookmarking the page keeps them. Permanent categories live in
`news_remix/categories.py`.

## Use it as a web app

The app is hosted free on Streamlit Community Cloud, straight from this
GitHub repository. Any change pushed here updates the web app within a
minute or two.

To set it up (one time): sign in at https://share.streamlit.io with GitHub,
choose **Create app**, pick this
repository, branch `main`, main file `app.py`, and press **Deploy**.

## Run it on your own computer

You need Python 3.10 or newer.

- **Mac / Linux:** double-click or run `./run.sh`
- **Windows:** double-click `run.bat`

The first start installs what it needs into a private `.venv` folder; after
that it opens in your web browser at http://localhost:8501.

Or by hand:

```
pip install -r requirements.txt
streamlit run app.py
```

## What each story shows

| Badge | Meaning |
|---|---|
| High quality / Generally reliable / Use with caution | The outlet's rating from the source list |
| Not vetted | The app doesn't know this outlet; it is checked for warning signs |
| 🔓 Free · 🔐 Metered or sign-up · 🔒 Paywall · ❓ Unknown | Paywall status |
| Source disclaimer | Red flags about the outlet (opens automatically for risky ones) |
| 🚨 Warning | Something wrong with this story's text (see below) |

Stories found through Google News link through Google's redirect to the
original article.

## How it guards against AI-generated and tampered news

- Uses RSS feeds (the publisher-approved way for apps to read headlines),
  not scraping behind logins.
- Treats every headline and summary as plain text: never run, never shown as
  HTML, and all invisible or hidden text is stripped.
- Flags **chatbot leftovers** such as "As an AI language model" or
  "Regenerate response", which have appeared in auto-generated articles.
- Flags **hidden instructions aimed at AI tools** (prompt injection) and
  hides that story's summary.
- Flags **imitation sites** (e.g. `bbc-news-daily.com`, `reuterss.com`),
  throwaway domain endings like `.xyz`, raw IP addresses, and anything in
  `blocklist.txt`.
- Only opens ordinary `http`/`https` links.
- The app uses no AI model itself, so planted instructions have nothing to
  take over.

## Customising

- `news_remix/sources.py`: source ratings, paywall types and red-flag notes.
- `news_remix/categories.py`: search terms, feeds and keywords per category.
- `blocklist.txt`: sites to flag everywhere (one per line).

## Tests

```
pip install pytest
python -m pytest
```

Ratings and checks reduce risk but can't guarantee a story is accurate. For
health news, read the original study or ask a clinician before acting on it.

## Licence

MIT-licensed (see [LICENSE](LICENSE)).
