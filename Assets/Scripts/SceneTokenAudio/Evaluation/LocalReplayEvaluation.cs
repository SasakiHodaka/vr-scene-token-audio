using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using UnityEngine;

namespace SceneTokenAudio
{
    [Serializable]
    public sealed class WarningReplayDataset
    {
        public string labelProtocol;
        public float radiusMetres = 1;
        public double horizonSeconds = 2;
        public double warningBudgetSeconds = 0.2;
        public WarningReplaySample[] samples;
    }

    [Serializable]
    public sealed class WarningReplaySample
    {
        public string scenarioId, eventId, receiverId;
        public double timeSeconds;
        public bool operationActive;
        public Vector3 position, velocity;
        // Independently authored labels, never obtained from the policy under test.
        public bool requiredReactive, requiredPredictive;
        public bool hasHazardTime;
        public double hazardAtSeconds;
    }

    [Serializable]
    public sealed class RecipientReplayDataset
    {
        public string labelProtocol;
        public string[] participants;
        public RecipientReplayCase[] cases;
    }

    [Serializable]
    public sealed class RecipientReplayCase
    {
        public string scenarioId;
        public DependencySceneToken token;
        // Full post-event snapshot: do not submit or apply the transition again per mode.
        public WorkProcess[] processes;
        public string[] requiredRecipients;
    }

    public static class LocalReplayEvaluation
    {
        private static readonly CultureInfo Invariant = CultureInfo.InvariantCulture;

        public static void WriteWarnings(WarningReplayDataset data, TextWriter rows, TextWriter summary)
        {
            Validate(data);
            // Warm up each path. Timings below measure policy CPU only, not transport/audio.
            foreach (bool predictive in new[] { false, true })
                foreach (var sample in data.samples) Decide(data, sample, predictive);

            Csv(rows, "scenario_id", "event_id", "mode", "receiver_id", "sample_time_s", "required", "selected",
                "stage", "predicted_entry_in_s", "hazard_at_s", "decision_lead_s", "decision_ms");
            Csv(summary, "mode", "samples", "tp", "fp", "fn", "precision", "recall", "f1", "unnecessary_warning_rate",
                "decision_ms_median", "decision_ms_p95");
            foreach (bool predictive in new[] { false, true })
            {
                string mode = predictive ? "PredictiveDirect" : "ReactiveDirect";
                var metrics = new RecipientMetrics();
                var timings = new List<double>();
                foreach (var sample in data.samples)
                {
                    long start = Stopwatch.GetTimestamp();
                    var decision = Decide(data, sample, predictive);
                    double ms = Elapsed(start);
                    timings.Add(ms);
                    bool required = predictive ? sample.requiredPredictive : sample.requiredReactive;
                    metrics.Add(decision == null ? Array.Empty<string>() : new[] { sample.receiverId },
                        required ? new[] { sample.receiverId } : Array.Empty<string>());
                    Csv(rows, sample.scenarioId, sample.eventId, mode, sample.receiverId, Number(sample.timeSeconds),
                        Bit(required), Bit(decision != null), decision == null ? "None" : decision.stage.ToString(),
                        decision == null ? "N/A" : Number(decision.predictedEntryInSeconds),
                        sample.hasHazardTime ? Number(sample.hazardAtSeconds) : "N/A",
                        decision != null && sample.hasHazardTime ? Number(sample.hazardAtSeconds - sample.timeSeconds) : "N/A",
                        Number(ms));
                }
                WriteSummary(summary, mode, data.samples.Length, metrics, timings);
            }
        }

        public static void WriteRecipients(RecipientReplayDataset data, TextWriter rows, TextWriter summary)
        {
            Validate(data);
            Csv(rows, "scenario_id", "utterance_id", "mode", "receiver_id", "required", "selected", "selection_ms");
            Csv(summary, "mode", "cases", "tp", "fp", "fn", "precision", "recall", "f1", "unnecessary_emphasis_rate",
                "selection_ms_median", "selection_ms_p95");
            foreach (RecipientMode mode in Enum.GetValues(typeof(RecipientMode)))
            {
                foreach (var sample in data.cases)
                    RecipientSelector.Select(sample.token, Snapshot(sample.processes), mode, data.participants);
                var metrics = new RecipientMetrics();
                var timings = new List<double>();
                foreach (var sample in data.cases)
                {
                    var model = Snapshot(sample.processes); // Fresh identical input per mode, outside timed region.
                    long start = Stopwatch.GetTimestamp();
                    var selected = RecipientSelector.Select(sample.token, model, mode, data.participants);
                    double ms = Elapsed(start);
                    timings.Add(ms);
                    metrics.Add(selected, sample.requiredRecipients);
                    var required = new HashSet<string>(sample.requiredRecipients);
                    foreach (string receiver in data.participants)
                        if (receiver != sample.token.speakerId)
                            Csv(rows, sample.scenarioId, sample.token.utteranceId, mode.ToString(), receiver,
                                Bit(required.Contains(receiver)), Bit(selected.Contains(receiver)), Number(ms));
                }
                WriteSummary(summary, mode.ToString(), data.cases.Length, metrics, timings);
            }
        }

        private static EmergencyWarningToken Decide(WarningReplayDataset data, WarningReplaySample sample, bool predictive) =>
            EmergencyWarningPolicy.Evaluate(sample.eventId, "rotor-01", sample.receiverId, sample.operationActive,
                sample.position, sample.velocity, data.radiusMetres, predictive ? data.horizonSeconds : 0,
                sample.timeSeconds, data.warningBudgetSeconds);

        private static DependencyModel Snapshot(WorkProcess[] processes)
        {
            if (processes == null) throw new ArgumentException("Missing process snapshot.");
            var copy = new WorkProcess[processes.Length];
            for (int i = 0; i < copy.Length; i++)
            {
                var p = processes[i] ?? throw new ArgumentException("Null process.");
                copy[i] = new WorkProcess { id = p.id, assignee = p.assignee, state = p.state,
                    prerequisites = p.prerequisites == null ? null : (string[])p.prerequisites.Clone() };
            }
            return new DependencyModel(copy);
        }

        private static void Validate(WarningReplayDataset data)
        {
            if (data == null || string.IsNullOrWhiteSpace(data.labelProtocol) || data.samples == null || data.samples.Length == 0)
                throw new ArgumentException("A nonempty labelled warning dataset is required.");
            var ids = new HashSet<string>();
            var times = new Dictionary<string, double>();
            var hazards = new Dictionary<string, double?>();
            foreach (var sample in data.samples)
            {
                if (sample == null || string.IsNullOrWhiteSpace(sample.scenarioId) || string.IsNullOrWhiteSpace(sample.receiverId) ||
                    string.IsNullOrWhiteSpace(sample.eventId) || !ids.Add(sample.scenarioId + "\n" + sample.eventId + "\n" + sample.receiverId))
                    throw new ArgumentException("Warning sample IDs must be nonempty and unique within a scenario/receiver.");
                string track = sample.scenarioId + "\n" + sample.receiverId;
                if (times.TryGetValue(track, out double previous) && sample.timeSeconds <= previous)
                    throw new ArgumentException("Track sample times must increase strictly.");
                times[track] = sample.timeSeconds;
                if (sample.hasHazardTime && (!Finite(sample.hazardAtSeconds) || sample.hazardAtSeconds < 0))
                    throw new ArgumentException("Invalid independent hazard time.");
                double? hazard = sample.hasHazardTime ? sample.hazardAtSeconds : (double?)null;
                if (hazards.TryGetValue(track, out double? known) && known != hazard)
                    throw new ArgumentException("Hazard time must be consistent within a track.");
                hazards[track] = hazard;
                Decide(data, sample, true); // Validate geometry even when the rotor is stopped.
            }
        }

        private static void Validate(RecipientReplayDataset data)
        {
            if (data == null || string.IsNullOrWhiteSpace(data.labelProtocol) || data.participants == null ||
                data.cases == null || data.cases.Length == 0) throw new ArgumentException("A labelled recipient dataset is required.");
            var people = new HashSet<string>();
            foreach (string id in data.participants)
                if (string.IsNullOrWhiteSpace(id) || !people.Add(id)) throw new ArgumentException("Invalid participant IDs.");
            if (people.Count < 2) throw new ArgumentException("At least two participants required.");
            var ids = new HashSet<string>();
            foreach (var sample in data.cases)
            {
                if (sample == null || string.IsNullOrWhiteSpace(sample.scenarioId) || sample.token == null ||
                    sample.requiredRecipients == null || !ids.Add(sample.scenarioId + "\n" + sample.token.utteranceId) ||
                    !people.Contains(sample.token.speakerId)) throw new ArgumentException("Invalid recipient case.");
                var model = Snapshot(sample.processes);
                foreach (var process in model.Processes)
                    if (!people.Contains(process.assignee)) throw new ArgumentException("Unknown process assignee.");
                var required = new HashSet<string>();
                foreach (string receiver in sample.requiredRecipients)
                    if (!people.Contains(receiver) || receiver == sample.token.speakerId || !required.Add(receiver))
                        throw new ArgumentException("Invalid independently labelled recipient.");
                RecipientSelector.Select(sample.token, model, RecipientMode.Proposed, data.participants);
                if (sample.token.hasStateChange && model.Find(sample.token.targetProcessId).state != sample.token.after)
                    throw new ArgumentException("Snapshot must contain the post-event state.");
            }
        }

        private static void WriteSummary(TextWriter writer, string mode, int count, RecipientMetrics metrics, List<double> timings)
        {
            timings.Sort();
            double median = timings.Count % 2 == 0 ? (timings[timings.Count / 2 - 1] + timings[timings.Count / 2]) / 2 : timings[timings.Count / 2];
            double p95 = timings[(int)Math.Ceiling(timings.Count * 0.95) - 1];
            Csv(writer, mode, count.ToString(Invariant), metrics.TruePositive.ToString(Invariant),
                metrics.FalsePositive.ToString(Invariant), metrics.FalseNegative.ToString(Invariant),
                Number(metrics.Precision), Number(metrics.Recall), Number(metrics.F1), Number(metrics.UnnecessaryEmphasisRate),
                Number(median), Number(p95));
        }

        private static double Elapsed(long start) => (Stopwatch.GetTimestamp() - start) * 1000d / Stopwatch.Frequency;
        private static bool Finite(double value) => !double.IsNaN(value) && !double.IsInfinity(value);
        private static string Number(double value) => Finite(value) ? value.ToString("R", Invariant) : "N/A";
        private static string Bit(bool value) => value ? "1" : "0";
        private static void Csv(TextWriter writer, params string[] fields)
        {
            for (int i = 0; i < fields.Length; i++)
            {
                if (i > 0) writer.Write(',');
                string field = fields[i] ?? "";
                writer.Write('"'); writer.Write(field.Replace("\"", "\"\"")); writer.Write('"');
            }
            writer.WriteLine();
        }
    }
}
