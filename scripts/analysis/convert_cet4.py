"""Slice the user's CET-4 listening archive into 5 s mono WAV covers.

Read-only with respect to the original archive; writes only into data/raw/cet4_listening.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(r"E:\hyc\study\学校\大学\大三\大三上\学术英语\四级学生听力")
OUT = Path("data/raw/cet4_listening")

# Deliberately span all nine units and all three container/codec families.
SELECTED = [
    ("Unit 1 Proposals", "4.1 Task 18 sa_Privacyd_podcast_080818.mp3"),
    ("Unit 1 Proposals", "4.1 Task 20 Panel discussion .mp3"),
    ("Unit 2 Technical Reports", "4.2 Task 16-Nobel Prize winnera.mp3"),
    ("Unit 3 Research Articles", "4.3 Task 14 Language.mp3"),
    ("Unit 4 Literature Reviews", "4.4 Task 16 Power transmission.aac"),
    ("Unit 4 Literature Reviews", "4.4 Task 20 JoelSelanikio_2013X-480p.mp4"),
    ("Unit 5 Research Article Introductions", "4.5 Task 18 NASA.mp3"),
    ("Unit 5 Research Article Introductions", "4.5 Task 19 Autism-Uta.aac"),
    ("Unit 6 Research Methods", "4.6 Task 13 El Nino prediction.mp3"),
    ("Unit 6 Research Methods", "4.7 Task 15 ArcticTundra_0.mp4"),
    ("Unit 7 Results and Discussions", "4.7 Task 18 Does money make you mean.mp3"),
    ("Unit 8 Research Article Conclusions", "4.8 Task 18 140428MindTeenDrivers.mp3"),
    ("Unit 9 Academic Abstracts", "4.9 Task 19 sa_d_podcast_100803.mp3"),
]


def duration(path: Path) -> float:
    p = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nokey=1:noprint_wrappers=1", str(path)],
        capture_output=True, text=True, check=True,
    )
    return float(p.stdout.strip())


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for i, (unit, name) in enumerate(SELECTED, 1):
        src = ROOT / unit / name
        if not src.is_file():
            raise FileNotFoundError(src)
        total = duration(src)
        # Skip intro music/jingles: start at 20% of the recording, cap at 60 s.
        offset = min(60.0, max(5.0, total * 0.2))
        dest = OUT / f"cet4_{i:02d}.wav"
        cmd = [
            "ffmpeg", "-v", "error", "-y", "-ss", f"{offset:.2f}", "-i", str(src),
            "-map", "0:a:0", "-vn", "-t", "5", "-ac", "1", "-ar", "44100",
            "-c:a", "pcm_s16le", str(dest),
        ]
        subprocess.run(cmd, check=True)
        print(f"{dest.name}: offset={offset:.1f}s total={total:.1f}s src={unit}/{name}")


if __name__ == "__main__":
    main()
