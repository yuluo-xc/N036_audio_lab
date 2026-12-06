"""Build a whitelist-only handoff ZIP; excludes data, environments and private files."""
from pathlib import Path
import argparse
import hashlib
import json
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PATTERNS = ["README.md", "pyproject.toml", "requirements.txt", "constraints-tested.txt", "*.cmd", "Dockerfile", "compose.yaml", ".dockerignore", ".gitignore",
            "audio_watermark/*.py", "audio_watermark/presets/*.json", "audio_watermark/static/*",
            "configs/*.json", "docs/*.md", "tests/*.py", "examples/*.py",
            "scripts/*.py", "scripts/analysis/*.py", "deploy/*.conf", "deploy/*.sh"]


def main():
    p=argparse.ArgumentParser();p.add_argument('--out',required=True);args=p.parse_args()
    dest=Path(args.out).resolve()
    if dest.exists(): raise SystemExit('Output already exists; choose a new ZIP name instead of overwriting.')
    files=sorted({f for pattern in PATTERNS for f in ROOT.glob(pattern) if f.is_file()})
    if not (ROOT/'docs'/'PROJECT_REPORT.md').exists(): raise SystemExit('Finish docs/PROJECT_REPORT.md before packaging.')
    dest.parent.mkdir(parents=True,exist_ok=True)
    manifest={f.relative_to(ROOT).as_posix():hashlib.sha256(f.read_bytes()).hexdigest() for f in files}
    with zipfile.ZipFile(dest,'x',compression=zipfile.ZIP_DEFLATED) as archive:
        for file in files:
            if file.is_symlink() or ROOT not in file.resolve().parents: raise ValueError('Unexpected symlink/outside file')
            archive.write(file,'N036_audio_lab/'+file.relative_to(ROOT).as_posix())
        archive.writestr('N036_audio_lab/MANIFEST_SHA256.json',json.dumps(manifest,indent=2))
    digest=hashlib.sha256(dest.read_bytes()).hexdigest()
    dest.with_suffix('.sha256').write_text(digest+'  '+dest.name+'\n',encoding='ascii')
    print(json.dumps({'zip':str(dest),'files':len(files)+1,'bytes':dest.stat().st_size,'sha256':digest},ensure_ascii=False,indent=2))


if __name__=='__main__':main()
