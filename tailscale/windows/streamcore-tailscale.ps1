[CmdletBinding()]
param(
    [ValidateSet("check","configure-firewall","remove-firewall")]
    [string]$Action = "check",
    [string]$ServerPort = "8765",
    [string]$RuleName = "StreamCore-Tailscale-API"
)
$ErrorActionPreference = "Stop"

function Get-TailscaleAdapter {
    $adapter = Get-NetAdapter -IncludeHidden | Where-Object {
        $_.Name -match "Tailscale" -or $_.InterfaceDescription -match "Tailscale"
    } | Select-Object -First 1
    if (-not $adapter) { throw "Tailscale adapter not found. Install and connect the official Tailscale Windows client." }
    return $adapter
}
function Get-TailscaleIPv4 {
    $adapter = Get-TailscaleAdapter
    $ip = Get-NetIPAddress -InterfaceIndex $adapter.ifIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue |
        Where-Object { $_.IPAddress -like "100.*" } | Select-Object -First 1
    if (-not $ip) { throw "No Tailscale IPv4 address found. Sign in and connect this Windows device to your tailnet." }
    return @{ Adapter = $adapter; Address = $ip.IPAddress }
}

switch ($Action) {
    "check" {
        if (-not (Get-Command tailscale -ErrorAction SilentlyContinue)) {
            throw "Tailscale CLI not found. Install it from https://tailscale.com/download."
        }
        & tailscale status
        if ($LASTEXITCODE -ne 0) { throw "Tailscale status failed; sign in and connect this device first." }
        $network = Get-TailscaleIPv4
        Write-Host "StreamCore Tailscale address: $($network.Address)"
        Write-Host "Set server.host to this address and server.port to $ServerPort."
        Write-Host "Remote probe: Test-NetConnection $($network.Address) -Port $ServerPort"
        Write-Host "Install Tailscale on both Android devices and sign them into the same tailnet."
        Write-Host "Do not expose or port-forward this API to the public Internet."
    }
    "configure-firewall" {
        $network = Get-TailscaleIPv4
        Get-NetFirewallRule -DisplayName $RuleName -ErrorAction SilentlyContinue | Remove-NetFirewallRule
        New-NetFirewallRule -DisplayName $RuleName -Direction Inbound -Action Allow -Protocol TCP -LocalPort $ServerPort -InterfaceAlias $network.Adapter.Name -Profile Any
        Write-Host "Created TCP $ServerPort allow rule scoped to Tailscale interface $($network.Adapter.Name)."
        Write-Host "Confirm Tailscale access controls restrict access to your own devices."
    }
    "remove-firewall" {
        Get-NetFirewallRule -DisplayName $RuleName -ErrorAction SilentlyContinue | Remove-NetFirewallRule
        Write-Host "Removed firewall rule $RuleName."
    }
}
