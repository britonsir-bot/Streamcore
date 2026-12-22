# StreamCore V6 Remote Architecture — Repository Audit

**Audit date:** 2026-12-22  
**Repository:** `britonsir-bot/Streamcore`  
**Branch:** `feature/windows-vlc-server-v6`  
**Audited HEAD:** `aaf4342734f20295526c63697eaae858566500d8`  
**Pull request:** #1

## Executive summary

The existing branch is a useful Windows + Android integration baseline. It already contains a FastAPI/SQLite server, PySide6 desktop, local media indexing, HTTP byte-range delivery, crawler queue/catalogue, playback history, VLC controls, and one Kotlin/Compose Android client.

It is **not ready for remote Internet access**. The current API has no implemented authentication or authorization, the Android client is LAN-oriented and uses cleartext HTTP, and the Android project is still a single application module. Do not expose the current API through public port forwarding or a public reverse proxy.

The recommended direction is to preserve one Windows backend and introduce two separately packaged Android clients (Player and Admin), sharing an Android core module and API contract. Tailscale is a replaceable network transport; StreamCore must not depend on Tailscale-specific APIs.

## Verified repository state

- Branch HEAD is `aaf4342734f20295526c63697eaae858566500d8`.
- Latest Windows CI run #131 for this exact commit completed with conclusion `success`.
- Pull request #1 is open and marked draft.
- Existing Android build workflow is `workflow_dispatch` only. No APK build is triggered by normal branch pushes or pull requests.
- Android project currently has one Gradle module: `:app`.
- Android app uses Kotlin, Jetpack Compose and Android Media3.
- Android `minSdk` is 26. No explicit ABI filter is currently configured.
- Existing Windows tests cover local scan/search, byte-range responses, playback history/resume and crawler source policy.
- Existing code and README explicitly describe authentication/pairing as not implemented.

## Findings

### P0 — Remote exposure must remain disabled

**Evidence:** `windows-server/server_core.py` registers application routes without authentication dependencies. This includes library scan, media streaming, crawler source/job mutation, crawler inspection, catalogue, search and YouTube resolution. `windows-server/main.py` binds to `0.0.0.0` when `server.lan_enabled` is true. `config.example.yaml` has `security.authentication_enabled: false`.

**Risk:** Any reachable client can call sensitive endpoints. Crawler mutation and local media delivery must not be exposed to an untrusted network.

**Required change:** Implement authentication and server-side role authorization before enabling remote access. Add a secure default that refuses non-loopback binding unless authentication is enabled and a deliberate remote-access mode is configured. Keep local desktop operation available.

### P0 — Admin operations need a distinct authorization boundary

**Evidence:** Existing player-facing and administrative routes share the same unprotected API surface. There are no user, device, pairing, refresh-token or audit-event tables.

**Risk:** A player client could perform crawler or other server-management operations once network access is available.

**Required change:** Add user roles, registered devices, one-time expiring pairing invitations, revocable device sessions, token rotation and audit logging. Require explicit permissions for every protected route. Never expose arbitrary shell/PowerShell execution.

### P1 — Android client is LAN-oriented and not remotely authenticated

**Evidence:** `app/src/main/java/com/streamcore/app/MainActivity.kt` initializes the server URL to `http://192.168.1.10:8765`, allows direct editing of the address and sends unauthenticated requests to legacy `/api/*` endpoints. The UI tells the user to enter a LAN IP. The manifest enables cleartext traffic.

**Risk:** It cannot meet the cross-network authenticated-client requirement as currently implemented.

**Required change:** Replace the hard-coded LAN assumption with a secure server profile and pairing/login flow. Use HTTPS for application traffic, persist credentials with Android Keystore, handle token refresh/revocation, and show connection state. Do not embed Tailscale-specific logic in feature screens.

### P1 — Android project needs two app identities and shared code

**Evidence:** The Gradle project currently includes only `:app`, with application ID `com.streamcore.app`. One `MainActivity` contains a combined search/player experience. No separate Admin application exists.

**Required change:** Refactor to a shared module plus two app modules, for example:
- `:shared` — API client, authentication, DTOs, storage and common UI.
- `:player` — streaming, catalogue, library and playback history.
- `:admin` — dashboard, crawler, tasks, diagnostics and device management.

Choose distinct package IDs, app names and signing/release identities. Preserve 32-bit ARM compatibility and verify the final APK ABI contents. Do not build APKs during this foundation work.

### P1 — Remote streaming needs authenticated session semantics

**Evidence:** The existing `/api/media/{media_id}/file` endpoint supports single byte ranges and is tested for basic and suffix ranges. It has no authentication, device ownership or playback-session tracking. The Android client creates a Media3 player but does not submit playback progress or resume state.

**Required change:** Retain and harden byte-range delivery, authorize media access, introduce playback sessions and bind progress to the authenticated user/device. Test invalid, unsatisfiable, open-ended and suffix ranges, disconnects and concurrent readers. Keep direct play as the initial strategy; do not require transcoding for the first remote release.

### P1 — Windows server lifecycle and network binding need hardening

**Evidence:** `main.py` starts Uvicorn in a daemon thread and uses a configuration-controlled host. The sample configuration defaults to loopback, which is safe, but the code does not enforce an authentication precondition for LAN binding.

**Required change:** Add explicit server startup validation, a deliberate remote-access mode, shutdown tests and a documented Windows Firewall policy. Tailscale connectivity should be an optional network adapter/profile, not a dependency of local startup.

### P2 — Test coverage is not yet sufficient for remote release

**Existing coverage:** Local media scan/search, basic HTTP ranges, playback history/resume and crawler policy bounds.

**Missing coverage:** Authentication, authorization, pairing expiry/reuse, token rotation/revocation, player/admin separation, audit events, device limits, HTTPS deployment assumptions, concurrent streaming, stream disconnects, Android API behavior and end-to-end cross-network operation.

**Required change:** Add security tests before implementing the Android clients against the new API. Extend Windows CI and add Android compile/unit-test CI without publishing or uploading APK artifacts.

### P2 — Documentation contains LAN-only assumptions

**Evidence:** Root and Windows README instructions describe entering the Windows LAN address and explicitly warn that authentication is not implemented.

**Required change:** Keep those instructions accurate until remote authentication is complete. Then document Tailscale self-hosting, peer enrollment, private addressing, relay fallback, device pairing, recovery and firewall rules.

## Existing functionality to preserve

- PySide6 desktop and local server startup.
- Existing SQLite database and forward migrations.
- Media indexing, thumbnail extraction and configured media-root restrictions.
- Existing HTTP byte-range behavior.
- Crawler source/job/catalogue functionality and public URL validation.
- Home shelves and playback-history persistence.
- VLC desktop controls and progress polling.
- Existing Windows CI and manual-only APK build workflow.

Do not rewrite the crawler or create a second catalogue/backend for the Android Admin application.

## Recommended implementation order

1. **Baseline protection:** Keep remote/LAN exposure disabled. Add startup validation so unauthenticated mode is loopback-only.
2. **Server identity and auth:** Add users, roles, device records, one-time pairing, token refresh/revocation and audit events.
3. **Route authorization:** Classify every route and apply player/admin permissions. Keep a deliberate local desktop service identity rather than bypassing all security checks.
4. **API versioning:** Introduce `/api/v1` contracts for authentication, devices, player, playback and admin. Migrate existing clients incrementally; preserve legacy routes for local compatibility until cutover.
5. **Network adapter:** Document and deploy managed Tailscale. The Windows service and Android clients should only need a reachable HTTPS server base URL.
6. **Streaming hardening:** Add authorized byte-range sessions, progress and resume.
7. **Android refactor:** Split shared/player/admin Gradle modules; implement Player and Admin against the stable API.
8. **Integration and release:** Test different networks, NAT traversal, relay fallback, concurrent streaming, revocation and recovery. Only then produce the two APKs.

## First implementation scope

The first coding sprint should be limited to the Windows server:

- Add security configuration validation and safe loopback defaults.
- Add database migrations for users, devices, pairing invitations, refresh tokens and audit events.
- Implement password hashing, pairing, token issuance/rotation/revocation.
- Add route permission classification and tests.
- Preserve local desktop functionality through an explicit local service context.
- Add Windows CI coverage.

Do not deploy Tailscale, expose the server publicly, split/build APKs or change the crawler in this sprint. These are subsequent milestones after the authentication boundary is proven.

## Acceptance criteria for the first sprint

- Unauthenticated non-loopback binding is rejected.
- Existing loopback desktop behavior and current Windows tests remain functional.
- Pairing invitations expire and cannot be redeemed twice.
- Player credentials cannot call admin routes.
- Admin credentials can call only explicitly authorized management routes.
- Refresh-token rotation invalidates the previous token.
- Device revocation immediately prevents new authenticated requests.
- Passwords and refresh tokens are never stored in plaintext.
- Security events are auditable without logging credentials or secrets.
- Windows CI passes against the updated branch.
- No APK is built or uploaded.


## Follow-up implementation status — 2026-12-22

The first server-side authentication milestone has since been implemented on this branch:

- Added startup validation that refuses non-loopback binding unless authentication is enabled and a strong `STREAMCORE_AUTH_SECRET` is configured.
- Added a separate loopback listener when a dedicated Tailscale interface address is configured, preserving the existing desktop's `127.0.0.1` API access. The remote listener uses the same SQLite database; only the local app instance starts the crawler worker.
- Added idempotent SQLite schema creation for users, devices, one-time pairing invitations, refresh tokens, audit events and schema migration tracking.
- Added PBKDF2-HMAC-SHA256 password hashing with random salts.
- Added one-time administrator bootstrap, one-time device pairing, paired-device login, access-token expiry, refresh-token rotation/reuse detection, device revocation and authentication audit history.
- Added middleware that separates player and administrator access for crawler, library-scan, pairing, device and audit routes.
- Added automated tests for safe binding, bootstrap, pairing reuse, login, refresh rotation, device revocation and Player/Admin separation.
- Added the current endpoint contract in [REMOTE_AUTH_API.md](REMOTE_AUTH_API.md).

**Windows CI:** Run #172 completed successfully, including Python compilation and API/database tests: https://github.com/britonsir-bot/Streamcore/actions/runs/51008396755

**Not yet complete:** TLS/certificate deployment, authentication endpoint rate limiting, user-scoped playback history, API versioning, actual Tailscale deployment and end-to-end tests across independent networks, Android Player/Admin implementation, and release APK builds.

No APK was built as part of this milestone. The original audit findings above remain the baseline snapshot; this section records the implementation that followed it.


## Networking decision update — 2026-12-22

The original self-hosted overlay recommendation is superseded. StreamCore personal remote access now uses the managed Tailscale service. Do not deploy a self-hosted coordination server, rent a VPS, buy a domain, or configure public DNS for this setup. Install the official Tailscale client on the Windows server and both Android devices, authenticate them into one tailnet, and bind StreamCore's remote API to the Windows Tailscale IPv4 address. Use the Tailscale interface for the Windows Firewall allow rule. The StreamCore API remains protected by its own authentication and Player/Admin authorization.

Tailscale enrollment, mobile-data connectivity, direct-versus-relay path behavior, and real streaming throughput remain operator validation tasks. The repository does not claim those tests have been performed.
