<#
.SYNOPSIS
  Reach the farm dashboard from anywhere, privately, through Tailscale: no router port opened, nothing exposed to the
  internet, no fee (Tailscale's free Personal plan). README: "Remote access".

.DESCRIPTION
  Run on the farm PC in PowerShell, from the project folder, after installing Tailscale and signing in:
      powershell -ExecutionPolicy Bypass -File scripts\remote_access.ps1          # set up and test
      powershell -ExecutionPolicy Bypass -File scripts\remote_access.ps1 -Check   # report only, change nothing
      powershell -ExecutionPolicy Bypass -File scripts\remote_access.ps1 -Off     # stop serving the dashboard

  What it does:
    1. checks Tailscale is installed and signed in, and that HTTPS certificates are on for your tailnet;
    2. refuses to continue while Tailscale Funnel (public internet access) is on for this PC;
    3. adds this PC's tailnet name (farm-pc.<tailnet>.ts.net) to SITE_HOSTS in .env, so Caddy answers to it and the
       gateway accepts the live feed from it, and restarts only caddy and gateway;
    4. runs "tailscale serve": https://farm-pc.<tailnet>.ts.net reaches https://localhost on this PC, for the devices
       signed in to YOUR tailnet only, with a real certificate (no CA to install on the phone);
    5. tests https://farm-pc.<tailnet>.ts.net/api/health.
  The dashboard still asks for its own sign-in; Tailscale only decides which devices can reach it.
#>
param([switch]$Check, [switch]$Off)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$EnvFile = Join-Path $Root '.env'

function Find-Tailscale {
    $cmd = Get-Command tailscale -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $default = Join-Path $env:ProgramFiles 'Tailscale\tailscale.exe'
    if (Test-Path $default) { return $default }
    return $null
}

# SITE_HOSTS=localhost, 192.168.1.10  ->  ..., farm-pc.tail1234.ts.net (only that line changes; no BOM, LF kept)
function Add-SiteHost([string]$Text, [string]$HostName) {
    $nl = if ($Text.Contains("`r`n")) { "`r`n" } else { "`n" }
    $lines = $Text -split "`r?`n"
    $found = $false
    for ($i = 0; $i -lt $lines.Count; $i++) {
        if ($lines[$i] -match '^\s*SITE_HOSTS\s*=(.*)$') {
            $found = $true
            $hosts = @($Matches[1].Split(',') | ForEach-Object { $_.Trim() } | Where-Object { $_ })
            if ($hosts -notcontains $HostName) { $hosts += $HostName }
            $lines[$i] = 'SITE_HOSTS=' + ($hosts -join ', ')
        }
    }
    if (-not $found) {
        if ($lines[-1] -eq '') { $lines[-1] = "SITE_HOSTS=localhost, $HostName"; $lines += '' }
        else { $lines += "SITE_HOSTS=localhost, $HostName" }
    }
    return ($lines -join $nl)
}

function Write-Utf8NoBom([string]$Path, [string]$Text) {
    $tmp = "$Path.tmp"
    [System.IO.File]::WriteAllText($tmp, $Text, (New-Object System.Text.UTF8Encoding($false)))
    Move-Item -Force $tmp $Path
}

function Say([string]$Mark, [string]$Text) { Write-Host ("  [{0}] {1}" -f $Mark, $Text) }

if ($MyInvocation.InvocationName -eq '.') { return }     # dot-sourced (tests): functions only

$ts = Find-Tailscale
if (-not $ts) {
    Say 'FAIL' 'Tailscale is not installed. Install it (free): winget install --id Tailscale.Tailscale'
    Say '    ' 'or https://tailscale.com/download/windows, then sign in from its tray icon and run this again.'
    exit 1
}
$status = & $ts status --json | ConvertFrom-Json
if ($status.BackendState -ne 'Running') {
    Say 'FAIL' "Tailscale is not signed in ($($status.BackendState)). Open it from the tray and sign in, or run: tailscale up"
    exit 1
}
$name = ($status.Self.DNSName).TrimEnd('.')
Say 'OK ' "Tailscale signed in; this PC is $name ($($status.Self.TailscaleIPs -join ', '))"

if ($Off) {
    & $ts serve reset
    Say 'OK ' 'Stopped: the dashboard is no longer served on the tailnet (https://localhost still works on this PC).'
    exit 0
}

if (-not $status.CertDomains -or $status.CertDomains.Count -eq 0) {
    Say 'FAIL' 'HTTPS certificates are off for your tailnet. In the admin console (login.tailscale.com > DNS) turn on'
    Say '    ' 'MagicDNS and "HTTPS Certificates", then run this again.'
    exit 1
}
Say 'OK ' 'MagicDNS and HTTPS certificates are on'

$serve = $null
try { $serve = & $ts serve status --json 2>$null | ConvertFrom-Json } catch { $serve = $null }
if ($serve -and $serve.AllowFunnel -and ($serve.AllowFunnel.PSObject.Properties | Where-Object { $_.Value })) {
    Say 'FAIL' 'Tailscale Funnel is ON for this PC: that publishes it to the whole internet. Turn it off first:'
    Say '    ' 'tailscale funnel reset    (then run this script again)'
    exit 1
}
Say 'OK ' 'Funnel is off: nothing is published to the internet'

$envText = [System.IO.File]::ReadAllText($EnvFile)
$current = ([regex]::Match($envText, '(?m)^\s*SITE_HOSTS\s*=(.*)$')).Groups[1].Value
$listed = @($current.Split(',') | ForEach-Object { $_.Trim() }) -contains $name

if ($Check) {
    Say ($(if ($listed) { 'OK ' } else { '-- ' })) "SITE_HOSTS $(if ($listed) { 'lists' } else { 'does not list yet' }) $name"
    & $ts serve status
    exit 0
}

if (-not $listed) {
    Write-Utf8NoBom $EnvFile (Add-SiteHost $envText $name)
    Say 'OK ' "Added $name to SITE_HOSTS in .env; restarting caddy and gateway"
    Push-Location $Root
    try { docker compose up -d caddy gateway | Out-Null } finally { Pop-Location }
    Start-Sleep -Seconds 8
}

& $ts serve --bg https+insecure://localhost:443 | Out-Null
Say 'OK ' "Serving https://$name on your tailnet only (tailscale serve status shows it)"

$code = & curl.exe -s -o NUL -w '%{http_code}' --max-time 20 "https://$name/api/health"
if ($code -eq '200') {
    Say 'OK ' "https://$name/api/health answers 200"
    Write-Host ""
    Write-Host "Ready. On your phone or laptop: install Tailscale, sign in with the same account, open https://$name"
    Write-Host "(the dashboard asks for its own sign-in as usual)."
    exit 0
}
Say 'FAIL' "https://$name/api/health answered '$code'. Check: docker compose ps (caddy and gateway up), then run with -Check."
exit 1
