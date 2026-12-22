# StreamCore — Cross-device media discovery and playback

StreamCore is evolving into a connected media system with two coordinated clients:

- **Windows VLC Media Server:** native PySide6 desktop application, local media catalogue, search, poster thumbnails, VLC integration and a LAN API.
- **Android StreamCore:** Kotlin + Jetpack Compose companion clients that connect to the Windows server, search the same catalogue, display provider thumbnails and play media through Media3.

## Windows server

See [windows-server/README.md](windows-server/README.md). Install Python 3.12 x64 and VLC, then run `windows-server/run.ps1` from PowerShell. Configure media roots in `windows-server/config.yaml` and scan the library.

## Android clients

The repository preserves the original `:app` project and adds separate `:player` and `:admin` applications backed by `:core:shared`. Player is for browsing and playback; Admin is for server and crawler management. These are integration scaffolds, not release-ready APKs.

For remote personal use, install the official [Tailscale client](https://tailscale.com/download) on the Windows server and both Android devices, and sign all three into the same tailnet. Configure StreamCore with the Windows PC's Tailscale IPv4 address (100.x.y.z) and port 8765. No custom domain, VPS, public API port-forward or self-hosted coordination server is required. Android clients use the Tailscale app separately; StreamCore does not embed VPN code.

## Search and thumbnails

- Local results come from the Windows server's SQLite media index.
- YouTube discovery uses yt-dlp metadata search and returns provider thumbnails.
- Local video posters are generated with FFmpeg when FFmpeg is installed.
- Selecting a YouTube result opens the source page. This project does not bypass paywalls, authentication, age/region restrictions or platform access controls.

## Security and status

The Windows API binds to localhost by default. Remote access requires authentication and a strong `STREAMCORE_AUTH_SECRET`; bind the remote listener only to the Windows Tailscale IPv4 address and scope Windows Firewall to the Tailscale interface. Do not enable broad LAN binding, port-forward the API, or expose it to the public Internet. Tailscale provides private encrypted connectivity; StreamCore still enforces its own Player/Admin authorization.

This branch is an integration baseline. See [windows-server/README.md](windows-server/README.md) for implemented functionality and remaining work. CI builds the Android app and runs Windows API/database tests.


## Build packages

Pushing to `feature/windows-vlc-server-v6` runs the package workflows:
- **Windows x64:** `StreamCore.exe` in a self-contained PyInstaller folder package. Install VLC 64-bit separately.
- **Android:** debug APKs for the preserved legacy app, StreamCore Player and StreamCore Admin.

Download the generated files from the successful run's **Artifacts** section in GitHub Actions. Debug APKs are for testing, not Play Store release signing. The Android apps require the official Tailscale app to be connected for remote use.
