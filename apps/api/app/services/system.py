from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Optional


class LocalToolError(RuntimeError):
    pass


class ToolUnavailableError(LocalToolError):
    pass


def tool_available(name: str) -> bool:
    return shutil.which(name) is not None


def require_tool(name: str) -> None:
    if not tool_available(name):
        raise ToolUnavailableError(
            f"{name} is not installed or is not available on PATH. See the README setup steps."
        )


def run_command(args: list[str], timeout: int = 3600) -> subprocess.CompletedProcess[str]:
    if not args:
        raise ValueError("Command arguments cannot be empty")
    require_tool(args[0])
    try:
        return subprocess.run(
            args,
            check=True,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        raise LocalToolError(f"{args[0]} timed out after {timeout} seconds") from exc
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or exc.stdout or "Unknown local tool error").strip()
        raise LocalToolError(f"{args[0]} failed: {detail[-2000:]}") from exc


def probe_duration(path: Path) -> float:
    result = run_command(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "json",
            str(path),
        ],
        timeout=120,
    )
    data = json.loads(result.stdout)
    return round(float(data["format"]["duration"]), 3)


def try_probe_duration(path: Path) -> float:
    try:
        return probe_duration(path)
    except (LocalToolError, KeyError, ValueError, json.JSONDecodeError):
        return 0.0


def extract_audio(video_path: Path, audio_path: Path) -> None:
    run_command(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(video_path),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-c:a",
            "pcm_s16le",
            str(audio_path),
        ]
    )


def convert_to_mp4(source: Path, destination: Path) -> None:
    run_command(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(source),
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            "-movflags",
            "+faststart",
            str(destination),
        ]
    )
