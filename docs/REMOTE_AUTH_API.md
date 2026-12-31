# StreamCore Remote Authentication API (Current Server Contract)

**Status:** Server-side foundation implemented; Android clients are not yet fully migrated to this contract.  
**Base URL:** `http://<windows-tailscale-ip>:8765` inside the private Tailscale network.  
**Current prefix:** `/api`. A versioned `/api/v1` migration is a follow-on compatibility task.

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
  "username": "streamcore-owner",
  "password": "<at least 12 characters>",
  "device_id": "stable-device-identifier",
  "device_name": "StreamCore Admin phone"
}
```

The response contains the initial session tokens. Store them securely.

## Device pairing and login

An authenticated administrator creates a short-lived, one-use invitation with `POST /api/auth/pairings`. The target StreamCore client redeems it through `POST /api/auth/pair` with its stable device ID, device name, username and password. Paired devices authenticate through `POST /api/auth/login`.

## Session lifecycle

- Access tokens are short-lived signed tokens.
- Refresh tokens are opaque and stored only as hashes.
- `POST /api/auth/refresh` rotates the refresh token. Reuse of a previous token revokes the affected device session.
- `POST /api/auth/logout` revokes the current refresh session.
- An administrator can inspect devices and revoke a device through the device administration endpoints.
- Authentication audit events are available to Admin clients.

## Authorization

Player credentials may use ordinary catalogue, search and playback endpoints. Admin-only operations include crawler management, library scanning, pairing administration, device administration and audit history. A Player request to an Admin-only route must receive HTTP 403. Missing or invalid credentials receive HTTP 401, except explicitly public bootstrap/pairing/login/refresh endpoints and the health check.

## Network and security boundary

The Android devices must be connected to the same private Tailscale tailnet as the Windows server. Use the Windows Tailscale IPv4 address or MagicDNS name as the API host. Tailscale encrypts private network traffic; StreamCore authentication and role checks remain mandatory. Restrict TCP 8765 to the Tailscale interface with Windows Firewall. Do not expose this HTTP API through public port forwarding or a public reverse proxy.

## Known limitations

Multi-device ownership semantics, rate limiting, HTTPS, user-scoped playback history, full Android token storage/refresh integration and complete Player/Admin UI workflows remain follow-up work. No APK is produced by this API milestone.
