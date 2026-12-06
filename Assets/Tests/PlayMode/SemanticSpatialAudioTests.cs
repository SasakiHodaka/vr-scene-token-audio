using System.Collections;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.TestTools;

namespace SceneTokenAudio.Tests
{
    public sealed class SemanticSpatialAudioTests
    {
        [UnityTest]
        public IEnumerator TaskEvidenceChangesClarityWithoutMovingVoiceAndEndRestoresBaseline()
        {
            var listener = new GameObject("Semantic listener");
            var item = new GameObject("Semantic speaker", typeof(AudioSource));
            var audio = item.GetComponent<AudioSource>();
            audio.volume = 0.5f; audio.spatialBlend = 1; audio.transform.position = new Vector3(3, 0, 4);
            audio.rolloffMode = AudioRolloffMode.Logarithmic;
            var renderer = item.AddComponent<SpatialAudioRendererAdapter>();
            renderer.audioSource = audio; renderer.smoothingSeconds = 0.001f;
            var collector = item.AddComponent<SceneStateCollector>();
            collector.sourceId = "A"; collector.listener = listener.transform;
            collector.audioSource = audio; collector.rendererAdapter = renderer;
            var control = item.AddComponent<SemanticSpatialAudio>(); control.source = collector;
            var model = DependencyModel.DroneAssembly(); model.Find("motors").state = ProcessState.Completed;
            double now = Time.realtimeSinceStartupAsDouble;
            control.Submit(new DependencySceneToken { utteranceId = "u1", speakerId = "A", targetProcessId = "motors",
                hasStateChange = true, before = ProcessState.Pending, after = ProcessState.Completed },
                model, new[] { "A", "B", "C" }, "completion-event", now, now + 10);
            Assert.That(control.Tick(), Is.True);
            yield return new WaitForSecondsRealtime(0.05f);
            float relevantVolume = audio.volume;
            Assert.That(control.LatestDecision.contextUsed, Is.True);
            Assert.That(audio.transform.position, Is.EqualTo(new Vector3(3, 0, 4)));
            Assert.That(audio.spatialBlend, Is.EqualTo(1));
            Assert.That(audio.rolloffMode, Is.EqualTo(AudioRolloffMode.Logarithmic));
            control.EndUtterance("u1"); control.Tick();
            yield return new WaitForSecondsRealtime(0.05f);
            Assert.That(audio.volume, Is.LessThan(relevantVolume));
            control.enabled = false;
            Assert.That(audio.volume, Is.EqualTo(0.5f));
            Object.Destroy(item); Object.Destroy(listener);
            yield return null;
        }
    }
}
