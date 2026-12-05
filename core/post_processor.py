import json
import os
import pathlib
import re
import shutil
import subprocess
import tempfile
from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .config import detect_gpu_encoder, find_ffmpeg, find_ffprobe, load_settings, push_log
from .template_registry import REGISTRY

POWER_KEYWORDS = {
    "XƯỞNG", "GIỎ", "HÀNG", "MIỄN", "PHÍ", "SHIP", "SỐC", "NGAY", "COMBO",
    "TẶNG", "GIẢM", "TRỢ", "GIÁ", "CHÍNH", "HÃNG", "SIÊU", "PHẨM", "RẺ", "DEAL",
}


def probe_video(path: str | pathlib.Path) -> dict[str, Any]:
    ffp = find_ffprobe()
    cmd = [ffp, "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", str(path)]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
    if r.returncode != 0:
        raise RuntimeError(f"ffprobe thất bại cho {path}: {r.stderr[:200]}")
    data = json.loads(r.stdout or "{}")
    v_stream = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)
    if not v_stream:
        raise RuntimeError(f"Tệp không có stream video hợp lệ: {path}")
    dur = float((data.get("format") or {}).get("duration") or v_stream.get("duration") or 0.0)
    w = int(v_stream.get("width") or 0)
    h = int(v_stream.get("height") or 0)
    return {
        "duration": dur,
        "width": w,
        "height": h,
        "has_audio": a_stream is not None,
        "codec": v_stream.get("codec_name", ""),
        "size_bytes": pathlib.Path(path).stat().st_size,
    }


def extract_end_frame(video_path: str | pathlib.Path, out_png: str | pathlib.Path) -> str:
    ff = find_ffmpeg()
    dst = pathlib.Path(out_png)
    dst.parent.mkdir(parents=True, exist_ok=True)
    cmd = [ff, "-y", "-hide_banner", "-loglevel", "error", "-sseof", "-0.08", "-i", str(video_path), "-frames:v", "1", str(dst)]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
    if r.returncode != 0 or not dst.is_file():
        raise RuntimeError(f"Không trích xuất được khung cuối từ {video_path}: {r.stderr[:200]}")
    return str(dst)


def _hex_to_ass_color(hex_rgb: str, alpha_pct: float = 0.0) -> str:
    h = (hex_rgb or "#FFFFFF").strip().lstrip("#")
    if len(h) != 6:
        h = "FFFFFF"
    r, g, b = h[0:2], h[2:4], h[4:6]
    # ASS alpha: 00 opaque -> FF transparent
    a_val = max(0, min(255, int(round((alpha_pct / 100.0) * 255))))
    return f"&H{a_val:02X}{b}{g}{r}".upper()


def _fmt_ass_ts(sec: float) -> str:
    cs_total = max(0, int(round(sec * 100)))
    h = cs_total // 360000
    cs_total %= 360000
    m = cs_total // 6000
    cs_total %= 6000
    s = cs_total // 100
    cs = cs_total % 100
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _fmt_srt_ts(sec: float) -> str:
    ms_total = max(0, int(round(sec * 1000)))
    h = ms_total // 3600000
    ms_total %= 3600000
    m = ms_total // 60000
    ms_total %= 60000
    s = ms_total // 1000
    ms = ms_total % 1000
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _escape_ffmpeg_path(p: str) -> str:
    return p.replace("\\", "/").replace(":", "\\:").replace("'", "\\'")


def _format_karaoke_text(text: str, dur: float, anim: str, fade_in: int, fade_out: int, hi_ass: str) -> str:
    clean = re.sub(r"\[[0-9.\-s]+\]", "", text).strip()
    if not clean:
        return ""
    words = clean.split()
    total_cs = max(10, int(round(dur * 100)))
    if anim == "karaoke_word":
        tot_len = sum(max(1, len(w)) for w in words)
        parts = [f"{{\\k{max(5, int(round(total_cs * max(1, len(w)) / tot_len)))}}}{w}" for w in words]
        return f"{{\\fad({fade_in},{fade_out})}}" + " ".join(parts)
    if anim == "karaoke_smooth":
        tot_len = sum(max(1, len(w)) for w in words)
        parts = [f"{{\\kf{max(5, int(round(total_cs * max(1, len(w)) / tot_len)))}}}{w}" for w in words]
        return f"{{\\fad({fade_in},{fade_out})}}" + " ".join(parts)
    if anim == "pop_karaoke":
        tot_len = sum(max(1, len(w)) for w in words)
        parts = [f"{{\\kf{max(5, int(round(total_cs * max(1, len(w)) / tot_len)))}}}{w}" for w in words]
        return f"{{\\fad({fade_in},{fade_out})\\fscx112\\fscy112\\t(0,150,\\fscx100\\fscy100)}}" + " ".join(parts)
    if anim == "glow_neon":
        tot_len = sum(max(1, len(w)) for w in words)
        parts = [f"{{\\kf{max(5, int(round(total_cs * max(1, len(w)) / tot_len)))}}}{w}" for w in words]
        return f"{{\\fad({fade_in},{fade_out})\\blur1.6}}" + " ".join(parts)
    if anim == "keyword_highlight":
        out_w = []
        for w in words:
            bare = re.sub(r"[^\wÀ-ỹ]", "", w).upper()
            if bare in POWER_KEYWORDS or re.search(r"\d", w):
                out_w.append(f"{{\\c{hi_ass}\\fscx110\\fscy110}}{w}{{\\r}}")
            else:
                out_w.append(w)
        return f"{{\\fad({fade_in},{fade_out})}}" + " ".join(out_w)
    if anim == "dual_line_split" and len(words) >= 4:
        mid = len(words) // 2
        return f"{{\\fad({fade_in},{fade_out})}}{' '.join(words[:mid])}\\N{{\\c{hi_ass}}}{' '.join(words[mid:])}"
    return f"{{\\fad({fade_in},{fade_out})}}{clean}"


def build_ass_and_srt(
    scene_durations: list[float],
    scenes: list[dict[str, Any]],
    sub_template_id: str,
    width: int,
    height: int,
    ass_out: pathlib.Path,
    srt_out: pathlib.Path | None = None,
    health_disclaimer: dict[str, Any] | None = None,
) -> list[tuple[float, float, str]]:
    raw_preset = REGISTRY.get_subtitle_preset(sub_template_id) or REGISTRY.get_subtitle_preset("SUB-001") or {}
    preset = {**raw_preset, **(raw_preset.get("settings") or {})}
    font_name = str(preset.get("font_family") or preset.get("font_name") or "Arial")
    if font_name.lower() == "dejavu sans":
        font_name = "Arial"
    font_size = int(round(float(preset.get("font_size") or 48) * (1.0 if height >= width else 0.90)))
    bold = -1 if preset.get("bold", True) else 0
    uppercase = bool(preset.get("uppercase", True))
    prim_hex = preset.get("primary_color") or "#FFFFFF"
    sec_hex = preset.get("secondary_color") or "#FFE066"
    out_hex = preset.get("outline_color") or "#000000"
    back_hex = preset.get("back_color") or preset.get("box_bg_color") or "#000000"
    back_opacity = float(preset.get("box_bg_opacity", preset.get("back_opacity", preset.get("box_opacity", 0))))
    border_style = int(preset.get("border_style") or 1)
    outline_w = float(preset.get("outline_width", preset.get("outline", 3.0)))
    shadow_d = float(preset.get("shadow_depth", preset.get("shadow", 0.0)))
    alignment = int(preset.get("alignment") or 2)
    margin_h = int(preset.get("margin_h") or 36)
    margin_v = int(preset.get("margin_v") or (225 if height >= width else 80))
    fade_in = int(preset.get("fade_in_ms") or 150)
    fade_out = int(preset.get("fade_out_ms") or 150)
    anim = str(preset.get("animation_style") or "karaoke_word")

    # Note: in ASS karaoke \k, SecondaryColour is un-sung and PrimaryColour is sung,
    # OR keep Primary=White & Secondary=Highlight cleanly for \k fill.
    prim_ass = _hex_to_ass_color(sec_hex if anim in ("karaoke_word", "karaoke_smooth", "pop_karaoke", "glow_neon") else prim_hex, 0)
    sec_ass = _hex_to_ass_color(prim_hex, 0)
    hi_ass = _hex_to_ass_color(sec_hex, 0)
    out_ass = _hex_to_ass_color(out_hex if border_style == 1 else back_hex, 0 if border_style == 1 else (100 - max(20, back_opacity)))
    back_ass = _hex_to_ass_color(back_hex, 100 - back_opacity if back_opacity > 0 else 75)

    lines = [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {width}",
        f"PlayResY: {height}",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Default,{font_name},{font_size},{prim_ass},{sec_ass},{out_ass},{back_ass},{bold},0,0,0,100,100,0,0,{border_style},{outline_w:.1f},{shadow_d:.1f},{alignment},{margin_h},{margin_h},{margin_v},1",
        f"Style: HealthDisc,Arial,28,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,2.6,0,2,36,36,46,1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]

    total_dur = sum(scene_durations)
    if health_disclaimer and health_disclaimer.get("enabled") and health_disclaimer.get("text"):
        dtxt = str(health_disclaimer["text"]).replace("\n", "\\N")
        lines.append(f"Dialogue: 1,{_fmt_ass_ts(0.0)},{_fmt_ass_ts(total_dur)},HealthDisc,,0,0,0,,{dtxt}")

    cues: list[tuple[float, float, str]] = []
    t_cursor = 0.0
    for idx, dur in enumerate(scene_durations):
        sc = scenes[idx] if idx < len(scenes) else {}
        phrases = sc.get("subtitle_phrases") or []
        if not phrases and sc.get("voice_text"):
            chunks = [c.strip() for c in re.split(r"[.,!?;]+", str(sc["voice_text"])) if c.strip()]
            phrases = [[c, max(1, len(c.split()))] for c in chunks]
        if phrases:
            norm_p = []
            for item in phrases:
                if isinstance(item, (list, tuple)) and len(item) >= 2:
                    norm_p.append((str(item[0]).strip(), max(1, int(item[1]))))
                elif isinstance(item, str) and item.strip():
                    norm_p.append((item.strip(), max(1, len(item.split()))))
            tot_w = sum(w for _, w in norm_p) or 1
            usable = max(0.6, dur - 0.20)
            cur = t_cursor + 0.08
            for txt, w in norm_p:
                seg = usable * (w / tot_w)
                t0 = cur
                t1 = min(t_cursor + dur - 0.05, cur + max(0.4, seg - 0.02))
                disp = txt.upper() if uppercase else txt
                formatted = _format_karaoke_text(disp, max(0.3, t1 - t0), anim, fade_in, fade_out, hi_ass)
                lines.append(f"Dialogue: 0,{_fmt_ass_ts(t0)},{_fmt_ass_ts(t1)},Default,,0,0,0,,{formatted}")
                cues.append((t0, t1, txt))
                cur += seg
        t_cursor += dur

    ass_out.write_text("\n".join(lines) + "\n", encoding="utf-8-sig")
    if srt_out is not None:
        srt_blocks = [f"{i}\n{_fmt_srt_ts(t0)} --> {_fmt_srt_ts(t1)}\n{txt}\n" for i, (t0, t1, txt) in enumerate(cues, 1)]
        srt_out.write_text("\n".join(srt_blocks), encoding="utf-8")
    return cues


def render_comment_card_png(cfg: dict[str, Any], out_png: pathlib.Path) -> pathlib.Path:
    """Render Postfully-style TikTok comment reply bubble at 4x supersampling."""
    ss = 4
    dark = "dark" in str(cfg.get("style", "")).lower()
    bg_col = (22, 24, 35, 255) if dark else (255, 255, 255, 255)
    hdr_col = (162, 166, 174, 255) if dark else (105, 108, 114, 255)
    txt_col = (255, 255, 255, 255) if dark else (18, 20, 29, 255)

    username = str(cfg.get("username") or "khach_hang").strip()
    body = str(cfg.get("text") or "Sản phẩm này dùng có tốt không ạ?").strip()
    header = f"Trả lời bình luận của {username}"

    win_fonts = pathlib.Path(r"C:\Windows\Fonts")
    f_hdr_p = win_fonts / "segoeui.ttf"
    f_body_p = win_fonts / "segoeuib.ttf"
    f_hdr = ImageFont.truetype(str(f_hdr_p if f_hdr_p.is_file() else "arial.ttf"), 22 * ss) if f_hdr_p.is_file() else ImageFont.load_default()
    f_body = ImageFont.truetype(str(f_body_p if f_body_p.is_file() else "arialbd.ttf"), 32 * ss) if f_body_p.is_file() else ImageFont.load_default()

    card_w = 720 * ss
    pad_x = 26 * ss
    av_sz = 68 * ss
    text_x = pad_x + av_sz + 18 * ss
    max_tw = card_w - text_x - pad_x

    dummy = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    words = body.split()
    wrapped, cur = [], ""
    for w in words:
        cand = (cur + " " + w).strip()
        if dummy.textlength(cand, font=f_body) <= max_tw:
            cur = cand
        else:
            if cur:
                wrapped.append(cur)
            cur = w
    if cur:
        wrapped.append(cur)

    line_h = 44 * ss
    body_h = max(1, len(wrapped)) * line_h
    bubble_h = max(av_sz + 40 * ss, 62 * ss + body_h + 26 * ss)
    tail_h = 30 * ss
    margin = 20 * ss

    full_w = card_w + 2 * margin
    full_h = bubble_h + tail_h + 2 * margin
    canvas = Image.new("RGBA", (full_w, full_h), (0, 0, 0, 0))

    # Drop shadow
    sh = Image.new("RGBA", (full_w, full_h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    sd.rounded_rectangle([margin, margin + 6 * ss, margin + card_w, margin + bubble_h + 6 * ss], radius=22 * ss, fill=(0, 0, 0, 62))
    sh = sh.filter(ImageFilter.GaussianBlur(radius=10 * ss))
    canvas.alpha_composite(sh)

    # Bubble + bottom-left tail
    d = ImageDraw.Draw(canvas)
    x0, y0, x1, y1 = margin, margin, margin + card_w, margin + bubble_h
    d.rounded_rectangle([x0, y0, x1, y1], radius=22 * ss, fill=bg_col)
    d.polygon([(x0, y1 - 24 * ss), (x0, y1 + tail_h), (x0 + 36 * ss, y1)], fill=bg_col)

    # Circular avatar silhouette
    ax, ay = x0 + pad_x, y0 + 24 * ss
    d.ellipse([ax, ay, ax + av_sz, ay + av_sz], fill=(204, 214, 221, 255))
    d.ellipse([ax + 20 * ss, ay + 14 * ss, ax + 48 * ss, ay + 42 * ss], fill=(101, 119, 134, 255))
    d.pieslice([ax + 10 * ss, ay + 42 * ss, ax + 58 * ss, ay + 82 * ss], 180, 360, fill=(101, 119, 134, 255))

    # Texts
    d.text((x0 + text_x, y0 + 22 * ss), header, font=f_hdr, fill=hdr_col)
    for i, ln in enumerate(wrapped):
        d.text((x0 + text_x, y0 + 56 * ss + i * line_h), ln, font=f_body, fill=txt_col)

    final_im = canvas.resize((full_w // ss, full_h // ss), Image.Resampling.LANCZOS)
    final_im.save(str(out_png), format="PNG")
    return out_png


def _compute_overlay_schedule(layout: str, scene_durations: list[float], n_ov: int, box_size_override: int | None = None, start_override: float | None = None, end_override: float | None = None) -> tuple[int, str, list[tuple[float, float]]]:
    total = sum(scene_durations)
    s1 = scene_durations[0] if scene_durations else 0.0
    if layout == "top_left_compact":
        box = int(box_size_override or 310)
        xy = "28:34"
        t_start = s1 if len(scene_durations) >= 2 else 0.0
        t_end = total
    elif layout == "top_right_compact":
        box = int(box_size_override or 310)
        xy = "W-w-28:34"
        ov_win = min(20.0, max(total - s1, total * 0.66))
        t_start = max(0.0, total - ov_win)
        t_end = total
    elif layout == "cta_white_card":
        box = int(box_size_override or 260)
        xy = "42:120"
        cta_dur = min(6.0, max(2.8, total * 0.36))
        t_start = max(0.4, total - cta_dur - 0.15)
        t_end = total - 0.10
    elif layout == "health_center_showcase" and len(scene_durations) >= 3:
        box = int(box_size_override or 800)
        xy = "(W-w)/2:835"
        t_start = s1 + scene_durations[1] * 0.35
        t_end = sum(scene_durations[:-1])
        if t_end - t_start <= 2.5:
            t_start, t_end = s1, total * 0.82
    else:  # default top_left
        box = int(box_size_override or 390)
        xy = "30:30"
        ov_win = min(20.0, max(total - s1, total * 0.66))
        t_start = max(0.0, total - ov_win)
        t_end = total

    if start_override is not None:
        t_start = max(0.0, float(start_override))
    if end_override is not None:
        t_end = min(total, float(end_override))
    if t_end <= t_start + 0.3:
        t_start, t_end = 0.0, total

    step = (t_end - t_start) / max(1, n_ov)
    marks = [(round(t_start + i * step, 2), round(t_start + (i + 1) * step, 2)) for i in range(n_ov)]
    return box, xy, marks


def render_final_video(
    scene_paths: list[str],
    scenes_meta: list[dict[str, Any]],
    post_cfg: dict[str, Any],
    output_mp4: pathlib.Path,
    output_srt: pathlib.Path | None = None,
) -> dict[str, Any]:
    """
    Single-pass FFmpeg assembler:
    normalize + 1080p upscale + concat filter + corner product slideshow (5 layouts)
    + optional Postfully comment card + ASS karaoke subtitles (16 presets) + health disclaimer
    + loudnorm -16 LUFS + optional BGM/external voiceover + GPU auto-encode (with CPU fallback).
    """
    if not scene_paths:
        raise ValueError("Danh sách clip phân cảnh trống.")
    for sp in scene_paths:
        if not pathlib.Path(sp).is_file():
            raise FileNotFoundError(f"Thiếu tệp phân cảnh: {sp}")

    res_str = str(post_cfg.get("target_resolution") or "1080x1920").lower()
    m_res = re.match(r"(\d+)\s*[x×]\s*(\d+)", res_str)
    W, H = (int(m_res.group(1)), int(m_res.group(2))) if m_res else (1080, 1920)
    fps = int(post_cfg.get("fps") or 30)

    probes = [probe_video(p) for p in scene_paths]
    speed = min(1.5, max(0.8, float(post_cfg.get("playback_speed") or 1.0)))
    use_speed = abs(speed - 1.0) > 0.01
    scene_durs = [max(1.0, p["duration"] / speed) for p in probes]
    total_dur = sum(scene_durs)

    work_dir = pathlib.Path(tempfile.mkdtemp(prefix="muse_ff_"))
    try:
        ff = find_ffmpeg()
        inputs: list[str] = []
        fparts: list[str] = []

        # 1. Scene inputs + normalize + optional pitch-preserving tempo polish + upscale to target 1080p
        v_spd = f"setpts=PTS/{speed:.4f}," if use_speed else ""
        a_spd = f",atempo={speed:.4f}" if use_speed else ""
        for idx, (sp, pr) in enumerate(zip(scene_paths, probes)):
            inputs.extend(["-i", str(sp)])
            fparts.append(
                f"[{idx}:v]scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,"
                f"crop={W}:{H},setsar=1,{v_spd}fps={fps},format=yuv420p[v{idx}]"
            )
            if pr["has_audio"]:
                fparts.append(
                    f"[{idx}:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,"
                    f"atrim=0:{pr['duration']:.3f},asetpts=PTS-STARTPTS{a_spd}[a{idx}]"
                )
            else:
                fparts.append(
                    f"anullsrc=channel_layout=stereo:sample_rate=44100,"
                    f"atrim=0:{(pr['duration'] / speed):.3f},asetpts=PTS-STARTPTS[a{idx}]"
                )

        n_sc = len(scene_paths)
        if n_sc > 1:
            v_in = "".join(f"[v{i}]" for i in range(n_sc))
            a_in = "".join(f"[a{i}]" for i in range(n_sc))
            fparts.append(f"{v_in}concat=n={n_sc}:v=1:a=0[vcat]")
            fparts.append(f"{a_in}concat=n={n_sc}:v=0:a=1[acat]")
            v_cur, a_cur = "vcat", "acat"
        else:
            v_cur, a_cur = "v0", "a0"

        next_in = n_sc

        # 2. Corner Product Slideshow Overlay (up to 5 real product images)
        ov_cfg = post_cfg.get("product_slide_overlay") or {}
        ov_layout = str(ov_cfg.get("layout") or "top_left")
        ov_imgs = [p for p in (ov_cfg.get("images") or []) if isinstance(p, str) and pathlib.Path(p).is_file()][:5]
        if ov_cfg.get("enabled", True) and ov_layout != "none" and ov_imgs:
            box, xy, marks = _compute_overlay_schedule(
                ov_layout,
                scene_durs,
                len(ov_imgs),
                ov_cfg.get("box_size"),
                ov_cfg.get("start_sec"),
                ov_cfg.get("end_sec"),
            )
            border_pad = 12 if ov_layout in ("cta_white_card", "top_left", "top_left_compact", "top_right_compact") else 0
            for j, img_p in enumerate(ov_imgs):
                inputs.extend(["-loop", "1", "-t", f"{total_dur:.2f}", "-i", img_p])
                t_s, t_e = marks[j]
                fade_d = min(0.25, max(0.05, (t_e - t_s) / 6.0))
                if border_pad:
                    pad_c = "white@0.94"
                    fparts.append(
                        f"[{next_in}:v]scale={box}:{box}:force_original_aspect_ratio=decrease,"
                        f"pad={box + border_pad}:{box + border_pad}:(ow-iw)/2:(oh-ih)/2:color={pad_c},"
                        f"format=rgba,fade=t=in:st={t_s:.2f}:d={fade_d:.2f}:alpha=1,"
                        f"fade=t=out:st={max(t_s, t_e - fade_d):.2f}:d={fade_d:.2f}:alpha=1[ov{j}]"
                    )
                else:
                    fparts.append(
                        f"[{next_in}:v]scale={box}:{box}:force_original_aspect_ratio=decrease,"
                        f"pad={box}:{box}:(ow-iw)/2:(oh-ih)/2:color=black@0.0,format=rgba[ov{j}]"
                    )
                fparts.append(
                    f"[{v_cur}][ov{j}]overlay={xy}:eof_action=repeat:enable='between(t,{t_s:.2f},{t_e:.2f})'[vm{j}]"
                )
                v_cur = f"vm{j}"
                next_in += 1

        # 3. TikTok Postfully Comment Card Overlay
        cmt_cfg = post_cfg.get("comment_card") or {}
        if cmt_cfg.get("enabled"):
            cmt_png = work_dir / "comment_card.png"
            render_comment_card_png(cmt_cfg, cmt_png)
            inputs.extend(["-loop", "1", "-t", f"{total_dur:.2f}", "-i", str(cmt_png)])
            cx = str(cmt_cfg.get("pos_x") or "48")
            if cx == "center":
                cx = "(W-w)/2"
            cy = str(cmt_cfg.get("pos_y") or 840)
            cs = float(cmt_cfg.get("start_sec") or 0.0)
            ce = float(cmt_cfg.get("end_sec") or min(4.9, total_dur))
            fparts.append(f"[{next_in}:v]scale='min(820,iw)':-1,format=rgba[vcmt]")
            fparts.append(f"[{v_cur}][vcmt]overlay={cx}:{cy}:eof_action=repeat:enable='between(t,{cs:.2f},{ce:.2f})'[vcmt_out]")
            v_cur = "vcmt_out"
            next_in += 1

        # 4. ASS Karaoke Subtitles + Optional Health Disclaimer Layer 1
        sub_cfg = post_cfg.get("subtitle") or {}
        disc_cfg = post_cfg.get("health_disclaimer") or {}
        if sub_cfg.get("enabled", True) or disc_cfg.get("enabled"):
            ass_p = work_dir / "subs.ass"
            build_ass_and_srt(
                scene_durs,
                scenes_meta if sub_cfg.get("enabled", True) else [],
                str(sub_cfg.get("template_id") or "SUB-001"),
                W,
                H,
                ass_p,
                srt_out=output_srt,
                health_disclaimer=disc_cfg if disc_cfg.get("enabled") else None,
            )
            fparts.append(f"[{v_cur}]ass='{_escape_ffmpeg_path(str(ass_p))}'[vsub]")
            v_cur = "vsub"

        # 5. Audio: optional external voiceover, optional BGM, loudnorm -16 LUFS
        ext_vo = str(post_cfg.get("external_voice_path") or "")
        if ext_vo and pathlib.Path(ext_vo).is_file():
            inputs.extend(["-i", ext_vo])
            fparts.append(
                f"[{next_in}:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,"
                f"apad=whole_dur={total_dur:.3f},atrim=0:{total_dur:.3f}[aext]"
            )
            fparts.append(f"[{a_cur}]volume=0.18[aorig_low]")
            fparts.append(f"[aext][aorig_low]amix=inputs=2:duration=first:normalize=0[avo_mix]")
            a_cur = "avo_mix"
            next_in += 1

        bgm_cfg = post_cfg.get("bgm") or {}
        bgm_file = str(bgm_cfg.get("file") or "")
        if bgm_cfg.get("enabled") and bgm_file and pathlib.Path(bgm_file).is_file():
            inputs.extend(["-stream_loop", "-1", "-i", bgm_file])
            bvol = float(bgm_cfg.get("volume") or 0.18)
            fparts.append(
                f"[{next_in}:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,"
                f"atrim=0:{total_dur:.3f},afade=t=out:st={max(0.0, total_dur - 1.2):.2f}:d=1.2,volume={bvol:.2f}[abgm]"
            )
            fparts.append(f"[{a_cur}][abgm]amix=inputs=2:duration=first:normalize=0[abgm_mix]")
            a_cur = "abgm_mix"
            next_in += 1

        if post_cfg.get("audio_loudnorm", True):
            fparts.append(f"[{a_cur}]loudnorm=I=-16:TP=-1.5:LRA=11[aout]")
            a_cur = "aout"

        output_mp4.parent.mkdir(parents=True, exist_ok=True)
        tmp_out = output_mp4.with_suffix(".rendering.mp4")

        st = load_settings()
        req_enc = str(post_cfg.get("encoder") or st.get("video_encoder") or "auto")
        chosen_enc = detect_gpu_encoder() if req_enc == "auto" else req_enc

        def _build_enc_args(enc: str) -> list[str]:
            if enc == "h264_nvenc":
                return ["-c:v", "h264_nvenc", "-preset", "p4", "-cq", "20", "-pix_fmt", "yuv420p"]
            if enc == "h264_amf":
                return ["-c:v", "h264_amf", "-usage", "high_quality", "-quality", "quality", "-b:v", "12M", "-pix_fmt", "yuv420p"]
            if enc == "h264_qsv":
                return ["-c:v", "h264_qsv", "-global_quality", "20", "-pix_fmt", "yuv420p"]
            return ["-c:v", "libx264", "-preset", "fast", "-crf", "19", "-pix_fmt", "yuv420p"]

        fc_str = ";".join(fparts)
        used_enc = chosen_enc
        for attempt_enc in ([chosen_enc, "libx264"] if chosen_enc != "libx264" else ["libx264"]):
            cmd = [
                ff, "-y", "-hide_banner", "-loglevel", "warning",
                *inputs,
                "-filter_complex", fc_str,
                "-map", f"[{v_cur}]", "-map", f"[{a_cur}]",
                *_build_enc_args(attempt_enc),
                "-r", str(fps),
                "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
                "-movflags", "+faststart",
                str(tmp_out),
            ]
            r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=360)
            if r.returncode == 0 and tmp_out.is_file() and tmp_out.stat().st_size > 1000:
                used_enc = attempt_enc
                break
            if attempt_enc == "libx264":
                raise RuntimeError(f"FFmpeg render thất bại: {r.stderr[-600:]}")
            push_log(f"GPU encoder {attempt_enc} lỗi, tự động chuyển sang libx264 CPU.", "warn", "ffmpeg")

        os.replace(tmp_out, output_mp4)
        final_probe = probe_video(output_mp4)
        push_log(
            f"Xuất Final {output_mp4.name} ({final_probe['width']}x{final_probe['height']}, {final_probe['duration']:.1f}s, {used_enc})",
            "info",
            "ffmpeg",
        )
        return {
            "video_path": str(output_mp4),
            "srt_path": str(output_srt) if output_srt and output_srt.is_file() else "",
            "encoder": used_enc,
            **final_probe,
        }
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
