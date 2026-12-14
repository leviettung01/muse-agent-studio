import json
import pathlib
import re
import shutil
import subprocess
import sys
import urllib.request

ROOT = pathlib.Path(r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio")
sys.path.insert(0, str(ROOT))

OUT_DIR = pathlib.Path(
    r"C:\Users\ADMIN\.gemini\antigravity\brain\0c8e1d65-8ee5-4405-ab6d-8fc80b01508a\scratch\b51_top3_research"
)
LOCAL_SCRATCH = ROOT / "scratch"

TOP3_IDS = [
    (1, "7716434826735127829"),
    (2, "7698391843460992277"),
    (3, "7678367242085616897"),
]


def parse_webvtt(vtt_text: str) -> list[dict]:
    lines = vtt_text.splitlines()
    entries = []
    i = 0
    ts_pat = re.compile(r"(\d{2}:\d{2}:\d{2}\.\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2}\.\d{3})")
    while i < len(lines):
        m = ts_pat.search(lines[i])
        if m:
            start, end = m.group(1), m.group(2)
            i += 1
            txt_lines = []
            while i < len(lines) and lines[i].strip() != "":
                txt_lines.append(re.sub(r"<[^>]+>", "", lines[i].strip()))
                i += 1
            txt = " ".join(t for t in txt_lines if t).strip()
            if txt:
                entries.append({"start": start, "end": end, "text": txt})
        else:
            i += 1
    return entries


def fetch_cla_captions(raw_aweme: dict) -> dict:
    vid = raw_aweme.get("video") or {}
    cla = vid.get("cla_info") or {}
    cap_infos = cla.get("caption_infos") or []
    result = {"has_original_audio": cla.get("has_original_audio"), "captions": []}
    for ci in cap_infos:
        if not isinstance(ci, dict):
            continue
        lang = ci.get("lang") or ci.get("language_code") or ""
        urls = ci.get("url_list") or ([ci.get("url")] if ci.get("url") else [])
        vtt_text = ""
        used_url = ""
        for u in urls:
            if not u:
                continue
            try:
                req = urllib.request.Request(
                    u,
                    headers={"User-Agent": "Mozilla/5.0", "Referer": "https://www.tiktok.com/"},
                )
                with urllib.request.urlopen(req, timeout=20) as r:
                    vtt_text = r.read().decode("utf-8", errors="replace")
                used_url = u
                if vtt_text:
                    break
            except Exception as e:
                print(f"  caption fetch failed ({lang}): {e}")
        parsed = parse_webvtt(vtt_text) if vtt_text else []
        full_text = " ".join(e["text"] for e in parsed)
        result["captions"].append({
            "lang": lang,
            "caption_type": ci.get("caption_type"),
            "is_auto_generated": ci.get("is_auto_generated"),
            "url": used_url,
            "segments": parsed,
            "full_text": full_text,
            "raw_vtt": vtt_text,
        })
    return result


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    cands = json.loads((LOCAL_SCRATCH / "b51_candidates_full.json").read_text(encoding="utf-8"))
    by_id = {str(c["aweme_id"]): c for c in cands}

    top3_data = []
    for rank, aid in TOP3_IDS:
        c = by_id[aid]
        src_mp4 = OUT_DIR / f"_cand{rank}_{aid}.mp4"
        src_sheet = OUT_DIR / f"_sheet_cand{rank}_{aid}.jpg"
        dst_mp4 = OUT_DIR / f"top{rank}.mp4"
        dst_sheet = OUT_DIR / f"sheet_top{rank}.jpg"
        dst_wav = OUT_DIR / f"top{rank}.wav"

        if src_mp4.exists():
            shutil.copy2(src_mp4, dst_mp4)
        if src_sheet.exists():
            shutil.copy2(src_sheet, dst_sheet)

        subprocess.run(
            ["ffmpeg", "-y", "-i", str(dst_mp4), "-vn", "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1", str(dst_wav)],
            capture_output=True, text=True, check=True,
        )

        cla_res = fetch_cla_captions(c["raw_aweme"])
        print(f"\n=== TOP {rank}: {aid} ({c['author_handle']}, {c['play_count']:,} views, {c['duration_s']}s) ===")
        for cap in cla_res["captions"]:
            print(f"  [CLA {cap['lang']}] {cap['full_text']}")
            if cap["segments"]:
                for seg in cap["segments"]:
                    print(f"    {seg['start']} -> {seg['end']}: {seg['text']}")

        top3_data.append({
            "rank": rank,
            "aweme_id": aid,
            "creator_handle": c["author_handle"],
            "creator_nickname": c["author_nickname"],
            "play_count": c["play_count"],
            "digg_count": c["digg_count"],
            "comment_count": c["comment_count"],
            "share_count": c["share_count"],
            "duration_s": c["duration_s"],
            "desc": c["desc"],
            "anchor_product_ids": c["anchor_product_ids"],
            "anchor_titles": c["anchor_titles"],
            "mp4_path": str(dst_mp4),
            "wav_path": str(dst_wav),
            "sheet_path": str(dst_sheet),
            "cla_captions": cla_res,
        })

    (OUT_DIR / "top3_cla_raw.json").write_text(json.dumps(top3_data, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
