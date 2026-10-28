using System;
using System.Collections.Generic;
using System.Diagnostics;
using UnityEngine;

namespace SceneTokenAudio
{
    public enum InterpretationStatus { Understood, NeedsClarification, Unavailable }
    public enum PresentationDecision { Deliver, Suppress, Clarify, Unavailable }

    [Serializable] public sealed class CommunicationEvent
    {
        public string id, kind, actor, processId, text, description;
        public bool hasTime;
        public double atSeconds;
    }

    [Serializable] public sealed class CommunicationInput
    {
        public string utteranceId, speakerId, text;
        public string[] participants;
        // Committed, post-event state. No selector applies state transitions.
        public WorkProcess[] processes;
        public CommunicationEvent[] history = Array.Empty<CommunicationEvent>();
        public SceneToken[] spatialState = Array.Empty<SceneToken>();
        public DependencySceneToken[] observedChanges = Array.Empty<DependencySceneToken>();
    }

    [Serializable] public sealed class SpeechInterpretation
    {
        public InterpretationStatus status;
        public string targetProcessId, addressedProcessId;
        public SpeechIntent intent;
        // Rule confidence is a match score, not a calibrated probability.
        public float confidence;
        public string[] missingInformation = Array.Empty<string>();
        public string reason, interpreterId;
        public bool actualAiInference;
    }

    [Serializable] public sealed class CommunicationResult
    {
        public SpeechInterpretation interpretation;
        public string[] recipients;
        public PresentationDecision presentation;
        public string reason;
        public double interpretationMs, selectionMs, totalMs;
    }

    public interface IUtteranceInterpreter
    {
        SpeechInterpretation Interpret(CommunicationInput input);
    }

    public interface ICommunicationRecipientSelector
    {
        string[] Select(CommunicationInput input, SpeechInterpretation interpretation, bool useDependencies);
    }

    public sealed class CommunicationPipeline
    {
        private readonly IUtteranceInterpreter interpreter;
        private readonly ICommunicationRecipientSelector selector;
        public CommunicationPipeline(IUtteranceInterpreter interpreter, ICommunicationRecipientSelector selector)
        {
            this.interpreter = interpreter ?? throw new ArgumentNullException(nameof(interpreter));
            this.selector = selector ?? throw new ArgumentNullException(nameof(selector));
        }

        public CommunicationResult Run(CommunicationInput input, bool useDependencies)
        {
            long total = Stopwatch.GetTimestamp();
            Validate(input);
            // Isolate observers, interpreters and modes from mutable legacy DTOs.
            var canonical = Copy(input);
            var forInterpreter = Copy(canonical);
            long start = Stopwatch.GetTimestamp();
            var interpretation = interpreter.Interpret(forInterpreter);
            double interpretationMs = Ms(start);
            ValidateInterpretation(interpretation, canonical);
            var forSelector = Copy(canonical);
            var interpretedCopy = new SpeechInterpretation { status = interpretation.status,
                targetProcessId = interpretation.targetProcessId, addressedProcessId = interpretation.addressedProcessId,
                intent = interpretation.intent, confidence = interpretation.confidence, reason = interpretation.reason,
                missingInformation = (string[])interpretation.missingInformation.Clone(), interpreterId = interpretation.interpreterId,
                actualAiInference = interpretation.actualAiInference };
            start = Stopwatch.GetTimestamp();
            var selected = interpretation.status == InterpretationStatus.Understood
                ? selector.Select(forSelector, interpretedCopy, useDependencies) : Array.Empty<string>();
            double selectionMs = Ms(start);
            var recipients = new HashSet<string>(selected ?? throw new ArgumentException("Null selection."));
            var people = new HashSet<string>(canonical.participants);
            foreach (string person in recipients)
                if (!people.Contains(person) || person == canonical.speakerId)
                    throw new ArgumentException("Invalid selected receiver.");
            var sorted = new List<string>(recipients); sorted.Sort(StringComparer.Ordinal);
            var decision = interpretation.status == InterpretationStatus.NeedsClarification ? PresentationDecision.Clarify :
                interpretation.status == InterpretationStatus.Unavailable ? PresentationDecision.Unavailable :
                sorted.Count > 0 ? PresentationDecision.Deliver : PresentationDecision.Suppress;
            return new CommunicationResult { interpretation = interpretation, recipients = sorted.ToArray(),
                presentation = decision, interpretationMs = interpretationMs, selectionMs = selectionMs, totalMs = Ms(total),
                reason = interpretation.reason + "; dependencies=" + useDependencies + "; " + decision };
        }

        public static CommunicationInput Copy(CommunicationInput input) =>
            JsonUtility.FromJson<CommunicationInput>(JsonUtility.ToJson(input));

        public static void Validate(CommunicationInput input)
        {
            if (input == null || string.IsNullOrWhiteSpace(input.utteranceId) || string.IsNullOrWhiteSpace(input.text) ||
                input.participants == null || input.history == null || input.spatialState == null || input.observedChanges == null)
                throw new ArgumentException("Incomplete communication input.");
            var people = new HashSet<string>();
            foreach (string id in input.participants)
                if (string.IsNullOrWhiteSpace(id) || !people.Add(id)) throw new ArgumentException("Invalid participants.");
            if (people.Count < 2 || !people.Contains(input.speakerId)) throw new ArgumentException("Unknown speaker.");
            var model = new DependencyModel(input.processes);
            foreach (var p in model.Processes)
                if (!people.Contains(p.assignee)) throw new ArgumentException("Unknown assignee.");
            foreach (var e in input.history)
                if (e == null || !people.Contains(e.actor) || (!string.IsNullOrEmpty(e.processId) && model.Find(e.processId) == null) ||
                    (e.hasTime && (!Finite(e.atSeconds) || e.atSeconds < 0))) throw new ArgumentException("Invalid history.");
            foreach (var change in input.observedChanges)
                if (change == null || model.Find(change.targetProcessId) == null || !change.hasStateChange ||
                    !Enum.IsDefined(typeof(ProcessState), change.before) || !Enum.IsDefined(typeof(ProcessState), change.after) ||
                    model.Find(change.targetProcessId).state != change.after)
                    throw new ArgumentException("Change must match committed snapshot.");
            foreach (var spatial in input.spatialState)
                if (!people.Contains(spatial.sourceId) || !Finite(spatial.timestamp) || spatial.timestamp < 0 ||
                    !Finite(spatial.distance) || spatial.distance < 0 || !Finite(spatial.relativeDirection.x) ||
                    !Finite(spatial.relativeDirection.y) || !Finite(spatial.relativeDirection.z))
                    throw new ArgumentException("Invalid spatial observation.");
        }

        private static void ValidateInterpretation(SpeechInterpretation result, CommunicationInput input)
        {
            if (result == null || !Enum.IsDefined(typeof(InterpretationStatus), result.status) ||
                !Enum.IsDefined(typeof(SpeechIntent), result.intent) || !Finite(result.confidence) ||
                result.confidence < 0 || result.confidence > 1 || result.missingInformation == null ||
                string.IsNullOrWhiteSpace(result.reason) || string.IsNullOrWhiteSpace(result.interpreterId))
                throw new ArgumentException("Invalid interpretation result.");
            var model = new DependencyModel(input.processes);
            if (string.IsNullOrWhiteSpace(result.targetProcessId)) result.targetProcessId = null;
            if (string.IsNullOrWhiteSpace(result.addressedProcessId)) result.addressedProcessId = null;
            if ((result.targetProcessId != null && model.Find(result.targetProcessId) == null) ||
                (result.addressedProcessId != null && model.Find(result.addressedProcessId) == null) ||
                (result.status == InterpretationStatus.Understood && result.targetProcessId == null))
                throw new ArgumentException("Interpretation references an unknown target.");
        }
        private static bool Finite(double value) => !double.IsNaN(value) && !double.IsInfinity(value);
        private static double Ms(long start) => (Stopwatch.GetTimestamp() - start) * 1000d / Stopwatch.Frequency;
    }
}
