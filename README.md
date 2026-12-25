# 实验四 课件工作流：从课件生成讲解视频与学习游戏

改造自指南描述的六段基线（parse → extract → storyboard → video_script → game_script → quality_gate），并新增显式返修回路 `repair`。

## 目录

- `backend/` — FastAPI 后端与工作流核心
  - `courseware.py` — 改造版工作流（v3）：多课件合并、objective/example/prereq 字段、规则化压缩、2 条新增质量门规则、返修回路
  - `courseware_baseline.py` — 基线工作流（v2 等价实现，7 条质量门规则）
  - `game_builder.py` — 5 玩法 × 4 皮肤单文件 HTML 游戏（0 外链）
  - `video_render.py` — Pillow 静帧 + ffmpeg 渲染 1280×720@30fps MP4
  - `main.py` — FastAPI：`/api/workflow/plan|game|video`、`/api/video/jobs/{id}`、`/api/llm/status`
- `docs/labs/lab4/课件/` — 示例课件（数据结构_栈与队列.md）与自备课件（操作系统_进程与线程.md）
- `docs/labs/lab4/scripts/` — `workflow_run.py`、`lab4_ab_run.py`、`make_figures.py`、`build_report.py`
- `实测数据/` — 运行产物（workflow.json、props.json、video.mp4、游戏 HTML、渲染日志、A/B 汇总、截图）

## 运行

```bash
python docs/labs/lab4/scripts/workflow_run.py --workflow v2 \
  --courseware docs/labs/lab4/课件/数据结构_栈与队列.md --out 实测数据/workflow_v2 --build-game --render-video
```

详见报告中的复现命令。

## 说明

- 本机未提供 Remotion 基线仓库，渲染层用 Pillow + imageio-ffmpeg 实现同一套帧契约（30fps、场景帧数相加 = 总帧数）。
- 不包含任何 API Key；`generator=llm` 未配置 Key 时按设计回退模板并记录 reason。
