# Portfolio

Personal portfolio of my data, AI and automation work: project case studies, a working-style page and a resume.

- **Stack:** plain HTML and CSS. No framework, no JavaScript, no build step, no third-party requests.
- **Security:** strict Content Security Policy on every page (`default-src 'none'`), no trackers, no cookies.
- **Hosting:** GitHub Pages, deployed by `.github/workflows/pages.yml` on every push to `main`, after an internal link check. HTML files under `src/` are project source (test and demo pages), so they are left out of the link check and the published site.

## Structure

```
index.html            Home: positioning, summary, project cards, about, contact
projects/*.html       One case study per project (7-section template)
how-i-work.html       How I deliver a project, step by step
resume.html           Web resume; prints cleanly to PDF
assets/resume.pdf     Downloadable resume
assets/style.css      All styles (light and dark themes, print styles)
src/news-remix/       News Remix source, copied from the dev repo (files only, no git history)
.streamlit/config.toml News Remix theme for the prod Streamlit app (Streamlit Cloud reads it from the repo root)
src/nopextension/     NOPExtension source, copied from the dev repo (files only, no git history)
```

## Run locally

```sh
python3 -m http.server 8000
# open http://localhost:8000
```

## Adding a project

1. Copy an existing file in `projects/` and fill in the seven case study sections.
2. Add a card for it in the Projects grid in `index.html`.
3. A project goes live only when it passes the readiness bar: runs from a clean clone, public demo on sample data only, CI green, case study written, privacy scrub passed.

## Updating the resume PDF

Edit `resume.html`, open it in a browser, print to PDF (Letter, margins default), and save over `assets/resume.pdf`.
