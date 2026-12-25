"""实验四 基线工作流（v2 等价实现）

六阶段：parse → extract → storyboard → video_script → game_script → quality_gate
常量与指南 3.2 一致：FPS=30，片头 120 帧、讲解 210 帧、测验 300 帧、
无题过渡 60 帧、片尾 150 帧。
"""
from __future__ import annotations

import re
import time
import uuid
from typing import Optional

FPS = 30
TITLE_FRAMES = 120
CONCEPT_FRAMES = 210
QUIZ_FRAMES = 300
PLAIN_FRAMES = 60
OUTRO_FRAMES = 150

GAME_TYPES = ["quiz_rush", "match", "memory", "cube3d", "flash"]
SKINS = ["starry", "aurora", "sunset", "candy"]
STYLES = ["standard", "speed", "quiz"]
THEMES = ["starry", "aurora", "sunset", "mono"]
DURATION_BUDGET = 180

CPS_LIMIT = 5.0
EXTRACT_MAX_POINT = 80


def _now_ms():
    return time.perf_counter()


def parse_courseware(text: str, filename: str = "") -> dict:
    """按 ## 分节，识别 - 要点：/ - 易错：/ - 练习： 行。"""
    if not text or not text.strip():
        raise ValueError("课件内容为空：请提供 Markdown 课件文本（以 ## 分节）")

    lines = [ln.rstrip("\n") for ln in text.replace("\r\n", "\n").split("\n")]
    title = ""
    subject = ""
    chapter = ""
    sections = []
    cur = None

    def _flush():
        nonlocal cur
        if cur is not None:
            sections.append(cur)
            cur = None

    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        if line.startswith("# ") and not line.startswith("## "):
            title = line[2:].strip()
            if "·" in title:
                subject, chapter = [x.strip() for x in title.split("·", 1)]
            elif "-" in title:
                subject, chapter = [x.strip() for x in title.split("-", 1)]
            else:
                subject, chapter = title, ""
            continue
        if line.startswith("## "):
            _flush()
            cur = {"title": line[3:].strip(), "point": "", "mistake": "", "quiz": None}
            continue
        if cur is None:
            continue
        if line.startswith("- ") and ("要点：" in line or "要点:" in line):
            cur["point"] = re.split(r"[：:]", line, 1)[1].strip()
        elif line.startswith("- ") and ("易错：" in line or "易错:" in line):
            cur["mistake"] = re.split(r"[：:]", line, 1)[1].strip()
        elif line.startswith("- ") and ("练习：" in line or "练习:" in line):
            body = re.split(r"[：:]", line, 1)[1].strip()
            cur["quiz"] = parse_quiz(body)
    _flush()

    if not sections:
        raise ValueError("未解析出知识点：课件需要用 ## 分节，并使用 - 要点：/ - 易错：/ - 练习： 行")

    return {"title": title or "未命名课件", "subject": subject, "chapter": chapter,
            "filename": filename, "sections": sections}


def parse_quiz(body: str) -> dict:
    """解析 `题干 | A. ... | B. ... | C. ... | D. ... | 答案：B | 解析：...`"""
    parts = [p.strip() for p in body.split("|")]
    quiz = {"question": parts[0] if parts else "", "options": [], "answer": None,
            "answer_raw": "", "explanation": "", "raw": body}
    for p in parts[1:]:
        m = re.match(r"^([A-Da-d])[.、．]\s*(.+)$", p)
        if m:
            quiz["options"].append(m.group(2).strip())
        elif p.startswith("答案：") or p.startswith("答案:"):
            ans = p.split("：", 1)[-1].split(":", 1)[-1].strip().upper()
            if len(ans) >= 1:
                quiz["answer_raw"] = ans[0]
            if len(ans) >= 1 and ans[0] in "ABCD":
                quiz["answer"] = "ABCD".index(ans[0])
        elif p.startswith("解析：") or p.startswith("解析:"):
            quiz["explanation"] = p.split("：", 1)[-1].split(":", 1)[-1].strip()
    return quiz


def extract_points(sections: list[dict]) -> tuple[list[dict], list[dict]]:
    """模板直取 + _clean_points 校验（80 字上限、4 选项校验）。"""
    points, dropped = [], []
    for sec in sections:
        p = {"id": f"kp-{len(points) + 1}", "title": sec["title"], "point": sec["point"],
             "mistake": sec["mistake"], "quiz": sec["quiz"]}
        reasons = []
        if not p["point"]:
            reasons.append("要点为空")
        if not p["mistake"]:
            reasons.append("易错为空")
        if len(p["point"]) > EXTRACT_MAX_POINT:
            reasons.append(f"要点超长({len(p['point'])}>{EXTRACT_MAX_POINT})")
        q = p["quiz"]
        if q:
            if len(q.get("options") or []) != 4:
                reasons.append(f"选项数不是 4（{len(q.get('options') or [])}）")
            if q.get("answer") is None or not (0 <= q["answer"] <= 3):
                reasons.append(f"答案超界/缺失（{q.get('answer_raw') or q.get('answer')}）")
            if not q.get("explanation"):
                reasons.append("解析为空")
        if reasons:
            dropped.append({"title": sec["title"], "reason": "；".join(reasons)})
            continue
        points.append(p)
    if not points:
        raise ValueError("未通过校验的知识点为 0：请检查课件格式（4 选项、答案 A–D、要点 ≤80 字）")
    return points, dropped


def plan_storyboard(points: list[dict], style: str = "standard", title: str = "") -> list[dict]:
    """片头 4s + 每点 7s 讲解 + 10s 测验（无题 2s 过渡）+ 片尾 5s。"""
    style = style if style in STYLES else "standard"
    scenes = [{"id": "title", "type": "title", "intent": "引入", "knowledge": "",
               "duration": TITLE_FRAMES / FPS, "frames": TITLE_FRAMES,
               "chars": 0, "cps": None, "text": title}]

    for i, p in enumerate(points):
        if style in ("standard", "speed"):
            chars = len(p["point"]) + len(p["mistake"])
            scenes.append({
                "id": f"concept-{i + 1}", "type": "concept", "intent": "讲解",
                "knowledge": p["title"], "duration": CONCEPT_FRAMES / FPS,
                "frames": CONCEPT_FRAMES, "chars": chars,
                "cps": round(chars / (CONCEPT_FRAMES / FPS), 2),
                "text": p["point"] + " " + p["mistake"],
                "point": p["point"], "mistake": p["mistake"], "quiz": p.get("quiz"),
            })
        if style in ("standard", "quiz"):
            if p.get("quiz"):
                scenes.append({
                    "id": f"quiz-{i + 1}", "type": "quiz", "intent": "练习",
                    "knowledge": p["title"], "duration": QUIZ_FRAMES / FPS,
                    "frames": QUIZ_FRAMES, "chars": 0, "cps": None, "text": "",
                    "quiz": p.get("quiz"),
                })
            elif style == "standard":
                scenes.append({
                    "id": f"plain-{i + 1}", "type": "plain", "intent": "过渡",
                    "knowledge": p["title"], "duration": PLAIN_FRAMES / FPS,
                    "frames": PLAIN_FRAMES, "chars": 0, "cps": None, "text": "",
                })

    scenes.append({"id": "outro", "type": "outro", "intent": "总结", "knowledge": "",
                   "duration": OUTRO_FRAMES / FPS, "frames": OUTRO_FRAMES,
                   "chars": 0, "cps": None, "text": ""})
    return scenes


def video_script(scenes: list[dict], style: str, theme: str, title: str,
                 subject: str = "", chapter: str = "") -> dict:
    """生成 Remotion 兼容风格的 props 与帧数元信息。"""
    style = style if style in STYLES else "standard"
    theme = theme if theme in THEMES else "starry"
    total_frames = sum(s["frames"] for s in scenes)
    props = {"fps": FPS, "style": style, "theme": theme, "title": title,
             "subject": subject, "chapter": chapter,
             "total_frames": total_frames, "est_seconds": round(total_frames / FPS),
             "scenes": scenes}
    return props


def build_game_script(points: list[dict], game_type: str = "quiz_rush",
                      skin: str = "starry", generator: str = "template",
                      llm=None) -> dict:
    """游戏脚本：模板通道（5 玩法 × 4 皮肤），generator=llm 时尝试 LLM 增强。"""
    game_type = game_type if game_type in GAME_TYPES else "quiz_rush"
    skin = skin if skin in SKINS else "starry"
    payload, fallback, reason, generated_by = None, False, "", "template"
    if generator == "llm":
        enhanced = None
        if llm is not None:
            enhanced = llm(points, game_type)
        if enhanced:
            payload = enhanced
            generated_by = "llm"
        else:
            fallback = True
            reason = (llm.last_error if hasattr(llm, "last_error") and getattr(llm, "last_error", None)
                      else "LLM 通道不可用（未配置 LLM_API_KEY 或调用失败），已回退模板通道")
    if payload is None:
        payload = template_payload(points, game_type)
    return {"game_type": game_type, "skin": skin, "skill": "css3d",
            "generated_by": generated_by, "fallback": fallback, "reason": reason,
            "payload": payload, "item_count": len(payload.get("items") or payload.get("pairs") or [])}


def template_payload(points: list[dict], game_type: str) -> dict:
    if game_type in ("quiz_rush", "cube3d"):
        items = []
        for p in points:
            q = p.get("quiz")
            if q and len(q.get("options", [])) == 4 and q["answer"] is not None:
                items.append({"q": q["question"], "options": q["options"],
                              "answer": q["answer"], "explain": q["explanation"]})
        return {"type": "quiz", "items": items}
    pairs = []
    for p in points:
        term = p["title"]
        definition = p["point"].split("，")[0].strip().rstrip("。")
        if len(definition) > 24:
            definition = definition[:24]
        pairs.append({"term": term, "def": definition})
    return {"type": "pairs", "pairs": pairs}


def quality_gate(points: list[dict], storyboard: list[dict], video: dict,
                 game: dict, duration_budget: int = DURATION_BUDGET,
                 dropped: Optional[list] = None) -> dict:
    """7 项常规检查；warn 扣 5 分，fail 扣 20 分。"""
    dropped = dropped or []
    checks = []

    def add(cid, ok, detail, hint, severity="fail"):
        checks.append({"id": cid, "status": "pass" if ok else severity,
                       "detail": detail, "hint": hint})

    add("coverage", len(points) >= 3, f"知识点数={len(points)}（阈值≥3）",
        "补充知识点，保证至少 3 个", "fail")
    add("fidelity", all(p.get("point") and p.get("mistake") for p in points),
        f"要点/易错缺失数={sum(1 for p in points if not p.get('point') or not p.get('mistake'))}",
        "补齐每个知识点的要点与易错", "fail")
    max_cps = max([s["cps"] for s in storyboard if s.get("cps") is not None] or [0])
    add("reading_speed", max_cps <= CPS_LIMIT, f"讲解最大字/秒={max_cps}（阈值≤{CPS_LIMIT}）",
        "压缩要点与易错到 ≤35 字/7 秒，或延长讲解时长", "warn")
    quiz_ok = sum(1 for p in points if p.get("quiz") and len(p["quiz"].get("options", [])) == 4
                  and p["quiz"].get("explanation"))
    ratio = quiz_ok / len(points) if points else 0
    add("quiz_validity", ratio >= 0.8, f"有效题占比={ratio:.0%}（阈值≥80%）",
        "为知识点补齐 4 选项 + 解析的随堂测验", "fail")
    add("duration_budget", video["est_seconds"] <= duration_budget,
        f"预计时长={video['est_seconds']}s（预算≤{duration_budget}s）",
        "减少场景或调整 style=duration_budget", "fail")
    need = 3 if game["game_type"] in ("quiz_rush", "cube3d") else 4
    add("game_usable", game["item_count"] >= need,
        f"游戏题量={game['item_count']}（阈值≥{need}）", "补充题目/配对，保证可成局", "fail")
    add("extract_problems", len(dropped) == 0,
        f"抽取丢弃数={len(dropped)}", "修正被丢弃的条目字段（选项/答案/长度）", "fail")

    passed = sum(1 for c in checks if c["status"] == "pass")
    warned = sum(1 for c in checks if c["status"] == "warn")
    failed = sum(1 for c in checks if c["status"] == "fail")
    score = max(0, 100 - 5 * warned - 20 * failed)
    return {"score": score, "passed": passed, "warned": warned, "failed": failed,
            "checks": checks, "rule_count": len(checks)}


def run_workflow(text: str, game_type: str = "quiz_rush", generator: str = "template",
                 llm=None, duration_budget: int = DURATION_BUDGET, style: str = "standard",
                 theme: str = "starry", skin: str = "starry", filename: str = "") -> dict:
    stages = {}
    t = _now_ms()
    parsed = parse_courseware(text, filename)
    stages["parse"] = round((_now_ms() - t) * 1000, 2)

    t = _now_ms()
    points, dropped = extract_points(parsed["sections"])
    stages["extract"] = round((_now_ms() - t) * 1000, 2)

    t = _now_ms()
    storyboard = plan_storyboard(points, style, parsed["title"])
    stages["storyboard"] = round((_now_ms() - t) * 1000, 2)

    t = _now_ms()
    props = video_script(storyboard, style, theme, parsed["title"],
                         parsed["subject"], parsed["chapter"])
    stages["video_script"] = round((_now_ms() - t) * 1000, 2)

    t = _now_ms()
    game = build_game_script(points, game_type, skin, generator, llm)
    stages["game_script"] = round((_now_ms() - t) * 1000, 2)

    t = _now_ms()
    qa = quality_gate(points, storyboard, props, game, duration_budget, dropped)
    stages["quality_gate"] = round((_now_ms() - t) * 1000, 2)

    return {
        "workflow_version": "baseline-v2",
        "options": {"game_type": game_type, "generator": generator, "duration_budget": duration_budget,
                    "style": style, "theme": theme, "skin": skin},
        "knowledge": {"title": parsed["title"], "subject": parsed["subject"],
                      "chapter": parsed["chapter"], "count": len(points),
                      "points": points, "rejected": dropped},
        "storyboard": storyboard,
        "video": {"frames": props["total_frames"], "est_seconds": props["est_seconds"],
                  "fps": FPS, "style": props["style"], "theme": props["theme"]},
        "props": props,
        "game": game,
        "qa": qa,
        "stages": stages,
        "total_ms": round(sum(stages.values()), 2),
    }
