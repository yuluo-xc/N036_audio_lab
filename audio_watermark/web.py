"""Local-first web app. One bounded CPU operation at a time; no external services."""
from __future__ import annotations
import base64
import hmac
import os
from pathlib import Path
import re
import shutil
import threading
from urllib.parse import urlsplit
import uuid

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from threadpoolctl import threadpool_limits
from .io import load_json, save_json, json_ready, read_audio
from .pipeline import (preset, synthetic, embed_file, receive_file, attack_file,
                       packet_config, detection_report)
from .attacks import AttackUnavailable

MAX_UPLOAD = 16*1024*1024
ALLOWED_FILES = {"original.wav", "watermarked.wav", "attacked.wav", "recovered.wav", "signal.wav", "metadata.json", "report.json", "embed_report.json", "attack.json", "waveforms.png", "spectra.png", "waveforms.csv"}


class Operation(BaseModel):
    job_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    stage: str = Field(default="embed", pattern=r"^(embed|incoming|attack_[0-9a-f]{12}|receive_[0-9a-f]{12})$")
    filename: str = "watermarked.wav"
    force: bool = False
    spec: dict = Field(default_factory=lambda: {"kind":"silence", "ratio":.2})


def create_app(workdir="outputs/web"):
    root = Path(workdir).resolve(); root.mkdir(parents=True, exist_ok=True)
    static = Path(__file__).with_name("static")
    app = FastAPI(title="N036 Audio Lab", docs_url="/api/docs")
    lock = threading.Lock()
    password = os.environ.get("N036_PASSWORD")
    username = os.environ.get("N036_USER", "n036")

    public_headers = {"Access-Control-Allow-Origin": "*",
                      "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
                      "Access-Control-Allow-Headers": "Content-Type",
                      "Access-Control-Max-Age": "600"}

    @app.middleware("http")
    async def protection(request, call_next):
        platform = request.url.path == "/platform" or request.url.path.startswith("/platform/")
        if platform and request.method == "OPTIONS":
            return JSONResponse({}, status_code=204, headers=public_headers)
        if password and not platform:
            header = request.headers.get("authorization", "")
            try:
                scheme, encoded = header.split(" ", 1)
                credentials = base64.b64decode(encoded, validate=True).decode()
            except Exception: scheme, credentials = "", ""
            if scheme.lower() != "basic" or not hmac.compare_digest(credentials.encode(), f"{username}:{password}".encode()):
                return JSONResponse({"detail":"authentication required"}, 401, headers={"WWW-Authenticate":"Basic"})
        if request.method == "POST":
            origin = request.headers.get("origin")
            if origin and not platform and urlsplit(origin).netloc != request.headers.get("host"):
                return JSONResponse({"detail":"cross-origin write refused"}, 403)
            length = request.headers.get("content-length")
            if length is None:
                return JSONResponse({"error" if platform else "detail": "Content-Length required"}, 411,
                                    headers=public_headers if platform else None)
            try: valid_length = 0 <= int(length) <= MAX_UPLOAD
            except ValueError: valid_length = False
            if not valid_length:
                return JSONResponse({"error" if platform else "detail": "request too large (16 MiB max)"}, 413,
                                    headers=public_headers if platform else None)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Cache-Control"] = "no-store"
        if platform:
            for key, value in public_headers.items(): response.headers[key] = value
        return response

    def job_path(job_id):
        if not re.fullmatch(r"[0-9a-f]{32}", job_id): raise HTTPException(404)
        p = root/job_id
        if not p.is_dir(): raise HTTPException(404)
        return p

    def upload_to(upload, dest, limit=MAX_UPLOAD):
        total = 0
        with dest.open("wb") as stream:
            while block := upload.file.read(1024*1024):
                total += len(block)
                if total > limit: raise HTTPException(413, "upload too large")
                stream.write(block)
        if not total: raise HTTPException(400, "empty file")

    def execute(function):
        if not lock.acquire(blocking=False): raise HTTPException(429, "another operation is running; retry when it finishes")
        try:
            with threadpool_limits(limits=1): return json_ready(function())
        except AttackUnavailable as exc:
            raise HTTPException(422, str(exc)) from exc
        except (ValueError, RuntimeError, KeyError, OSError) as exc:
            raise HTTPException(400, str(exc)) from exc
        finally: lock.release()

    def new_job():
        p = root/uuid.uuid4().hex; p.mkdir(); return p

    def links(job, stage):
        return {p.name:f"/api/files/{job.name}/{stage}/{p.name}" for p in (job/stage).iterdir() if p.name in ALLOWED_FILES}

    def imported_source(op):
        job = job_path(op.job_id)
        if op.filename not in ("watermarked.wav", "attacked.wav", "signal.wav", "recovered.wav"):
            raise HTTPException(400, "unsupported input file")
        path = job/op.stage/op.filename
        if not path.is_file(): raise HTTPException(404, "source file not found")
        return job, path, load_json(job/"metadata.json")

    @app.get("/")
    def index(): return FileResponse(static/"index.html")

    @app.get("/api/health")
    def health(): return {"status":"ok", "backend":"CPU", "dataset_required_for_demo":False, "auth_enabled":bool(password)}

    @app.get("/api/presets")
    def configs():
        return {name:{"sr":preset(name).sr, "frame_len":preset(name).frame_len, "solver":preset(name).recovery_solver} for name in ("paper_faithful", "best_recovery", "best_balanced")}

    @app.post("/api/embed")
    def embed(file: UploadFile = File(...), config_name: str = Form("paper_faithful")):
        def work():
            cfg = preset(config_name); job = new_job(); src = job/"source.bin"
            upload_to(file, src); read_audio(src, prepare=True, max_seconds=30)
            report = embed_file(src, job/"embed", cfg)
            shutil.copyfile(job/"embed"/"metadata.json", job/"metadata.json")
            return {"job_id":job.name, "stage":"embed", "filename":"watermarked.wav", "report":report, "files":links(job,"embed")}
        return execute(work)

    @app.post("/api/sample")
    def sample():
        def work():
            job = new_job(); synthetic(job/"sample.wav", duration=2)
            report = embed_file(job/"sample.wav", job/"embed", preset())
            shutil.copyfile(job/"embed"/"metadata.json", job/"metadata.json")
            return {"job_id":job.name, "stage":"embed", "filename":"watermarked.wav", "synthetic_only":True, "report":report, "files":links(job,"embed")}
        return execute(work)

    @app.post("/api/import")
    def import_received(file: UploadFile = File(...), metadata: UploadFile = File(...)):
        def work():
            job = new_job(); (job/"incoming").mkdir()
            upload_to(file, job/"incoming"/"signal.wav")
            upload_to(metadata, job/"metadata.json", 32768)
            meta = load_json(job/"metadata.json"); cfg = packet_config(meta)
            read_audio(job/"incoming"/"signal.wav", target_sr=cfg.sr, max_seconds=31)
            shutil.copyfile(job/"metadata.json", job/"incoming"/"metadata.json")
            return {"job_id":job.name, "stage":"incoming", "filename":"signal.wav", "files":links(job,"incoming"), "report":{"note":"imported without original reference; no ground-truth metrics available"}}
        return execute(work)

    @app.post("/api/attack")
    def attack(op: Operation):
        def work():
            job, source, meta = imported_source(op); stage = "attack_"+uuid.uuid4().hex[:12]
            result = attack_file(source, meta, job/stage, op.spec)
            return {"job_id":job.name, "stage":stage, "filename":"attacked.wav", "report":result.details, "files":links(job,stage)}
        return execute(work)

    def receive(op, recover):
        def work():
            job, source, meta = imported_source(op); stage = "receive_"+uuid.uuid4().hex[:12]
            report = receive_file(source, meta, job/stage, recover=recover, force=op.force)
            if recover and report["status"] == "ok" and (job/"embed"/"original.wav").exists():
                from .plotting import plot_case
                cfg = packet_config(meta)
                original, _, _ = read_audio(job/"embed"/"original.wav")
                watermarked, _, _ = read_audio(job/"embed"/"watermarked.wav", max_seconds=121)
                attacked, _, _ = read_audio(source, max_seconds=121)
                recovered, _, _ = read_audio(job/stage/"recovered.wav", max_seconds=121)
                plot_case(job/stage, original, watermarked[:len(original)], attacked[:len(original)], recovered[:len(original)], cfg.sr, report["frames"])
            return {"job_id":job.name, "stage":stage, "filename":"recovered.wav" if recover and report["status"] == "ok" else op.filename,
                    "report":report, "files":links(job,stage)}
        return execute(work)

    @app.post("/api/detect")
    def detect(op: Operation): return receive(op, False)

    @app.post("/api/recover")
    def recover(op: Operation): return receive(op, True)

    @app.get("/api/files/{job_id}/{stage}/{filename}")
    def download(job_id: str, stage: str, filename: str):
        job = job_path(job_id)
        if not re.fullmatch(r"embed|incoming|attack_[0-9a-f]{12}|receive_[0-9a-f]{12}", stage) or filename not in ALLOWED_FILES:
            raise HTTPException(404)
        p = job/stage/filename
        if not p.is_file() or job not in p.resolve().parents: raise HTTPException(404)
        if p.suffix in (".wav", ".png"): return FileResponse(p)
        return FileResponse(p, filename=p.name)

    # ---- Public adapter for the algorithm research platform (contract 1.0). ----
    # Deliberately unauthenticated (no cookies, no API keys) and CORS-enabled:
    # the platform page calls POST /platform/process, then GETs /platform/files/...
    # from a different origin.  The local-first UI under /api/* keeps Basic auth.
    def platform_execute(function):
        if not lock.acquire(blocking=False):
            raise HTTPException(429, "算法服务正忙，请稍后重试")
        try:
            with threadpool_limits(limits=1): return json_ready(function())
        except HTTPException:
            raise
        except AttackUnavailable as exc:
            raise HTTPException(422, str(exc)) from exc
        except (ValueError, RuntimeError, KeyError, OSError) as exc:
            raise HTTPException(400, str(exc)) from exc
        finally: lock.release()

    @app.post("/platform/process")
    def platform_process(audio: UploadFile = File(...), method_id: str = Form(""), parameters: str = Form("{}")):
        from .platform_adapter import PLATFORM_METHOD_ID, parse_parameters, run_platform_job
        def work():
            if method_id not in ("", PLATFORM_METHOD_ID):
                raise ValueError(f"未知的方法 ID：{method_id}（本接口只提供 {PLATFORM_METHOD_ID}）")
            params = parse_parameters(parameters)
            job = new_job(); src = job/"source.bin"
            upload_to(audio, src)
            result = run_platform_job(src, job, params)
            token = job.name
            return {"message": result["message"],
                    "artifacts": [{"kind": a["kind"], "label": a["label"], "filename": a["filename"],
                                   "url": f"files/{token}/{a['name']}"} for a in result["artifacts"]]}
        try:
            return platform_execute(work)
        except HTTPException as exc:
            return JSONResponse({"error": str(exc.detail)}, status_code=exc.status_code)

    @app.get("/platform/files/{job_id}/{filename}")
    def platform_file(job_id: str, filename: str):
        from .platform_adapter import PUBLIC_FILES
        job = job_path(job_id)
        if filename not in PUBLIC_FILES or not (job/filename).is_file():
            raise HTTPException(404)
        if filename.endswith(".json"): return FileResponse(job/filename, filename=filename)
        return FileResponse(job/filename)

    app.mount("/static", StaticFiles(directory=static), name="static")
    return app
