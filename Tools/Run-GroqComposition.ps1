param(
    [Parameter(Mandatory)] [string]$OutputDirectory,
    [Parameter(Mandatory)] [string]$UnityObservations,
    [Parameter(Mandatory)] [string]$UnityDesign,
    [string]$Ledger = 'SceneTokenLogs/groq-free-pilot-20261206/free-usage.sqlite'
)
$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
$confirmation = Read-Host 'Confirm the key belongs to a Groq Free organization (type Free)'
if ($confirmation -ne 'Free') { exit }
$secret = Read-Host 'Groq API key (hidden)' -AsSecureString
$out = (New-Item -ItemType Directory -Force -Path $OutputDirectory).FullName
foreach ($path in $UnityObservations, $UnityDesign) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { throw "Input file missing: $path" }
}
$Ledger = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Ledger)
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Ledger) | Out-Null
$common = @('--model-url', 'https://api.groq.com/openai/v1/chat/completions',
    '--model', 'openai/gpt-oss-120b', '--groq-free-ledger', $Ledger,
    '--groq-wait', '--reasoning-effort', 'low', '--max-completion-tokens', '512',
    '--compare-context')
$pair = @('model_full_context', 'model_target_context')
$synthetic = 'docs/fixtures/semantic-grounding-v2'
$history = 'docs/fixtures/semantic-operation-history-v1'
try {
    $env:SCENE_TOKEN_MODEL_API_KEY = [System.Net.NetworkCredential]::new('', $secret).Password.Trim()
    if ($env:SCENE_TOKEN_MODEL_API_KEY -cnotmatch '^gsk_[A-Za-z0-9_\-]+$') {
        Write-Host 'Enter only the Groq API key, without quotes, labels, or commands.'
        Set-Content -LiteralPath "$out/status.txt" -Value 'Invalid key input format; no API request'
        exit
    }
    Set-Content -LiteralPath "$out/progress.txt" -Value 'In progress'
    $ErrorActionPreference = 'Continue'
    foreach ($group in @(
        @{ Name = 'synthetic'; Obs = "$synthetic/observations.jsonl"; Design = "$synthetic/design.json"; Extra = @('--knowledge', "$synthetic/knowledge.json", '--recent-per-kind', '2'); Conditions = $pair },
        @{ Name = 'unity'; Obs = $UnityObservations; Design = $UnityDesign; Extra = @('--recent-per-kind', '1'); Conditions = $pair },
        @{ Name = 'history'; Obs = "$history/observations.jsonl"; Design = "$history/design.json"; Extra = @(); Conditions = @('history_full', 'history_purpose', 'history_no_events') }
    )) {
        $labels = (Get-Content -Encoding UTF8 -Raw $group.Design | ConvertFrom-Json).labels
        if ($group.Name -eq 'synthetic') {
            $priority = @('reference','failure','orientation','position','progress')
            $labels = @($priority | ForEach-Object { $id = $_; $labels | Where-Object utterance_id -eq $id }) +
                @($labels | Where-Object { $_.utterance_id -notin $priority })
        }
        $extra = $group.Extra
        $inputHashes = @((Get-FileHash -Algorithm SHA256 -LiteralPath $group.Obs).Hash,
            (Get-FileHash -Algorithm SHA256 -LiteralPath $group.Design).Hash)
        if ($group.Name -eq 'synthetic') {
            $inputHashes += (Get-FileHash -Algorithm SHA256 -LiteralPath "$synthetic/knowledge.json").Hash
        }
        foreach ($label in $labels) {
            $id = $label.utterance_id
            foreach ($condition in $group.Conditions) {
                $stem = "$out/$($group.Name)-$id-$condition"
                $existing = @(Get-ChildItem -Path "$stem*.json")
                $complete = $false
                foreach ($previous in $existing) {
                    $report = Get-Content -Encoding UTF8 -Raw $previous.FullName | ConvertFrom-Json
                    $savedHashes = @($report.inputs.PSObject.Properties.Value)
                    if ($report.model_id -ne 'openai/gpt-oss-120b' -or
                        @($inputHashes | Where-Object { $_ -notin $savedHashes }).Count) {
                        throw "Inputs differ from $($previous.Name); use a new output directory."
                    }
                    $matching = @($report.runs | Where-Object { $_.compact_format -eq 'observation-defaults/1' -and $_.condition -eq $condition })
                    if (@($matching.measured_model_calls | Where-Object response_model).Count) { $complete = $true; break }
                }
                if ($complete) { continue }
                $result = "$stem-$(Get-Date -Format 'HHmmss').json"
                python -B Tools/evaluate_scene_token_semantics.py $group.Obs $group.Design $result @common @extra --condition $condition --compact-context --utterance $id
                if ($LASTEXITCODE -ne 0) {
                    Set-Content -LiteralPath "$out/status.txt" -Value 'Stopped before a report was produced'
                    exit
                }
                $report = Get-Content -Encoding UTF8 -Raw $result | ConvertFrom-Json
                if (-not @($report.runs.measured_model_calls | Where-Object response_model).Count) {
                    Set-Content -LiteralPath "$out/status.txt" -Value "Stopped without a model response: $id $condition"
                    exit
                }
            }
        }
    }
    $summary = "$out/paired-summary-$(Get-Date -Format 'yyyyMMdd-HHmmss').json"
    python -B Tools/summarize_scene_token_semantics.py $out $summary
    if ($LASTEXITCODE -ne 0) {
        Set-Content -LiteralPath "$out/status.txt" -Value 'Responses complete; paired summary failed'
        exit
    }
    Set-Content -LiteralPath "$out/status.txt" -Value 'Completed'
} finally {
    Remove-Item Env:SCENE_TOKEN_MODEL_API_KEY -ErrorAction SilentlyContinue
    $secret.Dispose()
}
