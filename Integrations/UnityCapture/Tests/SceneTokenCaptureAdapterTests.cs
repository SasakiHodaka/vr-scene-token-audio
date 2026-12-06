using System;
using System.Collections;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using NUnit.Framework;
using SceneTokenAudio.Capture;
using SceneTokenAudio.Research;
using UnityEngine;
using UnityEngine.TestTools;

namespace SceneTokenAudio.Tests
{
    public sealed class SceneTokenCaptureAdapterTests
    {
        [TestCase("silence", 0)]
        [TestCase("short", 1)]
        [TestCase("quiet", 1)]
        [TestCase("murmur", 1)]
        [TestCase("dc-offset", 0)]
        [TestCase("consecutive", 2)]
        [TestCase("long", 2)]
        [TestCase("at-finish", 1)]
        public void AutomaticSpeechSegmentsAreBufferedAndFlushed(string scenario, int expected)
        {
            const int frameSize = 320;
            var starts = new System.Collections.Generic.List<double>();
            var ends = new System.Collections.Generic.List<double>();
            var clips = new System.Collections.Generic.List<float[]>();
            var detector = new SpeechActivityDetector(frameSize, starts.Add,
                (samples, end) => { clips.Add(samples); ends.Add(end); });
            double now = 0;
            void Feed(int count, float amplitude, float offset = 0)
            {
                var frame = Enumerable.Range(0, frameSize)
                    .Select(index => offset + (index % 2 == 0 ? amplitude : -amplitude)).ToArray();
                for (int i = 0; i < count; i++)
                {
                    now += .02;
                    detector.Push(frame, now);
                }
            }

            Feed(15, scenario == "quiet" || scenario == "murmur" ? .0001f : .002f);
            if (scenario == "silence")
            {
                Feed(1, .15f);
                Feed(40, .005f);
            }
            if (scenario == "short") { Feed(5, .06f); Feed(22, 0); }
            if (scenario == "quiet") { Feed(8, .0025f); Feed(15, .0012f); Feed(22, .0001f); }
            if (scenario == "murmur") { Feed(8, .0009f); Feed(12, .0005f); Feed(22, .0001f); }
            if (scenario == "dc-offset") Feed(40, .0001f, .04f);
            if (scenario == "consecutive")
            {
                Feed(8, .06f); Feed(22, 0); Feed(7, .06f); Feed(22, 0);
            }
            if (scenario == "long") Feed(625, .06f);
            if (scenario == "at-finish") Feed(6, .06f);
            detector.Flush();

            Assert.That(starts.Count, Is.EqualTo(expected));
            Assert.That(clips.Count, Is.EqualTo(expected));
            for (int i = 0; i < clips.Count; i++)
            {
                Assert.That(ends[i], Is.GreaterThan(starts[i]));
                Assert.That(clips[i].Length, Is.LessThanOrEqualTo(600 * frameSize));
            }
            if (scenario == "short")
            {
                Assert.That(starts[0], Is.EqualTo(.30).Within(.001));
                Assert.That(ends[0], Is.EqualTo(.40).Within(.001));
                Assert.That(clips[0].Length, Is.EqualTo(17 * frameSize));
            }
            if (scenario == "long")
                Assert.That(clips.Sum(clip => clip.Count(sample => Math.Abs(sample) > .01f)), Is.EqualTo(625 * frameSize));
            if (scenario == "at-finish")
                Assert.That(ends[0], Is.EqualTo(now).Within(.001));
        }

        [UnityTest]
        public IEnumerator ImportsVerifiedAudioReceiptIntoTheActiveCapture()
        {
            var root = new GameObject("Speech receipt test");
            try
            {
                root.AddComponent<AssemblyCaptureRecorder>();
                var adapter = root.AddComponent<SceneTokenCaptureAdapter>();
                adapter.executionMode = "unity_pc_automation";
                adapter.SelectCondition(SceneTokenCaptureAdapter.TrialCondition.Proposed);
                yield return null;
                var recorder = adapter.observations;
                recorder.Speech("worker", "u1", true);
                recorder.Speech("worker", "u1", false);
                string folder = Path.Combine(Path.GetDirectoryName(recorder.OutputPath), "speech-audio");
                Directory.CreateDirectory(folder);
                string stem = Path.Combine(folder, "clip");
                SceneObservationRecorder.WritePcm16(stem + ".wav", new float[800], 1, 16000);
                string hash;
                using (var sha = SHA256.Create())
                    hash = BitConverter.ToString(sha.ComputeHash(File.ReadAllBytes(stem + ".wav"))).Replace("-", "").ToLowerInvariant();
                string fields = "{\"session_id\":\"" + recorder.SessionId + "\",\"actor_id\":\"worker\",\"utterance_id\":\"u1\"";
                File.WriteAllText(stem + ".capture.json", fields + "}");
                File.WriteAllText(stem + ".recognized.json", fields + ",\"text\":\"Where?\",\"audio_sha256\":\"" + hash + "\"}");
                yield return new WaitForSecondsRealtime(.75f);
                Assert.That(File.Exists(stem + ".recognized.json.imported"), Is.True, adapter.LastError);
                recorder.Speech("worker", "u2", true);
                recorder.Speech("worker", "u2", false);
                recorder.Transcript("worker", "u2", "The board");
                Assert.Throws<ArgumentException>(() => recorder.ConfirmSpeechTarget("worker", "u2", "u1", "board", "mount"));
                string sessionFolder = Path.GetDirectoryName(recorder.OutputPath);
                string sessionFields = "\"session_id\":\"" + recorder.SessionId
                    + "\",\"worker_id\":\"worker-test\",\"revision\":\"observed-version\"";
                File.WriteAllText(Path.Combine(sessionFolder, "support-worker.active"), "worker-test");
                File.WriteAllText(Path.Combine(sessionFolder, "coach-preview.json"),
                    "{" + sessionFields + ",\"confirmation_scope\":{\"part\":\"board\",\"phase\":\"mount\"}}");
                File.WriteAllText(Path.Combine(sessionFolder, "coach-confirmation.json"), "{" + sessionFields
                    + ",\"id\":\"confirm-test\",\"created_utc\":\"" + DateTimeOffset.UtcNow.ToString("o")
                    + "\",\"actor_id\":\"worker\",\"question_id\":\"u1\",\"reply_id\":\"u2\",\"part\":\"board\",\"phase\":\"mount\"}");
                yield return new WaitForSecondsRealtime(.75f);
                StringAssert.Contains("\"accepted\":true",
                    File.ReadAllText(Path.Combine(sessionFolder, "coach-confirmation-result.json")), adapter.LastError);
                Assert.Throws<ArgumentException>(() => recorder.ConfirmSpeechTarget("worker", "u1", "u2", "board", "mount"));
                Assert.Throws<ArgumentException>(() => recorder.ConfirmSpeechTarget("other", "u1", "u2", "board", "mount"));
                recorder.End();
                var events = File.ReadAllLines(recorder.OutputPath).Select(JsonUtility.FromJson<SceneObservation>).ToArray();
                var transcript = events.Single(item => item.action == "speech_transcript" && item.utterance_id == "u1");
                Assert.That(transcript.evidence_note, Is.EqualTo("Where?"));
                Assert.That(transcript.source_event_id, Is.EqualTo(hash));
                var confirmation = events.Single(item => item.action == "speech_target_confirmed");
                Assert.That(confirmation.subject_id, Is.EqualTo("u1"));
                Assert.That(confirmation.utterance_id, Is.EqualTo("u2"));
            }
            finally { UnityEngine.Object.DestroyImmediate(root); }
        }

        [UnityTest]
        public IEnumerator CaptureSessionConnectsToThePresentationComponent()
        {
            var root = new GameObject("Capture support connection");
            try
            {
                root.AddComponent<AssemblyCaptureRecorder>();
                var adapter = root.AddComponent<SceneTokenCaptureAdapter>();
                adapter.executionMode = "unity_pc_automation";
                adapter.SelectCondition(SceneTokenCaptureAdapter.TrialCondition.Proposed);
                yield return null;
                var view = root.GetComponent<SceneTokenWorkSupportView>();
                Assert.That(view, Is.Not.Null);
                Assert.That(view.recorder, Is.SameAs(adapter.observations));
                Assert.That(view.recorder.Recording, Is.True);
                Assert.That(view.recorder.SupportCondition, Is.EqualTo("proposed"));
                Assert.Throws<InvalidOperationException>(() =>
                    adapter.SelectCondition(SceneTokenCaptureAdapter.TrialCondition.None));
                Assert.That(view.DisplayedSupportId, Is.Null);
            }
            finally { UnityEngine.Object.DestroyImmediate(root); }
        }

        [Test]
        public void NativeCallbackIsRecordedWithoutInventingAnActor()
        {
            var root = new GameObject("Native callback adapter test");
            var part = new GameObject("Observed part");
            AssemblyCaptureRecorder native = null; SceneTokenCaptureAdapter adapter = null;
            try
            {
                native = root.AddComponent<AssemblyCaptureRecorder>();
                adapter = root.AddComponent<SceneTokenCaptureAdapter>(); adapter.executionMode = "unity_pc_automation";
                native.Record("grab_confirmed", "unknown", "actor_not_in_callback", "motor", "not_applicable",
                    "unknown", "not_applicable", "unknown", "test_callback", "Automated API callback test", part.transform);
                native.Record("release_observed", "A", "previous_confirmed_grabber", "motor", "not_applicable",
                    "unknown", "not_applicable", "unknown", "test_callback", "Previous holder is not observed release actor", part.transform);
                adapter.observations.End();
                var events = File.ReadAllLines(adapter.observations.OutputPath).Select(JsonUtility.FromJson<SceneObservation>).ToArray();
                var grab = events.Single(e => e.kind == "operation" && e.action == "grab");
                Assert.That(grab.action, Is.EqualTo("grab")); Assert.That(grab.object_id, Is.EqualTo("motor"));
                Assert.That(string.IsNullOrWhiteSpace(grab.actor_id), Is.True);
                Assert.That(grab.source_event_id, Is.Not.Empty);
                Assert.That(string.IsNullOrWhiteSpace(events.Single(e => e.kind == "operation" && e.action == "release").actor_id), Is.True);
                Assert.That(events.All(e => e.execution_mode == "unity_pc_automation"), Is.True);
            }
            finally
            {
                if (adapter && adapter.observations) adapter.observations.End();
                if (native) native.Close();
                UnityEngine.Object.DestroyImmediate(root); UnityEngine.Object.DestroyImmediate(part);
            }
        }
    }
}
