param(
    [Parameter(Mandatory = $true)][string]$CliPath,
    [Parameter(Mandatory = $true)][string]$ModelPath,
    [string]$Language = 'ja',
    [switch]$CheckOnly
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
if (-not (Test-Path -LiteralPath $CliPath -PathType Leaf)) { throw "whisper.cpp executable not found: $CliPath" }
if (-not (Test-Path -LiteralPath $ModelPath -PathType Leaf)) { throw "whisper.cpp model not found: $ModelPath" }
if ($CheckOnly) { return }
$audioPath = [IO.Path]::Combine([IO.Path]::GetTempPath(), ('scene-token-' + [Guid]::NewGuid().ToString('N') + '.wav'))
try {
    $wavStream = [IO.File]::Open($audioPath, [IO.FileMode]::CreateNew)
    try { [Console]::OpenStandardInput().CopyTo($wavStream) }
    finally { $wavStream.Dispose() }
    $text = & $CliPath -m $ModelPath -f $audioPath -l $Language -nt -np
    if ($LASTEXITCODE -ne 0) { throw "whisper.cpp exited with code $LASTEXITCODE" }
    $transcript = ($text | Where-Object { $_ -and $_.Trim() } | ForEach-Object { $_.Trim() }) -join ' '
    if (-not $transcript) { throw 'No utterance was recognized' }
    [Console]::WriteLine($transcript)
}
finally {
    if (Test-Path -LiteralPath $audioPath) { [IO.File]::Delete($audioPath) }
}
