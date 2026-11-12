using NUnit.Framework;
using SceneTokenAudio.Research;
using UnityEngine;

public sealed class CaptureReflectionTests
{
    public class Parent { public int Field; public int Property => Field * 2; }
    public sealed class Child : Parent { }

    [Test]
    public void CachedMembersReadCurrentInheritedValuesAndMissingMembers()
    {
        var source = new Child { Field = 2 };
        Assert.That(DroneAssemblyEventBridge.Read(source, "Field"), Is.EqualTo(2));
        Assert.That(DroneAssemblyEventBridge.Read(source, "Property"), Is.EqualTo(4));
        source.Field = 7;
        Assert.That(DroneAssemblyEventBridge.Read(source, "Field"), Is.EqualTo(7));
        Assert.That(DroneAssemblyEventBridge.Read(source, "Property"), Is.EqualTo(14));
        Assert.That(DroneAssemblyEventBridge.Read(source, "Missing"), Is.Null);
        Assert.That(DroneAssemblyEventBridge.Read(source, "Missing"), Is.Null);
        Assert.That(DroneAssemblyEventBridge.Read(null, "Field"), Is.Null);
    }

    [Test]
    public void TypeCachePreservesBaseTypesAndNegativeResults()
    {
        var go = new GameObject("Type cache test");
        try
        {
            var recorder = go.AddComponent<AssemblyCaptureRecorder>();
            for (int i = 0; i < 2; i++)
            {
                Assert.That(DroneCaptureRuntimeBinder.IsType(recorder, typeof(MonoBehaviour).FullName), Is.True);
                Assert.That(DroneCaptureRuntimeBinder.IsType(recorder, typeof(AssemblyCaptureRecorder).FullName), Is.True);
                Assert.That(DroneCaptureRuntimeBinder.IsType(recorder, typeof(Transform).FullName), Is.False);
            }
        }
        finally { Object.DestroyImmediate(go); }
    }
}
