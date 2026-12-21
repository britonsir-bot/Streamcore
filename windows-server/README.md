# StreamCore + VLC Media Server (Windows)

This repository is being developed as a two-part system:

- **Windows server/desktop:** native PySide6 streaming-first desktop application, FastAPI API, SQLite catalogue, local folder scanning and VLC integration.
- **Android client:** existing StreamCore Kotlin/Jetpack Compose app, extended to connect to the Windows API and render thumbnail search results.

## Windows quick start
1. Install 64-bit Python 3.12 and VLC 64-bit.
2. Open PowerShell in `windows-server`.
3. Run `Set-ExecutionPolicy -Scope Process Bypass`.
4. Run ` .\\run.ps1`.

Add absolute media folders to `windows-server/config.yaml` under `paths.media_roots`, restart and use Scan.

Default API: `http://127.0.0.1:8765`. To allow Android/LAN access set `server.lan_enabled: true`, allow TCP port 8765 on Windows Firewall for Private networks, and connect using the Windows PC's LAN IPv4 address. Do not expose this unauthenticated development API to the public Internet.

## Desktop application experience

The Windows desktop is organised as a streaming application rather than a server-only control panel.

Primary navigation:
- Home, Discover, Movies, Series, Web, Video, My Library and History.
- Management: Crawler Manager, Downloads and Tasks, VLC Playback, Server Dashboard and Settings.

The current desktop milestone provides the navigation shell, catalogue-backed content grids, unified search, local library listing and scanning, source registration, and crawler job/source inspection. The crawler remains a metadata discovery service: the catalogue supplies content to the streaming interface. A catalogue record is not assumed to be playable; unsupported sources open externally. Full media detail pages, home recommendation shelves, watch progress/history, and richer VLC transport controls remain follow-up work.

## Search and discovery

StreamCore V6 uses an in-process Windows metasearch layer. It does not require Docker or a separate hosted search service.

- **DDGS native metasearch:** broad web text, video, image and news result categories.
- **YouTube adapter:** optional yt-dlp metadata discovery, isolated from the general search layer.
- **Local library:** SQLite catalogue results remain available when external providers fail.
- **Unified results:** normalized title, provider, source URL, description, thumbnail, content type and playback method.
- **Metadata crawler:** persistent SQLite source registry, background job queue, retry tracking and metadata catalogue. It extracts title, description, Open Graph artwork, canonical URL, publisher/site name, author, publication date, duration, keywords and language from public HTML pages; it does not download media.
- **Catalogue persistence:** crawled pages remain searchable across restarts and appear in unified web search.
- **Queue controls:** add sources, enqueue one-off URLs, inspect job state and browse the saved catalogue.
- **Provider health:** `GET /api/providers` reports configured discovery providers.

Crawler API:
- `POST /api/crawler/sources` with JSON `{"url":"https://example.org","label":"Example source","max_depth":2,"max_pages":200,"max_links_per_page":40,"recrawl_interval_hours":24}` registers a source and queues its first metadata fetch. Policy fields are optional and fall back to crawler config defaults.
- `GET /api/crawler/sources` lists registered sources.
- `POST /api/crawler/jobs` with JSON `{"url":"https://example.org/article"}` queues a one-off URL.
- `GET /api/crawler/jobs?status=pending` lists queued work; supported states are pending, running, completed and failed.
- `GET /api/catalogue?q=documentary` searches persistent crawled metadata.
- `GET /api/catalogue/{id}` returns one catalogue record.

The worker is single-threaded and SQLite-backed. It resumes pending jobs after restart, recovers stale running jobs, retries failed jobs up to the configured attempt count, and upserts records by canonical URL. A registered source is restricted to its original scheme/host/port; external links, non-HTTP schemes and fragment-only duplicates are not enqueued. The crawler does not execute JavaScript, download media, follow redirects or bypass site access controls. Crawl depth is bounded to 0–8, per-source page count to 1–10,000, links per page to 0–200, and recrawl interval to 1–8,760 hours. Configure defaults with `crawler.max_depth`, `max_pages_per_source`, `max_links_per_page` and `recrawl_interval_hours`; source-level values override defaults. Scheduled recrawls revisit every previously discovered URL for an enabled source once its per-page last-crawled timestamp is older than the source interval, refreshing existing catalogue entries as well as discovering newly linked pages.

Search examples:
- `GET /api/search?q=space+documentary&source=all`
- `GET /api/search?q=space+documentary&source=video`
- `GET /api/search?q=space+documentary&source=image`
- `GET /api/search?q=space+documentary&source=news`
- `GET /api/search?q=space+documentary&source=library`

The crawler accepts only public HTTP/HTTPS URLs on standard ports, blocks non-public resolved IP addresses, does not follow redirects, checks robots.txt when available, limits HTML response size, and extracts metadata only. Provider availability and result quality depend on upstream services and their access policies. Search results are not guaranteed to have direct playable streams; unsupported items open at their source page.

Install the new dependencies by rerunning `run.ps1` after updating the branch, or manually install `requirements.txt`.

## Current development status
This is an integration baseline, not a claim that all V6 requirements are complete. Secure authentication and pairing, HTTP byte-range streaming hardening, transcoding, full VLC transport controls, local artwork caching, Android remote playback and automated Windows packaging remain to be completed and tested. The recursive crawler and scheduled source refresh are implemented in this milestone but still require passing CI and runtime testing against representative sites before production use.
