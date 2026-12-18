param(
    [string]$CaptureProject = (Join-Path $env:USERPROFILE 'Downloads\fusion-vr-training-2.0.6'),
    [string]$ValidationProject = (Join-Path $env:USERPROFILE 'scene-token-performance-validation'),
    [string]$UnityEditor = 'C:\Program Files\Unity\Hub\Editor\6000.0.58f2\Editor\Unity.exe'
)
$ErrorActionPreference = 'Stop'
# The live Fusion project is open in Unity. Validate the SDK-independent capture module in isolation.
# The SDK stand-ins in the fixture MUST NOT be copied to the live Fusion project.
$captureSource = Join-Path $CaptureProject 'Assets\SceneTokenResearchIntegration'
if (-not (Test-Path -LiteralPath (Join-Path $captureSource 'Runtime\SceneTokenAudio.asmdef'))) {
    throw 'The existing SceneTokenResearchIntegration module is required.'
}
if ([IO.Path]::GetFullPath($CaptureProject).TrimEnd('\') -eq [IO.Path]::GetFullPath($ValidationProject).TrimEnd('\')) {
    throw 'The validation project must be separate from the live Fusion project.'
}
$captureAssets = Join-Path $ValidationProject 'Assets'
$captureLogs = Join-Path $ValidationProject 'Logs'
foreach ($folder in @($captureAssets, $captureLogs, (Join-Path $ValidationProject 'Packages'), (Join-Path $ValidationProject 'ProjectSettings'))) {
    New-Item -ItemType Directory -Path $folder -Force | Out-Null
}
Copy-Item -LiteralPath (Join-Path $captureSource 'Runtime'), (Join-Path $captureSource 'Tests') -Destination $captureAssets -Recurse -Force
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'fixtures\capture-scan\PlayMode\ScanBenchmarkTests.cs') -Destination (Join-Path $captureAssets 'Tests\PlayMode') -Force
$captureEditTests = Join-Path $captureAssets 'Tests\EditMode'
New-Item -ItemType Directory -Path $captureEditTests -Force | Out-Null
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'fixtures\capture-scan\EditMode\CaptureReflectionTests.cs'), (Join-Path $PSScriptRoot 'fixtures\capture-scan\EditMode\CaptureScan.EditModeTests.asmdef') -Destination $captureEditTests -Force
Copy-Item -LiteralPath (Join-Path $PSScriptRoot '..\Packages\manifest.json') -Destination (Join-Path $ValidationProject 'Packages\manifest.json') -Force
Copy-Item -LiteralPath (Join-Path $CaptureProject 'ProjectSettings\ProjectVersion.txt') -Destination (Join-Path $ValidationProject 'ProjectSettings\ProjectVersion.txt') -Force
foreach ($platform in @('EditMode', 'PlayMode')) {
    $captureResult = Join-Path $captureLogs ('optimized-' + $platform.ToLowerInvariant() + '.xml')
    $captureLog = Join-Path $captureLogs ('optimized-' + $platform.ToLowerInvariant() + '.log')
    # A unique result path prevents a stale XML being mistaken for this run.
    $captureResult = $captureResult.Replace('.xml', ('-' + [Guid]::NewGuid().ToString('N') + '.xml'))
    $captureArguments = @('-batchmode', '-nographics', '-projectPath', ('"' + $ValidationProject + '"'),
        '-runTests', '-testPlatform', $platform, '-testResults', ('"' + $captureResult + '"'), '-logFile', ('"' + $captureLog + '"'))
    $captureProcess = Start-Process -FilePath $UnityEditor -ArgumentList $captureArguments -WindowStyle Hidden -Wait -PassThru
    if ($captureProcess.ExitCode -ne 0 -or -not (Test-Path -LiteralPath $captureResult)) {
        throw "$platform failed to produce successful results. See $captureLog"
    }
    [xml]$captureReport = Get-Content -LiteralPath $captureResult -Raw
    $captureRun = $captureReport.'test-run'
    if ($captureRun.result -ne 'Passed' -or [int]$captureRun.failed -ne 0 -or [int]$captureRun.total -eq 0) {
        throw "$platform tests failed. See $captureResult"
    }
    Write-Output "$platform : $($captureRun.passed)/$($captureRun.total) passed ($captureResult)"
}
