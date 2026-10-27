using System;
using System.Collections;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.TestTools;

namespace SceneTokenAudio.Tests
{
    public sealed class DependencyAudioTests
    {
        [UnityTest]
        public IEnumerator OverlappingSpeechReassignmentAndDisableRestoreVolumes()
        {
            var root = new GameObject("dependency-test");
            try
            {
                var a = root.AddComponent<AudioSource>();
                var b = root.AddComponent<AudioSource>();
                a.volume = b.volume = 0.4f;
                a.spatialBlend = b.spatialBlend = 1f;
                var experiment = root.AddComponent<DependencyAudioExperiment>();
                experiment.listenerId = "C";
                experiment.routes = new[] {
                    new RecipientAudioRoute { speakerId = "A", audioSource = a },
                    new RecipientAudioRoute { speakerId = "B", audioSource = b }
                };
                var first = new DependencySceneToken {
                    utteranceId = "u1", speakerId = "A", targetProcessId = "motors",
                    hasStateChange = true, before = ProcessState.Pending, after = ProcessState.Completed
                };
                experiment.Submit(first);
                Assert.That(a.volume, Is.EqualTo(0.6f).Within(0.001f));
                Assert.That(b.volume, Is.EqualTo(0.4f).Within(0.001f));
                Assert.Throws<ArgumentException>(() => experiment.Submit(first));
                experiment.Submit(new DependencySceneToken {
                    utteranceId = "u2", speakerId = "B", targetProcessId = "wiring",
                    hasStateChange = true, before = ProcessState.Pending, after = ProcessState.Blocked
                });
                yield return null;
                Assert.That(a.volume, Is.EqualTo(0.6f).Within(0.001f));
                Assert.That(b.volume, Is.EqualTo(0.6f).Within(0.001f));
                experiment.EndUtterance("u1");
                Assert.That(a.volume, Is.EqualTo(0.4f).Within(0.001f));
                foreach (string id in new[] { "safety", "power", "operation" }) experiment.Assign(id, "A");
                Assert.That(b.volume, Is.EqualTo(0.4f).Within(0.001f));
                experiment.Assign("safety", "C");
                Assert.That(b.volume, Is.EqualTo(0.6f).Within(0.001f));
                experiment.mode = RecipientMode.Baseline;
                yield return null;
                Assert.That(b.volume, Is.EqualTo(0.4f).Within(0.001f));
                experiment.mode = RecipientMode.Proposed;
                yield return null;
                experiment.enabled = false;
                Assert.That(b.volume, Is.EqualTo(0.4f).Within(0.001f));
                Assert.That(b.spatialBlend, Is.EqualTo(1f));
            }
            finally { UnityEngine.Object.DestroyImmediate(root); }
        }
    }
}
