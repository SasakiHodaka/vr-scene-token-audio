using System.Collections;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.TestTools;

namespace SceneTokenAudio.Tests
{
    public sealed class TrainingSupportControllerTests
    {
        [UnityTest] public IEnumerator StateChangeCancelsHintAndRejectsLateRecognition()
        {
            var root = new GameObject("support-test");
            var clip = AudioClip.Create("hint", 44100, 1, 44100, false);
            try
            {
                var queue = root.AddComponent<BoundedHintPlayback>();
                queue.output = root.AddComponent<AudioSource>();
                var controller = root.AddComponent<TrainingSupportController>();
                controller.playback = queue;
                controller.knowledge = new[] { new SupportKnowledge { id = "k", processId = "frame",
                    questionKey = "next", text = "test hint", source = "test", version = "1", expertReviewed = true } };
                controller.recordings = new[] { new KnowledgeAudio { knowledgeId = "k", clip = clip } };
                string sessionId = controller.Session.Id;
                Assert.IsTrue(controller.ApplyRecognizedQuestion(sessionId, 0, "q1", "frame", "next"));
                Assert.AreEqual("test hint", controller.Subtitle);
                Assert.AreEqual(1, queue.PendingCount);
                controller.ApplyTransition("done", "frame", ProcessState.Pending, ProcessState.Completed);
                Assert.AreEqual("", controller.Subtitle);
                Assert.AreEqual(0, queue.PendingCount);
                Assert.IsFalse(controller.ApplyRecognizedQuestion(sessionId, 0, "late", "frame", "next"));
                controller.StartSession(DependencyModel.DroneAssembly().Processes);
                Assert.IsFalse(controller.ApplyRecognizedQuestion(sessionId, 0, "old-session", "frame", "next"));
                yield return null;
                Assert.AreEqual(0, queue.StartedCount);
            }
            finally { Object.DestroyImmediate(root); Object.DestroyImmediate(clip); }
        }
    }
}
