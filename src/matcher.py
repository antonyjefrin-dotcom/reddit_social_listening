"""Keyword and competitor matching against fetched posts."""
import csv
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"
OUTPUT_DIR = ROOT / "output"


def load_keywords():
    path = CONFIG_DIR / "keywords.txt"
    with open(path, encoding="utf-8") as f:
        return [line.strip() for line in f if line.strip()]


def load_competitors():
    path = CONFIG_DIR / "competitors.csv"
    competitors = []
    with open(path, encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            competitors.append({"name": row["name"].strip(), "category": row["category"].strip()})
    return competitors


def _word_boundary_pattern(term):
    escaped = re.escape(term)
    escaped = escaped.replace(r"\ ", r"[\s-]+")
    return re.compile(rf"(?<![A-Za-z0-9]){escaped}(?![A-Za-z0-9])", re.IGNORECASE)


def build_matchers(keywords, competitors):
    keyword_patterns = [(kw, _word_boundary_pattern(kw)) for kw in keywords]
    competitor_patterns = [(c["name"], c["category"], _word_boundary_pattern(c["name"])) for c in competitors]
    return keyword_patterns, competitor_patterns


def match_post(post, keyword_patterns, competitor_patterns):
    haystack = f"{post.get('title', '')}\n{post.get('text', '') or ''}"

    matched_keywords = [kw for kw, pattern in keyword_patterns if pattern.search(haystack)]
    matched_competitors = [
        {"name": name, "category": category}
        for name, category, pattern in competitor_patterns
        if pattern.search(haystack)
    ]

    return matched_keywords, matched_competitors


def run_matching(posts):
    keywords = load_keywords()
    competitors = load_competitors()
    keyword_patterns, competitor_patterns = build_matchers(keywords, competitors)

    matched_posts = []
    for post in posts:
        matched_keywords, matched_competitors = match_post(post, keyword_patterns, competitor_patterns)
        if matched_keywords or matched_competitors:
            post = dict(post)
            post["matched_keywords"] = matched_keywords
            post["matched_competitors"] = matched_competitors
            matched_posts.append(post)

    total = len(posts)
    matched = len(matched_posts)
    print(f"Matching complete: {matched}/{total} posts matched, {total - matched}/{total} did not match")
    return matched_posts


if __name__ == "__main__":
    raw_path = OUTPUT_DIR / "raw_posts.json"
    with open(raw_path, encoding="utf-8") as f:
        posts = json.load(f)
    matched = run_matching(posts)
    out_path = OUTPUT_DIR / "matched_posts.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(matched, f, indent=2, ensure_ascii=False)
    print(f"Saved {len(matched)} matched posts to {out_path}")
