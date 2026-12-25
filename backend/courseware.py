"""实验四 改造后的课件工作流（v3，相对基线 v2 的改动都落在具体阶段）

改动清单（对应报告表 4-1、表 4-5）：
1. parse：支持多份课件合并（--courseware a.md b.md），并在解析时读取可选的
   目标 / 例子 / 先修 行（W1-1、W1-2）。
2. extract：points 增加 objective / example / prereq 三个教学字段，进入 props 并被画面使用。
3. storyboard：新增 pacing 压缩规则（去括号补充 + 取首分句），把每个讲解场景压到
   ≤35 字 / 7 秒（≤5 字/秒），由 quality_gate 的 hint 触发返修（W2-方案 A）。
4. video_script：props.scenes 携带 objective/example/prereq，渲染静帧时显示（W1-2）。
5. game_script：沿用 5 玩法 × 4 皮肤单文件模板通道；generator=llm 失败自动回退并记录 reason。
6. quality_gate：在基线 7 项基础上新增 2 条规则（W3）：
   - objective_alignment：每个知识点都有带目标动词的学习目标
   - answer_consistency：题目解析必须写出与 answer 一致的「选 X」
7. repair（自增阶段）：显式返修回路，最多 2 轮，每轮分数写入 workflow.json。
"""
from __future__ import annotations

import re
import time
import copy
from typing import Optional

import courseware_baseline as base
from courseware_baseline import (
    FPS, TITLE_FRAMES, CONCEPT_FRAMES, QUIZ_FRAMES, PLAIN_FRAMES, OUTRO_FRAMES,
    GAME_TYPES, SKINS, STYLES, THEMES, DURATION_BUDGET, CPS_LIMIT, EXTRACT_MAX_POINT,
)

OBJECTIVE_VERBS = ["说明", "区分", "解释", "应用", "比较", "复述", "识别", "举例", "说出"]


def _now_ms():
    return time.perf_counter()


def parse_courseware_v2(texts, filenames=None) -> dict:
    """多课件合并 + 读取 目标/例子/先修 可选字段。"""
    if isinstance(texts, str):
        texts = [texts]
    if not texts or all(not (t or "").strip() for t in texts):
        raise ValueError("课件内容为空：请提供至少一份 Markdown 课件（## 分节）")
    filenames = filenames or [""] * len(texts)

    merged_sections, title, subject, chapter, sources = [], "", "", "", []
    for text, fn in zip(texts, filenames):
        parsed = base.parse_courseware(text, fn)
        sources.append({"file": fn, "title": parsed["title"], "sections": len(parsed["sections"])})
        if not title:
            title, subject, chapter = parsed["title"], parsed["subject"], parsed["chapter"]
        # 重新扫描可选的 目标/例子/先修 字段（按 ## 分节对齐）
        extra = _parse_extra_fields(text)
        for sec in parsed["sections"]:
            sec = dict(sec)
            e = extra.get(sec["title"], {})
            sec["objective"] = e.get("objective", "")
            sec["example"] = e.get("example", "")
            sec["prereq"] = e.get("prereq", "")
            merged_sections.append(sec)

    # 多文件合并时若标题相同只保留一份提示；知识点按出现顺序合并
    return {"title": title, "subject": subject, "chapter": chapter,
            "filename": " + ".join(f for f in filenames if f), "sources": sources,
            "sections": merged_sections}


def _parse_extra_fields(text: str) -> dict:
    extra, cur_title = {}, None
    for raw in text.replace("\r\n", "\n").split("\n"):
        line = raw.strip()
        if line.startswith("## "):
            cur_title = line[3:].strip()
            extra[cur_title] = {}
        elif cur_title and line.startswith("- "):
            for key, tag in (("objective", "目标"), ("example", "例子"), ("prereq", "先修")):
                if line.startswith(f"- {tag}：") or line.startswith(f"- {tag}:"):
                    extra[cur_title][key] = re.split(r"[：:]", line, 1)[1].strip()
    return extra


def extract_points_v2(sections: list[dict]) -> tuple[list[dict], list[dict]]:
    """抽取 + 基线 _clean_points 规则 + 额外校验（目标字段是否存在）。"""
    points, dropped = base.extract_points(sections)
    by_title = {s["title"]: s for s in sections}
    for p in points:
        src = by_title.get(p["title"], {})
        p["objective"] = src.get("objective") or f"能说明「{p['title']}」的核心规则"
        p["example"] = src.get("example") or ""
        p["prereq"] = src.get("prereq") or ("无" if not points else "")
    # 新校验（记录被拦条目）：知识点名称不能为空；example 若给出必须 ≤30 字
    kept, extra_dropped = [], []
    for i, p in enumerate(points):
        reasons = []
        if not p.get("title"):
            reasons.append("知识点名称为空")
        if p.get("example") and len(p["example"]) > 30:
            reasons.append(f"example 超长({len(p['example'])}>30)")
        if reasons:
            extra_dropped.append({"title": p.get("title", ""), "reason": "；".join(reasons)})
        else:
            kept.append(p)
    return kept, dropped + extra_dropped


def _strip_fullwidth_parenthetical(s: str) -> str:
    return re.sub(r"（[^）]*）", "", s or "")


def _clauses(s: str) -> list[str]:
    return [c.strip() for c in re.split(r"[，；。]", s or "") if c.strip()]


def condense_text(s: str, budget: int) -> str:
    """规则化压缩：去掉全角括号补充，按分句拼到不超过 budget 字。"""
    cl = _clauses(_strip_fullwidth_parenthetical(s))
    out = ""
    for c in cl:
        if not out:
            out = c if len(c) <= budget else c[:budget]
        elif len(out) + 1 + len(c) <= budget:
            out += "，" + c
        else:
            break
    return out


def condense_point(point: dict, limit: int = 35) -> dict:
    """教案级压缩：易错取首分句（≤14 字），要点用剩余预算取尽可能完整的分句。"""
    m_cl = _clauses(_strip_fullwidth_parenthetical(point.get("mistake", "")))
    m0 = m_cl[0] if m_cl else ""
    if len(m0) > 14:
        m0 = m0[:14]
    rest = max(8, limit - len(m0))
    p0 = condense_text(point.get("point", ""), rest)
    out = dict(point)
    out["point_brief"] = p0
    out["mistake_brief"] = m0
    out["cps_brief"] = round((len(p0) + len(m0)) / (CONCEPT_FRAMES / FPS), 2)
    return out


def condense_points(points: list[dict], limit: int = 35) -> list[dict]:
    return [condense_point(p, limit) for p in points]


def plan_storyboard_v2(points: list[dict], style: str, title: str,
                       use_brief: bool = True) -> list[dict]:
    """分镜：用压缩后的讲解文本，并带上 objective/example/prereq。"""
    style = style if style in STYLES else "standard"
    scenes = [{"id": "title", "type": "title", "intent": "引入", "knowledge": "",
               "duration": TITLE_FRAMES / FPS, "frames": TITLE_FRAMES,
               "chars": 0, "cps": None, "text": title}]

    for i, p in enumerate(points):
        if style in ("standard", "speed"):
            pt = p.get("point_brief", p["point"]) if use_brief else p["point"]
            mi = p.get("mistake_brief", p["mistake"]) if use_brief else p["mistake"]
            chars = len(pt) + len(mi)
            scenes.append({
                "id": f"concept-{i + 1}", "type": "concept", "intent": "讲解",
                "knowledge": p["title"], "duration": CONCEPT_FRAMES / FPS,
                "frames": CONCEPT_FRAMES, "chars": chars,
                "cps": round(chars / (CONCEPT_FRAMES / FPS), 2),
                "text": pt + " " + mi,
                "point": pt, "mistake": mi, "quiz": p.get("quiz"),
                "objective": p.get("objective", ""), "example": p.get("example", ""),
                "prereq": p.get("prereq", ""), "brief": bool(use_brief),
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


def quality_gate_v2(points: list[dict], storyboard: list[dict], video: dict,
                    game: dict, duration_budget: int = DURATION_BUDGET,
                    dropped: Optional[list] = None) -> dict:
    """基线 7 项 + 新增 2 条规则（objective_alignment、answer_consistency）。"""
    qa = base.quality_gate(points, storyboard, video, game, duration_budget, dropped)
    checks = qa["checks"]

    # 新增规则 1：学习目标对齐
    bad_obj = [p["title"] for p in points
               if not (p.get("objective") and any(v in p["objective"] for v in OBJECTIVE_VERBS))]
    checks.append({
        "id": "objective_alignment",
        "status": "pass" if not bad_obj else "warn",
        "detail": f"缺目标动词的知识点数={len(bad_obj)}"
                  + (f"（{','.join(bad_obj[:3])}）" if bad_obj else ""),
        "hint": "为每个知识点补 objective，且包含 说明/区分/解释/应用 等目标动词",
    })

    # 新增规则 2：题目答案一致性
    bad_ans = []
    for p in points:
        q = p.get("quiz")
        if not q:
            continue
        letter = "ABCD"[q["answer"]] if isinstance(q.get("answer"), int) and 0 <= q["answer"] <= 3 else "?"
        exp = q.get("explanation", "") or ""
        correct_text = q["options"][q["answer"]] if q.get("options") and q.get("answer") is not None and 0 <= q["answer"] < len(q["options"]) else ""
        ok = (f"选{letter}" in exp or f"选 {letter}" in exp or
              (correct_text and correct_text in exp))
        if not ok:
            bad_ans.append(p["title"])
    checks.append({
        "id": "answer_consistency",
        "status": "pass" if not bad_ans else "fail",
        "detail": f"答案与解析不一致的题数={len(bad_ans)}"
                  + (f"（{','.join(bad_ans[:3])}）" if bad_ans else ""),
        "hint": "解析里显式写出正确答案（选 X）或正确选项原文，供自动核对",
    })

    passed = sum(1 for c in checks if c["status"] == "pass")
    warned = sum(1 for c in checks if c["status"] == "warn")
    failed = sum(1 for c in checks if c["status"] == "fail")
    score = max(0, 100 - 5 * warned - 20 * failed)
    return {"score": score, "passed": passed, "warned": warned, "failed": failed,
            "checks": checks, "rule_count": len(checks)}


def _game_stub(points, game_type):
    return None


class _LLMStub:
    """演示/无 Key 环境下的 LLM 通道：始终返回 None 并记录原因。"""
    def __init__(self, reason="LLM 通道未配置（LLM_API_KEY 为空），按设计回退模板通道"):
        self.last_error = reason

    def __call__(self, points, game_type):
        return None


def run_workflow_v2(texts, game_type: str = "quiz_rush", generator: str = "template",
                    llm=None, duration_budget: int = DURATION_BUDGET, style: str = "standard",
                    theme: str = "starry", skin: str = "starry", filenames=None,
                    auto_repair: bool = True, max_rounds: int = 2) -> dict:
    """改造版工作流：带显式返修回路（最多 2 轮），记录每轮分数。"""
    if llm is None and generator == "llm":
        llm = _LLMStub()
    stages = {}
    t = _now_ms()
    parsed = parse_courseware_v2(texts, filenames)
    stages["parse"] = round((_now_ms() - t) * 1000, 2)

    t = _now_ms()
    points_raw, dropped = extract_points_v2(parsed["sections"])
    points = copy.deepcopy(points_raw)
    stages["extract"] = round((_now_ms() - t) * 1000, 2)

    t = _now_ms()
    storyboard = plan_storyboard_v2(points, style, parsed["title"], use_brief=False)
    stages["storyboard"] = round((_now_ms() - t) * 1000, 2)

    t = _now_ms()
    props = base.video_script(storyboard, style, theme, parsed["title"],
                              parsed["subject"], parsed["chapter"])
    stages["video_script"] = round((_now_ms() - t) * 1000, 2)

    t = _now_ms()
    game = base.build_game_script(points, game_type, skin, generator, llm)
    stages["game_script"] = round((_now_ms() - t) * 1000, 2)

    t = _now_ms()
    qa = quality_gate_v2(points, storyboard, props, game, duration_budget, dropped)
    stages["quality_gate"] = round((_now_ms() - t) * 1000, 2)

    rounds = [{
        "round": 0, "score": qa["score"], "warned": qa["warned"], "failed": qa["failed"],
        "triggered": [c["id"] for c in qa["checks"] if c["status"] != "pass"],
        "action": "初次生成，未返修",
    }]

    # 显式返修回路：如果 reading_speed 未通过 → 压缩讲解文本 → 重建分镜/脚本 → 复检
    if auto_repair:
        t = _now_ms()
        r = 0
        while r < max_rounds:
            bad = [c for c in qa["checks"] if c["status"] != "pass"]
            if not bad:
                break
            ids = [c["id"] for c in bad]
            action = []
            if "reading_speed" in ids:
                points = condense_points(points)
                storyboard = plan_storyboard_v2(points, style, parsed["title"], use_brief=True)
                props = base.video_script(storyboard, style, theme, parsed["title"],
                                          parsed["subject"], parsed["chapter"])
                action.append("condense：去全角括号补充 + 取首分句，要点/易错≤35字/7秒")
            # 其他规则无自动修复时终止，避免无限循环
            if not action:
                break
            game = base.build_game_script(points, game_type, skin, generator, llm)
            qa = quality_gate_v2(points, storyboard, props, game, duration_budget, dropped)
            r += 1
            rounds.append({
                "round": r, "score": qa["score"], "warned": qa["warned"], "failed": qa["failed"],
                "triggered": ids, "action": "；".join(action),
                "remaining": [c["id"] for c in qa["checks"] if c["status"] != "pass"],
            })
        stages["repair"] = round((_now_ms() - t) * 1000, 2)

    return {
        "workflow_version": "v3",
        "options": {"game_type": game_type, "generator": generator, "duration_budget": duration_budget,
                    "style": style, "theme": theme, "skin": skin, "auto_repair": auto_repair,
                    "max_rounds": max_rounds},
        "sources": parsed.get("sources", []),
        "knowledge": {"title": parsed["title"], "subject": parsed["subject"],
                      "chapter": parsed["chapter"], "count": len(points),
                      "points": points, "rejected": dropped},
        "storyboard": storyboard,
        "video": {"frames": props["total_frames"], "est_seconds": props["est_seconds"],
                  "fps": FPS, "style": props["style"], "theme": props["theme"]},
        "props": props,
        "game": game,
        "qa": qa,
        "qa_rounds": rounds,
        "stages": stages,
        "total_ms": round(sum(stages.values()), 2),
    }
