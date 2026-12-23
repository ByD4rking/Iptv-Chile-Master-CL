#!/usr/bin/env python3
"""Probe public HLS candidates; test media tracks/decoding without promoting or exporting."""
from __future__ import annotations
import argparse, json, os, subprocess, sys
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from generator import probe_hls_playback

def media_decode_probe(url: str) -> dict:
    """Use ffprobe/ffmpeg to verify that real audio/video packets decode."""
    try:
        p = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name",
             "-of", "json", url],
            capture_output=True, text=True, timeout=25
        )
        if p.returncode:
            return {"status": "failed", "detail": (p.stderr or "ffprobe_failed")[-500:]}
        streams = json.loads(p.stdout or "{}").get("streams", [])
        types = sorted({s.get("codec_type") for s in streams if s.get("codec_type")})
        if not {"video", "audio"}.issubset(set(types)):
            return {"status": "failed", "detail": "missing_audio_or_video_track", "tracks": types}
        d = subprocess.run(
            ["ffmpeg", "-nostdin", "-v", "error", "-rw_timeout", "15000000",
             "-i", url, "-t", "30", "-map", "0:v:0", "-map", "0:a:0",
             "-f", "null", "-"],
            capture_output=True, text=True, timeout=65
        )
        if d.returncode:
            return {"status": "failed", "detail": (d.stderr or "decode_failed")[-700:], "tracks": types}
        return {"status": "passed", "detail": "audio_video_tracks_decoded_30s", "tracks": types}
    except subprocess.TimeoutExpired:
        return {"status": "failed", "detail": "media_probe_timeout"}
    except Exception as exc:
        return {"status": "failed", "detail": f"{type(exc).__name__}:{exc}"}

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
        media = media_decode_probe(config["url"]) if ok else {"status": "not_run", "detail": "HLS probe failed"}
        results.append({
            "candidate": config["name"], "country": config.get("country"),
            "url": config["url"], "source_url": config.get("source_url"),
            "checked_at": datetime.now(timezone.utc).isoformat(),
            "technical_probe": "passed" if ok else "failed", "detail": detail,
            "media_decode_probe": media,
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
        lines = ["## FAST candidate media validation", "", f"- Candidates: {len(results)}", ""]
        for item in results:
            media = item["media_decode_probe"]
            lines.append(f"- **{item['candidate']}** ({item['country']}): HLS={item['technical_probe']}; A/V decode={media['status']} ({media['detail']}); authorization={item['authorization']}")
        lines += ["", "A successful decode verifies technical audio/video decoding only; it does not prove redistribution rights or real-world player compatibility.", "M3U export remains blocked until redistribution rights are documented."]
        Path(os.environ["GITHUB_STEP_SUMMARY"]).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0 if results and all(x["technical_probe"] == "passed" and x["media_decode_probe"]["status"] == "passed" for x in results) else 1

if __name__ == "__main__":
    raise SystemExit(main())
