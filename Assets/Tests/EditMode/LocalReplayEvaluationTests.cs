using System;
using System.Globalization;
using System.IO;
using NUnit.Framework;
using UnityEngine;

namespace SceneTokenAudio.Tests
{
    public sealed class LocalReplayEvaluationTests
    {
        private static T Load<T>(string file) => JsonUtility.FromJson<T>(File.ReadAllText(
            Path.Combine(Directory.GetParent(Application.dataPath).FullName, "docs", "fixtures", file)));

        [Test]
        public void WarningReplayIncludesIndependentFalsePositiveAndNegativeLead()
        {
            var data = Load<WarningReplayDataset>("warning-replay.json");
            var rows = new StringWriter(); var summary = new StringWriter();
            LocalReplayEvaluation.WriteWarnings(data, rows, summary);
            Assert.That(rows.ToString().Split('\n').Length - 2, Is.EqualTo(26));
            Assert.That(summary.ToString(), Does.Contain("\"ReactiveDirect\",\"13\",\"4\",\"0\",\"0\""));
            Assert.That(summary.ToString(), Does.Contain("\"PredictiveDirect\",\"13\",\"6\",\"1\",\"0\""));
            Assert.That(rows.ToString(), Does.Contain("\"turn-away\",\"t0\",\"PredictiveDirect\",\"A\",\"0\",\"0\",\"1\""));
            Assert.That(rows.ToString(), Does.Contain("\"InsideHazard\",\"0\",\"2\",\"-0.5\""));
        }

        [Test]
        public void RecipientReplayRetainsKnownMissesAndDoesNotMutateInput()
        {
            var data = Load<RecipientReplayDataset>("recipient-replay.json");
            string before = JsonUtility.ToJson(data);
            var rows = new StringWriter(); var summary = new StringWriter();
            LocalReplayEvaluation.WriteRecipients(data, rows, summary);
            Assert.That(JsonUtility.ToJson(data), Is.EqualTo(before));
            Assert.That(rows.ToString().Split('\n').Length - 2, Is.EqualTo(80));
            Assert.That(summary.ToString(), Does.Contain("\"Baseline\",\"8\",\"0\",\"0\",\"9\",\"N/A\""));
            Assert.That(summary.ToString(), Does.Contain("\"Proposed\",\"8\",\"7\",\"0\",\"2\""));
            Assert.That(rows.ToString(), Does.Contain("\"same-process-request\",\"same-process-request-u1\",\"Proposed\",\"B\",\"1\",\"0\""));
            Assert.That(rows.ToString(), Does.Contain("\"after-assignment\",\"after-assignment-u1\",\"Proposed\",\"B\",\"0\",\"0\""));
        }

        [Test]
        public void InvalidLabelsAndSnapshotsFailBeforeWritingRows()
        {
            var data = Load<RecipientReplayDataset>("recipient-replay.json");
            data.cases[0].requiredRecipients = new[] { "unknown" };
            var rows = new StringWriter();
            Assert.Throws<ArgumentException>(() => LocalReplayEvaluation.WriteRecipients(data, rows, new StringWriter()));
            Assert.That(rows.ToString(), Is.Empty);
            data = Load<RecipientReplayDataset>("recipient-replay.json");
            data.cases[0].processes[1].state = ProcessState.Pending;
            Assert.Throws<ArgumentException>(() => LocalReplayEvaluation.WriteRecipients(data, rows, new StringWriter()));
        }

        [Test]
        public void DuplicateOrUnorderedWarningSamplesFailBeforeOutput()
        {
            var data = Load<WarningReplayDataset>("warning-replay.json");
            data.samples[1].timeSeconds = 0;
            var rows = new StringWriter();
            Assert.Throws<ArgumentException>(() => LocalReplayEvaluation.WriteWarnings(data, rows, new StringWriter()));
            Assert.That(rows.ToString(), Is.Empty);
            data = Load<WarningReplayDataset>("warning-replay.json");
            data.samples[1].eventId = data.samples[0].eventId;
            Assert.Throws<ArgumentException>(() => LocalReplayEvaluation.WriteWarnings(data, rows, new StringWriter()));
        }

        [Test]
        public void CsvEscapesLabelsAndUsesInvariantDecimalSeparator()
        {
            var oldCulture = CultureInfo.CurrentCulture;
            try
            {
                CultureInfo.CurrentCulture = CultureInfo.GetCultureInfo("fr-FR");
                var data = Load<WarningReplayDataset>("warning-replay.json");
                data.samples[12].scenarioId = "quoted,\"scenario";
                var rows = new StringWriter();
                LocalReplayEvaluation.WriteWarnings(data, rows, new StringWriter());
                Assert.That(rows.ToString(), Does.Contain("\"quoted,\"\"scenario\""));
                Assert.That(rows.ToString(), Does.Contain("\"2.5\""));
            }
            finally { CultureInfo.CurrentCulture = oldCulture; }
        }
    }
}
