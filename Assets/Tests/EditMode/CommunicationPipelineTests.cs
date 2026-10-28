using System;
using System.Globalization;
using System.IO;
using NUnit.Framework;
using UnityEngine;

namespace SceneTokenAudio.Tests
{
    public sealed class CommunicationPipelineTests
    {
        private static CommunicationInput Input(string text = "モーター取り付け完了")
        {
            var model = DependencyModel.DroneAssembly();
            model.Find("frame").state = ProcessState.Completed;
            model.Find("controller").state = ProcessState.Completed;
            model.Find("motors").state = ProcessState.Completed;
            return new CommunicationInput { utteranceId = "u1", speakerId = "A", text = text,
                participants = new[] { "A", "B", "C" }, processes = model.Processes,
                observedChanges = new[] { new DependencySceneToken { utteranceId = "u1", speakerId = "A",
                    targetProcessId = "motors", hasStateChange = true, before = ProcessState.InProgress, after = ProcessState.Completed } } };
        }
        private static CommunicationPipeline Pipeline(IUtteranceInterpreter interpreter = null) =>
            new CommunicationPipeline(interpreter ?? new RuleSpeechInterpreter(), new RuleCommunicationSelector());
        private static CommunicationComparisonCase Case(CommunicationInput input) => new CommunicationComparisonCase {
            scenarioId = "synthetic", input = input, reviewStatus = "draft", hasRequiredRecipients = true,
            requiredRecipients = new[] { "B" } };
        private static CommunicationComparisonDataset Dataset(params CommunicationComparisonCase[] entries) => new CommunicationComparisonDataset {
            format = "communication-comparison-v1", scope = "development", cases = entries };

        [Test] public void DependencyToggleChangesOnlySelectionAndNeverMutatesInput()
        {
            var input = Input(); string before = JsonUtility.ToJson(input);
            var without = Pipeline().Run(input, false); var with = Pipeline().Run(input, true);
            Assert.That(without.recipients, Is.Empty);
            Assert.That(with.recipients, Is.EqualTo(new[] { "B", "C" }));
            Assert.That(JsonUtility.ToJson(with.interpretation), Is.EqualTo(JsonUtility.ToJson(without.interpretation)));
            Assert.That(JsonUtility.ToJson(input), Is.EqualTo(before));
            Assert.That(with.totalMs, Is.GreaterThanOrEqualTo(with.selectionMs));
        }
        [Test] public void ExplicitRequestWorksWithoutStateChange()
        {
            var input = Input("配線担当の方、コネクタの向きを確認してください");
            input.speakerId = "C"; input.observedChanges = Array.Empty<DependencySceneToken>();
            var result = Pipeline().Run(input, false);
            Assert.That(result.interpretation.intent, Is.EqualTo(SpeechIntent.Request));
            Assert.That(result.recipients, Is.EqualTo(new[] { "B" }));
            Assert.That(result.presentation, Is.EqualTo(PresentationDecision.Deliver));
        }
        [Test] public void AssignmentChangesUseLatestCommittedAssignee()
        {
            var input = Input("配線をお願いします"); input.observedChanges = Array.Empty<DependencySceneToken>();
            Assert.That(Pipeline().Run(input, false).recipients, Is.EqualTo(new[] { "B" }));
            Array.Find(input.processes, p => p.id == "wiring").assignee = "C";
            Assert.That(Pipeline().Run(input, false).recipients, Is.EqualTo(new[] { "C" }));
        }
        [Test] public void RegressionUsesLegacyDownstreamSelection()
        {
            var input = Input("配線で異常を発見"); input.speakerId = "B";
            Array.Find(input.processes, p => p.id == "wiring").state = ProcessState.Blocked;
            Array.Find(input.processes, p => p.id == "safety").state = ProcessState.Completed;
            input.observedChanges = new[] { new DependencySceneToken { utteranceId = "rework", speakerId = "B", targetProcessId = "wiring",
                hasStateChange = true, before = ProcessState.Completed, after = ProcessState.Blocked } };
            Assert.That(Pipeline().Run(input, false).recipients, Is.Empty);
            Assert.That(Pipeline().Run(input, true).recipients, Is.EqualTo(new[] { "C" }));
        }
        [Test] public void AmbiguousSpeechRequestsClarification()
        {
            var input = Input("それ、待って"); input.observedChanges = Array.Empty<DependencySceneToken>();
            var result = Pipeline().Run(input, true);
            Assert.That(result.presentation, Is.EqualTo(PresentationDecision.Clarify));
            Assert.That(result.interpretation.missingInformation, Does.Contain("target_process"));
            Assert.That(result.recipients, Is.Empty);
        }
        [Test] public void ContextUsesObservedHistoryRatherThanLabels()
        {
            var input = Input("それ、まだ挿さないで。向きが逆です"); input.speakerId = "C";
            input.observedChanges = Array.Empty<DependencySceneToken>();
            input.history = new[] { new CommunicationEvent { id = "previous", kind = "speech", actor = "B", processId = "wiring", text = "このコネクタを挿します" } };
            Assert.That(Pipeline().Run(input, false).recipients, Is.EqualTo(new[] { "B" }));
        }
        [Test] public void InformationSuppressesAndMultipleAddressesClarify()
        {
            var input = Input("モーターは取り付け中です"); input.observedChanges = Array.Empty<DependencySceneToken>();
            Assert.That(Pipeline().Run(input, true).presentation, Is.EqualTo(PresentationDecision.Suppress));
            input.text = "配線担当と安全確認担当、確認してください";
            Assert.That(Pipeline().Run(input, true).presentation, Is.EqualTo(PresentationDecision.Clarify));
        }
        private sealed class MutatingInterpreter : IUtteranceInterpreter
        {
            public SpeechInterpretation Interpret(CommunicationInput input)
            {
                var result = new RuleSpeechInterpreter().Interpret(input);
                Array.Find(input.processes, p => p.id == "wiring").assignee = "A";
                return result;
            }
        }
        [Test] public void InterpreterMutationCannotChangeSelectionSnapshot()
        {
            var input = Input("配線をお願いします"); input.observedChanges = Array.Empty<DependencySceneToken>();
            Assert.That(Pipeline(new MutatingInterpreter()).Run(input, false).recipients, Is.EqualTo(new[] { "B" }));
            Assert.That(Array.Find(input.processes, p => p.id == "wiring").assignee, Is.EqualTo("B"));
        }
        private sealed class OfflineBackend : IAiSpeechBackend
        {
            public string BackendId => "offline-test-fixture";
            public bool PerformsActualAiInference => false;
            public SpeechInterpretation Interpret(CommunicationInput input) => new RuleSpeechInterpreter().Interpret(input);
        }
        private sealed class FailingBackend : IAiSpeechBackend
        {
            public string BackendId => "failed-test";
            public bool PerformsActualAiInference => false;
            public SpeechInterpretation Interpret(CommunicationInput input) => throw new InvalidOperationException();
        }
        [Test] public void UnconnectedFailedAndOfflineAiAreNeverReportedAsActualAi()
        {
            foreach (var backend in new IAiSpeechBackend[] { null, new FailingBackend() })
            {
                var result = Pipeline(new AiSpeechInterpreterAdapter(backend)).Run(Input(), true);
                Assert.That(result.presentation, Is.EqualTo(PresentationDecision.Unavailable));
                Assert.That(result.interpretation.actualAiInference, Is.False);
            }
            var offline = Pipeline(new AiSpeechInterpreterAdapter(new OfflineBackend())).Run(Input(), true);
            Assert.That(offline.interpretation.actualAiInference, Is.False);
            Assert.That(offline.interpretation.interpreterId, Is.EqualTo("offline-test-fixture"));
        }
        [Test] public void InvalidChangesAndUnknownParticipantsAreRejected()
        {
            var input = Input(); input.observedChanges[0].after = ProcessState.Blocked;
            Assert.Throws<ArgumentException>(() => Pipeline().Run(input, true));
            input = Input(); input.speakerId = "unknown";
            Assert.Throws<ArgumentException>(() => Pipeline().Run(input, true));
        }
        [Test] public void CsvComputesIndependentErrorsAndNaRatios()
        {
            var rows = new StringWriter(); var decisions = new StringWriter(); var summary = new StringWriter();
            CommunicationComparison.Write(Dataset(Case(Input())), new RuleSpeechInterpreter(), rows, decisions, summary);
            // Independent required set B; graph predicts B/C -> TP1 FP1, no graph -> FN1.
            Assert.That(summary.ToString(), Does.Contain("\"1\",\"1\",\"0\",\"0.5\",\"1\""));
            Assert.That(summary.ToString(), Does.Contain("\"N/A\",\"0\",\"0\",\"N/A\",\"1\""));
            Assert.That(decisions.ToString(), Does.Contain("\"rule-lexicon-v1\",\"0\""));
        }
        [Test] public void ResearchExcludesDraftAndUnlabelledEvenIfApprovalFlagIsSet()
        {
            var entry = Case(Input()); entry.evaluationApproved = true;
            var data = Dataset(entry); data.scope = "research";
            var summary = new StringWriter();
            CommunicationComparison.Write(data, new RuleSpeechInterpreter(), new StringWriter(), new StringWriter(), summary);
            Assert.That(summary.ToString(), Does.Contain("\"0\",\"1\",\"0\",\"0\",\"0\",\"0\",\"0\",\"N/A\""));
            entry.reviewStatus = "reviewed"; entry.reviewer = "synthetic-test"; entry.reviewDate = "2026-10-28";
            entry.reviewRationale = "synthetic test only";
            var rows = new StringWriter();
            CommunicationComparison.Write(data, new RuleSpeechInterpreter(), rows, new StringWriter(), new StringWriter());
            Assert.That(rows.ToString(), Does.Contain("\"synthetic\""));
            entry.hasRequiredRecipients = false;
            rows = new StringWriter();
            CommunicationComparison.Write(data, new RuleSpeechInterpreter(), rows, new StringWriter(), new StringWriter());
            Assert.That(rows.ToString().Split('\n').Length - 2, Is.EqualTo(0));
        }
        [Test] public void DevelopmentUnlabelledCasesAreDecidedButNotScored()
        {
            var entry = Case(Input()); entry.hasRequiredRecipients = false; entry.requiredRecipients = Array.Empty<string>();
            var rows = new StringWriter(); var summary = new StringWriter();
            CommunicationComparison.Write(Dataset(entry), new RuleSpeechInterpreter(), rows, new StringWriter(), summary);
            Assert.That(rows.ToString(), Does.Contain("\"B\",\"N/A\""));
            Assert.That(summary.ToString(), Does.Contain("\"1\",\"0\",\"0\",\"1\",\"0\",\"0\",\"0\",\"N/A\""));
        }
        [Test] public void CsvRejectsBadInputBeforeWritingAndEscapesCultureAndIds()
        {
            var entry = Case(Input()); entry.requiredRecipients = new[] { "unknown" };
            var rows = new StringWriter();
            Assert.Throws<ArgumentException>(() => CommunicationComparison.Write(Dataset(entry), new RuleSpeechInterpreter(), rows, new StringWriter(), new StringWriter()));
            Assert.That(rows.ToString(), Is.Empty);
            var old = CultureInfo.CurrentCulture;
            try
            {
                CultureInfo.CurrentCulture = CultureInfo.GetCultureInfo("fr-FR");
                entry = Case(Input()); entry.scenarioId = "quoted,\"id";
                CommunicationComparison.Write(Dataset(entry), new RuleSpeechInterpreter(), rows, new StringWriter(), new StringWriter());
                Assert.That(rows.ToString(), Does.Contain("\"quoted,\"\"id\""));
            }
            finally { CultureInfo.CurrentCulture = old; }
        }
    }
}
