"""Offline package integrity and render self-test."""

import hashlib
import os
import sqlite3
import subprocess as sp
import sys
import tempfile
from pathlib import Path
from platform import platform

from minecraft_studio.settings import ROOT, VERSION

HERE = ROOT


def diagnose():
    print(f"Minecraft Studio {VERSION}   |   Offline self-test")
    print(platform(), sys.version)
    checksum = HERE / "SHA256SUMS.txt"
    if checksum.is_file():
        for line in checksum.read_text("utf-8").splitlines():
            digest, filename = line.split("  ", 1)
            with (HERE / filename).open("rb") as f:
                if hashlib.file_digest(f, "sha256").hexdigest() != digest:
                    raise RuntimeError(
                        "File missing or changed since packaging: " + filename
                    )
        print("Checked the package contents.")
    if (HERE / "runtime").is_dir():
        os.environ["QT_PLUGIN_PATH"] = str(HERE / "runtime" / "PySide6" / "plugins")
        os.environ["QT_QPA_PLATFORM_PLUGIN_PATH"] = str(
            HERE / "runtime" / "PySide6" / "plugins" / "platforms"
        )
    from PySide6.QtWidgets import QApplication

    from minecraft_studio.core.models import Job
    from minecraft_studio.core.store import Store
    from minecraft_studio.media.pipeline import run_job
    from minecraft_studio.media.tools import binary, toolcheck
    from minecraft_studio.ui.theme import setup_app
    from minecraft_studio.ui.window import StudioWindow

    app = QApplication.instance() or QApplication([])
    setup_app(app)
    print("Qt platform:", app.platformName())
    print("SQLite:", sqlite3.sqlite_version)
    if (HERE / "runtime").is_dir():
        from minecraft_studio.media.tools import downloader

        cmd = downloader()
        sp.run(
            cmd[:3]
            + [
                "-c",
                "import unicodedata, yt_dlp, yt_dlp_ejs, certifi, requests, brotli, ssl, http.client",
            ],
            check=True,
        )
        sp.run(cmd + ["--version"], check=True)
        print("Bundled link downloader passed its startup check.")
    print(toolcheck())
    with tempfile.TemporaryDirectory() as d:
        base = Path(d)
        store = Store(base / "test.sqlite")
        win = StudioWindow(store, base)
        win.show()
        app.processEvents()
        win.close()
        inp = base / "sample.mp4"
        sp.run(
            [
                binary("ffmpeg"),
                "-nostdin",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "testsrc2=size=320x180:rate=30:duration=1",
                "-c:v",
                "libx264",
                str(inp),
            ],
            check=True,
        )
        j = run_job(
            Job(str(inp), "DIAGNOSTIC", "TEST CLIP"),
            base,
            store,
            lambda m, r: print(m, f"{r:.0%}"),
        )
        if j.status != "Ready":
            raise RuntimeError(j.error)
        print("Passed the desktop, database and local render test.")
    print(
        "Temporary files removed. Live YouTube access and TikTok publishing were not tested."
    )


if __name__ == "__main__":
    diagnose()
