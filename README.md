# Minecraft Studio

A Windows desktop application that converts authorised landscape gameplay recordings into vertical video clips and publishes them to TikTok in sequence.

![Minecraft Studio editor](docs/images/editor.png)

[![Tests](https://github.com/Oyetola2k18/minecraft-video-clipper-and-post-automation-app/actions/workflows/ci.yml/badge.svg)](https://github.com/Oyetola2k18/minecraft-video-clipper-and-post-automation-app/actions/workflows/ci.yml)
![License](https://img.shields.io/badge/license-MIT-green)
![Python](https://img.shields.io/badge/Python-3.12%20%7C%203.13-blue)
![Version](https://img.shields.io/badge/version-0.2.3-lightgrey)

Minecraft Studio is an independent open-source project for creators who own or have permission to edit and republish source videos. Editing runs locally and requires no AI service, transcription model or subscription.

## Features

- Add local video files or a list of individual YouTube links for videos you have permission to download.
- Supply the heading and creator credit manually.
- Split footage into evenly sized parts of at most **8 minutes**.
- Compose a 1080 × 1920 portrait video with a sharp central frame and a synchronized blurred background.
- Show a two-line heading for five seconds and a persistent part number on multi-part videos.
- Export H.264 MP4 at 30 fps, with AAC audio when present, validating each part against the **300 MB** limit.
- Pause, resume and recover usable downloads. Keep the queue and posting history in SQLite.
- Publish manually through TikTok Studio or connect Zernio for optional direct posting.
- Review each clip, edit captions, approve a batch and publish its parts in order.
- Check remote publication status and recover interrupted submissions without automatically sending another copy.

Subtitles embedded in the source picture remain visible. Separate subtitle tracks are ignored.

## Quick start

### Portable Windows application

If you already have a portable release, close the old instance, extract the complete new release to a fresh folder and open **MinecraftStudio.exe**. Keep the existing export folders. History is retained under the same Windows user account.

Use the [portable build instructions](docs/packaging.md) to create the Windows package from the repository. Source code and third-party binaries are managed separately. The repository itself does not contain a prebuilt runtime.

### Run from source

Requirements

- Python 3.12 or 3.13.
- FFmpeg and FFprobe on PATH, including libx264, AAC and drawtext support.
- Deno on PATH for the optional link downloader.
- Windows 11 x64 for the primary deployment. Linux is used for development and offline testing.

Install [FFmpeg](https://ffmpeg.org/download.html) and [Deno](https://docs.deno.com/runtime/getting_started/installation/) separately. Verify that both tools work in PowerShell.

```powershell
git clone https://github.com/Oyetola2k18/minecraft-video-clipper-and-post-automation-app.git
cd minecraft-video-clipper-and-post-automation-app

py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m minecraft_studio
```

On Linux, use `python3 -m venv .venv` and `.venv/bin/python` in place of the Windows Python executable.

### Create and publish clips

1. Add local files or authorised video links.
2. Enter a heading and creator credit for each source. Choose **Full frame** or **4:3 crop**.
3. Choose an output folder and press **Start queue**.
4. When the exports are ready, open the **Posting queue**.
5. Select the next part. To publish manually, copy the caption, open TikTok Studio and mark the part as posted once it goes live.
6. For direct publishing, use **Connect TikTok**, following the setup below.

![Minecraft Studio posting queue](docs/images/posting.png)

### Optional Zernio connection

1. Sign in to [Zernio](https://zernio.com) and connect TikTok through its dashboard.
2. Create a posting-capable [API key](https://zernio.com/dashboard/api-keys) with access to your selected account.
3. Choose **Posting queue → Connect TikTok**. Paste the key into the masked field, load the accounts and select the destination.
4. Choose **Review & post**. Review each clip and caption. Choose the audience, interaction settings and disclosure. Explicitly approve publication.
5. The app streams the approved MP4s to Zernio and checks each publication before uploading the next part.

The key is session-only. No YouTube API key is needed. Zernio receives selected videos and captions during connected publishing. See its [pricing](https://zernio.com/pricing) and [TikTok posting limits](https://docs.zernio.com/platforms/tiktok/posts). The app has no daily rendering quota. External publishing limits may apply.

## How it works

```mermaid
flowchart TD
    A["Local file or authorised video link"] --> B["Source acquisition and inspection"]
    B --> C["Split plan"]
    C --> D["FFmpeg render"]
    D --> E{"Valid MP4?"}
    E -->|No| F["Retry or report error"]
    E -->|Yes| G["Save file, caption and checkpoint"]
    G --> H{"Next part?"}
    H -->|Yes| D
    H -->|No| I["Posting queue"]
    I --> J["Review and consent"]
    J --> K["Manual Studio or Zernio"]
    K --> L["Confirm publication"]
```

The pipeline calculates contiguous intervals on a 30 fps timeline and validates actual output sizes. Completed exports and publishing transitions are saved locally. If a submit response is lost, the app can look up the original request.

## Repository structure

```text
src/minecraft_studio/
├── app.py            # Startup, logging, single-instance lock
├── settings.py       # Shared limits and paths
├── core/             # Model, rules and SQLite persistence
├── media/            # Download, inspect, render, export, resume
├── publishing/       # Zernio transport and delivery workflow
├── ui/               # Qt editor, queue, dialogs and preview
├── assets/           # Fonts and original desktop assets
└── diagnostics.py    # Offline diagnostic and sample render

tests/                # Offline unit and integration tests
packaging/            # Windows launcher and portable builder
docs/                 # Architecture, user guide and packaging
licenses/             # Third-party notices
.github/              # CI and contribution templates
```

## Development

Run the test suite and static checks from the repository root after installing development dependencies.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
```

Set `QT_QPA_PLATFORM=offscreen` before running tests on a machine without a display. Tests use generated footage, temporary databases and simulated publishing responses. They do not require real account credentials or publish anything. GitHub Actions runs the checks when code is pushed.

For a diagnostic, run `python -m minecraft_studio.diagnostics` in the activated virtual environment. The portable distribution also includes **Diagnose.cmd**.

## Documentation

- [Architecture and design](docs/architecture.md)
- [User guide and troubleshooting](docs/user-guide.md)
- [Publishing and data handling](docs/publishing.md)
- [Windows packaging](docs/packaging.md)
- [Contributing](CONTRIBUTING.md)
- [Security](SECURITY.md)
- [Release history](CHANGELOG.md)

## Project status

Version 0.2.2 caps new YouTube downloads at 720p by default. Choose up to 1080p in the link dialog for the entire batch. At the selected resolution, 30 fps is preferred when available. Saved downloads are reused. Local files and export compression are unchanged.

Version 0.2.1 reorganizes the original 0.2.0 application into an installable Python package and preserves existing SQLite records and part checkpoints. Local rendering, offline download conversion and simulated sequential publishing are covered by automated tests. The application has been exercised with Qt offscreen and FFmpeg on Linux. The new unsigned Windows package still needs a native Windows smoke test. Live YouTube downloading and TikTok publishing depend on external services and account authorisation.

## Responsible use and licensing

Only process and publish media you have permission to use. Credit does not replace permission. TikTok may set separate requirements for Creator Rewards. The app does not control program eligibility, account region or audience distribution.

The original application code is licensed under the [MIT License](LICENSE). Dependencies and fonts retain their own licenses. See [third-party notices](licenses/NOTICE.txt). Review the redistribution requirements before distributing a portable package containing third-party binaries.

Minecraft Studio is independent of Mojang, Microsoft, YouTube, TikTok and Zernio.

## Schedule TikTok posts

In Posting queue, open Review & post. Post now waits for each publication before sending the next part. Schedule via Zernio uses your PC clock and time zone. Choose the first date and time and, for batches, the minutes between parts (default 60). Review and approve every part. The app uploads the files immediately, so leave enough time for the entire batch. A slot with less than one minute remaining after upload is rejected locally. Earlier accepted posts stay scheduled.

Keep the app open until submission finishes. Zernio handles delivery afterwards. Manage changes and cancellations in Zernio. The queue shows the original requested time. Use Check status in source order after publication to unlock the next part. Provider limits or failures may delay posts or change their actual order.
