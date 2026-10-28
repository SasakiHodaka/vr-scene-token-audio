using System;
using System.Collections.Generic;

namespace SceneTokenAudio
{
    public sealed class RuleSpeechInterpreter : IUtteranceInterpreter
    {
        // Explicit, replaceable lexical rules. This is not general language understanding.
        private static readonly Dictionary<string, string[]> Names = new Dictionary<string, string[]> {
            { "frame", new[] { "frame", "フレーム" } }, { "motors", new[] { "motors", "モーター" } },
            { "controller", new[] { "controller", "制御基板" } }, { "wiring", new[] { "wiring", "配線" } },
            { "propellers", new[] { "propellers", "プロペラ" } }, { "safety", new[] { "safety", "安全確認" } },
            { "power", new[] { "power", "通電" } }, { "operation", new[] { "operation", "動作確認" } }
        };

        public SpeechInterpretation Interpret(CommunicationInput input)
        {
            string text = input.text.ToLowerInvariant();
            var named = new HashSet<string>();
            var addressed = new HashSet<string>();
            foreach (var process in input.processes)
            {
                string[] names = Names.TryGetValue(process.id, out var aliases) ? aliases : new[] { process.id };
                foreach (string name in names)
                {
                    if (text.Contains(name)) named.Add(process.id);
                    if (text.Contains(name + "担当") || text.Contains(name + "をお願い") ||
                        text.Contains(name + "を待って")) addressed.Add(process.id);
                }
            }
            if (addressed.Count > 1) return Clarify("Multiple explicitly addressed processes.");
            string address = Single(addressed);
            string target = address;
            if (input.observedChanges.Length == 1) target = input.observedChanges[0].targetProcessId;
            if (target == null && named.Count == 1) target = Single(named);
            if (target == null && named.Count == 0 && text.Contains("それ"))
            {
                // Bounded context baseline: most recent speech's recorded process, not oracle labels.
                for (int i = input.history.Length - 1; i >= 0; i--)
                    if (input.history[i].kind == "speech") { target = input.history[i].processId; break; }
            }
            if (string.IsNullOrWhiteSpace(target)) return Clarify("Target process cannot be uniquely identified.");
            bool request = Contains(text, "お願い", "確認して", "待って", "挿さない", "request", "please");
            bool warning = Contains(text, "緩み", "異常", "危険", "向きが逆", "warning", "fault");
            bool complete = Contains(text, "終わり", "終わった", "完了", "complete", "終わりました");
            var intent = warning ? SpeechIntent.Warning : request ? SpeechIntent.Request :
                complete ? SpeechIntent.Completion : SpeechIntent.Information;
            return new SpeechInterpretation { status = InterpretationStatus.Understood, targetProcessId = target,
                addressedProcessId = address, intent = intent, confidence = 1, interpreterId = "rule-lexicon-v1",
                reason = address != null ? "Explicit addressed process matched." : "Process/event/context rule matched." };
        }

        private static bool Contains(string text, params string[] words)
        { foreach (string word in words) if (text.Contains(word)) return true; return false; }
        private static string Single(HashSet<string> items)
        { foreach (string item in items) return item; return null; }
        private static SpeechInterpretation Clarify(string reason) => new SpeechInterpretation {
            status = InterpretationStatus.NeedsClarification, confidence = 0, interpreterId = "rule-lexicon-v1",
            missingInformation = new[] { "target_process" }, reason = reason };
    }

    public sealed class RuleCommunicationSelector : ICommunicationRecipientSelector
    {
        public string[] Select(CommunicationInput input, SpeechInterpretation interpretation, bool useDependencies)
        {
            var model = new DependencyModel(input.processes);
            var selected = new HashSet<string>();
            if (interpretation.status != InterpretationStatus.Understood) return Array.Empty<string>();
            if (interpretation.addressedProcessId != null || interpretation.intent == SpeechIntent.Request ||
                interpretation.intent == SpeechIntent.Warning)
                selected.Add(model.Find(interpretation.addressedProcessId ?? interpretation.targetProcessId).assignee);
            if (useDependencies)
                foreach (var change in input.observedChanges)
                    if (change.targetProcessId == interpretation.targetProcessId)
                        selected.UnionWith(RecipientSelector.Select(change, model, RecipientMode.Proposed, input.participants));
            selected.Remove(input.speakerId);
            selected.IntersectWith(input.participants);
            var ordered = new List<string>(selected); ordered.Sort(StringComparer.Ordinal);
            return ordered.ToArray();
        }
    }

    // No API, credentials, network or implicit fallback. A backend is injected later.
    public interface IAiSpeechBackend
    {
        string BackendId { get; }
        bool PerformsActualAiInference { get; }
        SpeechInterpretation Interpret(CommunicationInput observation);
    }

    public sealed class AiSpeechInterpreterAdapter : IUtteranceInterpreter
    {
        private readonly IAiSpeechBackend backend;
        public AiSpeechInterpreterAdapter(IAiSpeechBackend backend = null) { this.backend = backend; }
        public SpeechInterpretation Interpret(CommunicationInput input)
        {
            if (backend == null) return Unavailable("AI backend is not connected.");
            try
            {
                var result = backend.Interpret(CommunicationPipeline.Copy(input));
                if (result == null) return Unavailable("AI backend returned no result.");
                result.interpreterId = backend.BackendId;
                result.actualAiInference = backend.PerformsActualAiInference;
                return result;
            }
            catch (Exception ex) { return Unavailable("Backend failed: " + ex.GetType().Name); }
        }
        private static SpeechInterpretation Unavailable(string reason) => new SpeechInterpretation {
            status = InterpretationStatus.Unavailable, interpreterId = "ai-unconnected-or-failed",
            actualAiInference = false, missingInformation = new[] { "ai_backend" }, reason = reason };
    }
}
