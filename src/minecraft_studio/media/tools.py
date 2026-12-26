"""External tool discovery, subprocess invocation and diagnostics."""

from __future__ import annotations

import logging
import os
import re
import shutil
import subprocess as sp
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

from minecraft_studio.core.errors import StudioError
from minecraft_studio.settings import ROOT

LOG = logging.getLogger("studio")


NO_WINDOW = getattr(sp, "CREATE_NO_WINDOW", 0)


Progress = Callable[[str, float], None]


def binary(name: str) -> str:
    local = ROOT / "tools" / (name + (".exe" if os.name == "nt" else ""))
    if local.is_file():
        return str(local)
    if (ROOT / "runtime").exists():
        raise StudioError(
            f"{name} is missing. Extract the complete Windows ZIP into a new folder."
        )
    path = shutil.which(name)
    if not path:
        raise StudioError(
            f"{name} was not found. Install it or use the complete Windows package."
        )
    return str(Path(path).resolve())


def downloader() -> list[str]:
    runtime = ROOT / "runtime"
    if runtime.is_dir():
        for name in (
            "python.exe",
            "unicodedata.pyd",
            "yt_dlp/__main__.py",
            "yt_dlp_ejs/__init__.py",
            "certifi/cacert.pem",
        ):
            if not (runtime / name).is_file():
                raise StudioError(
                    "Missing downloader component "
                    + name
                    + ". Extract the full ZIP into a new folder and run Diagnose.cmd."
                )
        return [str(runtime / "python.exe"), "-B", "-I", "-m", "yt_dlp"]
    return [sys.executable, "-B", "-m", "yt_dlp"]


def toolcheck() -> str:
    lines = []
    for tool in ("ffmpeg", "ffprobe", "yt-dlp", "deno"):
        try:
            cmd = (
                [*downloader(), "--version"]
                if tool == "yt-dlp"
                else [
                    binary(tool),
                    "-version" if tool.startswith("ff") else "--version",
                ]
            )
            r = sp.run(
                cmd,
                capture_output=True,
                timeout=20,
                creationflags=NO_WINDOW,
                check=False,
            )
            line = (r.stdout or r.stderr).decode("utf8", "replace").splitlines()
            lines.append(
                f"{tool}   •   "
                + (line[0][:90] if r.returncode == 0 and line else "Check installation")
            )
        except (OSError, StudioError, sp.TimeoutExpired) as exc:
            lines.append(f"{tool}   •   {exc}")
    return "\n".join(lines)


def brief_error(data: bytes) -> str:
    message = data.decode("utf8", "replace").strip()
    return re.sub(r"https?://\S+", "[link]", message)[-650:]


def run_progress(args: list[str], work: Path, callback: Callable[[str], None]):
    # Keep stderr off the progress pipe. Process one progress line at a time.
    with tempfile.TemporaryFile() as err:
        p = sp.Popen(
            args,
            cwd=work,
            stdout=sp.PIPE,
            stdin=sp.DEVNULL,
            stderr=err,
            creationflags=NO_WINDOW,
            text=True,
            encoding="utf8",
            errors="replace",
        )
        try:
            with p.stdout:
                for line in p.stdout:
                    callback(line.strip())
            code = p.wait()
        finally:
            if p.poll() is None:
                p.kill()
                p.wait()
        if code:
            err.seek(max(0, err.tell() - 4096))
            reason = brief_error(err.read())
            raise StudioError(
                reason or f"{Path(args[0]).name} exited with code {code}."
            )
