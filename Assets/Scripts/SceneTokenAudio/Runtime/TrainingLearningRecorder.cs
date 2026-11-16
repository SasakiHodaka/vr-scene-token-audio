using System;
using System.Collections.Generic;
using System.IO;
using System.Threading.Tasks;
using UnityEngine;

namespace SceneTokenAudio
{
    // Opt in via explicit initialization with a pseudonymous learner ID and a journal path.
    // One active attempt. Nothing records microphone audio or infers success automatically.
    public sealed class TrainingLearningRecorder : MonoBehaviour
    {
        public TrainingSupportController controller;
        public SupportPolicyMode mode = SupportPolicyMode.Fixed;
        public HistorySupportPolicy policy = new HistorySupportPolicy();
        public string Status { get; private set; } = "未初期化";
        public bool HasActiveAttempt => active != null;
        public string JournalPath => journal?.Path;
        private SupportAttemptJournal journal;
        private SupportAttempt active;
        private readonly List<SupportExposure> exposures = new List<SupportExposure>();
        private double started;
        private ProactiveSupport adaptation;
        private bool saving;
        private HistorySupportPolicy previousPolicy;
        private SupportAttempt[] frozenTrainingHistory;
        private bool syntheticPolicyOnly, previousSyntheticPolicyOnly, exposureOverflow;
        private PolicyAdoptionEvidence adoption, previousAdoption;

        public void FreezeTrainingHistory()
        {
            if (journal == null || active != null || saving) throw new InvalidOperationException("Freeze between attempts.");
            frozenTrainingHistory = journal.Snapshot();
        }

        public void LoadPolicy(TextAsset policyJson, PolicyAdoptionEvidence evidence)
        {
            if (active != null || saving || !policyJson) throw new InvalidOperationException("Load policy between attempts.");
            var next = JsonUtility.FromJson<HistorySupportPolicy>(policyJson.text);
            if (next == null) throw new ArgumentException("Policy required.");
            next.Validate();
            if (next.version == policy.version) throw new ArgumentException("New policy version required.");
            if (evidence == null || evidence.candidateVersion != next.version || evidence.previousVersion != policy.version ||
                !evidence.independentlyReviewedImprovement || string.IsNullOrWhiteSpace(evidence.reportId) ||
                string.IsNullOrWhiteSpace(evidence.reviewer) ||
                (evidence.evaluationSplit != ResearchSplit.Validation && evidence.evaluationSplit != ResearchSplit.Test))
                throw new ArgumentException("Independent held-out evaluation review required for policy update.");
            previousPolicy = JsonUtility.FromJson<HistorySupportPolicy>(JsonUtility.ToJson(policy));
            previousSyntheticPolicyOnly = syntheticPolicyOnly;
            previousAdoption = adoption;
            adoption = JsonUtility.FromJson<PolicyAdoptionEvidence>(JsonUtility.ToJson(evidence));
            syntheticPolicyOnly = evidence.syntheticOnly;
            policy = next;
        }
        public void RollbackPolicy()
        {
            if (active != null || saving || previousPolicy == null) throw new InvalidOperationException("No rollback available.");
            policy = previousPolicy;
            syntheticPolicyOnly = previousSyntheticPolicyOnly;
            adoption = previousAdoption;
            previousPolicy = null;
        }

        public void Initialize(string path)
        {
            if (journal != null || !controller) throw new InvalidOperationException("Controller required; initialize once.");
            if (controller.ResolveProactiveSupport != null) throw new InvalidOperationException("Policy owner already assigned.");
            journal = new SupportAttemptJournal(path);
            controller.SupportEvaluated += RecordSupport;
            controller.ResolveProactiveSupport = Resolve;
            Status = "履歴準備完了";
        }
        private ProactiveSupport Resolve(string processId)
        {
            if (active == null || saving || active.processId != processId || active.sessionId != controller.Session.Id ||
                active.mode == SupportPolicyMode.Fixed || active.level != controller.Session.Level) return ProactiveSupport.Default;
            return adaptation;
        }
        public void BeginAttempt(string learnerId, string processId, string taskVersion, string tokenSchemaVersion,
            string tokenId, SceneToken token, ResearchSplit split = ResearchSplit.Training, bool synthetic = false)
        {
            if (journal == null || saving || active != null || journal.Error != null)
                throw new InvalidOperationException("Journal unavailable, saving, or attempt already active.");
            if (string.IsNullOrWhiteSpace(learnerId) || string.IsNullOrWhiteSpace(taskVersion) ||
                string.IsNullOrWhiteSpace(tokenSchemaVersion) || string.IsNullOrWhiteSpace(tokenId) ||
                !Enum.IsDefined(typeof(ResearchSplit), split) || !Enum.IsDefined(typeof(SupportPolicyMode), mode))
                throw new ArgumentException("Attempt identifiers and split required.");
            var state = controller.Session.Snapshot();
            if (new DependencyModel(state).Find(processId) == null) throw new ArgumentException("Unknown process.");
            policy.Validate();
            if (mode == SupportPolicyMode.HistoryAdaptive && syntheticPolicyOnly && !synthetic)
                throw new InvalidOperationException("Synthetic-only policy is not approved for human attempts.");
            if (split != ResearchSplit.Training && frozenTrainingHistory == null)
                throw new InvalidOperationException("Freeze training history before validation/test.");
            var history = split == ResearchSplit.Training
                ? journal.RecentTrainingHistory(learnerId, processId, taskVersion, controller.Session.Level,
                    synthetic, tokenSchemaVersion, policy.windowSize) : frozenTrainingHistory;
            adaptation = mode == SupportPolicyMode.HistoryAdaptive
                ? SupportLearning.Adapt(history, learnerId, processId, taskVersion,
                    controller.Session.Level, synthetic, policy, tokenSchemaVersion) : ProactiveSupport.Default;
            active = new SupportAttempt { attemptId = Guid.NewGuid().ToString("N"), learnerId = learnerId,
                processId = processId, sessionId = controller.Session.Id, taskVersion = taskVersion,
                tokenSchemaVersion = tokenSchemaVersion, beforeTokenId = tokenId, beforeToken = token,
                beforeState = state, revisionBefore = controller.Session.Revision, level = controller.Session.Level,
                recentOperations = controller.Session.History(),
                split = split, synthetic = synthetic, mode = mode,
                policyVersion = mode == SupportPolicyMode.Fixed ? "fixed-v1" : policy.version,
                policyConfiguration = JsonUtility.ToJson(policy),
                adoptionReportId = adoption?.reportId, adoptionReviewer = adoption?.reviewer,
                startedUtc = DateTime.UtcNow.ToString("O") };
            active.trialId = active.attemptId;
            var evidence = new List<string>();
            if (mode == SupportPolicyMode.HistoryAdaptive)
                foreach (var record in history)
                    if (record.split == ResearchSplit.Training && record.synthetic == synthetic &&
                        record.learnerId == learnerId && record.processId == processId && record.taskVersion == taskVersion &&
                        record.tokenSchemaVersion == tokenSchemaVersion &&
                        record.level == active.level && record.outcome != AttemptOutcome.Undetermined)
                        evidence.Add(record.attemptId);
            if (evidence.Count > policy.windowSize) evidence.RemoveRange(0, evidence.Count - policy.windowSize);
            active.historyEvidenceIds = evidence.ToArray();
            var pending = JsonUtility.FromJson<SupportAttempt>(JsonUtility.ToJson(active));
            pending.attemptId += "-begin";
            pending.afterTokenId = tokenId;
            pending.afterToken = token;
            pending.afterState = state;
            pending.outcomeSource = "incomplete-attempt-checkpoint";
            if (!journal.TryAppend(pending)) { active = null; throw new IOException("Could not enqueue attempt checkpoint."); }
            started = Time.realtimeSinceStartupAsDouble;
            exposures.Clear();
            exposureOverflow = false;
            Status = "試行中 / " + active.policyVersion + " / " + adaptation;
        }
        private void RecordSupport(string eventId, SupportDecision decision, bool shown, bool audioQueued)
        {
            if (active == null || saving || decision.sessionId != active.sessionId || decision.processId != active.processId ||
                decision.reason == "Duplicate event.") return;
            if (exposures.Count >= 256)
            { exposureOverflow = true; Status = "支援記録上限・結果は未判定として扱います"; return; }
            exposures.Add(new SupportExposure { eventId = eventId, knowledgeId = decision.knowledgeId,
                knowledgeVersion = decision.knowledgeVersion, knowledgeSource = decision.knowledgeSource,
                action = decision.action, text = decision.text, reason = decision.reason,
                elapsedSeconds = Time.realtimeSinceStartupAsDouble - started,
                subtitlePresented = shown, audioQueued = audioQueued });
        }
        public async Task<bool> EndAttemptAsync(AttemptOutcome outcome, string outcomeSource, string afterTokenId,
            SceneToken afterToken, int retries, int expertQuestions, bool expertIntervened = false)
        {
            if (active == null || saving || active.sessionId != controller.Session.Id)
                throw new InvalidOperationException("No matching active attempt, or save in progress.");
            bool invalidContext = exposureOverflow || active.level != controller.Session.Level;
            active.outcome = invalidContext ? AttemptOutcome.Undetermined : outcome;
            active.outcomeSource = invalidContext ? outcomeSource + ":incomplete-exposure-or-level-change" : outcomeSource;
            active.afterTokenId = afterTokenId;
            active.afterToken = afterToken;
            active.afterState = controller.Session.Snapshot();
            active.revisionAfter = controller.Session.Revision;
            active.durationSeconds = Time.realtimeSinceStartupAsDouble - started;
            active.endedUtc = DateTime.UtcNow.ToString("O");
            active.retries = retries;
            active.expertQuestions = expertQuestions;
            active.expertIntervened = expertIntervened;
            active.support = exposures.ToArray();
            if (!journal.TryAppend(active)) { Status = "保存拒否: " + (journal.Error ?? "容量・重複を確認"); return false; }
            saving = true;
            bool saved = await journal.FlushAsync();
            saving = false;
            Status = saved ? "結果保存済み（因果効果は未判定）" : "保存失敗: " + journal.Error;
            active = null;
            exposures.Clear();
            return saved;
        }
        public void AbandonAttempt()
        {
            if (saving) throw new InvalidOperationException("Save in progress.");
            active = null;
            exposures.Clear();
            Status = "試行中断・開始チェックポイントは未判定のまま保持";
        }
        public Task<bool> FlushHistoryAsync()
        {
            if (journal == null) throw new InvalidOperationException("Initialize journal first.");
            return journal.FlushAsync();
        }
        public async Task<bool> CloseAsync()
        {
            if (active != null || saving) throw new InvalidOperationException("Finish attempt before closing.");
            Detach();
            return journal == null || await journal.CloseAsync();
        }
        private void Detach()
        {
            if (!controller) return;
            controller.SupportEvaluated -= RecordSupport;
            controller.ResolveProactiveSupport = null;
        }
        private void OnDestroy()
        {
            Detach();
            if (journal != null) _ = journal.CloseAsync();
            // Shutdown cannot guarantee awaiting disk IO: owner must call EndAttemptAsync/CloseAsync first.
        }
    }
}
