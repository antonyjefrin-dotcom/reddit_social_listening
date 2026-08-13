# Netcore Reddit Social Listening — Local Test Build

Local-first pipeline: fetch hot posts from 10 test subreddits via [redditapis.com](https://redditapis.com), match
them against Netcore product keywords and competitor names, run matched posts through Claude for pain-point
analysis, and view results in a local Streamlit dashboard.

## Setup

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
pip install -r requirements.txt
```

`.env` must contain:

```
REDDIT_API_KEY=...
ANTHROPIC_API_KEY=...
```

Never commit `.env` — it's already in `.gitignore`.

## Pipeline

```bash
python main.py --dry-run        # 1. preview config, zero API calls
python main.py --skip-claude    # 2. fetch + match + fetch comments, no Claude spend
python main.py                  # 3. full pipeline including Claude analysis
streamlit run dashboard/app.py  # 4. view results
```

Flags:
- `--dry-run` — no API calls, just prints what would be fetched.
- `--skip-claude` — runs Steps 1-3 (fetch, match, comment-fetch) and stops before Claude analysis.
- `--max-reads N` — override the redditapis.com read cap (default 100). The pipeline hard-stops and refuses
  to make further reads once the cap is hit.
- `--yes` — skip the confirmation prompts (otherwise the pipeline pauses after Step 2 for you to review the
  match rate before it spends credits on comments, and again before Step 4's Claude calls).

Every redditapis.com call and running cost estimate is logged to `output/credit_log.txt`.

## Pipeline steps

1. **`src/scraper.py`** — fetches top 5 "hot" posts per subreddit from `config/subreddits.txt`.
2. **`src/matcher.py`** — case-insensitive, word-boundary matching against `config/keywords.txt` and
   `config/competitors.csv`. Only posts with at least one match proceed.
3. **`src/scraper.py`** (comments) — fetches top 5 comments for matched posts only.
4. **`src/analyzer.py`** — sends each matched post + its comments to Claude (`claude-sonnet-4-6`) for pain-point
   and competitor-sentiment analysis, saved to `output/analyzed_posts.json`.
5. **`dashboard/app.py`** — Streamlit dashboard, reads only from `output/analyzed_posts.json` (no live API
   calls). "Pain Points" tab grouped by category, sorted by relevance; "Competitor Mentions" tab with
   mention counts, sentiment breakdown, and expandable source posts. Sidebar filters by subreddit and
   minimum relevance score.

## Known limitations from this test run

- **redditapis.com's actual response shape differs from its public docs.** Posts use `text`/`upvotes` fields
  (not `selftext`/`score`), and the comments endpoint requires a `permalink` query param (not `post_id`) and
  returns Reddit's native `kind`/`data` comment tree. `src/scraper.py` is written against the verified live
  behavior, not the docs.
- **A few competitor names in `config/competitors.csv` are generic English words** ("Native", "Unity") and will
  produce false-positive regex matches on unrelated posts (e.g. a game-dev post mentioning "Unity" the engine).
  In practice this only affects Step 2's keyword matcher — Claude's own analysis in Step 4 re-derives
  `competitors_mentioned` from the actual text and reliably drops these false positives, so `analyzed_posts.json`
  stays accurate. If you want Step 2's raw match-rate stat to be cleaner, consider removing or qualifying these
  entries before scaling to 77 subreddits.
- Some competitor names appear under multiple categories in the source list (e.g. Blueshift, Braze-adjacent
  entries); the dashboard aggregates competitor mentions by name only, not by category.

## Test run results (this session)

- 10 subreddits × 5 posts = 50 posts fetched, 8 matched (16% match rate).
- 20 redditapis.com reads used out of the 100-read cap (~$0.04 of the $0.55 budget).
- 8 Claude analyses completed successfully.

## Scaling to 77 subreddits / production

This build is intentionally local-only (SQLite-free, no server, no scheduler). Before scaling:
- Add pagination/backoff handling to `src/scraper.py` if redditapis.com rate-limits at higher volume.
- Persist `output/*.json` to a real datastore instead of flat files.
- Reconsider the credit cap and `--max-reads` default for the larger subreddit list.
