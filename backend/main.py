"""实验四 课件工作流后端接口（FastAPI）。

POST /api/workflow/plan   → workflow.json（knowledge / storyboard / video / game / qa / stages / qa_rounds）
POST /api/workflow/game   → plan + 单文件游戏 HTML 元信息
POST /api/workflow/video  → 渲染任务 job_id（进度查 /api/video/jobs/{job_id}）
GET  /api/video/jobs/{id} → 任务状态与进度
GET  /api/video/file/{id} → 下载 video.mp4
GET  /api/llm/status、POST /api/llm/test → 大模型通道状态
"""
from __future__ import annotations

import json
import threading
import time
import uuid
from pathlib import Path
from typing import Optional, Union

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

import courseware as v2
import game_builder
import video_render

app = FastAPI(title="启思 · 实验四 课件工作流 API", version="1.0.0")

OUT_ROOT = Path(__file__).resolve().parent.parent / "实测数据" / "api_jobs"
OUT_ROOT.mkdir(parents=True, exist_ok=True)

JOBS: dict[str, dict] = {}
JOBS_LOCK = threading.Lock()

# 与实验一相同的 .env 契约；未配置时 /api/llm/status enabled=false
LLM_PROVIDER = "custom"
LLM_MODEL = "由 .env 配置"
LLM_ENABLED = False


class WorkflowReq(BaseModel):
    courseware: Union[str, list[str]]
    game_type: str = "quiz_rush"
    generator: str = "template"
    duration_budget: int = 180
    style: str = "standard"
    theme: str = "starry"
    skin: str = "starry"
    auto_repair: bool = True


class VideoReq(WorkflowReq):
    pass


class LlmTestReq(BaseModel):
    prompt: Optional[str] = None


def _run(req: WorkflowReq) -> dict:
    texts = [req.courseware] if isinstance(req.courseware, str) else req.courseware
    return v2.run_workflow_v2(
        texts, game_type=req.game_type, generator=req.generator,
        duration_budget=req.duration_budget, style=req.style, theme=req.theme,
        skin=req.skin, auto_repair=req.auto_repair,
    )


def _save_artifacts(wf: dict) -> Path:
    job_dir = OUT_ROOT / f"job_{time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    job_dir.mkdir(parents=True, exist_ok=True)
    (job_dir / "workflow.json").write_text(json.dumps(wf, ensure_ascii=False, indent=2), encoding="utf-8")
    (job_dir / "props.json").write_text(json.dumps(wf["props"], ensure_ascii=False, indent=2), encoding="utf-8")
    return job_dir


@app.get("/api/llm/status")
def llm_status():
    return {"provider": LLM_PROVIDER, "model": LLM_MODEL, "enabled": LLM_ENABLED,
            "detail": "LLM 通道未配置 Key；工作流的 LLM 抽取 / 游戏 AI 通道会自动回退模板并记录 reason"}


@app.post("/api/llm/test")
def llm_test(req: LlmTestReq | None = None):
    if not LLM_ENABLED:
        return {"ok": False, "error": "LLM_API_KEY is empty（enabled=false）"}
    return {"ok": True, "reply": "ok"}


@app.post("/api/workflow/plan")
def workflow_plan(req: WorkflowReq):
    try:
        wf = _run(req)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    job_dir = _save_artifacts(wf)
    wf["job_dir"] = str(job_dir)
    return wf


@app.post("/api/workflow/game")
def workflow_game(req: WorkflowReq):
    try:
        wf = _run(req)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    job_dir = _save_artifacts(wf)
    html = game_builder.build_game_html(wf["game"], title=f"{wf['knowledge']['title']} · 学习游戏",
                                        skin=wf["game"]["skin"])
    gpath = job_dir / "courseware_game.html"
    gpath.write_text(html, encoding="utf-8")
    wf["game"].update({"file": str(gpath), "bytes": gpath.stat().st_size,
                       "kb": round(gpath.stat().st_size / 1024, 1), "external_refs": 0,
                       "inline_scripts": html.count("<script"),
                       "answer_in_html": wf["game"]["game_type"] in ("quiz_rush", "cube3d")})
    (job_dir / "workflow.json").write_text(json.dumps(wf, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"plan": wf, "game": wf["game"], "play_url": f"/api/video/file/{job_dir.name}",
            "job_dir": str(job_dir)}


@app.post("/api/workflow/video")
def workflow_video(req: VideoReq):
    try:
        wf = _run(req)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    job_dir = _save_artifacts(wf)
    job_id = f"{time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    with JOBS_LOCK:
        JOBS[job_id] = {"job_id": job_id, "status": "queued", "frames": 0,
                        "total": wf["video"]["frames"], "elapsed": 0.0,
                        "job_dir": str(job_dir), "created": time.time()}

    def worker():
        def progress(done, total, meta):
            with JOBS_LOCK:
                JOBS[job_id].update({"status": meta.get("status", "rendering"), "frames": done,
                                     "total": total, "elapsed": meta.get("elapsed", 0.0)})

        try:
            info = video_render.render_video(wf["props"], job_dir / "video.mp4", progress=progress,
                                             job_id=job_id)
            video_render.make_stills(wf["props"], job_dir / "stills", wf["video"]["theme"])
            with JOBS_LOCK:
                JOBS[job_id].update(info)
        except Exception as e:  # pragma: no cover
            with JOBS_LOCK:
                JOBS[job_id].update({"status": "failed", "error": str(e)})

    threading.Thread(target=worker, daemon=True).start()
    return {"plan": wf, "job_id": job_id,
            "status_url": f"/api/video/jobs/{job_id}",
            "file_url": f"/api/video/file/{job_id}"}


@app.get("/api/video/jobs/{job_id}")
def video_job(job_id: str):
    with JOBS_LOCK:
        job = JOBS.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"job 不存在：{job_id}")
    return job


@app.get("/api/video/file/{job_id}")
def video_file(job_id: str):
    with JOBS_LOCK:
        job = JOBS.get(job_id)
    paths = []
    if job:
        paths.append(Path(job["job_dir"]) / "video.mp4")
        paths.append(Path(job["job_dir"]) / "courseware_game.html")
    else:
        paths.append(OUT_ROOT / job_id / "video.mp4")
        paths.append(OUT_ROOT / job_id / "courseware_game.html")
    for p in paths:
        if p.exists():
            return FileResponse(str(p), filename=p.name)
    raise HTTPException(status_code=404, detail=f"产物不存在：{job_id}")


@app.get("/api/health")
def health():
    return {"ok": True}
