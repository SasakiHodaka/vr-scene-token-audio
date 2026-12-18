param(
    [string]$CaptureProject = (Join-Path $env:USERPROFILE 'Downloads\fusion-vr-training-2.0.6')
)
$ErrorActionPreference = 'Stop'
$observationRoot = Split-Path -Parent $PSScriptRoot
$observationModule = Join-Path $CaptureProject 'Assets\SceneTokenResearchIntegration'
if (-not (Test-Path -LiteralPath (Join-Path $observationModule 'Runtime\Research\AssemblyCaptureRecorder.cs'))) {
    throw 'The existing drone capture module is required; no SDK/sample replacement is performed.'
}
$observationBackup = Join-Path $observationRoot ('SceneTokenLogs\capture-install-backup-' + [Guid]::NewGuid().ToString('N') + '.zip')
New-Item -ItemType Directory -Path (Split-Path -Parent $observationBackup) -Force | Out-Null
Compress-Archive -LiteralPath $observationModule -DestinationPath $observationBackup
$observationFiles = @(
    @('Assets\Scripts\SceneTokenAudio\Capture\SceneObservationRecorder.cs', 'Runtime\Research\SceneObservationRecorder.cs'),
    @('Assets\Scripts\SceneTokenAudio\Capture\SceneTokenWorkSupportView.cs', 'Runtime\Research\SceneTokenWorkSupportView.cs'),
    @('Integrations\UnityCapture\SceneTokenSceneScope.cs', 'Runtime\Research\SceneTokenSceneScope.cs'),
    @('Integrations\UnityCapture\SpeechActivityDetector.cs', 'Runtime\Research\SpeechActivityDetector.cs'),
    @('Integrations\UnityCapture\SceneTokenExperimentWindow.cs', 'Editor\SceneTokenExperimentWindow.cs'),
    @('Integrations\UnityCapture\SceneTokenCaptureAdapter.cs', 'Runtime\Research\SceneTokenCaptureAdapter.cs'),
    @('Integrations\UnityCapture\Tests\SceneTokenCaptureAdapterTests.cs', 'Tests\PlayMode\SceneTokenCaptureAdapterTests.cs')
)
foreach ($pair in $observationFiles) {
    $observationSource = Join-Path $observationRoot $pair[0]
    $observationTarget = Join-Path $observationModule $pair[1]
    Copy-Item -LiteralPath $observationSource -Destination $observationTarget -Force
    if (-not (Test-Path -LiteralPath ($observationTarget + '.meta'))) {
        $observationGuid = [Guid]::NewGuid().ToString('N')
        [IO.File]::WriteAllText(($observationTarget + '.meta'), "fileFormatVersion: 2`nguid: $observationGuid`n")
    }
    if ((Get-FileHash -LiteralPath $observationSource -Algorithm SHA256).Hash -ne (Get-FileHash -LiteralPath $observationTarget -Algorithm SHA256).Hash) {
        throw 'Installed source hash mismatch'
    }
}
Write-Output "Installed observation adapter and Scene Token support view. Backup: $observationBackup"
Write-Output 'Capture adapter starts in Drone Training Capture. The support view requires a session-bound worker.'

$captureScene = Join-Path $CaptureProject 'Assets\Training\Scene\Drone Training Capture.unity'
if (Test-Path -LiteralPath $captureScene) {
    foreach ($trialName in @('Drone Assessment.unity', 'Drone Education.unity')) {
        $trialScene = Join-Path (Split-Path -Parent $captureScene) $trialName
        if (-not (Test-Path -LiteralPath $trialScene)) {
            Copy-Item -LiteralPath $captureScene -Destination $trialScene
        }
    }
}