# Changelog

## 0.2.3

- Choose Post now or Schedule via Zernio with local date, time and spacing for batches.

## 0.2.2

- Limit YouTube downloads to 720p by default with an optional 1080p limit per batch. Prefer 30 fps.

## 0.2.1

- Introduced an installable Python package with a standard src layout.
- Separated core rules, queue models and SQLite persistence.
- Split the media engine into tool discovery, source acquisition, validation, rendering, exports and job orchestration.
- Separated the Zernio HTTP client and delivery workflow.
- Split UI shared widgets, worker threads and posting controls.
- Added MIT licensing, source installation, contributor and security guides, architecture documentation and CI.
- Retained existing workspace history and per-part posting state.

## 0.2.0

- Added optional Zernio direct posting, per-part review, account limits and consent, streamed uploads, and status recovery.
- Eliminated the PyInstaller downloader's temporary runtime extraction by using separately installed yt-dlp modules.
- Added reuse of usable completed downloads and improved downloader error reporting.

## 0.1.0

- Initial portable Windows editor with multiple files or individual links.
- Heading, crop preview, vertical composition, balanced multipart splitting and compression.
- Persistent SQLite queue, pause/resume and manual posting checklist.
