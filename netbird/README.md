# StreamCore private networking with self-hosted NetBird

## Deployment topology
- A publicly reachable Linux host runs the self-hosted NetBird control plane.
- The Windows StreamCore server and both Android phones join that control plane as peers.
- Android uses the official NetBird Android client for the encrypted WireGuard overlay. The custom StreamCore APKs do not embed VPN code.
- NetBird peer policy allows Android clients to reach only the Windows server peer on TCP 8765.
- StreamCore binds its remote API to the Windows NetBird IPv4 address; the desktop keeps its loopback listener.

## Control-plane setup
1. Provision a Linux VPS with a stable public IPv4 address, DNS name, Docker Engine and Docker Compose plugin.
2. Follow the current official guide: https://docs.netbird.io/selfhosted/selfhosted-guide
3. Use the installer-generated dashboard and management URLs, certificates and configuration. Never commit secrets or setup keys.
4. Create a dedicated StreamCore peer group and a least-privilege policy allowing Android Player/Admin peers to reach the Windows peer on TCP 8765 only.
5. Install the official NetBird Windows client, authenticate the Windows peer and run elevated PowerShell:
   powershell -ExecutionPolicy Bypass -File .\netbird\windows\streamcore-netbird.ps1 -Action check
6. Set server.host in windows-server/config.yaml to the reported NetBird IPv4 address. Enable authentication and set STREAMCORE_AUTH_SECRET to at least 32 random bytes. Use STREAMCORE_BOOTSTRAP_TOKEN only for initial administrator creation; remove it after bootstrap.
7. Optional firewall rule, in elevated PowerShell:
   powershell -ExecutionPolicy Bypass -File .\netbird\windows\streamcore-netbird.ps1 -Action configure-firewall
8. Restart StreamCore. On each Android phone install the official NetBird app, configure the self-hosted management URL, authenticate and verify that the peer is connected.
9. Probe http://<windows-netbird-ip>:8765/api/health from a phone using mobile data, not the same Wi-Fi. Then test pairing/login and authenticated API calls.

## Acceptance checks
- [ ] Linux control plane healthy; DNS and TLS valid.
- [ ] Windows and both Android peers show connected.
- [ ] Peer policy allows only TCP 8765 to the Windows StreamCore peer.
- [ ] StreamCore binds to the NetBird IP, not 0.0.0.0.
- [ ] Windows Firewall is scoped to the NetBird interface.
- [ ] Android reaches /api/health from a different physical network.
- [ ] Player token can search but receives HTTP 403 on /api/crawler/sources.
- [ ] Admin token can list devices and create pairing invitations.
- [ ] Device revocation invalidates the device's existing access token.
- [ ] TCP 8765 is not reachable through the server's public IP.

## Validation boundary
This repository supplies Windows peer checks and firewall setup guidance. It cannot provision your VPS, DNS, public firewall, identity provider, or enroll actual peers without your infrastructure and credentials. NetBird relay fallback is managed by the overlay when direct peer connectivity is unavailable; measure throughput on the deployed path before relying on high-bitrate media. StreamCore's API is HTTP inside the encrypted WireGuard overlay. Do not publish it outside that overlay. No APKs are built by this milestone.
