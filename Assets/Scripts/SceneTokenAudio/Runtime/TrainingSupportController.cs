using System;
using UnityEngine;

namespace SceneTokenAudio
{
    [Serializable] public sealed class KnowledgeAudio
    {
        public string knowledgeId;
        public AudioClip clip;
    }
    [Serializable] public sealed class SupportKnowledgeFile
    {
        public SupportKnowledge[] entries = Array.Empty<SupportKnowledge>();
    }
    // Explicit callbacks only: no scene scan, network call or inference in Update.
    public sealed class TrainingSupportController : MonoBehaviour
    {
        public SupportKnowledge[] knowledge = Array.Empty<SupportKnowledge>();
        public TextAsset knowledgeJson;
        public KnowledgeAudio[] recordings = Array.Empty<KnowledgeAudio>();
        public BoundedHintPlayback playback;
        public bool showDesktopMonitor;
        public double hintLifetimeSeconds = 8;
        public TrainingSession Session { get; private set; }
        public SupportDecision Latest { get; private set; }
        public string Subtitle { get; private set; } = "";
        public string AudioStatus { get; private set; } = "未提示";
        private double subtitleDeadline;
        private Vector2 scroll;
        public event Action<SupportDecision> Presented;
        public event Action<string, SupportDecision, bool, bool> SupportEvaluated;
        public Func<string, ProactiveSupport> ResolveProactiveSupport;

        private void Awake()
        {
            if (knowledgeJson)
                knowledge = JsonUtility.FromJson<SupportKnowledgeFile>(knowledgeJson.text)?.entries
                    ?? Array.Empty<SupportKnowledge>();
            StartSession(DependencyModel.DroneAssembly().Processes);
        }
        public void StartSession(WorkProcess[] processes)
        {
            var next = new TrainingSession(Guid.NewGuid().ToString("N"), processes);
            if (playback) playback.CancelAll();
            Session = next;
            Invalidate();
        }
        private void Invalidate()
        {
            if (playback) playback.CancelAll();
            Latest = null;
            Subtitle = "";
            AudioStatus = "未提示";
        }
        public bool ApplyTransition(string eventId, string processId, ProcessState before, ProcessState after)
        {
            bool changed = Session.Transition(eventId, processId, before, after);
            if (changed) Invalidate();
            return changed;
        }
        public void SetLevel(int level)
        {
            int before = Session.Revision;
            Session.SetLevel(level);
            if (Session.Revision != before) Invalidate();
        }
        public SupportDecision RequestSupport(string eventId, string processId, string questionKey, bool struggling)
        {
            var decision = Session.Decide(eventId, processId, questionKey, struggling, knowledge,
                ResolveProactiveSupport?.Invoke(processId) ?? ProactiveSupport.Default);
            bool shown = Present(decision);
            SupportEvaluated?.Invoke(eventId, decision, shown, shown && AudioStatus == "音声待機");
            return decision;
        }
        // ASR/image adapters supply a category, never executable instructions or invented knowledge.
        // Call on main thread after awaiting AsyncObservationGate; stale results are rejected.
        public bool ApplyRecognizedQuestion(string sessionId, int revision, string eventId,
            string processId, string questionKey)
        {
            if (!isActiveAndEnabled || sessionId != Session.Id || revision != Session.Revision ||
                string.IsNullOrWhiteSpace(questionKey)) return false;
            RequestSupport(eventId, processId, questionKey, false);
            return true;
        }
        private bool Present(SupportDecision decision)
        {
            if (!isActiveAndEnabled || decision == null || decision.sessionId != Session.Id ||
                decision.revision != Session.Revision || double.IsNaN(hintLifetimeSeconds) ||
                double.IsInfinity(hintLifetimeSeconds) || hintLifetimeSeconds <= 0) return false;
            // Only locally validated decisions reach presentation.
            if (decision.action == SupportAction.Observe) return false;
            Latest = decision;
            Subtitle = decision.text;
            subtitleDeadline = Time.realtimeSinceStartupAsDouble + hintLifetimeSeconds;
            AudioStatus = "字幕のみ（対応する録音なし）";
            if (playback)
            {
                // One active hint; replace older suggestions without building a speech backlog.
                playback.CancelAll();
                // Playback's revision is local to its lifetime; session revision is validated above.
                foreach (var entry in recordings)
                    if (entry != null && entry.knowledgeId == decision.knowledgeId && entry.clip)
                    {
                        AudioStatus = playback.Enqueue(Guid.NewGuid().ToString("N"), entry.clip, 0,
                            hintLifetimeSeconds) ? "音声待機" : "音声拒否・字幕を確認";
                        break;
                    }
            }
            Presented?.Invoke(decision);
            return true;
        }
        private void Update()
        {
            if (Subtitle.Length > 0 && Time.realtimeSinceStartupAsDouble >= subtitleDeadline)
            { Subtitle = ""; Latest = null; }
        }
        private void OnDisable() => Invalidate();
        private void OnGUI()
        {
            if (!showDesktopMonitor || Session == null) return;
            GUILayout.BeginArea(new Rect(12, 12, Mathf.Min(720, Screen.width - 24), Screen.height - 24), GUI.skin.box);
            scroll = GUILayout.BeginScrollView(scroll);
            GUILayout.Label("ドローン組立支援 / ローカルモニター（ネットワーク未接続）");
            GUILayout.Label("習熟度 " + Session.Level + " / 状態版 " + Session.Revision);
            GUILayout.BeginHorizontal();
            for (int i = 1; i <= 3; i++) if (GUILayout.Button("レベル " + i)) SetLevel(i);
            GUILayout.EndHorizontal();
            foreach (var process in Session.Snapshot())
            {
                GUILayout.Label(string.Join(" + ", process.prerequisites) + " → " + process.id +
                    " [" + process.state + "] / " + process.assignee);
                if (GUILayout.Button(process.id + " の次の操作を質問"))
                    RequestSupport(Guid.NewGuid().ToString("N"), process.id, "next", false);
            }
            GUILayout.Label("支援: " + Subtitle);
            GUILayout.Label(AudioStatus);
            if (Latest != null) GUILayout.Label("根拠: " + Latest.reason);
            GUILayout.Label("直近の履歴（最大64件、永続保存ではありません）");
            foreach (var item in Session.History())
                GUILayout.Label(item.revision + " / " + item.processId + " / " + item.kind + " / " + item.text);
            GUILayout.EndScrollView();
            GUILayout.EndArea();
        }
    }
}
