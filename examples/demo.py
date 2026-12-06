"""Compatibility example. Prefer `python -m audio_watermark demo --out ...`."""
import argparse
from datetime import datetime
from audio_watermark.pipeline import preset, run_case, synthetic, fresh_directory
from audio_watermark.io import json_ready
import json

if __name__ == '__main__':
    p=argparse.ArgumentParser();p.add_argument('--input');p.add_argument('--output-dir');p.add_argument('--duration',type=float,default=2)
    p.add_argument('--force',action='store_true');a=p.parse_args()
    root=fresh_directory(a.output_dir or 'outputs/example_'+datetime.now().strftime('%Y%m%d_%H%M%S'))
    source=a.input or synthetic(root/'synthetic.wav',duration=a.duration)
    result=run_case(source,root/'case',preset(),{'kind':'random_frames','ratio':.2,'seed':31},force=a.force,plots=True)
    print(json.dumps(json_ready(result.get('metrics',result)),ensure_ascii=False,indent=2))
