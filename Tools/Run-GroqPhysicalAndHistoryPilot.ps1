param(
    [Parameter(Mandatory)] [string]$OutputDirectory,
    [string]$WaitForStatus,
    [switch]$PhysicalOnly,
    [switch]$HistoryOnly,
    [ValidateRange(1, 10)] [int]$HistoryRepeats = 1
)
$ErrorActionPreference = 'Stop'
if ($PhysicalOnly -and $HistoryOnly) { throw 'Choose either PhysicalOnly or HistoryOnly.' }
Set-Location (Join-Path $PSScriptRoot '..')
$out = (New-Item -ItemType Directory -Force -Path $OutputDirectory).FullName
$status = Join-Path $out 'status.txt'
Set-Content -LiteralPath $status -Value 'Waiting for Free organization confirmation and secure key input'
if ((Read-Host 'Confirm Groq Free organization (type Free)') -ne 'Free') {
    Set-Content -LiteralPath $status -Value 'Cancelled before key input'
    return
}
$secret = Read-Host 'Groq API key (hidden)' -AsSecureString
$ledger = 'SceneTokenLogs/groq-free-pilot-20261206/free-usage.sqlite'
try {
    $env:SCENE_TOKEN_MODEL_API_KEY = [System.Net.NetworkCredential]::new('', $secret).Password.Trim()
    if ($env:SCENE_TOKEN_MODEL_API_KEY -cnotmatch '^gsk_[A-Za-z0-9_\-]+$') {
        Set-Content -LiteralPath $status -Value 'Invalid key format; no API request'
        exit
    }
    if ($WaitForStatus) {
        Set-Content -LiteralPath $status -Value 'Waiting for the frozen composition batch'
        $deadline = (Get-Date).AddMinutes(60)
        while (-not (Test-Path -LiteralPath $WaitForStatus) -and (Get-Date) -lt $deadline) {
            Start-Sleep -Seconds 5
        }
        if (-not (Test-Path -LiteralPath $WaitForStatus) -or
            (Get-Content -LiteralPath $WaitForStatus -TotalCount 1) -ne 'Completed') {
            Set-Content -LiteralPath $status -Value 'Previous composition batch did not complete'
            exit
        }
    }
    $physicalStatus = 'Unity pilot skipped'
    $ErrorActionPreference = 'Continue'
    if (-not $HistoryOnly) {
        $editor = 'C:/Program Files/Unity/Hub/Editor/6000.0.58f2/Editor/Unity.exe'
        $project = 'SceneTokenLogs/semantic-persona-20261206/FusionClone'
        Set-Content -LiteralPath $status -Value 'Unity one-operation pilot running'
        python -B Tools/run_fusion_persona_session.py $editor $project (Join-Path $out 'unity') --persona 'docs/fixtures/fusion-persona-groq-smoke.json' --model-url 'https://api.groq.com/openai/v1/chat/completions' --model 'openai/gpt-oss-120b' --groq-free-ledger $ledger --groq-wait 2>&1 | ForEach-Object {
            $line = ([string]$_).Replace($env:SCENE_TOKEN_MODEL_API_KEY, '[redacted]')
            Add-Content -LiteralPath (Join-Path $out 'unity-run.log') -Value $line
            Write-Host $line
        }
        $physicalExit = $LASTEXITCODE
        $physicalStatus = "Unity pilot exit $physicalExit"
        $calls = Join-Path $out 'unity/model-calls.jsonl'
        if (Test-Path -LiteralPath $calls) {
            $blocked = @(Get-Content -Encoding UTF8 -LiteralPath $calls | ForEach-Object { $_ | ConvertFrom-Json } |
                Where-Object { $_.http_status -in 401,403,429 })
            if ($blocked.Count) {
                Set-Content -LiteralPath $status -Value 'Groq authentication, permission or rate-limit refusal; no further calls'
                exit 2
            }
        }
        if ($PhysicalOnly) {
            Set-Content -LiteralPath $status -Value $physicalStatus
            exit $physicalExit
        }
    }
    Set-Content -LiteralPath $status -Value "$physicalStatus; corrected supplementary evaluation running"
    $supplement = 'docs/fixtures/semantic-operation-history-v2'
    $supplementOut = (New-Item -ItemType Directory -Path (Join-Path $out 'supplement')).FullName
    $labels = (Get-Content -Encoding UTF8 -Raw "$supplement/design.json" | ConvertFrom-Json).labels
    foreach ($label in $labels) {
        foreach ($condition in 'history_full','history_purpose','history_no_events') {
            $id = $label.utterance_id
            $dest = Join-Path $supplementOut "$id-$condition.json"
            python -B Tools/evaluate_scene_token_semantics.py "$supplement/observations.jsonl" "$supplement/design.json" $dest --model-url 'https://api.groq.com/openai/v1/chat/completions' --model 'openai/gpt-oss-120b' --groq-free-ledger $ledger --groq-wait --reasoning-effort low --max-completion-tokens 512 --condition $condition --compact-context --utterance $id
            if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $dest)) {
                Set-Content -LiteralPath $status -Value "Corrected supplementary evaluation stopped at $id/$condition"
                exit 2
            }
            $saved = Get-Content -Encoding UTF8 -Raw -LiteralPath $dest | ConvertFrom-Json
            if (-not @($saved.runs.measured_model_calls | Where-Object response_model).Count) {
                Set-Content -LiteralPath $status -Value "No model response in corrected supplementary evaluation at $id/$condition"
                exit 2
            }
        }
    }
    for ($repeat = 1; $repeat -le $HistoryRepeats; $repeat++) {
        $name = if ($repeat -eq 1) { 'history.jsonl' } else { "history-repeat-$repeat.jsonl" }
        Set-Content -LiteralPath $status -Value "$physicalStatus; corrected holdout evaluation $repeat/$HistoryRepeats running"
        python -B Tools/evaluate_scene_token_retrieval.py 'docs/fixtures/semantic-retrieval-holdout-v2' (Join-Path $out $name) --groq-free-ledger $ledger
        $historyExit = $LASTEXITCODE
        if ($historyExit -ne 0) {
            Set-Content -LiteralPath $status -Value "$physicalStatus; corrected holdout repeat $repeat stopped with exit $historyExit"
            exit $historyExit
        }
    }
    Set-Content -LiteralPath $status -Value "$physicalStatus; corrected evaluation completed ($HistoryRepeats holdout repeats)"
} finally {
    Remove-Item Env:SCENE_TOKEN_MODEL_API_KEY -ErrorAction SilentlyContinue
    $secret.Dispose()
}
