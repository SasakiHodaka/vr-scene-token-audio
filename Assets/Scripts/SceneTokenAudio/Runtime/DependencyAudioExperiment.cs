using System;
using System.Collections.Generic;
using UnityEngine;

namespace SceneTokenAudio
{
    [Serializable]
    public sealed class RecipientAudioRoute
    {
        public string speakerId;
        public AudioSource audioSource;
    }

    // One component per local listener. AudioSource must be the local playback of that speaker.
    // This component owns volume exclusively; do not attach the legacy renderer to these sources.
    public sealed class DependencyAudioExperiment : MonoBehaviour
    {
        public string listenerId = "B";
        public string[] participants = { "A", "B", "C" };
        public RecipientMode mode = RecipientMode.Proposed;
        public RecipientAudioRoute[] routes = new RecipientAudioRoute[0];
        [Range(1f, 4f)] public float emphasisGain = 1.5f;
        public DependencyModel Model { get; private set; }
        public HashSet<string> LatestRecipients { get; private set; } = new HashSet<string>();
        public double LatestSelectionMs { get; private set; }
        private readonly Dictionary<string, DependencySceneToken> active = new Dictionary<string, DependencySceneToken>();
        private readonly Dictionary<AudioSource, float> original = new Dictionary<AudioSource, float>();

        private void Awake() => Model = DependencyModel.DroneAssembly();

        public void Submit(DependencySceneToken token)
        {
            if (Model == null) Model = DependencyModel.DroneAssembly();
            // Validate before modifying the shared state; reject stale transition labels.
            RecipientSelector.Select(token, Model, mode, participants);
            var process = Model.Find(token.targetProcessId);
            if (token.hasStateChange && process.state != token.before)
                throw new ArgumentException("Transition before-state does not match current process state.");
            Restore();
            if (token.hasStateChange) process.state = token.after;
            active[token.utteranceId] = token;
            Reevaluate();
        }

        public void SetProcessState(string processId, ProcessState state)
        {
            if (!Enum.IsDefined(typeof(ProcessState), state)) throw new ArgumentException("Invalid state.");
            var process = Model.Find(processId) ?? throw new ArgumentException("Unknown process.");
            process.state = state;
            Reevaluate();
        }

        public void Assign(string processId, string assignee)
        {
            if (Array.IndexOf(participants, assignee) < 0) throw new ArgumentException("Unknown participant.");
            var process = Model.Find(processId) ?? throw new ArgumentException("Unknown process.");
            process.assignee = assignee;
            Reevaluate();
        }

        private void Update() { if (active.Count > 0) Reevaluate(); }

        public void Reevaluate()
        {
            Restore();
            if (!isActiveAndEnabled) return;
            LatestRecipients.Clear();
            long start = System.Diagnostics.Stopwatch.GetTimestamp();
            foreach (var token in active.Values)
            {
                var recipients = RecipientSelector.Select(token, Model, mode, participants);
                LatestRecipients.UnionWith(recipients);
                if (!recipients.Contains(listenerId)) continue;
                foreach (var route in routes)
                {
                    if (route == null || route.speakerId != token.speakerId || !route.audioSource) continue;
                    if (!original.ContainsKey(route.audioSource)) original.Add(route.audioSource, route.audioSource.volume);
                    route.audioSource.volume = Mathf.Clamp01(original[route.audioSource] * emphasisGain);
                }
            }
            LatestSelectionMs = (System.Diagnostics.Stopwatch.GetTimestamp() - start) * 1000d / System.Diagnostics.Stopwatch.Frequency;
        }

        public void EndUtterance(string utteranceId) { active.Remove(utteranceId); Reevaluate(); }
        public void EndUtterance() { active.Clear(); LatestRecipients.Clear(); Restore(); }
        private void Restore()
        {
            foreach (var pair in original) if (pair.Key) pair.Key.volume = pair.Value;
            original.Clear();
        }
        private void OnDisable() => EndUtterance();
    }
}
