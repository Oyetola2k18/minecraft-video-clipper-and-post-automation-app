# Windows x64 packaging

The portable package contains the application sources under src/minecraft_studio. You can edit its Python modules without rebuilding the launcher. Work on a copy. After edits, Diagnose.cmd will report that the package differs from the release manifest.

To rebuild an unmodified version, start with the project directory, a separate dependency directory and an unused destination. The dependency directory takes the following files.

| File | Source |
| --- | --- |
| python-3.13.17-embed-amd64.zip | [Python embedded distribution](https://www.python.org/ftp/python/3.13.17/python-3.13.17-embed-amd64.zip) |
| win/pyside6_essentials-6.9.3-cp39-abi3-win_amd64.whl | [PySide6 Essentials](https://pypi.org/project/PySide6-Essentials/6.9.3/#files) |
| win/shiboken6-6.9.3-cp39-abi3-win_amd64.whl | [Shiboken](https://pypi.org/project/shiboken6/6.9.3/#files) |
| ffmpeg-release-essentials.zip | [Gyan FFmpeg release essentials](https://www.gyan.dev/ffmpeg/builds/) version 9.1 |
| yd_win/brotli-1.2.1-cp313-cp313-win_amd64.whl | [PyPI](https://pypi.org/project/brotli/1.2.1/#files) |
| yd_win/certifi-2026.11.20-py3-none-any.whl | [PyPI](https://pypi.org/project/certifi/2026.11.20/#files) |
| yd_win/charset_normalizer-3.5.3-cp313-cp313-win_amd64.whl | [PyPI](https://pypi.org/project/charset-normalizer/3.5.3/#files) |
| yd_win/idna-3.21-py3-none-any.whl | [PyPI](https://pypi.org/project/idna/3.21/#files) |
| yd_win/requests-2.34.2-py3-none-any.whl | [PyPI](https://pypi.org/project/requests/2.34.2/#files) |
| yd_win/urllib3-2.8.0-py3-none-any.whl | [PyPI](https://pypi.org/project/urllib3/2.8.0/#files) |
| yd_win/yt_dlp_ejs-0.9.0-py3-none-any.whl | [PyPI](https://pypi.org/project/yt-dlp-ejs/0.9.0/#files) |
| yt_dlp-2026.12.12-py3-none-any.whl | [PyPI](https://pypi.org/project/yt-dlp/2026.12.12/#files) |
| deno.zip | [Deno 2.9.10](https://github.com/denoland/deno/releases/tag/v2.9.10), Windows x86_64 MSVC archive |
| MinecraftStudio.exe | Build the local launcher as shown below |

The assembly script checks the upstream archives and tool binaries against pinned SHA-256 hashes. Moving release URLs can change. If updating, obtain the source notices and verify the new hashes with the publishers before changing the pins.

Use Zig 0.13.0 on PATH to build the native GUI launcher. Run these commands from the repository root. Place verified dependencies in builddeps.

```text
cd packaging
zig rc /fo launcher.res launcher.rc
zig cc -target x86_64-windows-gnu -municode -Wl,--subsystem,windows -O2 -s launcher.c launcher.res -o ../builddeps/MinecraftStudio.exe -luser32
cd ..
python packaging/assemble.py builddeps "dist/Minecraft Studio"
```

The included studio.ico is ready to use. To regenerate the matching icon and brand image from Qt primitives, run make_icon.py with PySide6 Essentials installed. The launcher starts the adjacent runtime with isolated imports. The runtime path file includes the standard library, runtime folder and source directory. Use a separate Python installation for development and building.

Zip the whole distribution folder and extract a fresh test copy on Windows. Run Diagnose.cmd before releasing to other users.


## Dependency notices

The source distribution contains application code, fonts and packaging scripts. Dependency binaries are omitted from Git. When distributing a portable package, review the [third-party notices](../licenses/NOTICE.txt), including the obligations for corresponding source for FFmpeg, Qt and other components, compatible library replacement and license attribution.

Checksums detect content changes relative to the assembled archive. Checksums alone do not establish independent trust in an unsigned release.
