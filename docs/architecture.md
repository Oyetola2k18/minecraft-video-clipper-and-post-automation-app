# Architecture

The application is a local layered Python desktop app. Qt owns the interface and background threads, Python coordinates media and publishing workflows, FFmpeg processes video and SQLite stores durable queue history. No application server or AI model is required.

## Module boundaries

| Package | Responsibility |
| --- | --- |
| core.errors | Shared exceptions |
| core.rules | Link normalization, user-entered title layout and frame planning |
| core.models | Job dataclass, captions and posted transitions |
| core.store | SQLite transactions, local preferences and recovery |
| media.tools | Binary resolution, subprocess invocation and progress |
| media.source | Individual source acquisition and saved download recovery |
| media.inspection | FFprobe metadata and output validation |
| media.renderer | FFmpeg filters, previews, bitrate budget and encoding |
| media.exports | Atomic writes of captions and manifests |
| media.pipeline | Job orchestration, pause/resume and checkpoints |
| publishing.client | Zernio HTTPS transport, media upload and account status |
| publishing.workflow | Sequential delivery, consent checks and recovery |
| ui | Qt editor, workers, posting queue and connection dialogs |
| settings | Constants and resources |
| app | Startup, logging and process locking |

```mermaid
flowchart TD
    UI["Qt desktop UI"] --> Jobs["Media workflow"]
    UI --> Post["Publishing workflow"]
    Jobs --> Rules["Job model and rules"]
    Jobs --> Media["FFmpeg and yt-dlp"]
    Post --> Rules
    Jobs --> DB["SQLite queue"]
    Post --> DB
    Media --> Files["Local MP4 and caption files"]
    Post --> Files
    Post --> Z["Zernio HTTPS API"]
    Z --> T["TikTok"]
```

Core rules and storage are independent of Qt. Media subprocesses receive argument arrays rather than shell commands. Workers send results and progress through Qt signals. UI widgets never hold direct database connections.

The portable distribution contains the embedded CPython runtime, native Qt libraries, FFmpeg, FFprobe, Deno and installed yt-dlp modules. Its native launcher calls the same package as a source installation.

## Rendering

Let D be the source duration in seconds. The planner uses F = ceil(30 × D) frames and N = ceil(F / 14,400) parts. Part i, starting at zero, covers the half-open interval from floor(i × F / N) to floor((i + 1) × F / N).

| Source duration | Number of parts | Typical duration |
| --- | ---: | --- |
| 7 minutes | 1 | 7 minutes |
| 10 minutes | 2 | 5 minutes |
| 21 minutes | 3 | 7 minutes |
| 40 minutes | 5 | 8 minutes |

Adjacent ranges have no gaps or overlap. The largest range is at most 14,400 frames. Video is normalized to 30 fps, duplicated, scaled and blurred. The sharp foreground fits within a centred 1080 × 810 region or fills it with a crop. FFmpeg drawtext receives literal UTF-8 text files. It draws a white/yellow heading for five seconds and a part label for multipart exports.

The renderer encodes H.264 MP4, yuv420p and AAC stereo when audio is present. A duration-dependent bitrate budget targets 285,000,000 bytes. Validation checks actual size, resolution, frame count, streams and duration. Oversized exports receive up to two further encodes at reduced rates. Only validated files enter the posting queue.

## Persistent data

On Windows the app stores its history under `%LOCALAPPDATA%\MinecraftStudio\history.sqlite3`. The directory also contains rotating diagnostic logs and the single-instance lock.

| Table | Columns | Purpose |
| --- | --- | --- |
| queue | seq, id, source, payload, updated | Stable original order and serialized Job records |
| settings | name, value | Persistent output choice |

The queue payload is JSON containing source, heading, credit, crop, status, export folder, source fingerprint and parts. Each part records its file name, frame range, bytes, seconds, caption and posted flag. Direct publishing adds a delivery record with an account ID, request reference, optional provider post ID and phase. The API key is held in memory and not serialized.

Job folders contain validated MP4s, caption text files, parts.json and the optional source subfolder. Captions and manifests are replaced atomically. Local source files stay untouched. A fingerprint helps detect changes when continuing an incomplete render.

## Lifecycle

```mermaid
stateDiagram-v2
    [*] --> Queued
    Queued --> Working: Start
    Working --> Paused: Pause or reopen
    Working --> Error: Source or render failure
    Paused --> Working: Resume
    Error --> Working: Resume after fixing issue
    Working --> Ready: All clips validated
    Ready --> Posted: All parts confirmed
```

During direct publication the original request is saved before submission. A pending part can be queried after restart without resending it. Subsequent parts wait for the previous confirmation. See [publishing](publishing.md).

## Upgrade compatibility

The refactor preserves the SQLite schema, JSON field names, part metadata, export locations and Windows data directory of versions 0.1.0 and 0.2.0. JSON persistence does not depend on Python class module paths. Moving the classes therefore does not invalidate saved records. Close the previous app before upgrading, retain export folders and avoid reverting to a version that cannot interpret pending direct posts. Future incompatible database changes should include an explicit migration and a regression fixture.
