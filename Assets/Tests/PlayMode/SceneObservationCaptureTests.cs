using System;
using System.Collections;
using System.IO;
using NUnit.Framework;
using SceneTokenAudio.Capture;
using UnityEngine;
using UnityEngine.TestTools;

namespace SceneTokenAudio.Tests
{
    public sealed class SceneObservationCaptureTests
    {
        [UnityTest]
        public IEnumerator UnityTransformCaptureProducesLabeledAutomationSession()
        {
            var root = new GameObject("Observation automation");
            var part = new GameObject("Observed motor");
            var listener = new GameObject("Listener B");
            var speaker = new GameObject("Speaker A");
            var wall = GameObject.CreatePrimitive(PrimitiveType.Cube);
            SceneObservationRecorder capture = null;
            string directory = Path.Combine(Application.dataPath, "../Logs/unity-observation-automation", Guid.NewGuid().ToString("N"));
            try
            {
                speaker.transform.position = new Vector3(0, 0, 4); wall.transform.position = new Vector3(0, 0, 2);
                var detector = root.AddComponent<OcclusionDetector>();
                Physics.SyncTransforms();
                capture = root.AddComponent<SceneObservationRecorder>(); capture.Begin(directory, "unity_pc_automation");
                part.transform.position = new Vector3(1, 0, 0);
                capture.Pose("motor", "object", part.transform.position);
                capture.Pose("A", "actor", speaker.transform.position);
                capture.Pose("B", "actor", listener.transform.position);
                capture.SpatialPair("A", "B", Vector3.Distance(speaker.transform.position, listener.transform.position), detector.Measure(listener.transform, speaker.transform));
                capture.Process("P01", "not_started"); capture.Process("P02", "started"); capture.Process("P03", "started");
                capture.Speech("A", "S01", true);
                capture.Relation("add", "target", "refers_to", "S01", "P01");
                capture.Relation("add", "assignment", "assigned_to", "B", "P02");
                capture.Relation("add", "dependency", "requires", "P02", "P01");
                capture.Operation("grab", "motor", "A");
                yield return new WaitForSecondsRealtime(1.1f);
                part.transform.position = new Vector3(2, 0, 0); capture.Pose("motor", "object", part.transform.position);
                capture.Operation("release", "motor", "A"); capture.Process("P01", "started");
                capture.Relation("update", "assignment", "assigned_to", "B", "P03");
                yield return new WaitForSecondsRealtime(1.1f);
                capture.Operation("attach", "motor"); capture.Process("P01", "completed");
                capture.Relation("retract", "assignment");
                yield return new WaitForSecondsRealtime(1.1f);
                capture.Speech("A", "S01", false);
                part.transform.position = new Vector3(3, 0, 0); capture.Pose("motor", "object", part.transform.position);
                yield return new WaitForSecondsRealtime(1.1f);
                capture.End();
                string[] lines = File.ReadAllLines(capture.OutputPath);
                Assert.That(lines.Length, Is.EqualTo(capture.Count));
                Assert.That(string.Join("\n", lines), Does.Contain("unity_pc_automation"));
                for (int i = 0; i < lines.Length; i++)
                {
                    var e = JsonUtility.FromJson<SceneObservation>(lines[i]);
                    Assert.That(e.sequence, Is.EqualTo(i + 1)); Assert.That(e.session_id, Is.EqualTo(capture.SessionId));
                }
                File.WriteAllText(Path.Combine(Application.dataPath, "../Logs/unity-observation-automation/latest-path.txt"), capture.OutputPath);
            }
            finally
            {
                if (capture) capture.End();
                UnityEngine.Object.Destroy(root); UnityEngine.Object.Destroy(part); UnityEngine.Object.Destroy(listener);
                UnityEngine.Object.Destroy(speaker); UnityEngine.Object.Destroy(wall);
            }
        }

        [Test]
        public void InterruptedCaptureRecordsGapAndEndOnTheSessionClock()
        {
            var root = new GameObject("Interrupted capture");
            var capture = root.AddComponent<SceneObservationRecorder>();
            string directory = Path.Combine(Application.temporaryCachePath, "Capture-" + Guid.NewGuid().ToString("N"));
            try
            {
                capture.Begin(directory);
                capture.Operation("grab", "motor", "worker");
                root.SetActive(false);

                string[] lines = File.ReadAllLines(capture.OutputPath);
                Assert.That(lines.Length, Is.EqualTo(4));
                Assert.That(JsonUtility.FromJson<SceneObservation>(lines[2]).kind, Is.EqualTo("gap"));
                Assert.That(JsonUtility.FromJson<SceneObservation>(lines[3]).kind, Is.EqualTo("session_end"));
                double previous = 0;
                foreach (string line in lines)
                {
                    var observation = JsonUtility.FromJson<SceneObservation>(line);
                    Assert.That(observation.clock_id, Is.EqualTo(capture.SessionId + "/unity-monotonic"));
                    Assert.That(observation.observed_at_s, Is.GreaterThanOrEqualTo(previous));
                    previous = observation.observed_at_s;
                }
            }
            finally { capture.End(); UnityEngine.Object.DestroyImmediate(root); }
        }

        [Test]
        public void RelationIdentityAndMarkerLifecycleAreValidated()
        {
            var root = new GameObject("Capture validation");
            var c = root.AddComponent<SceneObservationRecorder>();
            try
            {
                c.Begin(Path.Combine(Application.temporaryCachePath, "Capture-" + Guid.NewGuid().ToString("N")), "unity_pc_automation");
                c.Relation("add", "assignment", "assigned_to", "B", "P01");
                Assert.Throws<InvalidOperationException>(() => c.Relation("update", "assignment", "refers_to", "S01", "P02"));
                c.Relation("retract", "assignment");
                Assert.Throws<InvalidOperationException>(() => c.Relation("update", "assignment", "assigned_to", "B", "P02"));
                Assert.Throws<InvalidOperationException>(() => c.Speech("A", "S01", false));
                Assert.Throws<ArgumentException>(() => c.Pose("unknown", "actor", Vector3.zero));
            }
            finally { c.End(); UnityEngine.Object.DestroyImmediate(root); }
        }

        [Test]
        public void TranscriptCorrectionLinksOriginalAndRejectsCorrectionsAfterConfirmation()
        {
            var root = new GameObject("Transcript correction");
            var capture = root.AddComponent<SceneObservationRecorder>();
            string directory = Path.Combine(Application.temporaryCachePath, "Capture-" + Guid.NewGuid().ToString("N"));
            try
            {
                capture.Begin(directory);
                capture.Speech("worker", "question", true);
                capture.Speech("worker", "question", false);
                capture.Transcript("worker", "question", "Original");
                capture.CorrectTranscript("worker", "question", "Corrected");
                capture.Speech("worker", "reply", true);
                capture.Speech("worker", "reply", false);
                capture.Transcript("worker", "reply", "Board");
                capture.ConfirmSpeechTarget("worker", "question", "reply", "board", "phase");
                Assert.Throws<ArgumentException>(() => capture.CorrectTranscript("worker", "question", "Later"));
                Assert.Throws<ArgumentException>(() => capture.CorrectTranscript("worker", "reply", "Later"));
                capture.End();
                string[] lines = File.ReadAllLines(capture.OutputPath);
                var original = JsonUtility.FromJson<SceneObservation>(lines[3]);
                var correction = JsonUtility.FromJson<SceneObservation>(lines[4]);
                Assert.That(correction.action, Is.EqualTo("speech_transcript_corrected"));
                Assert.That(correction.source_event_id, Is.EqualTo(original.event_id));
                Assert.That(correction.evidence_note, Is.EqualTo("Corrected"));
            }
            finally { capture.End(); UnityEngine.Object.DestroyImmediate(root); }
        }

        [Test]
        public void CaptureNeverOverwritesAnExistingObservationFile()
        {
            var root = new GameObject("No overwrite capture"); var c = root.AddComponent<SceneObservationRecorder>();
            string dir = Path.Combine(Application.temporaryCachePath, "Capture-" + Guid.NewGuid().ToString("N"));
            try { c.Begin(dir, "unity_pc_automation"); c.End(); Assert.Throws<IOException>(() => c.Begin(dir, "unity_pc_automation")); }
            finally { c.End(); UnityEngine.Object.DestroyImmediate(root); }
        }
    }
}
