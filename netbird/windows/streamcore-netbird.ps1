[CmdletBinding()]
param(
    [ValidateSet("check","configure-firewall","remove-firewall")]
    [string]$Action = "check",
    [string]$ServerPort = "8765",
    [string]$RuleName = "StreamCore-NetBird-API",
    [string]$NetBirdInterfaceAlias = "wt0"
)
$ErrorActionPreference = "Stop"
function Get-NetBirdIPv4 {
    $adapter = Get-NetAdapter -IncludeHidden | Where-Object {
        $_.Name -eq $NetBirdInterfaceAlias -or $_.InterfaceDescription -match "NetBird"
    } | Select-Object -First 1
    if (-not $adapter) { throw "NetBird adapter not found. Install and connect the official NetBird Windows client." }
    $ip = Get-NetIPAddress -InterfaceIndex $adapter.ifIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue |
        Where-Object { $_.IPAddress -notlike "169.254.*" } | Select-Object -First 1
    if (-not $ip) { throw "NetBird adapter has no IPv4 address. Authenticate this peer with netbird up." }
    return $ip.IPAddress
}
switch ($Action) {
    "check" {
        if (-not (Get-Command netbird -ErrorAction SilentlyContinue)) { throw "NetBird CLI not found. See https://docs.netbird.io/." }
        & netbird status
        if ($LASTEXITCODE -ne 0) { throw "NetBird status failed; connect this peer first." }
        $ip = Get-NetBirdIPv4
        Write-Host "StreamCore NetBird address: $ip"
        Write-Host "Set server.host to this address and server.port to $ServerPort."
        Write-Host "Enable authentication and set STREAMCORE_AUTH_SECRET to at least 32 random bytes."
        Write-Host "Bootstrap once, then remove STREAMCORE_BOOTSTRAP_TOKEN."
        Write-Host "Remote probe: Test-NetConnection $ip -Port $ServerPort"
        Write-Host "Do not expose or port-forward this API to the public Internet."
    }
    "configure-firewall" {
        $null = Get-NetBirdIPv4
        Get-NetFirewallRule -DisplayName $RuleName -ErrorAction SilentlyContinue | Remove-NetFirewallRule
        New-NetFirewallRule -DisplayName $RuleName -Direction Inbound -Action Allow -Protocol TCP -LocalPort $ServerPort -InterfaceAlias $NetBirdInterfaceAlias -Profile Any
        Write-Host "Created TCP $ServerPort allow rule scoped to interface $NetBirdInterfaceAlias."
        Write-Host "Confirm peer ACLs restrict access to enrolled Player/Admin devices."
    }
    "remove-firewall" {
        Get-NetFirewallRule -DisplayName $RuleName -ErrorAction SilentlyContinue | Remove-NetFirewallRule
        Write-Host "Removed firewall rule $RuleName."
    }
}
