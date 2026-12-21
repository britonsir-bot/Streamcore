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

## Search and discovery

StreamCore V6 uses an in-process Windows metasearch layer. It does not require Docker or a separate hosted search service.

- **DDGS native metasearch:** broad web text, video, image and news result categories.
- **YouTube adapter:** optional yt-dlp metadata discovery, isolated from the general search layer.
- **Local library:** SQLite catalogue results remain available when external providers fail.
- **Unified results:** normalized title, provider, source URL, description, thumbnail, content type and playback method.
- **Metadata crawler:** `POST /api/crawler/inspect` extracts page title, description, Open Graph image and canonical URL from public HTML pages. It does not download media.
- **Provider health:** `GET /api/providers` reports configured discovery providers.

Search examples:
- `GET /api/search?q=space+documentary&source=all`
- `GET /api/search?q=space+documentary&source=video`
- `GET /api/search?q=space+documentary&source=image`
- `GET /api/search?q=space+documentary&source=news`
- `GET /api/search?q=space+documentary&source=library`

The crawler accepts only public HTTP/HTTPS URLs on standard ports, blocks non-public resolved IP addresses, does not follow redirects, checks robots.txt when available, limits HTML response size, and extracts metadata only. Provider availability and result quality depend on upstream services and their access policies. Search results are not guaranteed to have direct playable streams; unsupported items open at their source page.

Install the new dependencies by rerunning `run.ps1` after updating the branch, or manually install `requirements.txt`.

## Current development status
This is an integration baseline, not a claim that all V6 requirements are complete. Authentication, HTTP byte-range streaming, transcoding, full VLC transport controls, persistent crawler jobs, thumbnail caching, Android remote playback and automated Windows packaging remain to be completed and tested.
