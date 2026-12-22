# StreamCore private networking with self-hosted NetBird

## Deployment topology
- A publicly reachable Linux host runs the self-hosted NetBird control plane.
- The Windows StreamCore server and both Android phones join that control plane as peers.
- Android uses the official NetBird Android client for the encrypted WireGuard overlay. The custom StreamCore APKs do not embed VPN code.
- NetBird peer policy allows Android clients to reach only the Windows server peer on TCP 8765.
- StreamCore binds its remote API to the Windows NetBird IPv4 address; the desktop keeps its loopback listener.

## Self-hosted control-plane deployment
NetBird's current quickstart generates the Compose stack and combined server configuration. Do not maintain a hand-copied Compose file in this project because the supported topology and generated configuration evolve with NetBird releases.

Requirements:
- Linux VM with at least 1 vCPU and 2 GB RAM.
- Public DNS name resolving to the VM's public IPv4 address.
- Docker Engine with Compose v2, curl and jq.
- With the default built-in Traefik setup, allow inbound TCP 443 and UDP 3478. TCP 80 must be free for the proxy but does not need to be publicly reachable with the TLS-ALPN-01 certificate flow. If choosing a different reverse proxy, follow the official port and certificate requirements for that mode.

Official quickstart: https://docs.netbird.io/selfhosted/selfhosted-quickstart

From the Linux VPS, set your actual DNS name and certificate email, then run the repository wrapper (or run the official command directly):

    export NETBIRD_DOMAIN=netbird.example.com
    export NETBIRD_LETSENCRYPT_EMAIL=admin@example.com
    sudo -E bash netbird/deploy-linux.sh

The wrapper checks Docker Compose, curl and jq, downloads the current official installer to a temporary file, then executes it. It does not pin or vendor the upstream installer; review the official release and installer before use.

The equivalent official installer command is:

    export NETBIRD_DOMAIN=netbird.example.com
    export NETBIRD_LETSENCRYPT_EMAIL=admin@example.com
    curl -fsSL https://github.com/netbirdio/netbird/releases/latest/download/getting-started.sh | bash

Choose the default built-in Traefik option unless you already operate a supported reverse proxy. The installer generates docker-compose.yml, config.yaml, dashboard.env and other required files. Open the generated dashboard URL and create the first NetBird administrator account.

## StreamCore peer enrollment and policy
1. Install the official NetBird Windows client, configure the self-hosted management URL and authenticate the Windows server peer.
2. Install the official NetBird Android client on both phones, configure the same self-hosted management URL and authenticate each device.
3. Create dedicated groups for the Windows StreamCore server and Android Player/Admin clients.
4. Add a least-privilege peer policy allowing the Android client group to reach only the Windows server peer on TCP 8765. Do not allow broad subnet access unless required.
5. On Windows, run elevated PowerShell:
   powershell -ExecutionPolicy Bypass -File .\netbird\windows\streamcore-netbird.ps1 -Action check
6. Set server.host in windows-server/config.yaml to the reported NetBird IPv4 address. Enable authentication and set STREAMCORE_AUTH_SECRET to at least 32 random bytes. Use STREAMCORE_BOOTSTRAP_TOKEN only for initial administrator creation; remove it after bootstrap.
7. Optional firewall rule, in elevated PowerShell:
   powershell -ExecutionPolicy Bypass -File .\netbird\windows\streamcore-netbird.ps1 -Action configure-firewall
8. Restart StreamCore and verify the server's local loopback desktop remains available.

## Remote connectivity validation
From each enrolled Android device, disconnect from the Windows server's Wi-Fi and use mobile data. Then probe:

    http://<windows-netbird-ip>:8765/api/health

The health endpoint is public by design. Next, validate pairing/login and authenticated API calls:
- Player token can search and play authorized catalogue items but receives HTTP 403 on /api/crawler/sources.
- Admin token can list devices and create pairing invitations.
- Revoking a device invalidates its existing access token.
- Refresh-token rotation succeeds once and rejects replay.
- Repeat tests after a NetBird reconnect and with a relay path if the network cannot establish a direct peer route.
- Confirm TCP 8765 is not reachable through the Windows server's public IP.

## Acceptance checklist
- [ ] Linux control plane healthy; DNS and TLS valid.
- [ ] Windows and both Android peers show connected.
- [ ] Peer policy allows only TCP 8765 to the Windows StreamCore peer.
- [ ] StreamCore binds to the NetBird IP, not 0.0.0.0.
- [ ] Windows Firewall is scoped to the NetBird interface.
- [ ] Android reaches /api/health from a different physical network.
- [ ] Player/Admin role boundaries and device revocation pass.
- [ ] TCP 8765 is not reachable through the server's public IP.
- [ ] Direct and relay-path throughput are measured before high-bitrate playback is considered supported.

## Validation boundary
This repository supplies a repeatable deployment procedure and Windows peer checks. It cannot provision your VPS, DNS, public firewall, identity provider, or enroll actual peers without your infrastructure and credentials. NetBird relay fallback is managed by the overlay when direct peer connectivity is unavailable; measure throughput on the deployed path. StreamCore's API is HTTP inside the encrypted WireGuard overlay. Do not publish it outside that overlay. No APKs are built by this milestone.
