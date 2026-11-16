using System.Collections;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.TestTools;

namespace SceneTokenAudio.Tests
{
    public sealed class BoundedHintPlaybackTests
    {
        [UnityTest]
        public IEnumerator QueueRejectsOverflowDuplicatesAndStaleStateAndCancelsOnDisable()
        {
            var root = new GameObject("bounded-hints-test");
            var clip = AudioClip.Create("hint", 44100, 1, 44100, false);
            try
            {
                var player = root.AddComponent<BoundedHintPlayback>();
                player.output = root.AddComponent<AudioSource>();
                player.capacity = 1;
                Assert.IsTrue(player.Enqueue("one", clip, 0, 5));
                Assert.IsFalse(player.Enqueue("one", clip, 0, 5));
                Assert.IsFalse(player.Enqueue("two", clip, 0, 5));
                player.SetStateRevision(1);
                Assert.AreEqual(0, player.PendingCount);
                Assert.IsFalse(player.Enqueue("old", clip, 0, 5));
                Assert.IsFalse(player.Enqueue("invalid", clip, 1, double.NaN));
                Assert.IsTrue(player.Enqueue("new", clip, 1, 5));
                yield return null;
                Assert.AreEqual(1, player.StartedCount);
                player.SetStateRevision(2);
                Assert.IsFalse(player.output.isPlaying);
                Assert.IsTrue(player.Enqueue("next", clip, 2, 5));
                player.enabled = false;
                Assert.AreEqual(0, player.PendingCount);
                Assert.IsFalse(player.Enqueue("disabled", clip, 2, 5));
                Assert.Throws<System.ArgumentException>(() => player.SetStateRevision(1));
            }
            finally { Object.DestroyImmediate(root); Object.DestroyImmediate(clip); }
        }

        [UnityTest]
        public IEnumerator ExpiredQueuedHintNeverStarts()
        {
            var root = new GameObject("expiry-test");
            var clip = AudioClip.Create("hint", 44100, 1, 44100, false);
            try
            {
                var player = root.AddComponent<BoundedHintPlayback>();
                player.output = root.AddComponent<AudioSource>();
                Assert.IsTrue(player.Enqueue("expired", clip, 0, double.Epsilon));
                yield return null;
                Assert.AreEqual(0, player.StartedCount);
                Assert.AreEqual(0, player.PendingCount);
                Assert.AreEqual(1, player.ExpiredCount);
            }
            finally { Object.DestroyImmediate(root); Object.DestroyImmediate(clip); }
        }
    }
}
