using System.Collections;
using System.IO;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.TestTools;

namespace SceneTokenAudio.Tests
{
    public sealed class SceneTokenBridgeTests
    {
        private GameObject speaker, listener;
        private SemanticSpatialAudio route;
        private SceneTokenAudioReplay replay;
        private AudioSource audio;
        private byte[] token;
        private string views;

        [SetUp]
        public void Setup()
        {
            listener = new GameObject("Bridge listener B");
            speaker = new GameObject("Bridge speaker A", typeof(AudioSource));
            audio = speaker.GetComponent<AudioSource>();
            audio.volume = .5f; audio.spatialBlend = 1;
            audio.transform.position = new Vector3(2, 0, 6);
            var renderer = speaker.AddComponent<SpatialAudioRendererAdapter>();
            renderer.audioSource = audio; renderer.smoothingSeconds = .001f;
            var collector = speaker.AddComponent<SceneStateCollector>();
            collector.sourceId = "A"; collector.listener = listener.transform;
            collector.audioSource = audio; collector.rendererAdapter = renderer;
            route = speaker.AddComponent<SemanticSpatialAudio>(); route.source = collector;
            replay = speaker.AddComponent<SceneTokenAudioReplay>(); replay.route = route; replay.autoReplay = false;
            string directory = Path.Combine(Application.dataPath, "Tests/Fixtures/AudioBridge");
            token = File.ReadAllBytes(Path.Combine(directory, "token.json"));
            views = File.ReadAllText(Path.Combine(directory, "replay.json"));
        }
        [TearDown]
        public void Cleanup() { Object.DestroyImmediate(speaker); Object.DestroyImmediate(listener); }

        [UnityTest]
        public IEnumerator PythonTokenRestorationDrivesActualRendererAndMissingDataClearsIt()
        {
            Assert.That(replay.Load(token, views), Is.True, replay.LastError);
            Assert.That(replay.ApplyAt(1), Is.True); Assert.That(route.Tick(), Is.True);
            Assert.That(route.Context.evidenceId, Does.Contain("e4"));
            Assert.That(route.LatestDecision.contextUsed, Is.True);
            Assert.That(route.LatestDecision.audio.occlusionGain, Is.EqualTo(.8f).Within(.0001));
            yield return new WaitForSecondsRealtime(.05f);
            Assert.That(audio.volume, Is.EqualTo(.4f).Within(.02));
            Assert.That(audio.transform.position, Is.EqualTo(new Vector3(2, 0, 6)));
            Assert.That(audio.spatialBlend, Is.EqualTo(1));
            Assert.That(audio.rolloffMode, Is.EqualTo(AudioRolloffMode.Logarithmic));
            // Python restored speech end, unknown occlusion, recovery, relation expiry.
            foreach (int time in new[] { 2, 3, 4, 6, 8 })
            {
                Assert.That(replay.ApplyAt(time), Is.True); route.Tick();
                Assert.That(route.LatestDecision.contextUsed, Is.EqualTo(time == 4), "Replay time " + time);
            }
            yield return new WaitForSecondsRealtime(.05f);
            Assert.That(audio.volume, Is.EqualTo(.1f).Within(.02));
            File.WriteAllText(Path.Combine(Application.dataPath, "../Logs/audio-bridge-unity.json"),
                "{\"source_sha256\":\"" + replay.Data.sourceSha256 + "\",\"load_ms\":" +
                replay.LoadMs.ToString(System.Globalization.CultureInfo.InvariantCulture) + ",\"last_apply_ms\":" +
                replay.LastApplyMs.ToString(System.Globalization.CultureInfo.InvariantCulture) + "}");
        }

        [Test]
        public void SourceHashAndMissingTokenAreRejectedAndPreviousControlCleared()
        {
            Assert.That(replay.Load(token, views), Is.True); replay.ApplyAt(1);
            Assert.That(route.Context, Is.Not.Null);
            var changed = (byte[])token.Clone(); changed[0] ^= 1;
            Assert.That(replay.Load(changed, views), Is.False);
            Assert.That(route.Context, Is.Null);
            Assert.That(replay.Load(null, views), Is.False);
        }

        [Test]
        public void WrongRouteReorderMissingEvidenceAndMalformedViewAreRejected()
        {
            var data = JsonUtility.FromJson<SemanticAudioReplayData>(views);
            data.frames[1].evidenceId = null;
            Assert.That(replay.Load(token, JsonUtility.ToJson(data)), Is.False);
            data = JsonUtility.FromJson<SemanticAudioReplayData>(views);
            data.frames[2].at = data.frames[1].at;
            Assert.That(replay.Load(token, JsonUtility.ToJson(data)), Is.False);
            route.listenerId = "C";
            Assert.That(replay.Load(token, views), Is.False);
            Assert.That(replay.Load(token, "{}"), Is.False);
        }
    }
}
