using System;
using System.Collections;
using System.IO;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.TestTools;

namespace SceneTokenAudio.Tests
{
    public sealed class TrainingLearningRecorderTests
    {
        [Test] public void PolicyUpdateRequiresReviewedHoldoutEvidenceAndCanRollback()
        {
            var root = new GameObject("policy-update-test");
            var json = new TextAsset("{\"version\":\"history-rule-v2\",\"failureThreshold\":3,\"independentSuccessThreshold\":2,\"windowSize\":5}");
            try
            {
                var recorder = root.AddComponent<TrainingLearningRecorder>();
                Assert.Throws<ArgumentException>(() => recorder.LoadPolicy(json, null));
                recorder.LoadPolicy(json, new PolicyAdoptionEvidence { candidateVersion = "history-rule-v2",
                    previousVersion = "history-rule-v1", reportId = "synthetic-test-report", reviewer = "test-reviewer",
                    evaluationSplit = ResearchSplit.Validation, independentlyReviewedImprovement = true, syntheticOnly = true });
                Assert.AreEqual("history-rule-v2", recorder.policy.version);
                recorder.RollbackPolicy();
                Assert.AreEqual("history-rule-v1", recorder.policy.version);
            }
            finally { UnityEngine.Object.DestroyImmediate(root); UnityEngine.Object.DestroyImmediate(json); }
        }
        [UnityTest] public IEnumerator CompletedResultSurvivesNewSessionAndAdaptsNextAttempt()
        {
            string path = Path.Combine(Path.GetTempPath(), Guid.NewGuid().ToString("N") + ".jsonl");
            var root = new GameObject("learning-recorder-test");
            TrainingLearningRecorder recorder = null;
            try
            {
                var controller = root.AddComponent<TrainingSupportController>();
                recorder = root.AddComponent<TrainingLearningRecorder>();
                recorder.controller = controller;
                recorder.mode = SupportPolicyMode.HistoryAdaptive;
                recorder.Initialize(path);
                Assert.Throws<InvalidOperationException>(() => recorder.BeginAttempt("learner", "frame", "task-v1",
                    "token-v1", "before-validation", new SceneToken(), ResearchSplit.Validation));
                controller.SetLevel(2);
                controller.knowledge = new[] { new SupportKnowledge { id = "k", processId = "frame",
                    questionKey = "next", text = "hint", source = "expert", version = "1", expertReviewed = true } };
                for (int i = 0; i < 2; i++)
                {
                    recorder.BeginAttempt("learner", "frame", "task-v1", "token-v1", "before" + i, new SceneToken());
                    Assert.AreEqual(SupportAction.Observe, controller.RequestSupport("check" + i, "frame", null, false).action);
                    var save = recorder.EndAttemptAsync(AttemptOutcome.Failure, "observer", "after" + i, new SceneToken(), 1, 0);
                    while (!save.IsCompleted) yield return null;
                    Assert.IsTrue(save.GetAwaiter().GetResult());
                    controller.StartSession(DependencyModel.DroneAssembly().Processes);
                    controller.SetLevel(2);
                }
                recorder.BeginAttempt("learner", "frame", "task-v1", "token-v1", "before3", new SceneToken());
                Assert.AreEqual(SupportAction.Hint, controller.RequestSupport("adaptive-check", "frame", null, false).action);
                var final = recorder.EndAttemptAsync(AttemptOutcome.Undetermined, "observer-unsure", "after3", new SceneToken(), 0, 0);
                while (!final.IsCompleted) yield return null;
                Assert.IsTrue(final.GetAwaiter().GetResult());
                var close = recorder.CloseAsync();
                while (!close.IsCompleted) yield return null;
                Assert.IsTrue(close.GetAwaiter().GetResult());
                var reopened = new SupportAttemptJournal(path);
                Assert.AreEqual(6, reopened.Snapshot().Length); // Begin checkpoints + final records.
                Assert.AreEqual(1, reopened.Snapshot()[5].support.Length);
                var reopenedClose = reopened.CloseAsync();
                while (!reopenedClose.IsCompleted) yield return null;
            }
            finally { UnityEngine.Object.DestroyImmediate(root); if (File.Exists(path)) File.Delete(path); }
        }
    }
}
