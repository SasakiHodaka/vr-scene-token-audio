using System;
using UnityEngine;

namespace SceneTokenAudio
{
    // One per local speaker/listener route. Do not share its renderer with another controller.
    public sealed class SemanticSpatialAudio : MonoBehaviour
    {
        public SceneStateCollector source;
        public string listenerId = "B";
        public SemanticSpatialMode mode = SemanticSpatialMode.SemanticClarity;
        public SemanticAudioContext Context { get; private set; }
        public SemanticSpatialDecision LatestDecision { get; private set; }
        public string LastError { get; private set; }
        private float restoredOcclusion;
        private double restoredUntil;

        public void ClearRestored()
        {
            Context = null;
            restoredUntil = 0;
        }

        // Called only after the file bridge verifies source hash, session, route and order.
        public void ApplyRestored(SemanticAudioFrame frame, double replayTime)
        {
            ClearRestored();
            if (frame == null || !source || frame.speakerId != source.sourceId || frame.listenerId != listenerId ||
                !frame.known || !frame.occlusionKnown || replayTime < frame.at || replayTime >= frame.validUntil)
                return;
            double now = Time.realtimeSinceStartupAsDouble;
            restoredOcclusion = frame.occlusion;
            restoredUntil = now + frame.validUntil - replayTime;
            if (!frame.speaking) return;
            Context = new SemanticAudioContext {
                utteranceId = frame.utteranceId, speakerId = frame.speakerId, listenerId = frame.listenerId,
                processId = frame.processId, evidenceId = frame.evidenceId, relevant = frame.relevant,
                observedAt = now - (replayTime - frame.at), validUntil = restoredUntil
            };
        }

        // Caller supplies the current model, already updated to the observed state.
        // No state transition is committed here; this adapter only renders a decision.
        public void Submit(DependencySceneToken token, DependencyModel model, string[] participants,
            string evidenceId, double observedAt, double validUntil)
        {
            if (!source || token == null || token.speakerId != source.sourceId ||
                string.IsNullOrWhiteSpace(evidenceId) || string.IsNullOrWhiteSpace(listenerId) ||
                participants == null || Array.IndexOf(participants, listenerId) < 0 ||
                double.IsNaN(observedAt) || double.IsInfinity(observedAt) ||
                double.IsNaN(validUntil) || double.IsInfinity(validUntil) || validUntil <= observedAt)
                throw new ArgumentException("Invalid route, evidence, participants or validity interval.");
            var recipients = RecipientSelector.Select(token, model, RecipientMode.Proposed, participants);
            Context = new SemanticAudioContext {
                utteranceId = token.utteranceId, speakerId = token.speakerId, listenerId = listenerId,
                processId = token.targetProcessId, evidenceId = evidenceId, relevant = recipients.Contains(listenerId),
                observedAt = observedAt, validUntil = validUntil
            };
            restoredUntil = 0;
        }

        public void EndUtterance(string utteranceId)
        {
            if (Context != null && Context.utteranceId == utteranceId) Context = null;
        }

        private void Update() => Tick();

        public bool Tick()
        {
            if (!isActiveAndEnabled) return false;
            if (!source || !source.rendererAdapter || !source.audioSource ||
                source.rendererAdapter.audioSource != source.audioSource ||
                source.audioSource.spatialBlend != 1f || !source.TryCollect(out var state))
            {
                LastError = "Assign a matching collector/renderer and a fully 3D AudioSource.";
                if (source && source.rendererAdapter) source.rendererAdapter.Restore();
                return false;
            }
            float occlusion = Time.realtimeSinceStartupAsDouble < restoredUntil ? restoredOcclusion : state.occlusion;
            LatestDecision = SemanticSpatialPolicy.Evaluate(occlusion, source.sourceId, listenerId,
                Context, Time.realtimeSinceStartupAsDouble, mode);
            bool applied = source.rendererAdapter.Apply(LatestDecision.audio);
            LastError = applied ? null : "Renderer could not acquire the audio route.";
            return applied;
        }

        private void OnDisable()
        {
            Context = null;
            restoredUntil = 0;
            if (source && source.rendererAdapter) source.rendererAdapter.Restore();
        }
    }
}
