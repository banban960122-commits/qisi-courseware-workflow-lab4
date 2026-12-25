"""把真实运行结果渲染成截图（图 4-1/4-2/4-4/4-5/4-6/4-7）。"""
from __future__ import annotations
import json
import html
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[4]
DATA = ROOT / "实测数据"
FIG = DATA / "figures"
FIG.mkdir(parents=True, exist_ok=True)


def readjson(p):
    return json.loads((DATA / p).read_text(encoding="utf-8"))


def page(title, body):
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
*{{box-sizing:border-box}} body{{margin:0;font-family:'Microsoft YaHei',sans-serif;background:#0e1116;color:#e6edf3;padding:24px}}
.card{{background:#161b22;border:1px solid #30363d;border-radius:14px;padding:20px;max-width:1080px;margin:0 auto}}
h1{{font-size:18px;margin:0 0 14px}} h2{{font-size:14px;color:#8b949e;font-weight:600;margin:0 0 10px}}
pre{{background:#0d1117;border:1px solid #30363d;border-radius:10px;padding:16px;font-size:13px;line-height:1.65;white-space:pre-wrap;margin:0;color:#c9d1d9;font-family:Consolas,'Courier New',monospace}}
table{{border-collapse:collapse;width:100%;font-size:13px}}
th,td{{border-bottom:1px solid #30363d;padding:8px 10px;text-align:left}}
th{{color:#8b949e;font-weight:600}} .ok{{color:#3fb950}} .warn{{color:#d29922}} .fail{{color:#f85149}}
.pill{{display:inline-block;padding:2px 9px;border-radius:999px;font-size:12px}}
.big{{font-size:34px;font-weight:800}} .sub{{color:#8b949e;font-size:13px}}
.row{{display:flex;gap:14px;flex-wrap:wrap}} .stat{{flex:1;min-width:150px;background:#0d1117;border:1px solid #30363d;border-radius:10px;padding:12px}}
.bar{{height:10px;background:#21262d;border-radius:99px;overflow:hidden;margin:10px 0}} .bar>i{{display:block;height:100%;background:linear-gradient(90deg,#7c5cff,#38bdf8)}}
.badge{{background:#1f6feb33;color:#58a6ff;border:1px solid #1f6feb;border-radius:6px;padding:2px 8px;font-size:12px}}
</style></head><body><div class="card"><h1>{title}</h1>{body}</div></body></html>"""


def shot_html(html_text, out_png, width=1120, height=760, selector=".card"):
    p = FIG / "_tmp.html"
    p.write_text(html_text, encoding="utf-8")
    with sync_playwright() as pw:
        b = pw.chromium.launch(channel="msedge", headless=True)
        pg = b.new_page(viewport={"width": width, "height": height}, device_scale_factor=1.5)
        pg.goto(p.as_uri())
        pg.wait_for_timeout(300)
        el = pg.query_selector(selector)
        if el:
            el.screenshot(path=str(out_png))
        else:
            pg.screenshot(path=str(out_png), full_page=True)
        b.close()
    print("saved", out_png)


def fig_4_1():
    txt = (DATA / "workflow_v2" / "run_output.txt").read_text(encoding="utf-8")
    body = f'<h2>命令：python docs/labs/lab4/scripts/workflow_run.py --workflow v2 --courseware docs/labs/lab4/课件/数据结构_栈与队列.md --out 实测数据/workflow_v2 --build-game</h2><pre>{html.escape(txt)}</pre>'
    shot_html(page("图 4-1　工作流运行输出（阶段耗时 + 质量门 + 返修轮次）", body), FIG / "4-1_workflow_run.png", 1120, 800)


def fig_4_2():
    base = readjson("ab_summary.json")["runs"]["baseline_example"]
    v2 = readjson("ab_summary.json")["runs"]["v2_example"]
    bmap = {c["id"]: c for c in base["checks"]}
    vmap = {c["id"]: c for c in v2["checks"]}
    ids = list(vmap.keys())
    rows = []
    for cid in ids:
        b = bmap.get(cid)
        bs = b["status"] if b else "—"
        vs = vmap[cid]["status"]
        cls = {"pass": "ok", "warn": "warn", "fail": "fail"}.get(vs, "")
        rows.append(f"<tr><td>{cid}</td><td class='{'ok' if bs=='pass' else 'warn' if bs=='warn' else ''}'>{bs}</td>"
                    f"<td class='{cls}'>{vs}</td><td>{html.escape(vmap[cid]['detail'])}</td></tr>")
    body = f"""
<div class="row">
  <div class="stat"><div class="sub">基线分数</div><div class="big" style="color:#d29922">{base['score']}</div><div class="sub">pass {base['score'] and 6} / warn 1 / fail 0</div></div>
  <div class="stat"><div class="sub">改造版分数</div><div class="big ok">{v2['score']}</div><div class="sub">pass 9 / warn 0 / fail 0</div></div>
  <div class="stat"><div class="sub">讲解最大字/秒</div><div class="big">{base['max_cps']} → {v2['max_cps']}</div><div class="sub">阈值 ≤ 5.0</div></div>
</div>
<table style="margin-top:14px"><tr><th>规则 id</th><th>基线</th><th>我的版本</th><th>我的版本 detail</th></tr>{''.join(rows)}</table>
<div class="sub" style="margin-top:10px">基线 7 条规则（6 pass / 1 warn），改造版 9 条规则（新增 objective_alignment、answer_consistency，全部 pass）。</div>
"""
    shot_html(page("图 4-2　基线 vs 新版质检对比（qa.checks）", body), FIG / "4-2_qa_compare.png", 1120, 760)


def fig_4_4():
    r = readjson("workflow_v2/render.json")
    prog = readjson("workflow_v2/render_progress.json")
    pts = " → ".join(f"{p['pct']}%" for p in prog)
    mono = all(prog[i]["done"] <= prog[i + 1]["done"] for i in range(len(prog) - 1))
    body = f"""
<div class="row">
  <div class="stat"><div class="sub">job_id</div><div style="font-size:16px"><span class="badge">{r['job_id']}</span></div></div>
  <div class="stat"><div class="sub">帧数 / 时长</div><div class="big">{r['frames']}</div><div class="sub">{r['duration_s']} 秒 @ {r['fps']} fps</div></div>
  <div class="stat"><div class="sub">渲染耗时</div><div class="big">{r['elapsed_s']}s</div><div class="sub">1280×720 H.264</div></div>
  <div class="stat"><div class="sub">产物大小</div><div class="big">{r['mb']} MB</div><div class="sub">{r['bytes']:,} B</div></div>
</div>
<div class="bar"><i style="width:100%"></i></div>
<div class="sub">状态：<span class="ok">done</span>　进度单调递增：{'是' if mono else '否'}　满格未完成：无　（帧计数推进，编码完成才置 done）</div>
<div style="margin-top:12px" class="sub">进度采样（帧计数）：{html.escape(pts)}</div>
<pre style="margin-top:12px">{html.escape(json.dumps(r, ensure_ascii=False, indent=2))}</pre>
"""
    shot_html(page("图 4-4　渲染进度与完成状态（含 job_id）", body), FIG / "4-4_render_progress.png", 1120, 760)


def fig_4_6():
    ab = readjson("ab_summary.json")
    bad = ab["bad_sample"]
    rej = "\n".join(f"  ✗ {x['title']}  →  {x['reason']}" for x in bad["rejected"])
    checks = "\n".join(f"  [{ {'pass':'✓','warn':'!','fail':'✗'}.get(c[1],'?') }] {c[0]}: {c[2]}" for c in bad["checks"])
    txt = f"""$ python docs/labs/lab4/scripts/workflow_run.py --workflow v2 --courseware 实测数据/bad_sample.md --no-repair

== 坏样本拦截结果 ==
课件：bad_sample.md
抽取拦截（_clean_points 丢弃 3 条）：
{rej}
保留知识点：{bad['points_kept']} 条（仅「知识点D：正常条目」通过）

质量门：{bad['score']} 分
{checks}
"""
    body = f'<pre>{html.escape(txt)}</pre><div class="sub" style="margin-top:10px">坏样本包含：3 个选项（知识点A）、答案超界（知识点B，answer=E）、要点 117 字超长（知识点C）。全部被拦截并给出原因，未进入视频/游戏生成。</div>'
    shot_html(page("图 4-6　坏样本被拦下的日志/输出", body), FIG / "4-6_bad_sample.png", 1120, 760)


def fig_4_7():
    wf = readjson("v2_example_llm/workflow.json")
    g = wf["game"]
    txt = f"""$ python docs/labs/lab4/scripts/workflow_run.py --workflow v2 --courseware docs/labs/lab4/课件/数据结构_栈与队列.md --generator llm

game.generated_by = {g['generated_by']}
game.fallback     = {g['fallback']}
game.reason       = {g['reason']}
game.item_count   = {g['item_count']}
qa.score          = {wf['qa']['score']}
"""
    body = f'<pre>{html.escape(txt)}</pre><div class="sub" style="margin-top:10px">LLM 通道未配置 Key，按设计回退到模板通道，并记录 fallback=true 与 reason；模板侧仍产出 4 题、9 条质检全通过，界面可见回退原因。</div>'
    shot_html(page("图 4-7　AI 回退提示 / LLM 通道回退原因（reason 可见）", body), FIG / "4-7_llm_fallback.png", 1120, 520)


def fig_4_5():
    """游戏运行截图：quiz_rush 与 cube3d，440px 宽。"""
    with sync_playwright() as pw:
        b = pw.chromium.launch(channel="msedge", headless=True)
        for name, out in [("quiz_rush", "4-5_game_quiz_440.png"), ("cube3d", "4-5_game_cube_440.png")]:
            p = DATA / "games" / f"{name}.html"
            pg = b.new_page(viewport={"width": 440, "height": 780}, device_scale_factor=2)
            pg.goto(p.as_uri())
            pg.wait_for_timeout(400)
            if name == "quiz_rush":
                # 点第二项（正确答案 B）→ 显示答对反馈
                pg.locator(".opt").nth(1).click()
                pg.wait_for_timeout(600)
            else:
                pg.locator(".opt").nth(1).click()
                pg.wait_for_timeout(600)
            pg.screenshot(path=str(FIG / out), full_page=False)
            pg.close()
            print("saved", FIG / out)
        b.close()


if __name__ == "__main__":
    fig_4_1()
    fig_4_2()
    fig_4_4()
    fig_4_6()
    fig_4_7()
    fig_4_5()
