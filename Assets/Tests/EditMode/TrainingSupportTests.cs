using System;
using System.Threading;
using System.Threading.Tasks;
using NUnit.Framework;

namespace SceneTokenAudio.Tests
{
    public sealed class TrainingSupportTests
    {
        private static TrainingSession Session() => new TrainingSession("s", DependencyModel.DroneAssembly().Processes);
        private static SupportKnowledge[] Knowledge(bool reviewed = true) => new[] {
            new SupportKnowledge { id = "k", processId = "frame", questionKey = "next", text = "確認してください",
                source = "test expert", version = "test-1", expertReviewed = reviewed } };
        [Test] public void TransitionsAreIdempotentValidatePrerequisitesAndIsolateSnapshots()
        {
            var session = Session();
            Assert.Throws<ArgumentException>(() => session.Transition("bad", "motors", ProcessState.Pending, ProcessState.Completed));
            Assert.AreEqual(0, session.Revision);
            Assert.IsTrue(session.Transition("e1", "frame", ProcessState.Pending, ProcessState.Completed));
            Assert.IsFalse(session.Transition("e1", "frame", ProcessState.Pending, ProcessState.Completed));
            session.Snapshot()[0].state = ProcessState.Blocked;
            Assert.AreEqual(ProcessState.Completed, session.Snapshot()[0].state);
            Assert.IsTrue(session.Transition("e2", "motors", ProcessState.Pending, ProcessState.InProgress));
        }
        [Test] public void LevelsQuestionsEvidenceAndHistoryControlSupport()
        {
            var session = Session();
            Assert.AreEqual(SupportAction.Hint, session.Decide("a", "frame", null, false, Knowledge()).action);
            session.SetLevel(3);
            Assert.AreEqual(SupportAction.Observe, session.Decide("b", "frame", null, false, Knowledge()).action);
            Assert.AreEqual(SupportAction.Hint, session.Decide("c", "frame", "next", false, Knowledge()).action);
            Assert.AreEqual(SupportAction.Clarify, session.Decide("d", "frame", "next", false, Knowledge(false)).action);
            session.Decide("s1", "frame", null, true, Knowledge());
            session.Decide("s2", "frame", null, true, Knowledge());
            Assert.AreEqual(SupportAction.Escalate, session.Decide("s3", "frame", null, true, Knowledge()).action);
            Assert.AreEqual(SupportAction.Observe, session.Decide("s3", "frame", null, true, Knowledge()).action);
            session.History()[0].kind = "corrupted";
            Assert.AreNotEqual("corrupted", session.History()[0].kind);
        }
        [Test] public async Task TimeoutDoesNotAllowUncooperativeBackendToMultiply()
        {
            var gate = new AsyncObservationGate();
            var pending = new TaskCompletionSource<string>();
            Assert.IsNull(await gate.TryRun(token => pending.Task, TimeSpan.FromMilliseconds(20), CancellationToken.None));
            Assert.IsTrue(gate.IsBusy);
            int calls = 0;
            Assert.IsNull(await gate.TryRun(token => { calls++; return Task.FromResult("bad"); },
                TimeSpan.FromSeconds(1), CancellationToken.None));
            Assert.AreEqual(0, calls);
            pending.SetResult("late");
            Assert.IsFalse(gate.IsBusy);
            Assert.AreEqual("ok", await gate.TryRun(token => Task.FromResult("ok"),
                TimeSpan.FromSeconds(1), CancellationToken.None));
        }
        [Test] public void AmbiguousKnowledgeClarifiesAndHistoryStaysBounded()
        {
            var session = Session();
            var entry = Knowledge()[0];
            Assert.AreEqual(SupportAction.Clarify,
                session.Decide("ambiguous", "frame", "next", false, new[] { entry, entry }).action);
            for (int i = 0; i < 100; i++) session.Decide("q" + i, "frame", "next", false, Knowledge());
            Assert.AreEqual(64, session.History().Length);
            Assert.AreEqual("q99", session.History()[63].id);
        }
    }
}
