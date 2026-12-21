# StreamCore — Cross-device media discovery and playback

StreamCore is evolving into a connected media system with two coordinated clients:

- **Windows VLC Media Server:** native PySide6 desktop application, local media catalogue, search, poster thumbnails, VLC integration and a LAN API.
- **Android StreamCore:** Kotlin + Jetpack Compose companion client that connects to the Windows server, searches the same catalogue, displays provider thumbnails and plays local media through Media3.

## Windows server

See [windows-server/README.md](windows-server/README.md). Install Python 3.12 x64 and VLC, then run `windows-server/run.ps1` from PowerShell. Configure media roots in `windows-server/config.yaml` and scan the library.

## Android client

Open the repository in Android Studio, sync Gradle and run the app. Enter the Windows PC's LAN address and port (for example `http://192.168.1.20:8765`). The PC and phone must be on the same reachable network.

## Search and thumbnails

- Local results come from the Windows server's SQLite media index.
- YouTube discovery uses yt-dlp metadata search and returns provider thumbnails.
- Local video posters are generated with FFmpeg when FFmpeg is installed.
- Selecting a YouTube result opens the source page. This project does not bypass paywalls, authentication, age/region restrictions or platform access controls.

## Security and status

The Windows API binds to localhost by default. LAN mode is an opt-in development setting and currently has no authentication; use only on a trusted private network. Do not port-forward it or expose it to the public Internet.

This branch is an integration baseline. See [windows-server/README.md](windows-server/README.md) for implemented functionality and remaining work. CI builds the Android app and runs Windows API/database tests.
