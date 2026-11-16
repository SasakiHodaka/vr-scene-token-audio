using System;
using System.Collections.Generic;

namespace SceneTokenAudio
{
    public enum AttemptOutcome { Undetermined, Success, Failure }
    public enum ResearchSplit { Training, Validation, Test }
    public enum SupportPolicyMode { Fixed, HistoryAdaptive }
    public enum ProactiveSupport { Default, Encourage, Reduce }

    [Serializable] public sealed class SupportExposure
    {
        public string eventId, knowledgeId, knowledgeVersion, knowledgeSource, reason, text;
        public SupportAction action;
        public double elapsedSeconds;
        public bool subtitlePresented, audioQueued;
    }
    // Outcome is an explicit observation, never inferred from a hint or an LLM response.
    [Serializable] public sealed class SupportAttempt
    {
        public int schemaVersion = 1;
        public string attemptId, trialId, learnerId, sessionId, processId, taskVersion, tokenSchemaVersion;
        public string beforeTokenId, afterTokenId, startedUtc, endedUtc, outcomeSource;
        public SceneToken beforeToken, afterToken;
        public WorkProcess[] beforeState, afterState;
        public TrainingEvent[] recentOperations = Array.Empty<TrainingEvent>();
        public int level, revisionBefore, revisionAfter, retries, expertQuestions;
        public double durationSeconds;
        public AttemptOutcome outcome;
        public ResearchSplit split;
        public SupportPolicyMode mode;
        public string policyVersion;
        public string policyConfiguration;
        public string adoptionReportId, adoptionReviewer;
        public string[] historyEvidenceIds = Array.Empty<string>();
        public bool synthetic;
        public bool expertIntervened;
        public SupportExposure[] support = Array.Empty<SupportExposure>();
    }
    [Serializable] public sealed class HistorySupportPolicy
    {
        public string version = "history-rule-v1";
        public int failureThreshold = 2;
        public int independentSuccessThreshold = 2;
        public int windowSize = 5;
        public void Validate()
        {
            if (string.IsNullOrWhiteSpace(version) || failureThreshold < 1 || independentSuccessThreshold < 1 ||
                windowSize < Math.Max(failureThreshold, independentSuccessThreshold) || windowSize > 100)
                throw new ArgumentException("Invalid history policy.");
        }
    }
    [Serializable] public sealed class PolicyAdoptionEvidence
    {
        public string candidateVersion, previousVersion, reportId, reviewer;
        public ResearchSplit evaluationSplit;
        public bool independentlyReviewedImprovement, syntheticOnly;
    }
    public static class SupportLearning
    {
        public static void Validate(SupportAttempt item)
        {
            if (item == null || item.schemaVersion != 1 || string.IsNullOrWhiteSpace(item.attemptId) ||
                string.IsNullOrWhiteSpace(item.learnerId) || string.IsNullOrWhiteSpace(item.sessionId) ||
                string.IsNullOrWhiteSpace(item.processId) || string.IsNullOrWhiteSpace(item.taskVersion) ||
                string.IsNullOrWhiteSpace(item.tokenSchemaVersion) || string.IsNullOrWhiteSpace(item.beforeTokenId) ||
                string.IsNullOrWhiteSpace(item.afterTokenId) || string.IsNullOrWhiteSpace(item.outcomeSource) ||
                item.level < 1 || item.level > 3 || item.retries < 0 || item.expertQuestions < 0 ||
                double.IsNaN(item.durationSeconds) || double.IsInfinity(item.durationSeconds) || item.durationSeconds < 0 ||
                !Enum.IsDefined(typeof(AttemptOutcome), item.outcome) || !Enum.IsDefined(typeof(ResearchSplit), item.split) ||
                !Enum.IsDefined(typeof(SupportPolicyMode), item.mode) || string.IsNullOrWhiteSpace(item.policyVersion) ||
                item.beforeState == null || item.afterState == null || item.support == null)
                throw new ArgumentException("Invalid support attempt.");
            new DependencyModel(item.beforeState);
            new DependencyModel(item.afterState);
            if (new DependencyModel(item.beforeState).Find(item.processId) == null ||
                new DependencyModel(item.afterState).Find(item.processId) == null)
                throw new ArgumentException("Attempt process missing from snapshots.");
            foreach (var exposure in item.support)
                if (exposure == null || !Enum.IsDefined(typeof(SupportAction), exposure.action) ||
                    double.IsNaN(exposure.elapsedSeconds) || double.IsInfinity(exposure.elapsedSeconds) ||
                    exposure.elapsedSeconds < 0 || exposure.elapsedSeconds > item.durationSeconds)
                    throw new ArgumentException("Invalid exposure.");
        }
        public static bool IndependentSuccess(SupportAttempt attempt)
        {
            if (attempt.outcome != AttemptOutcome.Success || attempt.retries != 0 || attempt.expertQuestions != 0 ||
                attempt.expertIntervened) return false;
            foreach (var exposure in attempt.support)
                if (exposure.subtitlePresented || exposure.audioQueued || exposure.action == SupportAction.Escalate) return false;
            return true;
        }
        public static ProactiveSupport Adapt(IEnumerable<SupportAttempt> history, string learnerId,
            string processId, string taskVersion, int level, bool synthetic, HistorySupportPolicy policy,
            string tokenSchemaVersion = null)
        {
            policy.Validate();
            var recent = new Queue<SupportAttempt>();
            foreach (var item in history)
            {
                if (item.split != ResearchSplit.Training || item.synthetic != synthetic || item.learnerId != learnerId ||
                    item.processId != processId || item.taskVersion != taskVersion || item.level != level ||
                    (tokenSchemaVersion != null && item.tokenSchemaVersion != tokenSchemaVersion) ||
                    item.outcome == AttemptOutcome.Undetermined) continue;
                recent.Enqueue(item);
                if (recent.Count > policy.windowSize) recent.Dequeue();
            }
            int failures = 0, independent = 0;
            foreach (var item in recent)
            {
                failures = item.outcome == AttemptOutcome.Failure ? failures + 1 : 0;
                independent = IndependentSuccess(item) ? independent + 1 : 0;
            }
            if (failures >= policy.failureThreshold) return ProactiveSupport.Encourage;
            if (independent >= policy.independentSuccessThreshold) return ProactiveSupport.Reduce;
            return ProactiveSupport.Default;
        }
    }
}
