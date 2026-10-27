param(
    [string]$UnityEditor = 'C:\Program Files\Unity\Hub\Editor\6000.0.58f2\Editor\Unity.exe',
    [switch]$CreatePreview
)
$ErrorActionPreference = 'Stop'
$researchRoot = Split-Path -Parent $PSScriptRoot
$researchLogs = Join-Path $researchRoot 'Logs'
New-Item -ItemType Directory -Path $researchLogs -Force | Out-Null
$researchLog = Join-Path $researchLogs 'local-replay.log'
$researchMethod = if ($CreatePreview) { 'SceneTokenAudio.Editor.LocalReplayRunner.RunAndCreatePreview' } else { 'SceneTokenAudio.Editor.LocalReplayRunner.Run' }
$researchArguments = @('-batchmode', '-nographics', '-quit', '-projectPath', ('"' + $researchRoot + '"'),
    '-executeMethod', $researchMethod, '-logFile', ('"' + $researchLog + '"'))
$researchProcess = Start-Process -FilePath $UnityEditor -ArgumentList $researchArguments -WindowStyle Hidden -Wait -PassThru
if ($researchProcess.ExitCode -ne 0) { throw "Local replay failed. See $researchLog" }
$researchOutput = Join-Path $researchRoot 'SceneTokenLogs\local-replay'
foreach ($researchName in @('warning-rows.csv', 'warning-summary.csv', 'recipient-rows.csv', 'recipient-summary.csv',
    'warning-input.json', 'recipient-input.json', 'run-info.txt')) {
    if (-not (Test-Path -LiteralPath (Join-Path $researchOutput $researchName))) {
        throw "Missing replay output: $researchName. See $researchLog"
    }
}
Write-Output "Local replay exported: $researchOutput"
