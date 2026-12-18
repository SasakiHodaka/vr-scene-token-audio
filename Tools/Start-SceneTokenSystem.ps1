param(
    [int]$Port = 8765,
    [string]$LanAddress,
    [switch]$NoAI,
    [switch]$UnityLive,
    [string]$ResumeFolder
)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$python = (Get-Command python -ErrorAction Stop).Source
$entry = Join-Path $PSScriptRoot 'pc_support_loop.py'
$arguments = @('-X', 'utf8', '-B', $entry, '--port', "$Port")

if ($LanAddress) {
    $parsedAddress = $null
    if (-not [System.Net.IPAddress]::TryParse($LanAddress, [ref]$parsedAddress) -or
        $parsedAddress.AddressFamily -ne [System.Net.Sockets.AddressFamily]::InterNetwork) {
        throw 'LanAddress must be the PC IPv4 address shown by ipconfig.'
    }
    $arguments += @('--host', '0.0.0.0', '--advertise-host', $LanAddress)
}
if ($NoAI) { $arguments += '--no-ai' }
if ($UnityLive) { $arguments += '--unity-live' }
if ($ResumeFolder) { $arguments += @('--resume-folder', $ResumeFolder) }

Write-Host 'Starting integrated Scene Token session. Keep this window open.' -ForegroundColor Cyan
Write-Host "Project: $projectRoot"
if ($LanAddress) {
    Write-Host 'LAN mode uses a one-session access key over plain HTTP. Use only on a trusted private network.' -ForegroundColor Yellow
}
Push-Location $projectRoot
try {
    & $python @arguments
    if ($LASTEXITCODE -ne 0) { throw "Scene Token session exited with code $LASTEXITCODE" }
} finally {
    Pop-Location
}
