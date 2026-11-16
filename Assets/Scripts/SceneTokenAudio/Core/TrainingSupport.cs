using System;
using System.Collections.Generic;

namespace SceneTokenAudio
{
    public enum SupportAction { Observe, Hint, Clarify, Escalate }
    [Serializable] public sealed class SupportKnowledge
    {
        public string id, processId, questionKey, text, source, version;
        public bool expertReviewed;
    }
    [Serializable] public sealed class TrainingEvent
    {
        public string id, processId, kind, text;
        public int revision;
    }
    public sealed class SupportDecision
    {
        public string sessionId, processId, knowledgeId, knowledgeVersion, knowledgeSource, text, reason;
        public int revision;
        public SupportAction action;
    }

    // Main-thread owner. Copies isolate legacy mutable process DTOs from callers.
    public sealed class TrainingSession
    {
        private readonly DependencyModel model;
        private readonly Queue<TrainingEvent> history = new Queue<TrainingEvent>();
        private readonly HashSet<string> seen = new HashSet<string>();
        private readonly Queue<string> seenOrder = new Queue<string>();
        public string Id { get; }
        public int Revision { get; private set; }
        public int Level { get; private set; } = 1;
        public string CurrentProcess { get; private set; }
        public TrainingSession(string id, WorkProcess[] processes)
        {
            if (string.IsNullOrWhiteSpace(id)) throw new ArgumentException("Session ID required.");
            Id = id;
            model = new DependencyModel(Clone(processes));
        }
        private static WorkProcess[] Clone(WorkProcess[] input)
        {
            if (input == null) throw new ArgumentNullException(nameof(input));
            var output = new WorkProcess[input.Length];
            for (int i = 0; i < input.Length; i++)
            {
                var p = input[i] ?? throw new ArgumentException("Null process.");
                output[i] = new WorkProcess { id = p.id, assignee = p.assignee, state = p.state,
                    prerequisites = p.prerequisites == null ? null : (string[])p.prerequisites.Clone() };
            }
            return output;
        }
        public WorkProcess[] Snapshot() => Clone(model.Processes);
        public TrainingEvent[] History()
        {
            var result = new List<TrainingEvent>();
            foreach (var e in history) result.Add(new TrainingEvent { id = e.id, processId = e.processId,
                kind = e.kind, text = e.text, revision = e.revision });
            return result.ToArray();
        }
        private bool Accept(string eventId)
        {
            if (string.IsNullOrWhiteSpace(eventId)) throw new ArgumentException("Event ID required.");
            if (!seen.Add(eventId)) return false;
            seenOrder.Enqueue(eventId);
            if (seenOrder.Count > 256) seen.Remove(seenOrder.Dequeue());
            return true;
        }
        private void Record(string id, string process, string kind, string text)
        {
            history.Enqueue(new TrainingEvent { id = id, processId = process, kind = kind,
                text = text, revision = Revision });
            if (history.Count > 64) history.Dequeue();
        }
        public bool Transition(string eventId, string processId, ProcessState before, ProcessState after)
        {
            var process = model.Find(processId) ?? throw new ArgumentException("Unknown process.");
            if (!Enum.IsDefined(typeof(ProcessState), after)) throw new ArgumentException("Invalid state.");
            // Duplicate delivery is idempotent, even after the state has advanced.
            if (seen.Contains(eventId)) return false;
            if (process.state != before) throw new ArgumentException("Stale before-state.");
            if (after == ProcessState.InProgress || after == ProcessState.Completed)
                foreach (var prerequisite in process.prerequisites)
                    if (model.Find(prerequisite).state != ProcessState.Completed)
                        throw new ArgumentException("Prerequisite incomplete.");
            if (!Accept(eventId)) return false;
            process.state = after;
            CurrentProcess = processId;
            Revision++;
            Record(eventId, processId, "transition", before + " -> " + after);
            return true;
        }
        public void SetLevel(int level)
        {
            if (level < 1 || level > 3) throw new ArgumentOutOfRangeException(nameof(level));
            if (Level == level) return;
            Level = level;
            Revision++;
        }
        // questionKey is an explicit UI category, not an inferred natural-language intent.
        public SupportDecision Decide(string eventId, string processId, string questionKey,
            bool struggling, SupportKnowledge[] knowledge, ProactiveSupport proactive = ProactiveSupport.Default)
        {
            if (model.Find(processId) == null) throw new ArgumentException("Unknown process.");
            var decision = new SupportDecision { sessionId = Id, processId = processId,
                revision = Revision, action = SupportAction.Observe, reason = "No intervention needed." };
            if (!Accept(eventId)) { decision.reason = "Duplicate event."; return decision; }
            bool asked = !string.IsNullOrWhiteSpace(questionKey);
            int previousStruggles = 0;
            foreach (var item in history)
                if (item.processId == processId && item.kind == "struggle" && item.revision == Revision)
                    previousStruggles++;
            Record(eventId, processId, asked ? "question" : struggling ? "struggle" : "check", questionKey);
            if (model.Find(processId).state == ProcessState.Blocked || (struggling && previousStruggles >= 2))
            { decision.action = SupportAction.Escalate; decision.text = "作業を止め、熟練者に状況を確認してください。"; return decision; }
            var target = model.Find(processId);
            foreach (string prerequisite in target.prerequisites)
                if (model.Find(prerequisite).state != ProcessState.Completed)
                { decision.action = SupportAction.Clarify; decision.text = "前提工程「" + prerequisite + "」の完了を確認してください。"; return decision; }
            if (target.state == ProcessState.Completed && !asked) return decision;
            if (!asked && !struggling && (proactive == ProactiveSupport.Reduce ||
                (Level != 1 && proactive != ProactiveSupport.Encourage))) return decision;
            SupportKnowledge match = null;
            foreach (var entry in knowledge ?? Array.Empty<SupportKnowledge>())
                if (entry != null && entry.expertReviewed && entry.processId == processId &&
                    entry.questionKey == (asked ? questionKey : "next") &&
                    !string.IsNullOrWhiteSpace(entry.id) && !string.IsNullOrWhiteSpace(entry.text) &&
                    !string.IsNullOrWhiteSpace(entry.source) && !string.IsNullOrWhiteSpace(entry.version))
                {
                    if (match != null) { match = null; break; } // Ambiguous KB: do not guess.
                    match = entry;
                }
            if (match == null)
            { decision.action = SupportAction.Clarify; decision.text = "対象の部品と、困っている操作を教えてください。"; return decision; }
            decision.action = SupportAction.Hint;
            decision.knowledgeId = match.id;
            decision.knowledgeVersion = match.version;
            decision.knowledgeSource = match.source;
            decision.text = match.text;
            decision.reason = match.source + " / " + match.version;
            return decision;
        }
    }
}
