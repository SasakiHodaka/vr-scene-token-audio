using System;
using NUnit.Framework;

namespace SceneTokenAudio.Tests
{
    public sealed class RecipientSelectorTests
    {
        private static readonly string[] People = { "A", "B", "C" };
        private static DependencySceneToken Token(bool change = true) => new DependencySceneToken
        {
            utteranceId = "u1", speakerId = "A", targetProcessId = "motors",
            hasStateChange = change, before = ProcessState.Pending, after = ProcessState.Completed,
            priority = 0.8f, intent = SpeechIntent.Completion
        };

        [Test]
        public void FiveMethodsHaveExplicitControls()
        {
            var model = DependencyModel.DroneAssembly();
            model.Find("motors").state = ProcessState.Completed;
            Assert.That(RecipientSelector.Select(Token(), model, RecipientMode.Baseline, People), Is.Empty);
            Assert.That(RecipientSelector.Select(Token(), model, RecipientMode.Priority, People), Is.EquivalentTo(new[] { "B", "C" }));
            Assert.That(RecipientSelector.Select(Token(), model, RecipientMode.TaskAware, People), Is.Empty);
            Assert.That(RecipientSelector.Select(Token(), model, RecipientMode.Dependency, People), Is.EquivalentTo(new[] { "B", "C" }));
            Assert.That(RecipientSelector.Select(Token(), model, RecipientMode.Proposed, People), Is.EquivalentTo(new[] { "B", "C" }));
        }

        [Test]
        public void NoChangeIsNotEmphasizedAndCompletedWorkIsPruned()
        {
            var model = DependencyModel.DroneAssembly();
            Assert.That(RecipientSelector.Select(Token(false), model, RecipientMode.Proposed, People), Is.Empty);
            foreach (var p in model.Processes) if (p.assignee == "C") p.state = ProcessState.Completed;
            Assert.That(RecipientSelector.Select(Token(), model, RecipientMode.Proposed, People), Is.EquivalentTo(new[] { "B" }));
            var anomaly = Token();
            anomaly.before = ProcessState.Completed;
            anomaly.after = ProcessState.Blocked;
            Assert.That(RecipientSelector.Select(anomaly, model, RecipientMode.Proposed, People), Is.EquivalentTo(new[] { "B", "C" }));
        }

        [Test]
        public void AssignmentChangesAreReflectedAndSpeakerIsExcluded()
        {
            var model = DependencyModel.DroneAssembly();
            model.Find("wiring").assignee = "C";
            Assert.That(RecipientSelector.Select(Token(), model, RecipientMode.Proposed, People), Is.EquivalentTo(new[] { "C" }));
            model.Find("motors").state = ProcessState.InProgress;
            model.Find("motors").assignee = "B";
            Assert.That(RecipientSelector.Select(Token(), model, RecipientMode.TaskAware, People), Is.EquivalentTo(new[] { "B" }));
        }

        [Test]
        public void InvalidGraphAndLabelsAreRejected()
        {
            Assert.Throws<ArgumentException>(() => new DependencyModel(new[] { new WorkProcess { id = "a", prerequisites = new[] { "a" } } }));
            Assert.Throws<ArgumentException>(() => new DependencyModel(new[] { new WorkProcess { id = "a", prerequisites = new[] { "missing" } } }));
            var token = Token();
            token.priority = float.NaN;
            Assert.Throws<ArgumentException>(() => RecipientSelector.Select(token, DependencyModel.DroneAssembly(), RecipientMode.Proposed, People));
        }

        [Test]
        public void MetricsUseIndependentRequiredRecipientsAndDeduplicate()
        {
            var metrics = new RecipientMetrics();
            Assert.That(double.IsNaN(metrics.Precision), Is.True);
            metrics.Add(new[] { "A", "A", "B" }, new[] { "B", "C" });
            Assert.That(metrics.Precision, Is.EqualTo(0.5));
            Assert.That(metrics.Recall, Is.EqualTo(0.5));
            Assert.That(metrics.F1, Is.EqualTo(0.5));
            Assert.That(metrics.UnnecessaryEmphasisRate, Is.EqualTo(0.5));
        }
    }
}
