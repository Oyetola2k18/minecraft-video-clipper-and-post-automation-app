"""Create a new offline, uninstalled x64 distribution from verified local input files."""

from __future__ import annotations

import hashlib
import shutil
import sys
import zipfile
from pathlib import Path

SOURCE = Path(__file__).resolve().parent.parent
HASHES = {
    "python-3.13.17-embed-amd64.zip": "9e35319bffedab8b36ad44d8f377cb4f1733bcec257a0b6d04d94f01486ddb38",
    "win/pyside6_essentials-6.9.3-cp39-abi3-win_amd64.whl": "21f98077c135864473089e59a6a0bd828e64c6644b3dd7267b102da4a2ee8f21",
    "win/shiboken6-6.9.3-cp39-abi3-win_amd64.whl": "f1498176d2d5bcade7d662e1fc5143980fb008b6c78b966289d29a4ae86cd0c6",
    "ffmpeg-release-essentials.zip": "b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd",
    "deno.zip": "a450f28de01bcad49005eb4a1963883e871c19a0a1f642292882e5d079f3482d",
    "yt_dlp-2026.12.12-py3-none-any.whl": "76b13e5485f34841bf10807be1103bb9d8e0551c0aef9aedbfd0e8eb69d9d974",
    "yd_win/yt_dlp_ejs-0.9.0-py3-none-any.whl": "26645e3c6ef8cf9fe1ecd99fbbc56c4e2571ee00d0e405bf042b8ceeed55659b",
    "yd_win/certifi-2026.11.20-py3-none-any.whl": "7422df25243767b9877031a2248cb14d09ddac9beee846f4cef3d5c9191d488f",
    "yd_win/brotli-1.2.1-cp313-cp313-win_amd64.whl": "e6c4fa55eab6b5684b33239597876a18a35ce1280b63ab960164032afbb8783f",
    "yd_win/charset_normalizer-3.5.3-cp313-cp313-win_amd64.whl": "cb18428af7399e0a6f7e3b45f110d57a1a47cf07fd4b3ce50e2366d99a38959a",
    "yd_win/idna-3.21-py3-none-any.whl": "387ab0bbea1ee7a196ea5b24eb007bad0242cc3127fe96713939942bc9e720d7",
    "yd_win/requests-2.34.2-py3-none-any.whl": "2a0d60c172f83ac6ab31e4554906c0f3b3588d37b5cb939b1c061f4907e278e0",
    "yd_win/urllib3-2.8.0-py3-none-any.whl": "0cf3cae568d36aa9576b28dfb35f11328f1cb974ca7647d9475ebb86c75ac6e3",
}


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def assemble(deps, dist):
    for name, h in HASHES.items():
        if sha(deps / name) != h:
            raise ValueError("Verify the dependency before using this build: " + name)
    if dist.exists():
        raise FileExistsError("Choose a new distribution directory.")
    # Copy only known release inputs, even when the repository contains
    # development credentials, local videos or arbitrary untracked files.
    dist.mkdir(parents=True)
    for name in ("src", "tests", "docs", "licenses", "packaging"):
        shutil.copytree(
            SOURCE / name,
            dist / name,
            ignore=shutil.ignore_patterns(
                "__pycache__",
                "*.pyc",
                "*.res",
                "*.obj",
                "*.exe",
                "*.egg-info",
                ".ruff_cache",
                ".pytest_cache",
                ".git",
            ),
        )
    for name in (
        "README.md",
        "LICENSE",
        "START-HERE.txt",
        "Diagnose.cmd",
        "pyproject.toml",
        "CHANGELOG.md",
        "CONTRIBUTING.md",
        "SECURITY.md",
    ):
        shutil.copy2(SOURCE / name, dist / name)
    shutil.copy2(deps / "MinecraftStudio.exe", dist / "MinecraftStudio.exe")
    runtime = dist / "runtime"
    tools = dist / "tools"
    tools.mkdir()
    with zipfile.ZipFile(deps / "python-3.13.17-embed-amd64.zip") as z:
        z.extractall(runtime)
    (runtime / "python313._pth").write_text(
        "python313.zip\n.\n..\\src\n..\n", encoding="ascii"
    )
    (runtime / "qt.conf").write_text(
        "[Paths]\nPlugins=PySide6/plugins\n", encoding="ascii"
    )
    needed = {f"Qt6{m}.dll" for m in ("Core", "Gui", "Widgets", "Test", "Svg")}
    needed.update({f"Qt{m}.pyd" for m in ("Core", "Gui", "Widgets", "Test", "Svg")})
    needed.update(
        {
            "pyside6.abi3.dll",
            "msvcp140.dll",
            "msvcp140_1.dll",
            "msvcp140_2.dll",
            "vcruntime140.dll",
            "vcruntime140_1.dll",
            "concrt140.dll",
        }
    )
    for wheel in list(HASHES)[1:3]:
        with zipfile.ZipFile(deps / wheel) as z:
            for name in z.namelist():
                p = Path(name)
                keep = name.startswith("shiboken6/") and p.suffix in {
                    ".py",
                    ".dll",
                    ".pyd",
                }
                if name.startswith("PySide6/"):
                    keep = (
                        p.name in needed
                        or p.suffix == ".py"
                        or p.name
                        in {
                            "qwindows.dll",
                            "qoffscreen.dll",
                            "qminimal.dll",
                            "qjpeg.dll",
                            "qico.dll",
                            "qsvg.dll",
                            "qgif.dll",
                            "qwebp.dll",
                        }
                    )
                if ".dist-info/" in name and (
                    "license" in name.lower() or name.endswith("/METADATA")
                ):
                    keep = True
                if keep:
                    z.extract(name, runtime)
    with zipfile.ZipFile(deps / "ffmpeg-release-essentials.zip") as z:
        for tool in ["ffmpeg.exe", "ffprobe.exe"]:
            n = next(p for p in z.namelist() if p.endswith("/bin/" + tool))
            with z.open(n) as src, (tools / tool).open("wb") as out:
                shutil.copyfileobj(src, out)
    with zipfile.ZipFile(deps / "deno.zip") as z:
        z.extract("deno.exe", tools)
    # The downloader runs from real files alongside the embedded interpreter.
    # Never unpack a second Python runtime into the user's temporary folder.
    for wheel in list(HASHES)[5:]:
        with zipfile.ZipFile(deps / wheel) as z:
            for name in z.namelist():
                root = name.split("/", 1)[0]
                if not root.endswith(".data"):
                    z.extract(name, runtime)
    manifest = "".join(
        sha(p) + "  " + p.relative_to(dist).as_posix() + "\n"
        for p in sorted(dist.rglob("*"))
        if p.is_file()
    )
    (dist / "SHA256SUMS.txt").write_text(manifest, encoding="utf8")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(
            "Usage: python packaging/assemble.py DEPENDENCIES NEW_OUTPUT_DIRECTORY"
        )
    assemble(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
