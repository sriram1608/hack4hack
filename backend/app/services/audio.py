import re
import subprocess
from pathlib import Path
import imageio_ffmpeg


def get_ffmpeg() -> str:
    """Return path to the bundled ffmpeg binary."""
    return imageio_ffmpeg.get_ffmpeg_exe()


def probe_duration_sec(audio_path: Path) -> float:
    """Return audio duration in seconds via ffmpeg stderr probe."""
    cmd = [get_ffmpeg(), "-i", str(audio_path)]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", proc.stderr)
    if not match:
        return 0.0
    hours, mins, secs = int(match.group(1)), int(match.group(2)), float(match.group(3))
    return round(hours * 3600 + mins * 60 + secs, 2)


def slice_audio_clip(audio_path: Path, out_path: Path, start_sec: float, end_sec: float, pad_sec: float = 1.0) -> Path:
    """Slice an evidence MP3 clip around [start_sec, end_sec] with optional padding."""
    clip_start = max(0.0, start_sec - pad_sec)
    duration = max(2.0, (end_sec - start_sec) + (2 * pad_sec))
    cmd = [
        get_ffmpeg(),
        "-y",
        "-ss",
        f"{clip_start:.2f}",
        "-t",
        f"{duration:.2f}",
        "-i",
        str(audio_path),
        "-ac",
        "1",
        "-ar",
        "16000",
        "-b:a",
        "64k",
        str(out_path),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return out_path
