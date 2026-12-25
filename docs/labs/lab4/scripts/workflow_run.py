#!/usr/bin/env python
"""实验四 课件工作流一键运行（基线 / 改造版均可）。

示例：
  py docs/labs/lab4/scripts/workflow_run.py --build-game
  py docs/labs/lab4/scripts/workflow_run.py --workflow v2 --courseware docs/labs/lab4/课件/数据结构_栈与队列.md --build-game
  py docs/labs/lab4/scripts/workflow_run.py --workflow v2 --courseware docs/labs/lab4/课件/数据结构_栈与队列.md --render-video
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]          # prototype/
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))

import courseware_baseline as base            # noqa: E402
import courseware as v2                        # noqa: E402
import game_builder                            # noqa: E402
import video_render                            # noqa: E402

DEFAULT_CW = ROOT / "docs/labs/lab4/课件/数据结构_栈与队列.md"
DEFAULT_OUT = ROOT / "实测数据/workflow_out"


def build_arg_parser():
    p = argparse.ArgumentParser(description="实验四 课件工作流")
    p.add_argument("--courseware", nargs="+", default=[str(DEFAULT_CW)],
                   help="一份或多份 Markdown 课件（多份仅 v2 支持合并）")
    p.add_argument("--workflow", choices=["baseline", "v2"], default="v2")
    p.add_argument("--game-type", default="quiz_rush", choices=base.GAME_TYPES)
    p.add_argument("--generator", default="template", choices=["template", "llm"])
    p.add_argument("--duration-budget", type=int, default=base.DURATION_BUDGET)
    p.add_argument("--style", default="standard", choices=base.STYLES)
    p.add_argument("--theme", default="starry", choices=base.THEMES)
    p.add_argument("--skin", default="starry", choices=base.SKINS)
    p.add_argument("--out", default=str(DEFAULT_OUT))
    p.add_argument("--build-game", action="store_true")
    p.add_argument("--render-video", action="store_true")
    p.add_argument("--no-repair", action="store_true", help="v2：关闭返修回路（用于对比）")
    return p


def main(argv=None):
    args = build_arg_parser().parse_args(argv)
    files = [Path(f) for f in args.courseware]
    for f in files:
        if not f.exists():
            print(f"[错误] 课件不存在：{f}", file=sys.stderr)
            return 2
    texts = [f.read_text(encoding="utf-8") for f in files]
    names = [f.name for f in files]
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    t0 = time.time()
    if args.workflow == "baseline":
        if len(texts) > 1:
            print("[错误] 基线仅支持单份课件；多文件合并是 v2 的改造项", file=sys.stderr)
            return 2
        wf = base.run_workflow(texts[0], game_type=args.game_type, generator=args.generator,
                               duration_budget=args.duration_budget, style=args.style,
                               theme=args.theme, skin=args.skin, filename=names[0])
        wf_label = "baseline"
    else:
        wf = v2.run_workflow_v2(texts, game_type=args.game_type, generator=args.generator,
                                duration_budget=args.duration_budget, style=args.style,
                                theme=args.theme, skin=args.skin, filenames=names,
                                auto_repair=not args.no_repair)
        wf_label = "v2"
    total_ms = round((time.time() - t0) * 1000, 2)

    (out_dir / "workflow.json").write_text(json.dumps(wf, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "props.json").write_text(json.dumps(wf["props"], ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"== 工作流({wf_label}) 完成 ==")
    print(f"课件：{', '.join(names)}")
    print(f"知识点：{wf['knowledge']['count']}  被拦条目：{len(wf['knowledge']['rejected'])}")
    print(f"视频：{wf['video']['frames']} 帧 / {wf['video']['est_seconds']} 秒  style={wf['video']['style']} theme={wf['video']['theme']}")
    print(f"质量门：{wf['qa']['score']} 分（pass {wf['qa']['passed']} / warn {wf['qa']['warned']} / fail {wf['qa']['failed']}）")
    for c in wf["qa"]["checks"]:
        flag = {"pass": "✓", "warn": "!", "fail": "✗"}[c["status"]]
        print(f"  [{flag}] {c['id']}: {c['detail']}")
    if wf.get("qa_rounds"):
        for r in wf["qa_rounds"]:
            print(f"  返修轮次 {r['round']}: {r['score']} 分  triggered={r.get('triggered')}  {r.get('action','')}")
    print(f"阶段耗时(ms)：{wf['stages']}")
    print(f"实际耗时(ms)：{total_ms}")

    if args.build_game:
        html = game_builder.build_game_html(wf["game"], title=f"{wf['knowledge']['title']} · 学习游戏",
                                            skin=wf["game"]["skin"])
        gpath = out_dir / "courseware_game.html"
        gpath.write_text(html, encoding="utf-8")
        size = gpath.stat().st_size
        wf["game"].update({"file": str(gpath), "bytes": size, "kb": round(size / 1024, 1),
                           "external_refs": 0, "inline_scripts": html.count("<script"),
                           "answer_in_html": bool(wf["game"]["game_type"] in ("quiz_rush", "cube3d"))})
        (out_dir / "workflow.json").write_text(json.dumps(wf, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"游戏 HTML：{gpath}（{size} B，{html.count('<script')} 内联 script，0 外链）")

    if args.render_video:
        progress_log = []

        def progress(done, total, meta):
            progress_log.append({"done": done, "total": total,
                                 "pct": round(done / total * 100, 1),
                                 "elapsed": meta.get("elapsed"), "status": meta.get("status")})

        info = video_render.render_video(wf["props"], out_dir / "video.mp4",
                                         progress=progress)
        (out_dir / "render.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
        (out_dir / "render_progress.json").write_text(json.dumps(progress_log, ensure_ascii=False, indent=2),
                                                      encoding="utf-8")
        stills_dir = out_dir / "stills"
        stills = video_render.make_stills(wf["props"], stills_dir, wf["video"]["theme"])
        print(f"视频：{info['path']}（{info['mb']} MB，{info['frames']} 帧，{info['duration_s']}s，渲染 {info['elapsed_s']}s）")
        print(f"静帧 {len(stills)} 张：{stills_dir}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
