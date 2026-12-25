"""视频渲染：把 props 渲染成静帧并由 ffmpeg 编码为 MP4。

本机未提供 Remotion 基线仓库，这里用 Pillow + ffmpeg 实现同一份帧契约：
scene.frames 之和 = 视频帧数，30 fps。输出 1280×720 H.264 MP4。
"""
from __future__ import annotations

import json
import os
import subprocess
import time
import uuid
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
import imageio_ffmpeg

W, H = 1280, 720
FPS = 30
FONT_BOLD = r"C:\Windows\Fonts\msyh.ttc"
FONT_REG = r"C:\Windows\Fonts\msyh.ttc"

THEMES = {
    "starry": {"bg1": "#0b1026", "bg2": "#1a2148", "fg": "#eef0ff", "sub": "#9aa3d6",
               "accent": "#7c5cff", "accent2": "#38bdf8", "panel": "rgba(255,255,255,0.06)"},
    "aurora": {"bg1": "#041c1c", "bg2": "#0b3b36", "fg": "#eafff8", "sub": "#8fc9bd",
               "accent": "#2dd4bf", "accent2": "#a3e635", "panel": "rgba(255,255,255,0.06)"},
    "sunset": {"bg1": "#1f1020", "bg2": "#3b1d2e", "fg": "#fff3e8", "sub": "#e0b8a4",
               "accent": "#fb923c", "accent2": "#f43f5e", "panel": "rgba(255,255,255,0.07)"},
    "mono": {"bg1": "#141414", "bg2": "#2a2a2a", "fg": "#f5f5f5", "sub": "#b0b0b0",
             "accent": "#ffffff", "accent2": "#9ca3af", "panel": "rgba(255,255,255,0.08)"},
}


def _font(size, bold=False):
    try:
        return ImageFont.truetype(FONT_BOLD if bold else FONT_REG, size)
    except Exception:
        return ImageFont.load_default()


def _hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _bg(theme):
    t = THEMES.get(theme, THEMES["starry"])
    c1, c2 = _hex_rgb(t["bg1"]), _hex_rgb(t["bg2"])
    img = Image.new("RGB", (W, H), c1)
    d = ImageDraw.Draw(img)
    for y in range(H):
        r = y / (H - 1)
        col = tuple(int(c1[i] + (c2[i] - c1[i]) * r) for i in range(3))
        d.line([(0, y), (W, y)], fill=col)
    return img, t


def _wrap(text, font, max_width):
    """按像素宽度换行（中文按字符累加）。"""
    lines, cur = [], ""
    for ch in text:
        if ch == "\n":
            lines.append(cur)
            cur = ""
            continue
        trial = cur + ch
        if font.getlength(trial) <= max_width:
            cur = trial
        else:
            lines.append(cur)
            cur = ch
    if cur:
        lines.append(cur)
    return lines


def _draw_center(d, text, font, y, fill, width=W):
    tw = font.getlength(text)
    d.text(((width - tw) / 2, y), text, font=font, fill=fill)


def render_scene_still(scene, props, theme="starry"):
    """渲染单个场景的 1280×720 静帧。"""
    img, t = _bg(theme)
    d = ImageDraw.Draw(img, "RGBA")
    accent, accent2 = t["accent"], t["accent2"]
    st = scene.get("type")

    # 顶部装饰条
    d.rectangle([0, 0, W, 8], fill=accent)

    if st == "title":
        _draw_center(d, props.get("subject") or "启思课程", _font(30, True), 210, accent2)
        _draw_center(d, props.get("title") or "", _font(66, True), 270, t["fg"])
        _draw_center(d, "启思 · 课程讲解视频", _font(26), 420, t["sub"])
        _draw_center(d, "看要点 · 记易错 · 随堂练", _font(24), 470, t["sub"])
        return img

    if st == "outro":
        _draw_center(d, "本节结束", _font(72, True), 250, t["fg"])
        _draw_center(d, "去学习游戏里练一练，把知识点变成自己的", _font(30), 370, accent2)
        _draw_center(d, "启思 · 个人学习智能体", _font(24), 470, t["sub"])
        return img

    if st == "plain":
        _draw_center(d, "下一个知识点", _font(48, True), 310, t["fg"])
        return img

    if st == "quiz":
        q = scene.get("quiz") or {}
        badge = "随堂测验"
        d.rounded_rectangle([70, 70, 240, 116], 12, fill=accent)
        d.text((92, 78), badge, font=_font(24, True), fill="#fff")
        d.text((270, 76), scene.get("knowledge", ""), font=_font(24), fill=t["sub"])
        qlines = _wrap(q.get("question", ""), _font(34, True), W - 140)
        y = 170
        for ln in qlines:
            d.text((70, y), ln, font=_font(34, True), fill=t["fg"])
            y += 52
        y += 14
        opts = q.get("options") or []
        for i, o in enumerate(opts[:4]):
            col = 70 + (i % 2) * 570
            row = y + (i // 2) * 88
            d.rounded_rectangle([col, row, col + 540, row + 68], 14, fill=(255, 255, 255, 18),
                                outline=(255, 255, 255, 40))
            d.text((col + 18, row + 14), "ABCD"[i], font=_font(28, True), fill=accent2)
            d.text((col + 60, row + 16), o, font=_font(26), fill=t["fg"])
        _draw_center(d, "10 秒作答 · 答案在解析中揭晓", _font(22), 640, t["sub"])
        return img

    # concept
    idx = scene.get("concept_index") or scene.get("index") or ""
    tag = f"讲解 {idx}" if idx != "" else "讲解"
    d.rounded_rectangle([70, 64, 70 + 150 + 14 * len(str(idx)), 110], 12, fill=accent)
    d.text((90, 72), tag, font=_font(24, True), fill="#fff")
    d.text((250, 74), scene.get("knowledge", ""), font=_font(26), fill=t["sub"])

    point = scene.get("point") or ""
    mistake = scene.get("mistake") or ""
    if not point and scene.get("text"):
        parts = str(scene["text"]).split(" ", 1)
        point, mistake = parts[0], (parts[1] if len(parts) > 1 else "")

    y = 148
    plines = _wrap(point, _font(34, True), W - 140)
    for ln in plines[:3]:
        d.text((70, y), ln, font=_font(34, True), fill=t["fg"])
        y += 52

    y += 24
    # 易错
    mlines = _wrap("易错：" + mistake, _font(27), W - 180)
    box_h = 44 + 42 * len(mlines)
    d.rounded_rectangle([70, y, W - 70, y + box_h], 16, fill=(251, 113, 133, 30),
                        outline=(251, 113, 133, 120))
    yy = y + 22
    for ln in mlines:
        d.text((94, yy), ln, font=_font(27), fill="#ffd7de")
        yy += 42

    # 增强字段（v2：objective / example / prereq）
    y = y + box_h + 26
    extras = []
    if scene.get("objective"):
        extras.append(("目标", scene["objective"]))
    if scene.get("example"):
        extras.append(("例子", scene["example"]))
    if scene.get("prereq"):
        extras.append(("先修", scene["prereq"]))
    for k, v in extras[:3]:
        line = f"{k}：{v}"
        d.text((70, y), line[:48], font=_font(22), fill=t["sub"])
        y += 34
    return img


def make_stills(props, still_dir, theme=None):
    """导出各场景静帧 png，返回路径列表。"""
    theme = theme or props.get("theme", "starry")
    out = Path(still_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = []
    scenes = props.get("scenes", [])
    concept_i = 0
    for i, s in enumerate(scenes):
        if s.get("type") == "concept":
            concept_i += 1
            s = dict(s)
            s["concept_index"] = concept_i
        img = render_scene_still(s, props, theme)
        p = out / f"{i:02d}_{s.get('type','scene')}.png"
        img.save(p)
        paths.append(str(p))
    return paths


def render_video(props, out_path, still_dir=None, progress=None, job_id=None):
    """按 props 的 scenes[].frames 渲染 MP4；返回渲染元信息。"""
    t0 = time.time()
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    job_id = job_id or f"{time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    temp_dir = out_path.parent / (out_path.stem + "_stills")
    temp_dir.mkdir(parents=True, exist_ok=True)

    scenes = props.get("scenes", [])
    paths = make_stills(props, temp_dir, props.get("theme"))

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    W_, H_ = W, H
    fps = props.get("fps", FPS)
    cmd = [ffmpeg, "-y", "-loglevel", "error", "-f", "rawvideo", "-vcodec", "rawvideo",
           "-s", f"{W_}x{H_}", "-pix_fmt", "rgb24", "-r", str(fps), "-i", "-",
           "-an", "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
           str(out_path)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    total_frames = sum(s.get("frames", 0) for s in scenes)
    done_frames = 0
    try:
        for s, p in zip(scenes, paths):
            img = Image.open(p).convert("RGB")
            frame_bytes = img.tobytes()
            for _ in range(s.get("frames", 0)):
                proc.stdin.write(frame_bytes)
                done_frames += 1
            if progress is not None:
                progress(done_frames, total_frames, dict(job_id=job_id, elapsed=round(time.time() - t0, 2),
                                                         status="rendering"))
    finally:
        proc.stdin.close()
        proc.wait()

    elapsed = round(time.time() - t0, 2)
    size = out_path.stat().st_size
    info = {
        "job_id": job_id,
        "path": str(out_path),
        "frames": done_frames,
        "fps": fps,
        "duration_s": round(done_frames / fps, 2),
        "elapsed_s": elapsed,
        "bytes": size,
        "mb": round(size / 1024 / 1024, 2),
        "status": "done",
    }
    if progress is not None:
        progress(total_frames, total_frames, info)
    return info
