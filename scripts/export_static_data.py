"""Exports output/analyzed_posts.json (+ credit/raw counts) into web/data.js
for the static Vercel dashboard. Re-run this after every `python main.py` pass
so the deployed site reflects the latest pipeline run.

Usage: python scripts/export_static_data.py
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = ROOT / "output"
WEB_DIR = ROOT / "web"


def load_json(path, default):
    if not path.exists():
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main():
    analyzed = load_json(OUTPUT_DIR / "analyzed_posts.json", [])
    raw = load_json(OUTPUT_DIR / "raw_posts.json", [])

    credit_log_path = OUTPUT_DIR / "credit_log.txt"
    credit_reads = 0
    if credit_log_path.exists():
        with open(credit_log_path, encoding="utf-8") as f:
            credit_reads = len([l for l in f if l.strip()])

    payload = {
        "posts": analyzed,
        "posts_fetched": len(raw),
        "credits_used": credit_reads,
        "credits_cost": round(credit_reads * 0.002, 3),
    }

    WEB_DIR.mkdir(exist_ok=True)
    out_path = WEB_DIR / "data.js"
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("window.DASHBOARD_DATA = ")
        json.dump(payload, f, ensure_ascii=False)
        f.write(";\n")

    print(f"Exported {len(analyzed)} analyzed posts to {out_path}")


if __name__ == "__main__":
    main()
