"""Verify a release in a separate extraction path and interpreter.

--shared-deps is a faster local handoff check, NOT a clean dependency-install
proof. Without it, installs the full project into an isolated virtualenv.
"""
from pathlib import Path, PurePosixPath
import argparse
import hashlib
import json
import subprocess
import sys
import venv
import zipfile


def main():
    p=argparse.ArgumentParser();p.add_argument('--zip',required=True);p.add_argument('--out',required=True);p.add_argument('--shared-deps',action='store_true');args=p.parse_args()
    root=Path(args.out).resolve();root.mkdir(parents=True,exist_ok=False)
    extracted=root/'unpacked';extracted.mkdir()
    with zipfile.ZipFile(args.zip) as z:
        if len(z.infolist())>1000 or sum(f.file_size for f in z.infolist())>50*1024*1024: raise ValueError('Unexpected archive size')
        for info in z.infolist():
            rel=PurePosixPath(info.filename)
            if rel.is_absolute() or '..' in rel.parts or '\\' in info.filename or (info.external_attr>>16)&0o170000==0o120000:
                raise ValueError('Unsafe ZIP entry')
            dest=extracted.joinpath(*rel.parts)
            if info.is_dir(): dest.mkdir(parents=True,exist_ok=True);continue
            dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(z.read(info))
    project=extracted/'N036_audio_lab'
    manifest=json.loads((project/'MANIFEST_SHA256.json').read_text())
    for name,expected in manifest.items():
        path=project/name
        if hashlib.sha256(path.read_bytes()).hexdigest()!=expected: raise ValueError('Hash mismatch: '+name)
    assert not (project/'.venv').exists() and not list(project.rglob('*.pdf'))
    env=root/'verify_env';venv.EnvBuilder(with_pip=True,system_site_packages=args.shared_deps).create(env)
    python=env/('Scripts/python.exe' if sys.platform=='win32' else 'bin/python')
    commands=[]
    if args.shared_deps:
        commands.append([str(python),'-m','pip','install','--timeout','180','soundfile==0.13.1','python-multipart==0.0.20','threadpoolctl==3.6.0'])
        commands.append([str(python),'-m','pip','install','--no-deps','--no-build-isolation','-e',str(project)])
    else:
        commands.append([str(python),'-m','pip','install','--timeout','180','-e',str(project)+'[test]'])
    commands.extend([
        [str(python),'-c',"import audio_watermark; from pathlib import Path; p=Path(audio_watermark.__file__).resolve(); print(p); assert Path.cwd() in p.parents"],
        [str(python),'-m','pytest','tests','-q'],
        [str(python),'-m','audio_watermark','demo','--out','outputs/zip_demo'],
    ])
    for index,command in enumerate(commands):
        result=subprocess.run(command,cwd=project,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=600)
        (root/f'command_{index}.log').write_text(result.stdout+'\n'+result.stderr,encoding='utf-8')
        print(result.stdout)
        if result.returncode: raise SystemExit(f'Command {index} failed; inspect {root}')
    result={'verified_zip':str(Path(args.zip).resolve()),'files_hashed':len(manifest),'shared_dependencies':args.shared_deps,
            'result':'tests and CLI demo passed from extracted path','project':str(project)}
    (root/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':main()
