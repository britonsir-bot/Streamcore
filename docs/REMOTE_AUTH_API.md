# StreamCore Remote Authentication API (Current Server Contract)

**Status:** Server-side foundation implemented; Android clients are not yet migrated to this contract.  
**Base URL:** `http(s)://<server>:8765` over the private NetBird network.  
**Current prefix:** `/api`. A versioned `/api/v1` migration is a follow-on compatibility task; do not assume that prefix exists yet.

All JSON responses use the existing StreamCore envelope:

```json
{"ok": true, "data": {}}
```

Errors use FastAPI's `{"detail":"..."}` response shape.

## Initial administrator bootstrap

This endpoint is available only while the one-time bootstrap secret is configured and before any user exists.

`POST /api/auth/bootstrap`

Header:

```
X-StreamCore-Bootstrap-Token: <one-time bootstrap secret>
```

Request:

```json
{
  "username": "streamcore-admin",
  "password": "<at least 12 characters>",
  "device_id": "stable-device-identifier",
  "device_name": "StreamCore Admin phone"
}
```

The response contains the created administrator, device ID, short-lived access token and refresh token. Bootstrap returns HTTP 409 after the first user is created. Remove `STREAMCORE_BOOTSTRAP_TOKEN` from the process environment after setup; normal operation only requires `STREAMCORE_AUTH_SECRET`.

## Device pairing

An authenticated administrator creates an invitation:

`POST /api/auth/pairings`

Authorization:

```
Authorization: Bearer <admin access token>
```

Request:

```json
{"role":"player","expires_in_minutes":15}
```

Allowed roles are `player` and `admin`. Expiry is clamped to 1–60 minutes. The returned code is shown once and only its hash is stored.

The invited device redeems the code:

`POST /api/auth/pair`

Request:

```json
{
  "code": "<single-use pairing code>",
  "username": "streamcore-player",
  "password": "<at least 12 characters>",
  "device_id": "stable-device-identifier",
  "device_name": "StreamCore Player phone",
  "platform": "android"
}
```

Successful pairing creates a user and first device, consumes the invitation and returns access/refresh credentials. Reuse, expiry and duplicate usernames/device identifiers are rejected.

## Login

Login is restricted to an already paired device:

`POST /api/auth/login`

```json
{
  "username": "streamcore-player",
  "password": "<password>",
  "device_id": "stable-device-identifier"
}
```

A correct password from an unpaired or revoked device is not sufficient.

## Token lifecycle

Access tokens are signed HS256 tokens with a 15-minute lifetime. Refresh tokens are opaque random values; only SHA-256 hashes are stored in SQLite. Refresh tokens have a 30-day lifetime and rotate on each successful refresh.

`POST /api/auth/refresh`

```json
{"refresh_token":"<refresh token>"}
```

The response contains a new access token and replacement refresh token. Reuse of a rotated/revoked refresh token deactivates the device and revokes its refresh-token sessions.

Protected API requests use:

```
Authorization: Bearer <access token>
```

`POST /api/auth/logout` accepts the current refresh token and revokes it for the authenticated device.

## Device administration

All routes below require the admin role.

- `GET /api/auth/devices` — list device registrations and status.
- `POST /api/auth/devices/{device_id}/revoke` — deactivate a device and revoke its refresh tokens.
- `GET /api/auth/audit?limit=100&offset=0` — read authentication and device-management audit events.

## Authorization boundary

The current middleware applies these rules:

| Route group | Required role |
|---|---|
| `/api/auth/bootstrap`, `/api/auth/pair`, `/api/auth/login`, `/api/auth/refresh` | Public, with endpoint-specific credentials |
| `/api/crawler/*` | Admin |
| `/api/library/scan` | Admin |
| `/api/auth/pairings*` | Admin |
| `/api/auth/devices*` | Admin |
| `/api/auth/audit*` | Admin |
| Existing catalogue, search, media, playback and history APIs | Player or Admin |
| `/api/health` | Public |

A request without a valid access token receives HTTP 401. A player attempting an admin route receives HTTP 403. Device/user active state is checked against SQLite on each authenticated request, so revocation invalidates existing access tokens without waiting for their expiry.

## Network and local desktop behavior

- Authentication must be enabled before a non-loopback listener can start.
- `STREAMCORE_AUTH_SECRET` must contain at least 32 UTF-8 bytes.
- A configured NetBird interface IP starts a remote listener on that address and a separate loopback listener for the existing PySide6 desktop.
- The local loopback bypass is controlled by `security.allow_loopback_local_access`; it should remain enabled only for a trusted Windows host.
- If `server.lan_enabled` is used, the listener binds to all interfaces. Restrict Windows Firewall access to the intended private/NetBird peers.
- NetBird provides encrypted peer transport. HTTPS/TLS termination and certificate management remain release-hardening work; do not expose this HTTP API directly to the public Internet.

## Known follow-on work

- Migrate the existing Android client to pairing, login, refresh and role-aware API calls.
- Split Android into shared, Player and Admin modules.
- Move playback history to user-scoped records before supporting multiple independent viewer accounts.
- Add rate limiting for login/bootstrap/pairing endpoints.
- Add HTTPS/TLS support or a documented trusted reverse-proxy termination.
- Add API versioning under `/api/v1` with compatibility tests.
- Add integration tests over actual NetBird peers, including relay fallback and network interruption.
- Add password reset/account lifecycle administration.
