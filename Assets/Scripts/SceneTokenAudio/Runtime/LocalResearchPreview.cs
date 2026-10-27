using System;
using System.Collections.Generic;
using UnityEngine;

namespace SceneTokenAudio
{
    // Desktop-only sampled replay preview. No network, microphone or participant task.
    public sealed class LocalResearchPreview : MonoBehaviour
    {
        public WarningReplayDataset warningData;
        public RecipientReplayDataset recipientData;
        public Transform participantMarker;
        public AudioSource warningAudio;
        public bool predictive = true;
        public bool enableTestTone;
        public int SampleIndex { get; private set; }
        public int RecipientCaseIndex { get; private set; }
        public EmergencyWarningToken LatestDecision { get; private set; }
        private AudioClip testTone;
        private bool playing;
        private double nextStep;
        private Vector2 scroll;

        private void Start()
        {
            if (warningData == null || warningData.samples == null || warningData.samples.Length == 0) return;
            // A synthetic cue, not speech or a validated alert sound.
            const int rate = 24000;
            var samples = new float[rate / 5];
            for (int i = 0; i < samples.Length; i++)
                samples[i] = 0.15f * Mathf.Sin(2 * Mathf.PI * 880 * i / rate) * Mathf.Sin(Mathf.PI * i / samples.Length);
            testTone = AudioClip.Create("Synthetic warning cue", samples.Length, 1, rate, false);
            testTone.SetData(samples, 0);
            ShowSample(0);
        }

        public void ShowSample(int index)
        {
            if (warningData == null || warningData.samples == null || index < 0 || index >= warningData.samples.Length)
                throw new ArgumentOutOfRangeException(nameof(index));
            SampleIndex = index;
            var sample = warningData.samples[index];
            LatestDecision = EmergencyWarningPolicy.Evaluate(sample.eventId, "rotor-01", sample.receiverId,
                sample.operationActive, sample.position, sample.velocity, warningData.radiusMetres,
                predictive ? warningData.horizonSeconds : 0, sample.timeSeconds, warningData.warningBudgetSeconds);
            if (participantMarker) participantMarker.localPosition = sample.position;
            if (warningAudio)
            {
                warningAudio.Stop();
                if (enableTestTone && testTone && LatestDecision != null) warningAudio.PlayOneShot(testTone);
            }
        }

        private void Update()
        {
            if (!playing || Time.unscaledTimeAsDouble < nextStep) return;
            nextStep = Time.unscaledTimeAsDouble + 1;
            if (SampleIndex + 1 >= warningData.samples.Length) { playing = false; return; }
            ShowSample(SampleIndex + 1);
        }

        private void OnGUI()
        {
            if (warningData?.samples == null || warningData.samples.Length == 0 || recipientData?.cases == null) return;
            GUILayout.BeginArea(new Rect(12, 12, Mathf.Min(640, Screen.width - 24), Screen.height - 24), GUI.skin.box);
            scroll = GUILayout.BeginScrollView(scroll);
            GUILayout.Label("Scene Token: local research preview");
            GUILayout.Label("Synthetic sampled replay / desktop controls / no Photon or AI");
            bool nextPredictive = GUILayout.Toggle(predictive, "Predictive direct warning (off = reactive only)");
            bool nextTone = GUILayout.Toggle(enableTestTone, "Play synthetic test cue on sample selection");
            if (nextPredictive != predictive || nextTone != enableTestTone)
            { predictive = nextPredictive; enableTestTone = nextTone; ShowSample(SampleIndex); }
            GUILayout.BeginHorizontal();
            if (GUILayout.Button("Previous sample")) { playing = false; ShowSample(Math.Max(0, SampleIndex - 1)); }
            if (GUILayout.Button("Next sample")) { playing = false; ShowSample((SampleIndex + 1) % warningData.samples.Length); }
            if (GUILayout.Button(playing ? "Pause" : "Auto step (1s)"))
            { playing = !playing; nextStep = Time.unscaledTimeAsDouble + 1; }
            GUILayout.EndHorizontal();
            var sample = warningData.samples[SampleIndex];
            GUILayout.Label($"Sample {SampleIndex + 1}/{warningData.samples.Length}: {sample.scenarioId} / {sample.receiverId}");
            GUILayout.Label($"Recorded t={sample.timeSeconds:F2}s / rotor active={sample.operationActive}");
            GUILayout.Label($"Position={sample.position} / velocity={sample.velocity} m/s");
            GUILayout.Label("Independent required label: " + (predictive ? sample.requiredPredictive : sample.requiredReactive));
            GUILayout.Label("Decision: " + (LatestDecision == null ? "None" : LatestDecision.stage.ToString()));
            if (LatestDecision != null)
                GUILayout.Label($"Predicted entry in {LatestDecision.predictedEntryInSeconds:F2}s / deadline {LatestDecision.deadlineAtSeconds:F2}s");
            GUILayout.Space(16);
            GUILayout.Label("Legacy recipient emphasis selection (five methods)");
            GUILayout.BeginHorizontal();
            if (GUILayout.Button("Previous case")) RecipientCaseIndex = Math.Max(0, RecipientCaseIndex - 1);
            if (GUILayout.Button("Next case")) RecipientCaseIndex = (RecipientCaseIndex + 1) % recipientData.cases.Length;
            GUILayout.EndHorizontal();
            var entry = recipientData.cases[RecipientCaseIndex];
            GUILayout.Label(entry.scenarioId + " / speaker=" + entry.token.speakerId + " / target=" + entry.token.targetProcessId);
            GUILayout.Label("Independent required: " + string.Join(", ", entry.requiredRecipients));
            foreach (RecipientMode mode in Enum.GetValues(typeof(RecipientMode)))
            {
                var selected = new List<string>(RecipientSelector.Select(entry.token,
                    new DependencyModel(entry.processes), mode, recipientData.participants));
                selected.Sort(StringComparer.Ordinal);
                GUILayout.Label(mode + ": " + (selected.Count == 0 ? "(none)" : string.Join(", ", selected)));
            }
            GUILayout.Label("Auto stepping displays recorded samples, not a physics simulation. Cue onset is not measured.");
            GUILayout.EndScrollView();
            GUILayout.EndArea();
        }

        private void OnDisable() { playing = false; if (warningAudio) warningAudio.Stop(); }
        private void OnDestroy() { if (testTone) Destroy(testTone); }
    }
}
