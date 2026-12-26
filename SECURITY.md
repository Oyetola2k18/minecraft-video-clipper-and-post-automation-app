# Security

Report issues that can expose API keys, queue history, private media or connected accounts through GitHub's private vulnerability reporting feature if available. Otherwise contact the maintainer privately and request a secure reporting channel. Describe the affected versions, impact and reproduction using synthetic data. Do not report real tokens or personal account details publicly.

- Keys belong in the masked connection dialog and remain in memory for that session.
- The publishing key is sent only to the Zernio API host over HTTPS, never to its signed media storage endpoint.
- Private logs, databases, credentials and media are excluded from version control.
- A pending post can still publish later. Check its status before sending another copy.
- The portable launcher is unsigned. Verify the supplied checksum and obtain a complete release from a trusted source.
- Revoke an exposed key in the provider dashboard immediately.

The app processes untrusted video with third-party binaries. Keep Python, Qt, FFmpeg, Deno and yt-dlp current and verify the upstream hashes when rebuilding.
