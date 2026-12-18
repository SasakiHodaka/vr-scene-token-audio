param(
    [Parameter(Mandatory=$true)][ValidatePattern('^[a-z0-9][a-z0-9_-]{0,39}$')][string]$Batch,
    [ValidateRange(1,2)][int]$Jobs = 2,
    [ValidateRange(0,86400)][int]$WatchSeconds = 0,
    [ValidatePattern('^[a-z0-9_-]+\.json$')][string]$Plan
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$queue = Join-Path $root "SceneTokenLogs/queues/$Batch"
if ($Plan) {
    if (Test-Path -LiteralPath $queue) {throw 'Use a new batch ID'}
    if (!(Test-Path -LiteralPath (Join-Path $root "docs/$Plan") -PathType Leaf)) {throw 'Missing plan'}
    $folder = New-Item -ItemType Directory -Path (Join-Path $root 'SceneTokenLogs/queues') -Force
    $worker = Start-Process -FilePath (Get-Command python.exe).Source -ArgumentList '-B','Tools/lean_cycle.py','--run',$Batch,'--plan',$Plan -WorkingDirectory $root -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $folder "$Batch.out.log") -RedirectStandardError (Join-Path $folder "$Batch.error.log")
    Write-Output "Worker $($worker.Id) started. Summary $queue/brief.json"
    return
}
if (!(Test-Path -LiteralPath (Join-Path $queue 'queue.db'))) {throw 'Initialize this batch first'}
$stamp = [guid]::NewGuid().ToString('N')
$worker = Start-Process -FilePath (Get-Command python.exe).Source -ArgumentList '-B','Tools/agent_queue.py','run',$Batch,'--jobs',$Jobs,'--watch',$WatchSeconds -WorkingDirectory $root -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $queue "$stamp.log") -RedirectStandardError (Join-Path $queue "$stamp-error.log")
Write-Output "Worker $($worker.Id) started in $queue"
