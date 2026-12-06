using System.Collections;
using System.IO;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.TestTools;

namespace SceneTokenAudio.Tests
{
    public sealed class UnityObservationAudioTests
    {
        [Test]
        public void DetailedPosesKeepControllerCoordinatesAndTrackingLossSeparate()
        {
            string directory = Path.Combine(Application.temporaryCachePath, System.Guid.NewGuid().ToString("N"));
            var owner = new GameObject("Detailed capture");
            try
            {
                var recorder = owner.AddComponent<Capture.SceneObservationRecorder>();
                recorder.Begin(directory, "unity_pc_automation");
                recorder.Orientation("head", "actor", Quaternion.identity, "head_transform_orientation", buffer: true);
                recorder.HandTracking("left", true, Vector3.one, Quaternion.identity, buffer: true);
                recorder.HandTracking("left", false, default, default, buffer: true);
                recorder.End();
                string[] lines = File.ReadAllLines(recorder.OutputPath);
                var orientation = JsonUtility.FromJson<Capture.SceneObservation>(lines[1]);
                var tracked = JsonUtility.FromJson<Capture.SceneObservation>(lines[2]);
                var lost = JsonUtility.FromJson<Capture.SceneObservation>(lines[3]);
                Assert.That(orientation.action, Is.EqualTo("actor_orientation"));
                Assert.That(orientation.actor_id, Is.EqualTo("head"));
                Assert.That(tracked.evidence_note, Does.Contain("xr_tracking_origin"));
                Assert.That(tracked.known, Is.True);
                Assert.That(lost.known, Is.False);
            }
            finally
            {
                Object.DestroyImmediate(owner);
                File.Delete(Path.Combine(directory, "observations.jsonl"));
                if (Directory.Exists(directory)) Directory.Delete(directory);
            }
        }

        [UnityTest]
        public IEnumerator IndependentRelationsFromUnityCaptureDriveExistingAudioAndWithdrawalClearsIt()
        {
            var speaker = new GameObject("A", typeof(AudioSource));
            var listener = new GameObject("B");
            var wall = GameObject.CreatePrimitive(PrimitiveType.Cube);
            try
            {
                speaker.transform.position = new Vector3(0, 0, 4); wall.transform.position = new Vector3(0, 0, 2);
                var audio = speaker.GetComponent<AudioSource>(); audio.spatialBlend = 1; audio.volume = .5f;
                var renderer = speaker.AddComponent<SpatialAudioRendererAdapter>(); renderer.audioSource = audio; renderer.smoothingSeconds = .001f;
                var detector = speaker.AddComponent<OcclusionDetector>();
                var collector = speaker.AddComponent<SceneStateCollector>(); collector.sourceId = "A";
                collector.listener = listener.transform; collector.audioSource = audio; collector.rendererAdapter = renderer; collector.occlusionDetector = detector;
                var route = speaker.AddComponent<SemanticSpatialAudio>(); route.source = collector; route.listenerId = "B";
                var replay = speaker.AddComponent<SceneTokenAudioReplay>(); replay.route = route; replay.autoReplay = false;
                string directory = Path.Combine(Application.dataPath, "Tests/Fixtures/UnityObservation");
                Physics.SyncTransforms();
                Assert.That(replay.Load(File.ReadAllBytes(Path.Combine(directory, "token.json")), File.ReadAllText(Path.Combine(directory, "replay.json"))), Is.True, replay.LastError);
                Assert.That(replay.ApplyAt(1), Is.True); Assert.That(route.Tick(), Is.True);
                Assert.That(route.Context.relevant, Is.True); Assert.That(route.LatestDecision.audio.occlusionGain, Is.EqualTo(.8f).Within(.0001));
                yield return new WaitForSecondsRealtime(.05f);
                Assert.That(audio.volume, Is.EqualTo(.4f).Within(.02));
                replay.ApplyAt(2); route.Tick(); Assert.That(route.Context.relevant, Is.False, "New assignment P03 is unrelated");
                replay.ApplyAt(3); route.Tick(); Assert.That(route.Context, Is.Null, "Withdrawn assignment must clear restored context");
                yield return new WaitForSecondsRealtime(.05f);
                Assert.That(audio.volume, Is.EqualTo(.1f).Within(.02));
                Assert.That(speaker.transform.position, Is.EqualTo(new Vector3(0, 0, 4)));
            }
            finally { Object.Destroy(speaker); Object.Destroy(listener); Object.Destroy(wall); }
        }
    }
}
