#!/usr/bin/env python
"""实验四：一次跑出 A/B、五玩法 HTML、三风格四主题与坏样本拦截记录。"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))

import courseware_baseline as base      # noqa: E402
import courseware as v2                  # noqa: E402
import game_builder                      # noqa: E402
import video_render                      # noqa: E402

CW = ROOT / "docs/labs/lab4/课件"
DATA = ROOT / "实测数据"


def dump(path: Path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def main():
    example = CW / "数据结构_栈与队列.md"
    own = CW / "操作系统_进程与线程.md"
    t_ex = example.read_text(encoding="utf-8")
    t_own = own.read_text(encoding="utf-8")

    ab = {"generated_at": time.strftime("%Y-%m-%d %H:%M:%S"), "runs": {}}

    # 1) 基线：原始课件 / 自备课件
    for key, text, fn in [("baseline_example", t_ex, example.name), ("baseline_own", t_own, own.name)]:
        t0 = time.perf_counter()
        wf = base.run_workflow(text, filename=fn)
        wf["wall_ms"] = round((time.perf_counter() - t0) * 1000, 2)
        dump(DATA / key / "workflow.json", wf)
        ab["runs"][key] = {
            "score": wf["qa"]["score"], "warned": wf["qa"]["warned"], "failed": wf["qa"]["failed"],
            "checks": wf["qa"]["checks"], "points": wf["knowledge"]["count"],
            "rejected": wf["knowledge"]["rejected"], "frames": wf["video"]["frames"],
            "est_seconds": wf["video"]["est_seconds"],
            "max_cps": max(s["cps"] for s in wf["storyboard"] if s["cps"] is not None),
            "stages": wf["stages"], "wall_ms": wf["wall_ms"],
            "points_cps": [{"title": s["knowledge"], "chars": s["chars"], "cps": s["cps"]}
                           for s in wf["storyboard"] if s["type"] == "concept"],
        }

    # 2) 改造版 v2：原始课件（含返修回路）/ 自备课件
    for key, text, fn in [("v2_example", t_ex, example.name), ("v2_own", t_own, own.name)]:
        t0 = time.perf_counter()
        wf = v2.run_workflow_v2([text], filenames=[fn])
        wf["wall_ms"] = round((time.perf_counter() - t0) * 1000, 2)
        dump(DATA / key / "workflow.json", wf)
        ab["runs"][key] = {
            "score": wf["qa"]["score"], "warned": wf["qa"]["warned"], "failed": wf["qa"]["failed"],
            "checks": wf["qa"]["checks"], "points": wf["knowledge"]["count"],
            "rejected": wf["knowledge"]["rejected"], "frames": wf["video"]["frames"],
            "est_seconds": wf["video"]["est_seconds"],
            "max_cps": max(s["cps"] for s in wf["storyboard"] if s["cps"] is not None),
            "stages": wf["stages"], "wall_ms": wf["wall_ms"], "qa_rounds": wf["qa_rounds"],
            "points_cps": [{"title": s["knowledge"], "chars": s["chars"], "cps": s["cps"]}
                           for s in wf["storyboard"] if s["type"] == "concept"],
        }

    # 3) v2 关闭返修（用于展示第一轮 95 分）
    wf_norepair = v2.run_workflow_v2([t_ex], filenames=[example.name], auto_repair=False)
    dump(DATA / "v2_example_norepair" / "workflow.json", wf_norepair)
    ab["v2_norepair"] = {"score": wf_norepair["qa"]["score"],
                         "checks": [(c["id"], c["status"]) for c in wf_norepair["qa"]["checks"]],
                         "max_cps": max(s["cps"] for s in wf_norepair["storyboard"] if s["cps"] is not None)}

    # 4) v2 多文件合并（W1-1 验证）
    wf_multi = v2.run_workflow_v2([t_ex, t_own], filenames=[example.name, own.name])
    dump(DATA / "v2_multi" / "workflow.json", wf_multi)
    ab["v2_multi"] = {"points": wf_multi["knowledge"]["count"],
                      "sources": wf_multi["sources"], "score": wf_multi["qa"]["score"]}

    # 5) 五种玩法 HTML（v2 原始课件的最终 points）
    wf_v2 = json.loads((DATA / "v2_example" / "workflow.json").read_text(encoding="utf-8"))
    games_dir = DATA / "games"
    games_dir.mkdir(parents=True, exist_ok=True)
    games_summary = []
    for gt in base.GAME_TYPES:
        t0 = time.perf_counter()
        g = base.build_game_script(wf_v2["knowledge"]["points"], gt, "starry", "template")
        html = game_builder.build_game_html(g, title="栈与队列 · 学习游戏", skin="starry")
        ms = round((time.perf_counter() - t0) * 1000, 2)
        p = games_dir / f"{gt}.html"
        p.write_text(html, encoding="utf-8")
        size = p.stat().st_size
        ext = html.count("http://") + html.count("https://") + html.count("src=") + html.count("href=")
        games_summary.append({
            "game_type": gt, "game_id": time.strftime("%Y%m%d_%H%M%S") + "_" + f"{abs(hash(gt)) % 0xFFFFFF:06x}",
            "skin": "starry", "skill": "css3d", "bytes": size, "kb": round(size / 1024, 1),
            "inline_scripts": html.count("<script"), "external_refs": ext,
            "offline": ext == 0, "answer_in_html": gt in ("quiz_rush", "cube3d"),
            "item_count": g["item_count"], "build_ms": ms, "file": str(p),
        })
    dump(DATA / "games_summary.json", games_summary)
    ab["games"] = games_summary

    # 6) 三风格 × 四主题帧数（精算，不渲染）
    styles = []
    for st in base.STYLES:
        for th in base.THEMES:
            wf = v2.run_workflow_v2([t_ex], filenames=[example.name], style=st, theme=th)
            styles.append({"style": st, "theme": th, "frames": wf["video"]["frames"],
                           "est_seconds": wf["video"]["est_seconds"], "score": wf["qa"]["score"]})
    dump(DATA / "styles.json", styles)
    ab["styles"] = styles

    # 7) 坏样本拦截
    bad_md = """# 坏样本 · 校验测试

## 知识点A：选项只有三个
- 要点：这是用来测试校验规则的要点文本，长度正常。
- 易错：这是易错说明。
- 练习：下面哪个是正确选项？| A. 选项一 | B. 选项二 | C. 选项三 | 答案：B | 解析：选 B。

## 知识点B：答案超界
- 要点：这是用来测试校验规则的要点文本，长度正常。
- 易错：这是易错说明。
- 练习：下面哪个是正确选项？| A. 选项一 | B. 选项二 | C. 选项三 | D. 选项四 | 答案：E | 解析：选 E。

## 知识点C：要点超长
- 要点：这是一个特别长的要点文本，用来测试抽取校验能不能拦住超长条目，所以这里故意写了超过八十个字的长度，看看流程是否会把它记录下来并在质量门里报出来，反复确认这一点是否真的会被拦截下来，继续加长到足够触发上限为止，确保超过八十个字符的限制。
- 易错：这是易错说明。
- 练习：下面哪个是正确选项？| A. 选项一 | B. 选项二 | C. 选项三 | D. 选项四 | 答案：A | 解析：选 A。

## 知识点D：正常条目
- 要点：正常长度的要点。
- 易错：正常长度的易错。
- 练习：正常题目？| A. 甲 | B. 乙 | C. 丙 | D. 丁 | 答案：A | 解析：选 A。
"""
    bad_path = DATA / "bad_sample.md"
    bad_path.write_text(bad_md, encoding="utf-8")
    bad_result = {}
    try:
        wf_bad = v2.run_workflow_v2([bad_md], filenames=["bad_sample.md"], auto_repair=False)
        bad_result = {"ok": True, "score": wf_bad["qa"]["score"], "rejected": wf_bad["knowledge"]["rejected"],
                      "checks": [(c["id"], c["status"], c["detail"]) for c in wf_bad["qa"]["checks"]],
                      "points_kept": wf_bad["knowledge"]["count"]}
        dump(DATA / "bad_sample_workflow.json", wf_bad)
    except Exception as e:
        bad_result = {"ok": False, "error": str(e)}
    ab["bad_sample"] = bad_result

    # 8) generator=llm 回退记录
    wf_llm = v2.run_workflow_v2([t_ex], filenames=[example.name], generator="llm")
    dump(DATA / "v2_example_llm" / "workflow.json", wf_llm)
    ab["llm_channel"] = {
        "generated_by": wf_llm["game"]["generated_by"],
        "fallback": wf_llm["game"]["fallback"],
        "reason": wf_llm["game"]["reason"],
        "item_count": wf_llm["game"]["item_count"],
        "score": wf_llm["qa"]["score"],
    }

    dump(DATA / "ab_summary.json", ab)
    print(json.dumps({k: (v if k != "runs" else list(v.keys())) for k, v in ab.items()}, ensure_ascii=False, indent=1)[:3000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
