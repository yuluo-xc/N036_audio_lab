"""Command-line entry points; all output directories are explicit."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import sys
from threadpoolctl import threadpool_limits
from .config import Config
from .io import json_ready, load_json, save_json
from .pipeline import preset, synthetic, embed_file, receive_file, attack_file, run_case, fresh_directory


def main(argv=None):
    parser = argparse.ArgumentParser(prog="n036", description="N036 research reconstruction (CPU; no training)")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("doctor", help="check packages/FFmpeg and record runtime info")
    p = commands.add_parser("demo"); p.add_argument("--out", required=True); p.add_argument("--duration", type=float, default=2)
    p.add_argument("--preset", default="paper_faithful"); p.add_argument("--force", action="store_true")
    p = commands.add_parser("embed"); p.add_argument("--input", required=True); p.add_argument("--out", required=True)
    p.add_argument("--config"); p.add_argument("--preset", default="paper_faithful"); p.add_argument("--subtype", default="PCM_16", choices=["PCM_16", "PCM_24", "FLOAT"])
    for operation in ("detect", "recover", "attack"):
        p = commands.add_parser(operation); p.add_argument("--input", required=True); p.add_argument("--metadata", required=True); p.add_argument("--out", required=True)
        if operation == "recover": p.add_argument("--force", action="store_true")
        if operation == "attack":
            p.add_argument("--kind", default="silence"); p.add_argument("--ratio", type=float, default=.2)
            p.add_argument("--seed", type=int, default=31); p.add_argument("--spec", help="JSON attack specification overrides command-line attack flags")
    p = commands.add_parser("prepare"); p.add_argument("--source", required=True); p.add_argument("--out", required=True)
    p.add_argument("--sr", type=int, default=44100); p.add_argument("--seconds", type=float, default=5)
    p.add_argument("--limit", type=int, default=100); p.add_argument("--category", default="speech")
    p.add_argument("--group-by", choices=["file", "speaker"], default="file"); p.add_argument("--split", choices=["auto", "dev", "test"], default="auto")
    p = commands.add_parser("experiment"); p.add_argument("--manifest", required=True, nargs="+"); p.add_argument("--suite", required=True)
    p.add_argument("--out", required=True); p.add_argument("--split", choices=["dev", "test"], default="test")
    p.add_argument("--limit", type=int); p.add_argument("--resume", action="store_true"); p.add_argument("--keep-audio", action="store_true")
    p = commands.add_parser("summarize"); p.add_argument("--run", required=True)
    p = commands.add_parser("serve"); p.add_argument("--host", default="127.0.0.1"); p.add_argument("--port", type=int, default=8000)
    p.add_argument("--workdir", default="outputs/web")
    args = parser.parse_args(argv)
    try:
        with threadpool_limits(limits=1):
            if args.command == "doctor":
                from .experiments import environment
                result = environment(); result["preset"] = preset().to_dict()
            elif args.command == "demo":
                out = fresh_directory(args.out); cfg = preset(args.preset)
                synthetic(out/"synthetic.wav", cfg.sr, args.duration)
                result = run_case(out/"synthetic.wav", out/"case", cfg, {"kind":"random_frames", "ratio":.2, "seed":31}, force=args.force, plots=True)
                result = {"synthetic_only": True, "status":result["status"], "metrics":result.get("metrics"), "out":str(out)}
                save_json(out/"demo_summary.json", result)
            elif args.command == "embed":
                cfg = Config.load(args.config) if args.config else preset(args.preset)
                result = embed_file(args.input, args.out, cfg, args.subtype)
            elif args.command in ("detect", "recover"):
                result = receive_file(args.input, args.metadata, args.out, recover=args.command=="recover", force=getattr(args,"force",False))
                result = {k:v for k,v in result.items() if k not in ("frames", "recovery_groups")}
            elif args.command == "attack":
                spec = load_json(args.spec) if args.spec else {"kind":args.kind, "ratio":args.ratio, "seed":args.seed}
                result = attack_file(args.input, args.metadata, args.out, spec).details
            elif args.command == "prepare":
                from .datasets import prepare_dataset
                result = prepare_dataset(args.source, args.out, sr=args.sr, seconds=args.seconds, limit=args.limit,
                                         category=args.category, group_by=args.group_by, split=args.split)
            elif args.command == "experiment":
                from .experiments import run_experiments
                result = run_experiments(args.manifest, args.suite, args.out, split=args.split, limit=args.limit, resume=args.resume, keep_audio=args.keep_audio)
            elif args.command == "summarize":
                from .experiments import summarize
                out = Path(args.run)
                rows = [load_json(p) for p in sorted((out/"checkpoints").glob("*.json"))]
                if not rows: raise ValueError("no checkpoints found")
                summarize(rows, out); result = {"cases":len(rows), "out":str(out)}
            elif args.command == "serve":
                if args.host not in ("127.0.0.1", "localhost", "::1") and not os.environ.get("N036_PASSWORD"):
                    raise ValueError("non-local binding requires N036_PASSWORD; use HTTPS reverse proxy before public exposure")
                import uvicorn
                from .web import create_app
                uvicorn.run(create_app(args.workdir), host=args.host, port=args.port)
                return 0
        print(json.dumps(json_ready(result), ensure_ascii=False, indent=2))
        if args.command == "experiment" and (result["counts"].get("failed",0) or result["counts"].get("invalid_config",0)):
            return 2
        if result.get("status") == "unsupported_alignment": return 3
        return 0
    except (ValueError, OSError, KeyError, RuntimeError) as exc:
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
