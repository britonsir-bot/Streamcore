# StreamCore + VLC Media Server (Windows)

This repository is being developed as a two-part system:

- **Windows server/desktop:** native PySide6 streaming-first desktop application, FastAPI API, SQLite catalogue, local folder scanning and VLC integration.
- **Android clients:** preserved original StreamCore app plus separate Player and Admin applications using a shared API module.

## Windows quick start

1. Install 64-bit Python 3.12 and VLC 64-bit.
2. Open PowerShell in `windows-server`.
3. Run `Set-ExecutionPolicy -Scope Process Bypass`.
4. Run ` .\\run.ps1`.

Add absolute media folders to `windows-server/config.yaml` under `paths.media_roots`, restart and use Scan.

Default API: `http://127.0.0.1:8765`. Local-only mode is the default. StreamCore refuses to bind to a non-loopback address unless remote authentication is enabled and a strong `STREAMCORE_AUTH_SECRET` is configured.

## Remote personal access through Tailscale

1. Install the official Tailscale client on the Windows PC and both Android devices: https://tailscale.com/download
2. Sign all three devices into the same tailnet. No custom domain, public VPS, self-hosted coordination server or router port-forward is needed.
3. On Windows, run `tailscale ip -4` or use the included helper to identify the Tailscale IPv4 address.
4. Set `security.authentication_enabled: true` in `config.yaml`.
5. Set strong secrets in the Windows process environment; do not commit them:
   - `STREAMCORE_AUTH_SECRET` (at least 32 UTF-8 bytes)
   - `STREAMCORE_BOOTSTRAP_TOKEN` (at least 32 UTF-8 bytes, initial setup only)
6. Set `server.host` to the Windows machine's Tailscale IPv4 address (100.x.y.z). StreamCore starts a separate loopback listener for the desktop and a remote listener on that Tailscale IP.
7. Configure the Windows Firewall rule for TCP 8765 on the Tailscale interface only. The helper is in `tailscale/windows/streamcore-tailscale.ps1`.
8. Restart StreamCore. The API rejects unsafe network binding before initializing its database or workers.
9. Bootstrap the first administrator exactly once using `POST /api/auth/bootstrap` and the `X-StreamCore-Bootstrap-Token` header. Supply a username, a password of at least 12 characters, and a stable device ID.
10. Use the authenticated administrator session to create one-time invitations with `POST /api/auth/pairings`. Redeem an invitation from each Android app/device using `POST /api/auth/pair`.
11. Remove `STREAMCORE_BOOTSTRAP_TOKEN` after creating the owner account. Keep `STREAMCORE_AUTH_SECRET` for normal operation.
12. Configure each Android client with the Windows Tailscale IP (or MagicDNS hostname) and port 8765.

Authentication-enabled mode disables interactive API documentation endpoints. Do not expose the API directly to the public Internet; use the private Tailscale network and firewall restrictions.

## Desktop application experience

The Windows desktop is organised as a streaming application rather than a server-only control panel.

Primary navigation:
- Home, Discover, Movies, Series, Web, Video, My Library and History.
- Management: Crawler Manager, Downloads and Tasks, VLC Playback, Server Dashboard and Settings.

The current desktop milestone provides the navigation shell, catalogue-backed content grids, unified search, local library listing and scanning, source registration, and crawler job/source inspection. The crawler remains a metadata discovery service: the catalogue supplies content to the streaming interface. A catalogue record is not assumed to be playable; unsupported sources open externally.

## Search and discovery

StreamCore V6 uses an in-process Windows metasearch layer. It does not require Docker or a separate hosted search service.

- **DDGS native metasearch:** broad web text, video, image and news result categories.
- **YouTube adapter:** optional yt-dlp metadata discovery, isolated from the general search layer.
- **Local library:** SQLite catalogue results remain available when external providers fail.
- **Unified results:** normalized title, provider, source URL, description, thumbnail, content type and playback method.
- **Metadata crawler:** persistent SQLite source registry, background job queue, retry tracking and metadata catalogue. It extracts page metadata from public HTML pages; it does not download media.
- **Queue controls:** add sources, enqueue one-off URLs, inspect job state and browse the saved catalogue.
- **Provider health:** `GET /api/providers` reports configured discovery providers.

The crawler is bounded, metadata-only, restricted to public HTTP/HTTPS URLs, checks robots.txt when available, and does not execute JavaScript, download media, follow redirects or bypass site access controls.

## Remote authentication foundation

The remote security milestone adds one-time administrator bootstrap, PBKDF2-HMAC-SHA256 password hashing, Player/Admin roles, one-time device-pairing invitations, device registration/revocation, short-lived access tokens, rotating opaque refresh tokens and audit events. Crawler management, pairing administration, device administration and library scanning require Admin authorization; ordinary catalogue/playback APIs require an authenticated Player or Admin.

The first administrator is created through `POST /api/auth/bootstrap`. Subsequent devices are invited by an administrator. Pairing creates a user account and binds its first device; login is limited to a previously paired device. Device revocation immediately blocks its access tokens.

The authentication tables are created through an idempotent schema migration. Existing media, crawler and playback tables are retained. The first remote-security milestone does not build APKs. Android API integration and real network deployment remain follow-up validation tasks.

## Validation status

The repository contains the Tailscale deployment guide and Windows peer/firewall helper. It does not claim that the Windows PC or Android devices have been enrolled, that mobile-data access has been tested, or that direct/relay streaming performance has been measured. No APKs have been built by this milestone. The API uses HTTP inside the encrypted private tailnet; do not publish it outside Tailscale. HTTPS and additional Android credential hardening remain release follow-ups.
