using System;
using System.Collections.Generic;
using System.Diagnostics;
using NUnit.Framework;
using SceneTokenAudio.Research;
using UnityEngine;
using UnityEngine.Events;

// SDK stand-ins exist only in this isolated project. Never install alongside Fusion.
namespace Fusion.XR.Shared.Grabbing
{
    public sealed class NetworkGrabbable : MonoBehaviour
    {
        public UnityEngine.Object Object => this;
        public bool IsValid => true;
        public string Id => GetInstanceID().ToString();
        public bool IsGrabbed => false;
        public UnityEvent<Component> onDidGrab = new UnityEvent<Component>();
        public UnityEvent onDidUngrab = new UnityEvent();
    }
    public sealed class MockNetworkObject { public bool IsValid = true; }
}
namespace Fusion.Addons.StructureCohesion
{
    public sealed class AttachmentPoint : MonoBehaviour
    {
        public UnityEngine.Object Object => this;
        public bool IsValid => true;
        public string Id => GetInstanceID().ToString();
        public Component RelatedPoint;
        public UnityEvent onRegisterAttachment = new UnityEvent();
        public UnityEvent onRegisterReverseAttachment = new UnityEvent();
        public UnityEvent onUnregisterAttachment = new UnityEvent();
        public UnityEvent onUnregisterReverseAttachment = new UnityEvent();
    }
}
public sealed class ScanBenchmarkTests
{
    [Test]
    public void MeasureSteadyScanAndVerifyLatePointsAndReactivation()
    {
        var root = new GameObject("Scan benchmark");
        string path = null;
        try
        {
            var recorder = root.AddComponent<AssemblyCaptureRecorder>();
            var binder = root.AddComponent<DroneCaptureRuntimeBinder>();
            for (int i = 0; i < 1500; i++)
            {
                var filler = new GameObject("Unrelated"); filler.transform.SetParent(root.transform);
                filler.AddComponent<BoxCollider>();
            }
            var parts = new List<Fusion.XR.Shared.Grabbing.NetworkGrabbable>();
            for (int i = 0; i < 51; i++)
            {
                var part = new GameObject("Part " + i); part.transform.SetParent(root.transform);
                parts.Add(part.AddComponent<Fusion.XR.Shared.Grabbing.NetworkGrabbable>());
                for (int j = 0; j < 4; j++)
                {
                    var point = new GameObject("Point"); point.transform.SetParent(part.transform);
                    point.AddComponent<Fusion.Addons.StructureCohesion.AttachmentPoint>();
                }
            }
            binder.Scan(); binder.Scan();
            Assert.That(binder.BoundParts, Is.EqualTo(51));
            var samples = new List<double>();
            long allocated = GC.GetAllocatedBytesForCurrentThread();
            for (int i = 0; i < 15; i++)
            {
                var clock = Stopwatch.StartNew(); binder.Scan(); clock.Stop(); samples.Add(clock.Elapsed.TotalMilliseconds);
            }
            allocated = GC.GetAllocatedBytesForCurrentThread() - allocated;
            samples.Sort();
            UnityEngine.Debug.Log("SCAN_BENCHMARK median_ms=" + samples[7] + " allocated_bytes_per_scan=" + allocated / 15 + " parts=51 points=204 fillers=1500");
            var bridge = parts[0].GetComponent<DroneAssemblyEventBridge>();
            Assert.That(bridge.Subscriptions, Is.EqualTo(18));
            var late = new GameObject("Late point"); late.transform.SetParent(parts[0].transform);
            late.AddComponent<Fusion.Addons.StructureCohesion.AttachmentPoint>();
            binder.Scan(); binder.Scan();
            Assert.That(bridge.Subscriptions, Is.EqualTo(22));
            parts[0].gameObject.SetActive(false); binder.Scan();
            Assert.That(binder.BoundParts, Is.EqualTo(50));
            parts[0].gameObject.SetActive(true); binder.Scan();
            Assert.That(binder.BoundParts, Is.EqualTo(51));
            parts[0].onDidGrab.Invoke(null);
            parts[0].onDidUngrab.Invoke();
            path = recorder.DirectoryPath;
            Assert.That(recorder.RecordsWritten, Is.EqualTo(2));
            recorder.Close();
        }
        finally
        {
            UnityEngine.Object.DestroyImmediate(root);
            if (path != null)
            {
                foreach (var name in new [] {"capture-info.json", "observations.ndjson", "sender-frames.ndjson", "events-audio.csv"})
                    System.IO.File.Delete(System.IO.Path.Combine(path, name));
                System.IO.Directory.Delete(path);
            }
        }
    }
}
