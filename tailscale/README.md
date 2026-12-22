# StreamCore remote access with Tailscale

This is the supported remote-networking setup for personal use. It uses Tailscale's managed coordination service; StreamCore does not require a custom domain, public VPS, self-hosted control plane, router port-forward, or public API endpoint.

## Topology

- One Windows PC runs the StreamCore desktop, FastAPI API, SQLite catalogue, crawler and VLC.
- The Windows PC joins the owner's Tailscale tailnet.
- The Android Player and Admin devices each install the official Tailscale Android app and join the same tailnet.
- The Player and Admin APKs remain separate StreamCore applications. They do not embed VPN code; they connect to the server's Tailscale IPv4 address.
- StreamCore keeps its own authentication, device pairing, access-token and Player/Admin authorization controls.

## Setup

1. Create/sign in to a Tailscale account and install the official client on the Windows PC: https://tailscale.com/download
2. Sign in and confirm the Windows PC appears as connected in the Tailscale admin console.
3. Install the official Tailscale app on both Android devices and sign them into the same tailnet.
4. In the Tailscale admin console, confirm all three devices are approved and online. Enable MagicDNS if you want to use a device name instead of the 100.x.y.z address.
5. On Windows, inspect the Tailscale IPv4 address with: `tailscale ip -4`
6. Set `server.host` in `windows-server/config.yaml` to that exact Tailscale IPv4 address and keep `server.port: 8765`.
7. Enable StreamCore authentication. Set `STREAMCORE_AUTH_SECRET` to at least 32 random bytes and set `STREAMCORE_BOOTSTRAP_TOKEN` only for the initial administrator bootstrap. Remove the bootstrap token after creating the owner account.
8. Configure the Windows Firewall rule for TCP 8765 on the Tailscale interface only. Run the included PowerShell helper from an elevated terminal:
   `powershell -ExecutionPolicy Bypass -File .\tailscale\windows\streamcore-tailscale.ps1 -Action configure-firewall`
9. Restart StreamCore. The desktop continues to use its loopback listener; the remote API listens on the configured Tailscale IP.
10. Enter the Tailscale IP (or MagicDNS hostname) and port 8765 in the Android client server settings.

## Windows helper

Check Tailscale status and the assigned address:

```powershell
powershell -ExecutionPolicy Bypass -File .\tailscale\windows\streamcore-tailscale.ps1 -Action check
```

Create or remove the interface-scoped firewall rule:

```powershell
powershell -ExecutionPolicy Bypass -File .\tailscale\windows\streamcore-tailscale.ps1 -Action configure-firewall
powershell -ExecutionPolicy Bypass -File .\tailscale\windows\streamcore-tailscale.ps1 -Action remove-firewall
```

## Mobile-data acceptance test

1. Leave the Windows PC powered on, connected to the internet, and running StreamCore and Tailscale.
2. On an Android device, turn Wi-Fi off and use mobile data. Keep Tailscale connected.
3. Open `http://<windows-tailscale-ip>:8765/api/health` to verify basic reachability.
4. Sign in using a paired StreamCore device and test authenticated Player search and media playback.
5. Verify Player requests to Admin-only crawler/device endpoints return HTTP 403.
6. Verify the Admin client can access its authorized management endpoints.
7. Revoke a paired device and confirm its access token is rejected.
8. Play a representative video for several minutes and record startup delay, sustained bitrate, buffering and whether Tailscale reports a direct or relayed path.
9. Confirm the API is not reachable through the Windows PC's public IP and that no router port-forward was created.

## Important limits

- The Windows PC must remain powered on, connected to the internet, and running StreamCore. Tailscale cannot make a sleeping or disconnected server available.
- Tailscale provides private connectivity, not media hosting or transcoding. Streaming quality depends on the home upload bandwidth, mobile download bandwidth, codec support and whether the peer path is direct or relayed.
- The API uses HTTP inside the private encrypted Tailscale network in this milestone. Never expose that HTTP listener outside the tailnet. HTTPS remains a future hardening option.
- No Android APKs are built by this networking change. Real device enrollment and mobile-data playback validation remain pending.
