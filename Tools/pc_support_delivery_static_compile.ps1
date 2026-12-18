param([string]$DeliveryArtifact)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path $PSScriptRoot -Parent
$versionLine = Get-Content -LiteralPath (Join-Path $projectRoot 'ProjectSettings/ProjectVersion.txt') |
    Where-Object { $_ -match '^m_EditorVersion:' } | Select-Object -First 1
if (-not $versionLine) { throw 'Unity editor version is missing from ProjectSettings/ProjectVersion.txt.' }
$editorVersion = ($versionLine -split ':', 2)[1].Trim()
$unityManaged = Join-Path (Join-Path 'C:\Program Files\Unity\Hub\Editor' $editorVersion) 'Editor/Data/Managed/UnityEngine'
if (-not (Test-Path -LiteralPath $unityManaged)) { throw "Unity managed assemblies are missing for $editorVersion." }
$unityReferences = @(
    'UnityEngine.CoreModule.dll', 'UnityEngine.AudioModule.dll', 'UnityEngine.TextRenderingModule.dll',
    'UnityEngine.IMGUIModule.dll', 'UnityEngine.UIModule.dll', 'UnityEngine.XRModule.dll',
    'UnityEngine.JSONSerializeModule.dll', 'UnityEngine.VRModule.dll', 'UnityEngine.UnityWebRequestModule.dll'
) | ForEach-Object {
    $path = Join-Path $unityManaged $_
    if (-not (Test-Path -LiteralPath $path)) { throw "Required Unity reference is missing: $path" }
    "/reference:$path"
}
$dotnetCommand = Get-Command dotnet -ErrorAction Stop
$dotnetRoot = Split-Path $dotnetCommand.Source -Parent
$sdk = Get-ChildItem (Join-Path $dotnetRoot 'sdk') -Directory |
    Sort-Object { [version]$_.Name } -Descending | Select-Object -First 1
$refPack = Get-ChildItem (Join-Path $dotnetRoot 'packs/Microsoft.NETCore.App.Ref') -Directory |
    Sort-Object { [version]($_.Name -replace '-.*$','') } -Descending | Select-Object -First 1
if (-not $sdk -or -not $refPack) { throw 'A .NET SDK and reference pack are required.' }
$csc = Join-Path $sdk.FullName 'Roslyn/bincore/csc.dll'
$refsDirectory = Join-Path $refPack.FullName 'ref/net8.0'
$compileDirectory = Join-Path ([IO.Path]::GetTempPath()) ('scene-token-support-delivery-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $compileDirectory | Out-Null
foreach ($reference in $unityReferences) {
    Copy-Item -LiteralPath $reference.Substring('/reference:'.Length) -Destination $compileDirectory -ErrorAction Stop
}
$stubPath = Join-Path $compileDirectory 'RecorderStub.cs'
$programPath = Join-Path $compileDirectory 'Program.cs'
$assemblyPath = Join-Path $compileDirectory 'SceneTokenSupportDelivery.dll'
$stubs = @'
using System;
using UnityEngine;
namespace SceneTokenAudio.Capture {
 [Serializable] public sealed class SceneObservation { public string kind; }
 public sealed class SceneObservationRecorder : MonoBehaviour {
  public bool Recording; public string SessionId, OutputPath, SupportCondition;
  public int Count; public double ElapsedSeconds;
  public event Action<string> ObservationWritten;
  public static short ToPcm16(float value)=>0;
 }
}
'@
[IO.File]::WriteAllText($stubPath, $stubs, [Text.UTF8Encoding]::new($false))
$program = @'
using System;
using System.IO;
using System.Reflection;
using System.Text.Json;
using SceneTokenAudio.Capture;
using UnityEngine;
public static class Program {
 public static int Main(string[] args) {
  AppDomain.CurrentDomain.AssemblyResolve += (_, eventArgs) => {
   var name = new AssemblyName(eventArgs.Name).Name + ".dll";
   foreach (var directory in new[] { args[0], Path.Combine(args[0], "UnityEngine") }) {
    var path = Path.Combine(directory, name);
    if (File.Exists(path)) return Assembly.LoadFrom(path);
   }
   return null;
  };
  var now = DateTimeOffset.UtcNow;
  var current = new SceneTokenWorkSupportView.Message {
   schema="scene-token-work-support/1", worker_id="pc-loop", session_id="session-a",
   clock_id="session-a/unity-monotonic", support_id="support-a", status="guide",
   created_utc=now.ToString("o"), sequence=12, at_s=2.5, has_positions=true,
   coordinate_frame="simulated_workbench", part_position=new Vector3(-.025f,0,0),
   target_position=Vector3.zero, has_part_origin_target=true, part_origin_target=Vector3.zero,
   has_rotations=true, part_rotation=new Quaternion(0,.70710678f,0,.70710678f),
   target_rotation=Quaternion.identity, evidence_ids=new[]{"session-a/12"}
  };
  if (!SceneTokenWorkSupportView.IsCurrent(current,"session-a",now)) throw new Exception("complete pose guide was rejected");
  current.has_rotations=false; current.part_rotation=default; current.target_rotation=default;
  if (!SceneTokenWorkSupportView.IsCurrent(current,"session-a",now)) throw new Exception("position-only guide was rejected");
  current.has_rotations=true; current.part_rotation=new Quaternion(1e20f,0,0,0);
  if (SceneTokenWorkSupportView.IsCurrent(current,"session-a",now)) throw new Exception("oversized rotation was accepted");
  current.part_rotation=default;
  if (SceneTokenWorkSupportView.IsCurrent(current,"session-a",now)) throw new Exception("zero rotation was accepted");
  current.has_rotations=false;
  current.has_rotations=false; current.clock_id="session-a/simulation-clock";
  if (SceneTokenWorkSupportView.IsCurrent(current,"session-a",now)) throw new Exception("foreign clock was accepted");
  current.clock_id="";
  if (SceneTokenWorkSupportView.IsCurrent(current,"session-a",now)) throw new Exception("missing clock id was accepted");
  current.clock_id="session-a/unity-monotonic";
  current.has_rotations=false; current.has_part_origin_target=true;
  current.part_origin_target=new Vector3(float.NaN,0,0);
  if (SceneTokenWorkSupportView.IsCurrent(current,"session-a",now)) throw new Exception("non-finite target origin was accepted");
  current.part_origin_target=Vector3.zero; current.created_utc=now.AddSeconds(-4).ToString("o");
  if (SceneTokenWorkSupportView.IsCurrent(current,"session-a",now)) throw new Exception("expired guide was accepted");
  Console.WriteLine("PASS Unity support DTO contract: pose guide, translation-only guide, zero/oversized rotation, foreign/missing clock, non-finite target origin, expired guide.");
  if (args.Length > 1) {
   using var artifact = JsonDocument.Parse(File.ReadAllText(args[1]));
   int scenarios=0;
   foreach (var scenario in artifact.RootElement.GetProperty("scenarios").EnumerateArray()) {
    var wire = scenario.GetProperty("learner_delivery").GetRawText();
    var delivery = JsonSerializer.Deserialize<SceneTokenWorkSupportView.Message>(wire,
     new JsonSerializerOptions { IncludeFields=true });
    if (delivery == null || delivery.schema != "scene-token-support-delivery/1"
        || !delivery.has_positions || !delivery.has_rotations
        || !delivery.has_part_origin_target || delivery.part_label == null || delivery.target_label == null)
     throw new Exception("Ollama artifact does not match the Unity guide DTO contract");
    // The HTTP bridge validates its Unity recorder Session, then normalizes these two envelope fields.
    delivery.schema="scene-token-work-support/1";
    delivery.clock_id=delivery.session_id+"/unity-monotonic";
    var created = DateTimeOffset.Parse(delivery.created_utc);
    if (!SceneTokenWorkSupportView.IsCurrent(delivery,delivery.session_id,created))
     throw new Exception("Serialized Ollama guide was rejected by the Unity DTO validator");
    scenarios++;
   }
   if (scenarios != 2) throw new Exception("Expected drone and panel-kit delivery fixtures");
   Console.WriteLine("PASS actual drone + panel-kit learner_delivery pose fields parsed by the C# DTO and accepted after bridge envelope normalization (2/2).");
  }
  return 0;
 }
}
'@
[IO.File]::WriteAllText($programPath, $program, [Text.UTF8Encoding]::new($false))
$runtimeConfig = Join-Path $compileDirectory 'SceneTokenSupportDelivery.runtimeconfig.json'
[IO.File]::WriteAllText($runtimeConfig, '{"runtimeOptions":{"tfm":"net8.0","framework":{"name":"Microsoft.NETCore.App","version":"8.0.0"}}}', [Text.UTF8Encoding]::new($false))
$references = Get-ChildItem $refsDirectory -Filter '*.dll' | ForEach-Object { "/reference:$($_.FullName)" }
$sources = @(
    (Join-Path $projectRoot 'Assets/Scripts/SceneTokenAudio/Runtime/PcReceiverView.cs'),
    (Join-Path $projectRoot 'Assets/Scripts/SceneTokenAudio/Capture/SceneTokenWorkSupportView.cs'),
    (Join-Path $projectRoot 'Assets/Scripts/SceneTokenAudio/Capture/SceneTokenHttpBridge.cs'),
    $stubPath
)
$compilerArgs = @($csc, '/noconfig', '/nostdlib+', '/target:exe', "/out:$assemblyPath") +
    $references + $unityReferences + $sources + $programPath
& dotnet @compilerArgs
if ($LASTEXITCODE -ne 0) { throw "Unity-assembly static compile failed with exit code $LASTEXITCODE." }
if ([string]::IsNullOrWhiteSpace($DeliveryArtifact)) {
    & dotnet $assemblyPath $unityManaged
} else {
    $resolvedArtifact = (Resolve-Path -LiteralPath $DeliveryArtifact).Path
    & dotnet $assemblyPath $unityManaged $resolvedArtifact
}
if ($LASTEXITCODE -ne 0) { throw "Unity DTO contract smoke failed with exit code $LASTEXITCODE." }
Write-Output "Compiled PcReceiverView, SceneTokenWorkSupportView, and SceneTokenHttpBridge against Unity $editorVersion managed assemblies."
Write-Output 'SceneObservationRecorder is stubbed; Unity managed assemblies were loaded under .NET for the IsCurrent contract smoke. This does not compile the full project, run Unity JsonUtility/serialization or EditMode/PlayMode tests, or validate Quest runtime behavior.'
Write-Output "Assembly and stub source: $compileDirectory"
