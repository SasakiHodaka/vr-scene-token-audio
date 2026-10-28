param(
    [string]$UnityEditor = 'C:\Program Files\Unity\Hub\Editor\6000.0.58f2\Editor\Unity.exe'
)
$ErrorActionPreference = 'Stop'
$comparisonRoot = Split-Path -Parent $PSScriptRoot
$comparisonFolder = Join-Path $comparisonRoot 'SceneTokenLogs\communication-comparison'
& python (Join-Path $PSScriptRoot 'export_comparison.py') (Join-Path $comparisonRoot 'docs\fixtures\scenario-design-v0.1.json') --output-dir $comparisonFolder
if ($LASTEXITCODE -ne 0) { throw 'Scenario export failed.' }
$comparisonLogs = Join-Path $comparisonRoot 'Logs'
New-Item -ItemType Directory -Path $comparisonLogs -Force | Out-Null
$comparisonLog = Join-Path $comparisonLogs 'communication-comparison.log'
$comparisonArguments = @('-batchmode', '-nographics', '-quit', '-projectPath', ('"' + $comparisonRoot + '"'),
    '-executeMethod', 'SceneTokenAudio.Editor.CommunicationComparisonRunner.Run', '-logFile', ('"' + $comparisonLog + '"'))
$comparisonProcess = Start-Process -FilePath $UnityEditor -ArgumentList $comparisonArguments -WindowStyle Hidden -Wait -PassThru
if ($comparisonProcess.ExitCode -ne 0) { throw "Comparison failed. See $comparisonLog" }
foreach ($comparisonScope in @('development', 'research')) {
    foreach ($comparisonType in @('rows', 'decisions', 'summary')) {
        if (-not (Test-Path -LiteralPath (Join-Path $comparisonFolder "$comparisonScope-$comparisonType.csv"))) {
            throw "Missing comparison output: $comparisonScope-$comparisonType.csv"
        }
    }
}
Write-Output "Communication comparison exported: $comparisonFolder"
