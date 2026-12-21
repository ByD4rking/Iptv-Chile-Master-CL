#!/usr/bin/env python3
"""Probe one explicitly selected public HLS candidate; never promotes catalog status."""
from __future__ import annotations
import argparse, json, os, sys
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from generator import probe_hls_playback

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="generador-fast/probes/official_candidate.json")
    parser.add_argument("--report", default="generador-fast/probes/probe-report.json")
    args = parser.parse_args()
    config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    ok, detail = probe_hls_playback(config["url"])
    result = {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "candidate": config["name"],
        "country": config.get("country"),
        "url": config["url"],
        "technical_probe": "passed" if ok else "failed",
        "detail": detail,
        "authorization": config.get("authorization", "unknown"),
        "catalog_promotion": "not_performed",
        "m3u_export": "blocked_until_authorization_is_documented",
    }
    report = Path(args.report)
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        Path(os.environ["GITHUB_STEP_SUMMARY"]).write_text(
            "## HLS candidate probe\n\n"
            f"- Candidate: {result['candidate']}\n"
            f"- Technical probe: **{result['technical_probe']}**\n"
            f"- Detail: {detail}\n"
            f"- Authorization: **{result['authorization']}**\n"
            "- M3U export: blocked until redistribution rights are documented.\n",
            encoding="utf-8",
        )
    return 0 if ok else 1

if __name__ == "__main__":
    raise SystemExit(main())
