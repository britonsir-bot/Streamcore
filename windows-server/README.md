# StreamCore + VLC Media Server (Windows)

This repository is being developed as a two-part system:

- **Windows server/desktop:** native PySide6 desktop application, FastAPI LAN API, SQLite media catalogue, local folder scanning, thumbnail-based search UI and VLC discovery.
- **Android client:** existing StreamCore Kotlin/Jetpack Compose app, extended to connect to the Windows API and render thumbnail search results.

## Windows quick start
1. Install 64-bit Python 3.12 and VLC 64-bit.
2. Open PowerShell in `windows-server`.
3. Run `Set-ExecutionPolicy -Scope Process Bypass`.
4. Run ` .\\run.ps1`.

Add absolute media folders to `windows-server/config.yaml` under `paths.media_roots`, restart and use Scan.

Default API: `http://127.0.0.1:8765`. To allow Android/LAN access set `server.lan_enabled: true`, allow TCP port 8765 on Windows Firewall for Private networks, and connect using the Windows PC's LAN IPv4 address. Do not expose this unauthenticated development API to the public Internet.

## Search
- Local-library search is backed by SQLite after scanning configured media roots.
- Public YouTube discovery uses yt-dlp metadata search and returns real titles/channels/thumbnails. Selecting a YouTube result opens its YouTube page; it does not bypass account, age, region, paywall or platform restrictions.
- Local media thumbnails are currently optional; online provider thumbnails are returned directly. FFmpeg poster extraction and full playback integration are follow-up work.

## Current development status
This is an integration baseline, not a claim that all V6 requirements are complete. Authentication, HTTP byte-range streaming, transcoding, full VLC transport controls, persistent crawler jobs, thumbnail caching, Android remote playback and automated Windows packaging remain to be completed and tested.
