using System;
using System.IO;
using System.Threading.Tasks;
using NUnit.Framework;
using UnityEngine;

namespace SceneTokenAudio.Tests
{
    public sealed class SupportLearningTests
    {
        public static SupportAttempt Attempt(string id, AttemptOutcome outcome = AttemptOutcome.Failure)
            => new SupportAttempt { attemptId = id, trialId = id, learnerId = "learner-a", sessionId = "s-" + id,
                processId = "frame", taskVersion = "drone-1", tokenSchemaVersion = "scene-token-legacy-v1",
                beforeTokenId = "before-" + id, afterTokenId = "after-" + id,
                outcomeSource = "test-observer", level = 1, policyVersion = "fixed-v1",
                beforeState = DependencyModel.DroneAssembly().Processes,
                afterState = DependencyModel.DroneAssembly().Processes, outcome = outcome };
        [Test] public void OnlyMatchingTrainingHistoryInfluencesAdaptation()
        {
            var policy = new HistorySupportPolicy();
            var a = Attempt("a"); var b = Attempt("b");
            Assert.AreEqual(ProactiveSupport.Encourage, SupportLearning.Adapt(new[] { a, b },
                "learner-a", "frame", "drone-1", 1, false, policy));
            b.split = ResearchSplit.Test;
            Assert.AreEqual(ProactiveSupport.Default, SupportLearning.Adapt(new[] { a, b },
                "learner-a", "frame", "drone-1", 1, false, policy));
            b.split = ResearchSplit.Training; b.learnerId = "other";
            Assert.AreEqual(ProactiveSupport.Default, SupportLearning.Adapt(new[] { a, b },
                "learner-a", "frame", "drone-1", 1, false, policy));
            b.learnerId = "learner-a"; b.synthetic = true;
            Assert.AreEqual(ProactiveSupport.Default, SupportLearning.Adapt(new[] { a, b },
                "learner-a", "frame", "drone-1", 1, false, policy));
        }
        [Test] public void SuccessWithHelpDoesNotCountAsIndependentLearning()
        {
            var a = Attempt("a", AttemptOutcome.Success); var b = Attempt("b", AttemptOutcome.Success);
            Assert.AreEqual(ProactiveSupport.Reduce, SupportLearning.Adapt(new[] { a, b },
                "learner-a", "frame", "drone-1", 1, false, new HistorySupportPolicy()));
            b.support = new[] { new SupportExposure { action = SupportAction.Hint, subtitlePresented = true } };
            Assert.IsFalse(SupportLearning.IndependentSuccess(b));
            Assert.AreEqual(ProactiveSupport.Default, SupportLearning.Adapt(new[] { a, b },
                "learner-a", "frame", "drone-1", 1, false, new HistorySupportPolicy()));
            b.support = Array.Empty<SupportExposure>(); b.retries = 1;
            Assert.IsFalse(SupportLearning.IndependentSuccess(b));
        }
        [Test] public void ReducedProactiveSupportPreservesExplicitQuestionsAndPrerequisiteChecks()
        {
            var session = new TrainingSession("s", DependencyModel.DroneAssembly().Processes);
            var kb = new[] { new SupportKnowledge { id = "k", processId = "frame", questionKey = "next",
                text = "hint", source = "expert", version = "1", expertReviewed = true } };
            Assert.AreEqual(SupportAction.Observe, session.Decide("a", "frame", null, false, kb, ProactiveSupport.Reduce).action);
            Assert.AreEqual(SupportAction.Hint, session.Decide("b", "frame", "next", false, kb, ProactiveSupport.Reduce).action);
            Assert.AreEqual(SupportAction.Clarify, session.Decide("c", "motors", null, false, kb, ProactiveSupport.Reduce).action);
        }
        [Test] public async Task JournalRoundTripsSnapshotsRejectsDuplicatesAndShowsCorruption()
        {
            string path = Path.Combine(Path.GetTempPath(), Guid.NewGuid().ToString("N") + ".jsonl");
            SupportAttemptJournal journal = null;
            try
            {
                journal = new SupportAttemptJournal(path);
                var item = Attempt("one");
                Assert.IsTrue(journal.TryAppend(item));
                item.learnerId = "mutated";
                Assert.IsTrue(await journal.FlushAsync());
                Assert.IsTrue(await journal.CloseAsync()); journal = null;
                journal = new SupportAttemptJournal(path);
                Assert.AreEqual("learner-a", journal.Snapshot()[0].learnerId);
                Assert.IsFalse(journal.TryAppend(Attempt("one")));
                Assert.IsTrue(await journal.CloseAsync()); journal = null;
                File.AppendAllText(path, "damaged-json\n");
                Assert.Throws<ArgumentException>(() => new SupportAttemptJournal(path));
            }
            finally { if (journal != null) await journal.CloseAsync(); if (File.Exists(path)) File.Delete(path); }
        }
        [Test] public async Task JournalReportsWriteFailureInsteadOfClaimingSuccess()
        {
            string parentFile = Path.Combine(Path.GetTempPath(), Guid.NewGuid().ToString("N"));
            File.WriteAllText(parentFile, "not-a-directory");
            var journal = new SupportAttemptJournal(Path.Combine(parentFile, "attempts.jsonl"));
            try
            {
                Assert.IsTrue(journal.TryAppend(Attempt("one")));
                Assert.IsFalse(await journal.FlushAsync());
                Assert.IsNotNull(journal.Error);
                Assert.IsFalse(journal.TryAppend(Attempt("two")));
            }
            finally { await journal.CloseAsync(); File.Delete(parentFile); }
        }
    }
}
