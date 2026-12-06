using System;

namespace SceneTokenAudio
{
    public enum SemanticSpatialMode { SpatialOnly, UniformClarity, SemanticClarity }

    // Application-layer metadata; never a replacement for the speech waveform.
    [Serializable]
    public sealed class SemanticAudioContext
    {
        public string utteranceId, speakerId, listenerId, processId, evidenceId;
        public bool relevant;
        public double observedAt, validUntil;
    }

    public struct SemanticSpatialDecision
    {
        public AudioControlParameters audio;
        public bool contextUsed;
        public string reason;
    }

    public static class SemanticSpatialPolicy
    {
        public static SemanticSpatialDecision Evaluate(float occlusion, string speaker, string listener,
            SemanticAudioContext context, double now, SemanticSpatialMode mode)
        {
            if (!Enum.IsDefined(typeof(SemanticSpatialMode), mode) || double.IsNaN(now) || double.IsInfinity(now))
                throw new ArgumentException("Invalid mode or local monotonic time.");
            bool usable = context != null && !string.IsNullOrWhiteSpace(context.evidenceId) &&
                !string.IsNullOrWhiteSpace(context.utteranceId) && !string.IsNullOrWhiteSpace(context.processId) &&
                !string.IsNullOrWhiteSpace(speaker) && !string.IsNullOrWhiteSpace(listener) && speaker != listener &&
                context.speakerId == speaker && context.listenerId == listener &&
                !double.IsInfinity(context.observedAt) && !double.IsInfinity(context.validUntil) &&
                context.observedAt <= now && now < context.validUntil;
            bool semantic = mode == SemanticSpatialMode.SemanticClarity && usable && context.relevant;
            bool clear = mode == SemanticSpatialMode.UniformClarity || semantic;
            return new SemanticSpatialDecision {
                audio = AudioPolicyMath.Render(occlusion, clear ? 0.75f : 0f),
                contextUsed = mode == SemanticSpatialMode.SemanticClarity && usable,
                reason = mode == SemanticSpatialMode.UniformClarity ? "uniform-clarity" :
                    mode == SemanticSpatialMode.SpatialOnly ? "spatial-only" :
                    !usable ? "missing-expired-or-mismatched-context" :
                    semantic ? "task-relevant-with-evidence" : "not-selected-normal-spatial-audio"
            };
        }
    }
}
