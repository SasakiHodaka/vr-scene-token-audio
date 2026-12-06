param([string]$Culture = 'ja-JP', [switch]$CheckOnly)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Speech
$recognizer = [System.Speech.Recognition.SpeechRecognitionEngine]::new(
    [Globalization.CultureInfo]::GetCultureInfo($Culture))
$audioPath = [IO.Path]::Combine([IO.Path]::GetTempPath(), ('scene-token-' + [Guid]::NewGuid().ToString('N') + '.wav'))
try {
    $recognizer.LoadGrammar([System.Speech.Recognition.DictationGrammar]::new())
    if ($CheckOnly) { return }
    $wavStream = [IO.File]::Open($audioPath, [IO.FileMode]::CreateNew)
    try { [Console]::OpenStandardInput().CopyTo($wavStream) }
    finally { $wavStream.Dispose() }
    $recognizer.SetInputToWaveFile($audioPath)
    $result = $recognizer.Recognize()
    if (-not $result -or -not $result.Text) { throw 'No utterance was recognized' }
    [Console]::WriteLine($result.Text)
}
finally {
    $recognizer.Dispose()
    [IO.File]::Delete($audioPath)
}
