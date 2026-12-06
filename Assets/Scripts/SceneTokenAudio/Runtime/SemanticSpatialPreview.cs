using UnityEngine;

namespace SceneTokenAudio
{
    public sealed class SemanticSpatialPreview : MonoBehaviour
    {
        public SemanticSpatialAudio route;
        public SceneTokenAudioReplay tokenReplay;
        [Tooltip("Assign a consented speech recording. No synthetic speech or microphone capture is generated.")]
        public AudioClip speechClip;
        private string status = "No task evidence submitted";
        private void OnGUI()
        {
            if (!route || !route.source || !route.source.audioSource) return;
            GUILayout.BeginArea(new Rect(12, 12, 620, 390), GUI.skin.box);
            GUILayout.Label("Semantic spatial audio: local labelled demonstration");
            GUILayout.Label("Assign speechClip in Inspector. Position and distance rolloff stay unchanged.");
            GUILayout.Label("Listener B: wiring / speaker A: motors completion; manual evidence, not ASR.");
            foreach (SemanticSpatialMode mode in System.Enum.GetValues(typeof(SemanticSpatialMode)))
                if (GUILayout.Button(mode.ToString())) route.mode = mode;
            if (tokenReplay)
            {
                GUILayout.Label("Python Token -> restored views -> Unity / " + tokenReplay.LastError);
                GUILayout.Label($"Load {tokenReplay.LoadMs:F3} ms / apply {tokenReplay.LastApplyMs:F3} ms");
                GUILayout.BeginHorizontal();
                foreach (int time in new[] { 0, 1, 2, 3, 4, 6 })
                    if (GUILayout.Button("t=" + time)) { tokenReplay.autoReplay = false; tokenReplay.ApplyAt(time); }
                GUILayout.EndHorizontal();
            }
            if (!tokenReplay && GUILayout.Button("Submit motors completion (10 seconds)"))
            {
                var model = DependencyModel.DroneAssembly(); model.Find("motors").state = ProcessState.Completed;
                double now = Time.realtimeSinceStartupAsDouble;
                route.Submit(new DependencySceneToken { utteranceId = "preview-u1", speakerId = "A",
                    targetProcessId = "motors", hasStateChange = true, before = ProcessState.Pending,
                    after = ProcessState.Completed }, model, new[] { "A", "B", "C" }, "manual-preview-completion", now, now + 10);
                status = "Manual evidence submitted (expires after 10 seconds)";
            }
            if (!tokenReplay && GUILayout.Button("End utterance")) { route.EndUtterance("preview-u1"); status = "Evidence cleared"; }
            var audio = route.source.audioSource;
            if (GUILayout.Button(audio.isPlaying ? "Stop recording" : "Play assigned recording") && (audio.isPlaying || speechClip))
            { if (audio.isPlaying) audio.Stop(); else { audio.clip = speechClip; audio.Play(); } }
            GUILayout.Label(status);
            GUILayout.Label("Mode: " + route.mode + " / " + route.LatestDecision.reason);
            GUILayout.Label($"Local volume: {audio.volume:F3} / cutoff: {route.source.rendererAdapter.AppliedLowPassHz:F0} Hz");
            if (route.LastError != null) GUILayout.Label(route.LastError);
            GUILayout.EndArea();
        }
    }
}
