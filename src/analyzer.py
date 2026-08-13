"""Claude-based pain point analysis for matched Reddit posts."""
import json
import os
from pathlib import Path

from anthropic import Anthropic
from dotenv import load_dotenv

from src.matcher import load_competitors

load_dotenv()

ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = ROOT / "output"
MODEL = "claude-sonnet-4-6"

SYSTEM_PROMPT_TEMPLATE = """You are a market research analyst for Netcore Cloud, a B2B customer engagement and marketing automation platform (products: Personalization, CDP, Journey Orchestration, Email, SMS, WhatsApp, Push Notifications, In-App Messaging, Search & Product Discovery, Agentic Marketing, CPaaS).

Analyze this Reddit post and its comments. Return ONLY valid JSON with these fields:
- pain_point_category: one of [personalization, customer_retention, email_marketing, push_notifications, whatsapp_marketing, omnichannel, cdp_data, search_discovery, marketing_automation, agentic_marketing, tool_evaluation, pricing_complaint, other]
- pain_point_summary: 1-2 sentence summary of the actual pain point or question being discussed
- competitors_mentioned: list of any competitor names found in the text (from this known list: {competitor_list})
- sentiment_per_competitor: object mapping each mentioned competitor to sentiment (positive/negative/neutral)
- solutions_requested: what the person is looking for, if stated
- relevance_score: 1-10, how relevant this is to Netcore's product suite
- netcore_angle: 1-2 sentences on how Netcore could be relevant here, or 'not applicable' if relevance_score < 4
Return ONLY the JSON object, no other text."""


def build_system_prompt():
    competitor_names = sorted({c["name"] for c in load_competitors()})
    return SYSTEM_PROMPT_TEMPLATE.format(competitor_list=", ".join(competitor_names))


def format_post_for_analysis(post):
    comments = post.get("_fetched_comments", [])
    comment_lines = []
    for c in comments:
        body = c.get("body") or ""
        author = c.get("author", "unknown")
        comment_lines.append(f"- ({author}): {body}")
    comments_block = "\n".join(comment_lines) if comment_lines else "(no comments fetched)"

    return (
        f"Subreddit: r/{post.get('subreddit') or post.get('_subreddit', '')}\n"
        f"Title: {post.get('title', '')}\n"
        f"Body: {post.get('text', '') or '(no body)'}\n"
        f"Upvotes: {post.get('upvotes', 'unknown')}\n\n"
        f"Top comments:\n{comments_block}"
    )


def _extract_json(text):
    text = text.strip()
    if text.startswith("```"):
        text = text.split("```")[1]
        if text.startswith("json"):
            text = text[len("json"):]
    return json.loads(text.strip())


def analyze_post(client, post, system_prompt):
    user_content = format_post_for_analysis(post)
    response = client.messages.create(
        model=MODEL,
        max_tokens=1024,
        system=system_prompt,
        messages=[{"role": "user", "content": user_content}],
    )
    raw_text = "".join(block.text for block in response.content if hasattr(block, "text"))
    try:
        analysis = _extract_json(raw_text)
    except (json.JSONDecodeError, IndexError):
        analysis = {"error": "failed_to_parse_json", "raw_response": raw_text}
    return analysis


def run_analysis(matched_posts):
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        raise RuntimeError("ANTHROPIC_API_KEY not found in .env")
    client = Anthropic(api_key=api_key)
    system_prompt = build_system_prompt()

    results = []
    total = len(matched_posts)
    for i, post in enumerate(matched_posts, start=1):
        print(f"Analyzing post {i}/{total}: {post.get('title', '')[:60]!r}")
        analysis = analyze_post(client, post, system_prompt)
        result = dict(post)
        result["analysis"] = analysis
        results.append(result)
    return results


if __name__ == "__main__":
    with open(OUTPUT_DIR / "matched_posts.json", encoding="utf-8") as f:
        matched_posts = json.load(f)
    results = run_analysis(matched_posts)
    out_path = OUTPUT_DIR / "analyzed_posts.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    print(f"Saved {len(results)} analyzed posts to {out_path}")
