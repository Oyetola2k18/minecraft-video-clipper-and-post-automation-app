"""Shared export limits, resource locations and runtime configuration."""

from __future__ import annotations

from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
ROOT = PACKAGE_DIR.parent.parent if PACKAGE_DIR.parent.name == "src" else PACKAGE_DIR

ASSETS = PACKAGE_DIR / "assets"

WIDTH, HEIGHT, FPS = 1080, 1920, 30

MAX_SECONDS, MAX_BYTES, TARGET_BYTES = 480, 300_000_000, 285_000_000

TITLE_SECONDS = 5

VIDEO_EXTS = {
    ".mp4",
    ".mkv",
    ".mov",
    ".avi",
    ".webm",
    ".m4v",
    ".ts",
    ".mts",
    ".flv",
    ".wmv",
}

YOUTUBE = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"}

VERSION = "0.2.2"
