using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;

namespace SceneTokenAudio
{
    [Serializable] public sealed class CommunicationComparisonDataset
    {
        public string format, scope, sourceSha256;
        public CommunicationComparisonCase[] cases;
    }
    [Serializable] public sealed class CommunicationComparisonCase
    {
        public string scenarioId, reviewStatus, reviewer, reviewDate, reviewRationale;
        public bool evaluationApproved, hasRequiredRecipients;
        public string[] requiredRecipients;
        public CommunicationInput input;
    }

    public static class CommunicationComparison
    {
        public static void Write(CommunicationComparisonDataset data, IUtteranceInterpreter interpreter,
            TextWriter rows, TextWriter decisions, TextWriter summary)
        {
            if (data == null || data.format != "communication-comparison-v1" || data.cases == null ||
                (data.scope != "development" && data.scope != "research")) throw new ArgumentException("Invalid comparison dataset.");
            var ids = new HashSet<string>();
            var included = new List<CommunicationComparisonCase>();
            foreach (var entry in data.cases)
            {
                if (entry == null || string.IsNullOrWhiteSpace(entry.scenarioId) || !ids.Add(entry.scenarioId))
                    throw new ArgumentException("Unique scenario IDs required.");
                CommunicationPipeline.Validate(entry.input);
                if (entry.requiredRecipients == null) throw new ArgumentException("Required recipient array missing.");
                var required = new HashSet<string>();
                foreach (string id in entry.requiredRecipients)
                    if (Array.IndexOf(entry.input.participants, id) < 0 || id == entry.input.speakerId || !required.Add(id))
                        throw new ArgumentException("Invalid independent required recipients.");
                bool approved = entry.evaluationApproved && entry.reviewStatus == "reviewed" && entry.hasRequiredRecipients &&
                    !string.IsNullOrWhiteSpace(entry.reviewer) && !string.IsNullOrWhiteSpace(entry.reviewDate) &&
                    !string.IsNullOrWhiteSpace(entry.reviewRationale);
                if (data.scope == "development" || approved) included.Add(entry);
            }
            var pipeline = new CommunicationPipeline(interpreter, new RuleCommunicationSelector());
            // Complete validation and warmup before writing any CSV, including interpretation outputs.
            foreach (bool dependencies in new[] { false, true })
                foreach (var entry in included) pipeline.Run(entry.input, dependencies);
            Csv(rows, "scope", "scenario_id", "review_status", "mode", "receiver_id", "required", "selected");
            Csv(decisions, "scope", "scenario_id", "mode", "interpreter", "actual_ai_inference", "status", "target_process",
                "addressed_process", "intent", "confidence", "missing_information", "recipients", "presentation", "reason",
                "interpretation_ms", "selection_ms", "total_ms");
            Csv(summary, "scope", "mode", "included_cases", "excluded_cases", "scored_cases", "unlabelled_cases", "tp", "fp", "fn",
                "precision", "recall", "f1", "unnecessary_presentation_rate", "miss_rate", "interpretation_ms_median",
                "selection_ms_median", "total_ms_median", "total_ms_p95");
            foreach (bool dependencies in new[] { false, true })
            {
                string mode = dependencies ? "RulesWithDependencies" : "RulesWithoutDependencies";
                var metrics = new RecipientMetrics();
                var interpretTimes = new List<double>(); var selectionTimes = new List<double>(); var totalTimes = new List<double>();
                int scored = 0;
                foreach (var entry in included)
                {
                    var result = pipeline.Run(entry.input, dependencies);
                    interpretTimes.Add(result.interpretationMs); selectionTimes.Add(result.selectionMs); totalTimes.Add(result.totalMs);
                    if (entry.hasRequiredRecipients) { metrics.Add(result.recipients, entry.requiredRecipients); scored++; }
                    foreach (string receiver in entry.input.participants)
                        if (receiver != entry.input.speakerId)
                            Csv(rows, data.scope, entry.scenarioId, entry.reviewStatus, mode, receiver,
                                entry.hasRequiredRecipients ? Bit(Array.IndexOf(entry.requiredRecipients, receiver) >= 0) : "N/A",
                                Bit(Array.IndexOf(result.recipients, receiver) >= 0));
                    var speech = result.interpretation;
                    Csv(decisions, data.scope, entry.scenarioId, mode, speech.interpreterId, Bit(speech.actualAiInference),
                        speech.status.ToString(), speech.targetProcessId, speech.addressedProcessId, speech.intent.ToString(), Number(speech.confidence),
                        string.Join(";", speech.missingInformation), string.Join(";", result.recipients), result.presentation.ToString(), result.reason,
                        Number(result.interpretationMs), Number(result.selectionMs), Number(result.totalMs));
                }
                Csv(summary, data.scope, mode, included.Count.ToString(), (data.cases.Length - included.Count).ToString(), scored.ToString(),
                    (included.Count - scored).ToString(), metrics.TruePositive.ToString(), metrics.FalsePositive.ToString(), metrics.FalseNegative.ToString(),
                    Number(metrics.Precision), Number(metrics.Recall), Number(metrics.F1), Number(metrics.UnnecessaryEmphasisRate),
                    Number(Ratio(metrics.FalseNegative, metrics.TruePositive + metrics.FalseNegative)), Percentile(interpretTimes, false),
                    Percentile(selectionTimes, false), Percentile(totalTimes, false), Percentile(totalTimes, true));
            }
        }
        private static double Ratio(int n, int d) => d == 0 ? double.NaN : (double)n / d;
        private static string Percentile(List<double> values, bool p95)
        {
            if (values.Count == 0) return "N/A";
            values.Sort();
            return Number(p95 ? values[(int)Math.Ceiling(values.Count * 0.95) - 1] : values.Count % 2 == 1 ?
                values[values.Count / 2] : (values[values.Count / 2 - 1] + values[values.Count / 2]) / 2);
        }
        private static string Bit(bool value) => value ? "1" : "0";
        private static string Number(double value) => double.IsNaN(value) || double.IsInfinity(value) ? "N/A" : value.ToString("R", CultureInfo.InvariantCulture);
        private static void Csv(TextWriter writer, params string[] fields)
        {
            for (int i = 0; i < fields.Length; i++)
            { if (i > 0) writer.Write(','); writer.Write('"'); writer.Write((fields[i] ?? "").Replace("\"", "\"\"")); writer.Write('"'); }
            writer.WriteLine();
        }
    }
}
