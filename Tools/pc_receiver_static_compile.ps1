$ErrorActionPreference = 'Stop'
$dotnetCommand = Get-Command dotnet -ErrorAction Stop
$dotnetRoot = Split-Path $dotnetCommand.Source -Parent
$sdk = Get-ChildItem (Join-Path $dotnetRoot 'sdk') -Directory |
    Sort-Object { [version]$_.Name } -Descending | Select-Object -First 1
$refPack = Get-ChildItem (Join-Path $dotnetRoot 'packs\Microsoft.NETCore.App.Ref') -Directory |
    Sort-Object { [version]($_.Name -replace '-.*$','') } -Descending | Select-Object -First 1
if (-not $sdk -or -not $refPack) { throw 'A .NET SDK and reference pack are required.' }
$csc = Join-Path $sdk.FullName 'Roslyn\bincore\csc.dll'
$refsDirectory = Join-Path $refPack.FullName 'ref\net8.0'
if (-not (Test-Path -LiteralPath $csc) -or -not (Test-Path -LiteralPath $refsDirectory)) {
    throw 'Roslyn compiler or .NET reference assemblies are missing.'
}
$compileDirectory = Join-Path ([IO.Path]::GetTempPath()) ('scene-token-pc-receiver-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $compileDirectory | Out-Null
$stubs = @'
using System;
using System.Collections;
using System.Collections.Generic;
using System.Text.Json;
namespace UnityEngine {
 public class Object { public static implicit operator bool(Object value)=>value!=null; public static void Destroy(Object value){if(value is GameObject g)g.transform.SetParent(null,false);} public static void DestroyImmediate(Object value){Destroy(value);} }
 public class MonoBehaviour:Object { public Transform transform=new Transform(); protected static GameObject Instantiate(GameObject prefab,Transform parent)=>new GameObject(prefab.name); }
 [AttributeUsage(AttributeTargets.Field)] public sealed class TooltipAttribute:Attribute { public TooltipAttribute(string text){} }
 public enum PrimitiveType { Cube }
 public class GameObject:Object { public string name=""; public Transform transform; public GameObject(){transform=new Transform(this);} public GameObject(string n){name=n;transform=new Transform(this);} public static GameObject CreatePrimitive(PrimitiveType kind)=>new GameObject("Cube"); public T AddComponent<T>() where T:MonoBehaviour,new(){var c=new T();c.transform=this.transform;return c;} }
 public class Transform:Object,IEnumerable<Transform> { readonly List<Transform> children=new List<Transform>(); readonly GameObject owner; Transform parent; string ownName=""; public Transform(GameObject owner=null){this.owner=owner;} public string name{get=>owner!=null?owner.name:ownName;set{if(owner!=null)owner.name=value;else ownName=value;}} public Vector3 localPosition,localScale; public Quaternion localRotation; public int childCount=>children.Count; public void SetParent(Transform next,bool worldPositionStays){if(parent!=null)parent.children.Remove(this);parent=next;if(parent!=null&&!parent.children.Contains(this))parent.children.Add(this);} public IEnumerator<Transform> GetEnumerator()=>children.GetEnumerator(); IEnumerator IEnumerable.GetEnumerator()=>GetEnumerator(); }
 public struct Vector3 { public float x,y,z; public Vector3(float a,float b,float c){x=a;y=b;z=c;} public static Vector3 one=>new Vector3(1,1,1); public static Vector3 operator +(Vector3 a,Vector3 b)=>new Vector3(a.x+b.x,a.y+b.y,a.z+b.z); public static Vector3 operator *(Vector3 a,float b)=>new Vector3(a.x*b,a.y*b,a.z*b); public static float Distance(Vector3 a,Vector3 b)=>(float)Math.Sqrt((a.x-b.x)*(a.x-b.x)+(a.y-b.y)*(a.y-b.y)+(a.z-b.z)*(a.z-b.z)); }
 public struct Quaternion { public float x,y,z,w; public static float Dot(Quaternion a,Quaternion b)=>a.x*b.x+a.y*b.y+a.z*b.z+a.w*b.w; public static Quaternion identity=>new Quaternion{w=1}; public Quaternion normalized {get{float n=(float)Math.Sqrt(x*x+y*y+z*z+w*w);return n>0?new Quaternion{x=x/n,y=y/n,z=z/n,w=w/n}:identity;}} public static float Angle(Quaternion a,Quaternion b){float d=Math.Abs(Dot(a.normalized,b.normalized));return (float)(2*Math.Acos(Math.Min(1,d))*180/Math.PI);} }
 public static class JsonUtility { public static T FromJson<T>(string json)=>JsonSerializer.Deserialize<T>(json,new JsonSerializerOptions{IncludeFields=true}); }
 public static class Application { public static string dataPath=""; }
}
namespace SceneTokenAudio.Capture { public class SceneObservationRecorder:UnityEngine.Object { public string OutputPath=""; } }
namespace NUnit.Framework {
 [AttributeUsage(AttributeTargets.Method)] public sealed class TestAttribute:Attribute{}
 public sealed class IgnoreException:Exception { public IgnoreException(string text):base(text){} }
 public sealed class Constraint { readonly double threshold; public Constraint(double value){threshold=value;} public bool Accept(object value)=>Convert.ToDouble(value)<threshold; public static Constraint LessThan(object value)=>new Constraint(Convert.ToDouble(value)); }
 public static class Is { public static Constraint LessThan(object value)=>Constraint.LessThan(value); }
 public static class Assert { public static void IsTrue(bool v){if(!v)throw new Exception("Expected true");} public static void IsFalse(bool v){if(v)throw new Exception("Expected false");} public static void AreEqual(object a,object b){if(!Equals(a,b))throw new Exception($"Expected {a}, got {b}");} public static void AreEqual(object a,object b,string m){if(!Equals(a,b))throw new Exception($"{m}: expected {a}, got {b}");} public static void IsNotNull(object a){if(a==null)throw new Exception("Expected non-null");} public static void IsNotNull(object a,string m){if(a==null)throw new Exception(m);} public static void IsNotEmpty(object a){if(a==null||(a is string s&&s.Length==0)||(a is ICollection c&&c.Count==0))throw new Exception("Expected non-empty");} public static void Greater(object a,object b){if(Convert.ToDouble(a)<=Convert.ToDouble(b))throw new Exception($"Expected {a} > {b}");} public static void That(object a,Constraint c){if(!c.Accept(a))throw new Exception("Constraint was not satisfied");} public static void Ignore(string m){throw new IgnoreException(m);} }
 public static class StringAssert { public static void Contains(string a,string b){if(b==null||!b.Contains(a))throw new Exception($"Missing text: {a}");} }
 public static class CollectionAssert { public static void Contains(IEnumerable a,object b){foreach(var item in a)if(Equals(item,b))return;throw new Exception($"Collection missing {b}");} }
}
'@
$stubPath = Join-Path $compileDirectory 'UnityStubs.cs'
$programPath = Join-Path $compileDirectory 'Program.cs'
$assemblyPath = Join-Path $compileDirectory 'PcReceiverView.dll'
[IO.File]::WriteAllText($stubPath, $stubs, [Text.UTF8Encoding]::new($false))
$program = @'
using System;
using System.IO;
using System.Linq;
using System.Reflection;
using NUnit.Framework;
using UnityEngine;
public static class Program {
 public static int Main(string[] args){
  Application.dataPath=Path.Combine(args[0],"Assets");
  int passed=0,ignored=0,failed=0;
  foreach(var method in typeof(PcReceiverViewTests).GetMethods().Where(m=>m.GetCustomAttribute<TestAttribute>()!=null)){
   try{method.Invoke(new PcReceiverViewTests(),null);passed++;Console.WriteLine("PASS "+method.Name);}
   catch(TargetInvocationException ex){if(ex.InnerException is IgnoreException){ignored++;Console.WriteLine("IGNORE "+method.Name+": "+ex.InnerException.Message);}else{failed++;Console.WriteLine("FAIL "+method.Name+": "+ex.InnerException);}}
  }
  Console.WriteLine($"Stub EditMode harness: {passed} passed, {ignored} ignored, {failed} failed.");return failed==0?0:1;
 }
}
'@
[IO.File]::WriteAllText($programPath, $program, [Text.UTF8Encoding]::new($false))
$runtimeConfig = Join-Path $compileDirectory 'PcReceiverView.runtimeconfig.json'
[IO.File]::WriteAllText($runtimeConfig, '{"runtimeOptions":{"tfm":"net8.0","framework":{"name":"Microsoft.NETCore.App","version":"8.0.0"}}}', [Text.UTF8Encoding]::new($false))
$references = Get-ChildItem $refsDirectory -Filter '*.dll' | ForEach-Object { "/reference:$($_.FullName)" }
$projectRoot = Split-Path $PSScriptRoot -Parent
$source = Join-Path $projectRoot 'Assets\Scripts\SceneTokenAudio\Runtime\PcReceiverView.cs'
$tests = Join-Path $projectRoot 'Assets\Tests\EditMode\PcReceiverViewTests.cs'
$compilerArgs = @($csc, '/noconfig', '/nostdlib+', '/target:exe', "/out:$assemblyPath") +
    $references + @($stubPath, $source, $tests, $programPath)
& dotnet @compilerArgs
if ($LASTEXITCODE -ne 0) { throw "Static C# compile failed with exit code $LASTEXITCODE." }
& dotnet $assemblyPath $projectRoot
if ($LASTEXITCODE -ne 0) { throw "Stub EditMode harness failed with exit code $LASTEXITCODE." }
Write-Output 'This uses mock Unity/NUnit APIs and is not a Unity Editor, Unity serialization, EditMode runner, or Quest validation.'
