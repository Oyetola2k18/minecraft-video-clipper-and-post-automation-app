# User guide

Install or extract the full application as described in the [README](../README.md). Only process media you have permission to download, edit and publish.

## Editing and rendering

- Use **Add files** or drag one or more files into the editor.
- Use **Paste links** for individual video links, one per line. The app strips tracking and playlist parameters. It does not expand channel or playlist URLs.
- Fill the first heading line and optionally the yellow second line. Supply the original creator's credit as appropriate.
- Choose between full frame and 4:3 crop. Review the layout.
- Choose the export directory and start the queue. The app processes one source and one part at a time.
- When rendering finishes, inspect the exported parts in the posting queue.

**Pause** takes effect between complete downloads or clips. **Resume queue** retains validated clips. Existing embedded subtitles remain visible, and no transcription is generated.

## Posting

The posting queue orders parts by source and part number. For manual publishing, copy the caption, open TikTok Studio and choose the exported MP4. Mark the part as posted once it goes live. For direct publishing, follow the [account connection guide](publishing.md). Review and approve one part or a batch, and leave the app open while it publishes.

## Troubleshooting

| Symptom | What to do |
| --- | --- |
| Old error mentioning PYI, decompression or unicodedata.pyd | Upgrade to 0.2.0 or newer. The downloader now runs installed modules inside the bundled runtime. Resume queue checks for an already completed download. |
| Source unavailable | Confirm the source is accessible and you have permission. Add an authorised local copy if necessary. |
| Missing tool or runtime | Extract the entire portable ZIP to a fresh folder. Run Diagnose.cmd. For a source installation, verify FFmpeg, FFprobe and Deno are on PATH. |
| Heading too wide or unsupported | Shorten the title or use the second line. The font supports a limited character set. |
| Render failure | Check available storage, input validity and codec support. Leave space for the original source, outputs and temporary files. |
| API key rejected | Reconnect TikTok or make a suitable key in the Zernio dashboard. Never share your key in issue reports. |
| Post remains pending | Check its status in the app or dashboard. It may still go live. Avoid uploading a duplicate. |
| Daily publishing cap | Wait for the next available provider slot and use Check status before posting the next part. |
| Export file missing | Restore it to the original export directory. |

Diagnose.cmd verifies the package files, starts the runtime and renders a temporary synthetic sample without downloading or publishing actual content.

## Back up your history

Close Minecraft Studio and back up its history database and export folders. The SQLite database is outside the application program folder, so opening the updated portable build under the same Windows account retains it. Keep backups private because they can contain file paths and account identifiers. The Zernio key is stored only in the session.
