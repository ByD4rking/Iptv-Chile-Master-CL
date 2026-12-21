#!/usr/bin/env python3
"""Batch-probe public HLS candidates; never promotes catalog status or exports M3U."""
from __future__ import annotations
import argparse, json, os, sys
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from generator import probe_hls_playback

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="generador-fast/probes/official_candidates.json")
    parser.add_argument("--report", default="generador-fast/probes/probe-report.json")
    args = parser.parse_args()
    data = json.loads(Path(args.config).read_text(encoding="utf-8"))
    candidates = data.get("candidates", [data]) if isinstance(data, dict) else data
    results = []
    for config in candidates:
        ok, detail = probe_hls_playback(config["url"])
        results.append({
            "candidate": config["name"], "country": config.get("country"),
            "url": config["url"], "source_url": config.get("source_url"),
            "checked_at": datetime.now(timezone.utc).isoformat(),
            "technical_probe": "passed" if ok else "failed", "detail": detail,
            "authorization": config.get("authorization", "unknown"),
            "catalog_promotion": "not_performed",
            "m3u_export": "blocked_until_authorization_is_documented"
        })
    report = {"checked_at": datetime.now(timezone.utc).isoformat(),
              "candidate_count": len(results), "results": results}
    path = Path(args.report)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        lines = ["## HLS candidate batch probe", "", f"- Candidates: {len(results)}", ""]
        for item in results:
            lines.append(f"- **{item['candidate']}** ({item['country']}): {item['technical_probe']} — {item['detail']}; authorization: {item['authorization']}")
        lines += ["", "M3U export remains blocked until redistribution rights are documented."]
        Path(os.environ["GITHUB_STEP_SUMMARY"]).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0 if results and all(x["technical_probe"] == "passed" for x in results) else 1

if __name__ == "__main__":
    raise SystemExit(main())
