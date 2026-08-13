"""Orchestrates the Netcore Reddit monitor pipeline (Steps 1-4)."""
import argparse
import json
import sys
from pathlib import Path

from src.scraper import RedditClient, CreditLimitError, load_subreddits, fetch_all_posts, save_raw_posts
from src.matcher import run_matching
from src.analyzer import run_analysis

ROOT = Path(__file__).resolve().parent
OUTPUT_DIR = ROOT / "output"

POSTS_PER_SUBREDDIT = 5
COMMENTS_PER_POST = 5


def parse_args():
    parser = argparse.ArgumentParser(description="Netcore Reddit social listening pipeline (local test).")
    parser.add_argument("--dry-run", action="store_true", help="Preview what would be fetched, no API calls.")
    parser.add_argument("--skip-claude", action="store_true", help="Fetch + match + fetch comments, skip Claude analysis.")
    parser.add_argument("--max-reads", type=int, default=100, help="Hard cap on redditapis.com reads (default 100).")
    parser.add_argument("--yes", action="store_true", help="Skip the confirmation pause after matching.")
    return parser.parse_args()


def confirm(prompt):
    reply = input(f"{prompt} [y/N]: ").strip().lower()
    return reply == "y"


def main():
    args = parse_args()
    subreddits = load_subreddits()

    print(f"Loaded {len(subreddits)} subreddits, keyword/competitor config from config/")

    if args.dry_run:
        print("\n=== DRY RUN: no API calls will be made ===")
        for i, sub in enumerate(subreddits, start=1):
            print(f"[DRY RUN] Would fetch r/{sub} ({i}/{len(subreddits)})... top {POSTS_PER_SUBREDDIT} hot posts")
        estimated_reads = len(subreddits) * POSTS_PER_SUBREDDIT
        print(f"\nEstimated minimum reads for Step 1 alone: {len(subreddits)} (1 read per subreddit listing call)")
        print("Comment-fetch reads in Step 3 depend on how many posts match keywords/competitors.")
        print("Config loaded OK. Exiting dry run.")
        return

    # --- Step 1: fetch posts ---
    client = RedditClient(max_reads=args.max_reads)
    print(f"\n=== Step 1: Fetching hot posts (cap: {args.max_reads} reads, ~$0.002/read) ===")
    try:
        posts = fetch_all_posts(client, subreddits, posts_per_sub=POSTS_PER_SUBREDDIT)
    except CreditLimitError as e:
        print(str(e))
        sys.exit(1)
    save_raw_posts(posts)

    # --- Step 2: matching ---
    print("\n=== Step 2: Keyword & competitor matching ===")
    matched_posts = run_matching(posts)

    if not matched_posts:
        print("No posts matched. Stopping before spending more credits.")
        return

    print(f"\n{len(matched_posts)}/{len(posts)} posts matched and are candidates for comment fetching + Claude analysis.")
    est_comment_reads = len(matched_posts)
    est_cost_so_far = client.read_count * 0.002
    est_cost_after_comments = (client.read_count + est_comment_reads) * 0.002
    print(f"Reads so far: {client.read_count} (${est_cost_so_far:.3f}). "
          f"Fetching comments for matched posts would add ~{est_comment_reads} reads "
          f"(total ~${est_cost_after_comments:.3f}).")

    if not args.yes:
        if not confirm("Proceed to Step 3 (fetch comments for matched posts)?"):
            print("Stopped after Step 2 at user request. Matched posts saved to output/raw_posts.json only.")
            return

    # --- Step 3: fetch comments for matched posts only ---
    print("\n=== Step 3: Fetching comments for matched posts only ===")
    for i, post in enumerate(matched_posts, start=1):
        try:
            comments = client.fetch_comments(post["permalink"], limit=COMMENTS_PER_POST)
        except CreditLimitError as e:
            print(str(e))
            break
        post["_fetched_comments"] = comments
        print(f"Fetched {len(comments)} comments for post {i}/{len(matched_posts)}: {post.get('title', '')[:50]!r}")

    with open(OUTPUT_DIR / "matched_posts.json", "w", encoding="utf-8") as f:
        json.dump(matched_posts, f, indent=2, ensure_ascii=False)
    print(f"Saved {len(matched_posts)} matched posts (with comments) to output/matched_posts.json")

    if args.skip_claude:
        print("\n--skip-claude set: stopping before Step 4 (Claude analysis).")
        return

    if not args.yes:
        if not confirm(f"Proceed to Step 4 (Claude analysis of {len(matched_posts)} posts)?"):
            print("Stopped before Step 4 at user request.")
            return

    # --- Step 4: Claude analysis ---
    print("\n=== Step 4: Claude pain point analysis ===")
    analyzed = run_analysis(matched_posts)
    with open(OUTPUT_DIR / "analyzed_posts.json", "w", encoding="utf-8") as f:
        json.dump(analyzed, f, indent=2, ensure_ascii=False)
    print(f"Saved {len(analyzed)} analyzed posts to output/analyzed_posts.json")
    print(f"\nFinal reddit API reads used: {client.read_count}/{args.max_reads} (~${client.read_count * 0.002:.3f})")
    print("Run `streamlit run dashboard/app.py` to view results.")


if __name__ == "__main__":
    main()
