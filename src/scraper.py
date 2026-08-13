"""Reddit fetching via redditapis.com, with a hard credit-usage cap."""
import json
import os
import time
from pathlib import Path

import requests
from dotenv import load_dotenv

load_dotenv()

BASE_URL = "https://api.redditapis.com"
COST_PER_READ = 0.002
MAX_READS = 100

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"
OUTPUT_DIR = ROOT / "output"
CREDIT_LOG = OUTPUT_DIR / "credit_log.txt"


class CreditLimitError(Exception):
    pass


class RedditClient:
    def __init__(self, max_reads=MAX_READS):
        self.api_key = os.getenv("REDDIT_API_KEY")
        if not self.api_key:
            raise RuntimeError("REDDIT_API_KEY not found in .env")
        self.max_reads = max_reads
        self.read_count = 0
        OUTPUT_DIR.mkdir(exist_ok=True)

    def _log(self, message):
        print(message)
        with open(CREDIT_LOG, "a", encoding="utf-8") as f:
            f.write(message + "\n")

    def _check_budget(self):
        if self.read_count >= self.max_reads:
            raise CreditLimitError(
                f"HARD STOP: reached {self.max_reads} reddit API reads for this run. "
                "Re-run with a higher --max-reads if you explicitly want to continue."
            )

    def _request(self, path, params, call_desc):
        self._check_budget()
        headers = {"Authorization": f"Bearer {self.api_key}"}
        resp = requests.get(f"{BASE_URL}{path}", headers=headers, params=params, timeout=30)
        resp.raise_for_status()
        self.read_count += 1
        cost = self.read_count * COST_PER_READ
        self._log(
            f"[read {self.read_count}/{self.max_reads}] {call_desc} "
            f"-> running cost ${cost:.3f}"
        )
        return resp.json()

    def fetch_hot_posts(self, subreddit, limit=5):
        data = self._request(
            "/api/reddit/posts",
            {"subreddit": subreddit, "sort": "hot", "limit": limit},
            f"GET /api/reddit/posts subreddit={subreddit} sort=hot limit={limit}",
        )
        posts = data.get("posts", data.get("data", data)) if isinstance(data, dict) else data
        if isinstance(posts, dict):
            posts = posts.get("children", [])
        return posts or []

    def fetch_comments(self, permalink, limit=5):
        data = self._request(
            "/api/reddit/comments",
            {"permalink": permalink, "limit": limit},
            f"GET /api/reddit/comments permalink={permalink} limit={limit}",
        )
        raw_comments = data.get("comments", []) if isinstance(data, dict) else (data or [])
        comments = []
        for item in raw_comments[:limit]:
            body = item.get("data", item) if isinstance(item, dict) else item
            comments.append(body)
        return comments


def load_subreddits():
    path = CONFIG_DIR / "subreddits.txt"
    with open(path, encoding="utf-8") as f:
        return [line.strip() for line in f if line.strip()]


def fetch_all_posts(client, subreddits, posts_per_sub=5, dry_run=False):
    all_posts = []
    total = len(subreddits)
    for i, sub in enumerate(subreddits, start=1):
        if dry_run:
            print(f"[DRY RUN] Would fetch r/{sub} ({i}/{total})... top {posts_per_sub} hot posts")
            continue
        try:
            posts = client.fetch_hot_posts(sub, limit=posts_per_sub)
        except CreditLimitError as e:
            print(str(e))
            break
        print(f"Fetching r/{sub} ({i}/{total})... found {len(posts)} posts")
        for p in posts:
            record = p.get("data", p) if isinstance(p, dict) else p
            record["_subreddit"] = sub
            all_posts.append(record)
        time.sleep(0.2)
    return all_posts


def save_raw_posts(posts):
    OUTPUT_DIR.mkdir(exist_ok=True)
    path = OUTPUT_DIR / "raw_posts.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(posts, f, indent=2, ensure_ascii=False)
    print(f"Saved {len(posts)} raw posts to {path}")


if __name__ == "__main__":
    subs = load_subreddits()
    client = RedditClient()
    posts = fetch_all_posts(client, subs, posts_per_sub=5)
    save_raw_posts(posts)
