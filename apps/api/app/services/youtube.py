from __future__ import annotations

import json
import subprocess
from collections import deque
from pathlib import Path
from typing import Callable, Optional, Union
from urllib.parse import urlparse

from .system import LocalToolError, convert_to_mp4, require_tool, run_command


YOUTUBE_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "music.youtube.com",
    "youtu.be",
}
PROGRESS_PREFIX = "__YTDLP_PROGRESS__|"
ProgressCallback = Callable[[dict[str, Optional[Union[float, int]]]], None]


def is_youtube_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
    except ValueError:
        return False
    return parsed.scheme in {"http", "https"} and (parsed.hostname or "").lower() in YOUTUBE_HOSTS


def fetch_metadata(url: str) -> dict:
    result = run_command(
        ["yt-dlp", "--dump-single-json", "--skip-download", "--no-playlist", url],
        timeout=180,
    )
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise LocalToolError("yt-dlp returned invalid metadata") from exc


def parse_progress_line(line: str) -> dict[str, float | int | None] | None:
    if not line.startswith(PROGRESS_PREFIX):
        return None

    values = line.removeprefix(PROGRESS_PREFIX).strip().split("|")
    if len(values) != 5:
        return None

    def number(value: str) -> float | None:
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    downloaded = number(values[0])
    total = number(values[1]) or number(values[2])
    return {
        "downloaded_bytes": int(downloaded) if downloaded is not None else None,
        "total_bytes": int(total) if total is not None else None,
        "speed": number(values[3]),
        "eta": number(values[4]),
    }


def download_video(
    url: str,
    destination_base: Path,
    progress_callback: ProgressCallback | None = None,
) -> Path:
    output_template = f"{destination_base}.%(ext)s"
    command = [
        "yt-dlp",
        "--no-playlist",
        "--restrict-filenames",
        "--newline",
        "--progress",
        "--progress-template",
        (
            "download:"
            f"{PROGRESS_PREFIX}"
            "%(progress.downloaded_bytes)s|%(progress.total_bytes)s|"
            "%(progress.total_bytes_estimate)s|%(progress.speed)s|%(progress.eta)s"
        ),
        "-f",
        "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/bv*+ba/b",
        "--merge-output-format",
        "mp4",
        "--remux-video",
        "mp4",
        "-o",
        output_template,
        url,
    ]
    require_tool(command[0])
    output: deque[str] = deque(maxlen=100)
    try:
        process = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        assert process.stdout is not None
        for line in process.stdout:
            output.append(line)
            progress = parse_progress_line(line)
            if progress is not None and progress_callback is not None:
                progress_callback(progress)
        return_code = process.wait()
    except OSError as exc:
        raise LocalToolError(f"yt-dlp failed to start: {exc}") from exc

    if return_code != 0:
        detail = "".join(output).strip() or "Unknown local tool error"
        raise LocalToolError(f"yt-dlp failed: {detail[-2000:]}")

    mp4_path = destination_base.with_suffix(".mp4")
    if mp4_path.exists():
        return mp4_path

    matches = sorted(destination_base.parent.glob(f"{destination_base.name}.*"))
    if not matches:
        raise LocalToolError("yt-dlp completed but no downloaded file was found")

    source = matches[0]
    convert_to_mp4(source, mp4_path)
    if source != mp4_path:
        source.unlink(missing_ok=True)
    return mp4_path
