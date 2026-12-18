using System;
using System.Diagnostics;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.XR;
using SceneTokenAudio.Research;

public sealed class SceneTokenExperimentWindow : EditorWindow
{
    const string CaptureScene = "Assets/Training/Scene/Drone Training Capture.unity";
    const string Prefix = "SceneToken.Experiment.";
    static readonly SceneTokenCaptureAdapter.TrialCondition[] TrialConditions =
    {
        SceneTokenCaptureAdapter.TrialCondition.None,
        SceneTokenCaptureAdapter.TrialCondition.Baseline,
        SceneTokenCaptureAdapter.TrialCondition.Proposed
    };
    static readonly string[] Conditions = { "支援なし", "提案手法", "Scene Tokenなし（映像・音声）" };
    // Keep the saved condition IDs used by existing sessions.
    static readonly int[] ConditionIds = { 0, 2, 1 };

    [Serializable] sealed class Results
    {
        public double seconds;
        public int observations, tokens, utterances, supports, pose, operation, process, speech, relation;
        public int transcripts, attachment_events;
    }

    Process session, job;
    string jobName, message, secret;
    bool openedCoach, settings, failing;
    Vector2 scroll;
    readonly List<XRDisplaySubsystem> xrDisplays = new List<XRDisplaySubsystem>();
    string[] microphones = Array.Empty<string>();
    double nextDeviceRefresh, nextTick;
    string Root => EditorPrefs.GetString(Prefix + "Root",
        Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), "vr-scene-token-audio"));
    string Log => SessionState.GetString(Prefix + "Log", "");
    int Condition => SessionState.GetInt(Prefix + "Condition", 0);
    string RecognitionPreference => SceneTokenCaptureAdapter.RecognitionPreference(TrialConditions[Condition]);
    bool LiveRecognition => EditorPrefs.GetBool(RecognitionPreference, Condition != 0);
    bool EventDriven => EditorPrefs.GetBool(Prefix + "EventDriven", false);
    string WorkerMode => Condition == 2
        ? (EditorPrefs.GetBool(Prefix + "ExpertApproval", false) ? "pair" : "solo-auto")
        : "solo-manual";
    string CoachUrl => "http://127.0.0.1:8765/" + (Condition == 1 ? "baseline" : "coach");
    bool ScenePlay => SessionState.GetBool(Prefix + "ScenePlay", false);
    bool Pending => SessionState.GetBool(Prefix + "Pending", false);
    SceneTokenCaptureAdapter Adapter => EditorApplication.isPlaying
        ? UnityEngine.Object.FindFirstObjectByType<SceneTokenCaptureAdapter>() : null;

    [MenuItem("Scene Token/実験管理", false, 0)]
    public static void Open()
    {
        var window = GetWindow<SceneTokenExperimentWindow>("Scene Token 実験管理");
        window.minSize = new Vector2(380, 340);
    }
    [InitializeOnLoadMethod]
    static void RestorePendingWindow()
    {
        EditorApplication.playModeStateChanged -= PrepareScenePlay;
        EditorApplication.playModeStateChanged += PrepareScenePlay;
        if (SessionState.GetBool(Prefix + "Pending", false))
            EditorApplication.delayCall += Open;
    }

    static void PrepareScenePlay(PlayModeStateChange state)
    {
        if (state != PlayModeStateChange.ExitingEditMode) return;
        if (SessionState.GetBool(Prefix + "Pending", false)) return;
        var name = EditorSceneManager.GetActiveScene().name;
        bool education = name == "Drone Education";
        bool assessment = name == "Drone Assessment";
        if (!education && !assessment && name != "Drone Training Capture") return;
        SessionState.SetBool(Prefix + "ScenePlay", education || assessment);
        int selected = EditorPrefs.GetInt("SceneToken.DroneTraining.TrialCondition");
        SessionState.SetInt(Prefix + "Condition", education ? 2 : assessment ? 0 :
            selected == (int)SceneTokenCaptureAdapter.TrialCondition.Proposed ? 2 :
            selected == (int)SceneTokenCaptureAdapter.TrialCondition.Baseline ? 1 : 0);

        SessionState.SetString(Prefix + "Log", "");
        SessionState.SetString(Prefix + "Requested", DateTimeOffset.UtcNow.ToString("O"));
        SessionState.SetBool(Prefix + "Pending", true);
    }
    void OnEnable()
    {
        EditorApplication.update -= Tick;
        EditorApplication.update += Tick;
    }
    void OnDisable() => EditorApplication.update -= Tick;

    void OnGUI()
    {
        scroll = EditorGUILayout.BeginScrollView(scroll);
        EditorGUILayout.LabelField("Scene Token 実験システム", EditorStyles.boldLabel);
        var adapter = Adapter;
        DrawXrStatus(adapter);
        DrawMicrophone(adapter);
        EditorGUILayout.LabelField("収録", adapter && adapter.CaptureActive ? "収録中" : "停止");
        if (adapter && adapter.CaptureActive)
            EditorGUILayout.LabelField("終了", adapter.AutomaticFinishReady ? "登録した終端工程で自動保存" : "終端工程の確定前・手動終了可");
        EditorGUILayout.LabelField("生成・支援ワーカー", session != null && !session.HasExited ? "起動中" : "停止");
        EditorGUILayout.LabelField("熟練者画面", openedCoach ? "ローカル画面を開きました" : "待機");
        EditorGUILayout.LabelField("AI", string.IsNullOrEmpty(EditorPrefs.GetString(Prefix + "Model")) ? "ルールベース" : "実モデル設定あり・応答未確認");
        using (new EditorGUI.DisabledScope(EditorApplication.isPlayingOrWillChangePlaymode || job != null))
        {
            SessionState.SetInt(Prefix + "Condition", EditorGUILayout.IntPopup("実験条件", Condition, Conditions, ConditionIds));

            if (Condition == 2 && !File.Exists(Path.Combine(Application.dataPath, "..", SceneTokenCaptureAdapter.CatalogFileName)))
                EditorGUILayout.HelpBox(
                    "作業対応表が未登録です。支援なしで一工程を収録し、scene-scope.json を使って工程・部品・取付先を照合してください。",
                    MessageType.Warning);
            if (GUILayout.Button("実験開始", GUILayout.Height(34))) StartTrial();
        }
        if (adapter && adapter.CaptureActive)
        {
            using (new EditorGUI.DisabledScope(adapter.IsFinishing))
            {
                if (adapter.UsesAutomaticAudio && GUILayout.Button(adapter.MicrophoneRunning ? "マイクをミュート" :
                        adapter.AudioMuted ? "ミュートを解除" : "マイクを再起動"))
                    adapter.ToggleMicrophone();
                if (GUILayout.Button("実験終了・保存", GUILayout.Height(30))) adapter.EndManagedCapture();
            }
        }
        if (openedCoach && session != null)
        {
            if (GUILayout.Button("熟練者画面を開く"))
                Application.OpenURL(CoachUrl);
            if (!string.IsNullOrEmpty(secret) && GUILayout.Button("パスワードをコピー（利用者名 viewer）"))
                EditorGUIUtility.systemCopyBuffer = secret;
        }
        if (!string.IsNullOrEmpty(message))
            EditorGUILayout.HelpBox(message, failing ? MessageType.Error : MessageType.Info);
        DrawResults();
        settings = EditorGUILayout.Foldout(settings, "詳細設定");
        if (settings)
        {
            EditorPrefs.SetString(Prefix + "Root", EditorGUILayout.TextField("研究コード", Root));
            EditorPrefs.SetString(Prefix + "Python", EditorGUILayout.TextField("Python", EditorPrefs.GetString(Prefix + "Python", "python")));
            EditorPrefs.SetBool(RecognitionPreference, EditorGUILayout.Toggle("収録中のWindows速報", LiveRecognition));
            EditorPrefs.SetBool(Prefix + "Whisper", EditorGUILayout.Toggle("収録後のWhisper", EditorPrefs.GetBool(Prefix + "Whisper", true)));
            EditorPrefs.SetBool(Prefix + "EventDriven", EditorGUILayout.Toggle("????????????", EventDriven));
            EditorPrefs.SetBool(Prefix + "ExpertApproval", EditorGUILayout.Toggle("?????????",
                EditorPrefs.GetBool(Prefix + "ExpertApproval", false)));
            EditorPrefs.SetString(Prefix + "LearnerId", EditorGUILayout.TextField("???ID????",
                EditorPrefs.GetString(Prefix + "LearnerId")));
            EditorPrefs.SetString(Prefix + "LearnedPolicy", EditorGUILayout.TextField("??????JSON",
                EditorPrefs.GetString(Prefix + "LearnedPolicy")));
            EditorPrefs.SetString(Prefix + "ModelUrl", EditorGUILayout.TextField("モデルURL", EditorPrefs.GetString(Prefix + "ModelUrl")));
            EditorPrefs.SetString(Prefix + "Model", EditorGUILayout.TextField("モデル名", EditorPrefs.GetString(Prefix + "Model")));
            if (GUILayout.Button("日本語認識器を確認") && job == null) LaunchJob("check-asr");
        }
        EditorGUILayout.EndScrollView();
    }

    void DrawMicrophone(SceneTokenCaptureAdapter adapter)
    {
        if (adapter && adapter.CaptureActive)
        {
            EditorGUILayout.LabelField("入力マイク", adapter.ActiveMicrophone ?? "未作動");
            EditorGUILayout.LabelField("音声", adapter.AudioStatus);
            if (adapter.UsesAutomaticAudio)
            {
                var meter = EditorGUILayout.GetControlRect();
                float db = 20 * Mathf.Log10(Mathf.Max(.001f, adapter.InputLevel));
                EditorGUI.ProgressBar(meter, Mathf.InverseLerp(-60, 0, db),
                    adapter.MicrophoneRunning ? $"入力レベル {db:F0} dBFS" : "入力停止");
                EditorGUILayout.LabelField("保存済みの発話", adapter.SavedUtterances.ToString());
                EditorGUILayout.LabelField("文字起こし", adapter.RecognitionEnabled
                    ? $"{adapter.ImportedTranscripts} 件取り込み済み" : "設定で無効");
                if (!string.IsNullOrEmpty(adapter.MicrophoneError))
                    EditorGUILayout.HelpBox(adapter.MicrophoneError, MessageType.Warning);
                if (!string.IsNullOrEmpty(adapter.LastError))
                    EditorGUILayout.HelpBox(adapter.LastError, MessageType.Warning);
            }
            return;
        }

        if (!settings) return;
        if (EditorApplication.timeSinceStartup >= nextDeviceRefresh)
        {
            microphones = Microphone.devices;
            nextDeviceRefresh = EditorApplication.timeSinceStartup + 1;
        }
        string preference = EditorPrefs.GetString(Prefix + "Microphone", "");
        var deviceNames = new[] { "自動選択（Quest優先）" }.Concat(microphones).ToList();
        int selected = Array.IndexOf(microphones, preference) + 1;
        if (selected == 0 && !string.IsNullOrEmpty(preference))
        {
            selected = deviceNames.Count;
            deviceNames.Add(preference + "（未接続）");
        }
        using (new EditorGUI.DisabledScope(EditorApplication.isPlayingOrWillChangePlaymode))
        {
            int choice = EditorGUILayout.Popup("入力マイク", selected, deviceNames.ToArray());
            if (choice != selected)
                EditorPrefs.SetString(Prefix + "Microphone", choice == 0 ? "" : microphones[choice - 1]);
        }
        if (microphones.Length == 0)
            EditorGUILayout.HelpBox("入力マイクがありません。Quest LinkとWindowsのマイク設定を確認してください。", MessageType.Warning);
    }

    void DrawXrStatus(SceneTokenCaptureAdapter adapter)
    {
        if (!EditorApplication.isPlaying)
        {
            EditorGUILayout.LabelField("Quest / XR", "Quest Link のホームを表示してから実験開始");
            return;
        }

        SubsystemManager.GetSubsystems(xrDisplays);
        var display = xrDisplays.Find(candidate => candidate.running);
        bool displayRunning = display != null;
        var headset = InputDevices.GetDeviceAtXRNode(XRNode.Head);
        if (!headset.isValid) headset = InputDevices.GetDeviceAtXRNode(XRNode.CenterEye);
        var camera = Camera.main;
        bool stereoCamera = camera && camera.isActiveAndEnabled &&
            camera.stereoTargetEye == StereoTargetEyeMask.Both && !camera.targetTexture;

        EditorGUILayout.LabelField("Quest / XR", displayRunning ? "XR display running" : "XR display stopped");
        if (displayRunning)
        {
            string refreshBudget = display.TryGetDisplayRefreshRate(out float refreshRate) && refreshRate > 0
                ? $"{refreshRate:F1} Hz / {1000f / refreshRate:F2} ms"
                : "取得できません";
            EditorGUILayout.LabelField("XR 表示周期", refreshBudget);
        }
        EditorGUILayout.LabelField("Headset tracking", TrackingStatus(headset));
        EditorGUILayout.LabelField("Controller tracking",
            $"L: {TrackingStatus(InputDevices.GetDeviceAtXRNode(XRNode.LeftHand))}  " +
            $"R: {TrackingStatus(InputDevices.GetDeviceAtXRNode(XRNode.RightHand))}");
        EditorGUILayout.LabelField("VR camera", stereoCamera ? camera.name + " (both eyes)" : "Main stereo camera unavailable");
        if (adapter && adapter.FrameTimeMs > 0)
            EditorGUILayout.LabelField("Unity frame time", $"{adapter.FrameTimeMs:F1} ms");

        if (!displayRunning)
            EditorGUILayout.HelpBox("Stop Play, open Quest Link Home inside the headset, then start the trial again.",
                MessageType.Warning);
        else if (!headset.isValid || !stereoCamera)
            EditorGUILayout.HelpBox("Check headset tracking and the active Main Camera in Drone Training Capture.",
                MessageType.Warning);
    }

    static string TrackingStatus(InputDevice device)
    {
        if (!device.isValid) return "Unavailable";
        if (!device.TryGetFeatureValue(CommonUsages.isTracked, out bool tracked)) return "Detected";
        return tracked ? "Tracked" : "Tracking lost";
    }

    void StartTrial()
    {
        failing = true;
        if (!File.Exists(Path.Combine(Root, "Tools", "scene_token_experiment.py")))
        { message = "詳細設定で研究コードのフォルダーを選んでください。"; return; }

        if (Condition == 1 && !EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return;
        if (EditorSceneManager.GetActiveScene().path != CaptureScene)
        {
            if (Condition != 1 && !EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return;
            EditorSceneManager.OpenScene(CaptureScene);
        }
        if (Condition == 1 && !UnityEngine.Object.FindObjectsByType<Camera>(FindObjectsInactive.Exclude, FindObjectsSortMode.None)
                .Any(camera => camera.name == "SceneTokenBaselineCamera" && camera != Camera.main && !camera.GetComponent<AudioListener>()))
        { message = "固定カメラを作業台に配置してください。名称は SceneTokenBaselineCamera です。"; return; }
        SessionState.SetBool(Prefix + "ScenePlay", false);
        EditorPrefs.SetInt("SceneToken.DroneTraining.TrialCondition", (int)TrialConditions[Condition]);
        SessionState.SetString(Prefix + "Log", "");
        SessionState.SetBool(Prefix + "Pending", true);
        SessionState.SetString(Prefix + "Requested", DateTimeOffset.UtcNow.ToString("O"));
        failing = openedCoach = false;
        message = "Unityを起動しています。収録と結果保存は自動で進みます。";
        EditorApplication.isPlaying = true;
    }

    void Tick()
    {
        double now = EditorApplication.timeSinceStartup;
        if (now < nextTick) return;
        nextTick = now + .2;
        if (Pending && Adapter && Adapter.CaptureActive && File.Exists(Adapter.CapturePath))
        {
            SessionState.SetBool(Prefix + "Pending", false);
            SessionState.SetString(Prefix + "Log", Adapter.CapturePath);
            try
            {
                secret = Guid.NewGuid().ToString("N");
                session = Run("start", Log, $" --mode {WorkerMode}" +
                    (ScenePlay ? " --scene-play" : Condition == 2 ? " --scene-scope" : "") +
                    (Adapter.RecognitionEnabled ? " --asr" : "") +
                    SupportArguments(), true);
                message = "収録中。登録した終端工程で自動保存します。途中で終える場合は右手グリップ＋Bを2秒。";
            }
            catch (Exception error) { failing = true; message = error.Message; UnityEngine.Debug.LogException(error); }
        }
        if (Pending && DateTimeOffset.TryParse(SessionState.GetString(Prefix + "Requested", ""), out var requested)
            && DateTimeOffset.UtcNow - requested > TimeSpan.FromSeconds(45))
        {
            SessionState.SetBool(Prefix + "Pending", false);
            failing = true;
            message = "収録を開始できません。Unity Consoleと取得シーンを確認してください。";
        }
        if (session != null && session.HasExited)
        {
            var code = session.ExitCode;
            var output = session.StandardError.ReadToEnd().Trim();
            session.Dispose();
            session = null;
            if (code != 0) { failing = true; message = "一括処理が停止しました。" + output; UnityEngine.Debug.LogWarning(message); }
            if ((!Adapter || !Adapter.CaptureActive) && File.Exists(Log) && job == null)
            {
                if (!ScenePlay || code != 0) LaunchJob("results");
                else if (EditorApplication.isPlaying) EditorApplication.isPlaying = false;
            }
        }
        if (!openedCoach && session != null && (Condition == 1 || WorkerMode == "pair") &&
            !string.IsNullOrEmpty(Log) && Directory.GetDirectories(Path.GetDirectoryName(Log), "session-run-*").Length > 0)
        {
            openedCoach = true;
            Application.OpenURL(CoachUrl);
        }
        if (job != null && job.HasExited)
        {
            var code = job.ExitCode;
            var error = job.StandardError.ReadToEnd().Trim();
            job.Dispose();
            job = null;
            failing = code != 0;
            if (failing) message = "処理に失敗しました。 " + error;
            else if (jobName == "check-asr") message = "Windows日本語認識器を起動できました。";
            else if (jobName == "whisper")
                message = File.Exists(Path.Combine(Path.GetDirectoryName(Log), "experiment-whisper.jsonl"))
                    ? "Whisperの収録後処理が完了しました。" : "文字起こし対象の録音がありません。";
            else
            {
                message = "収録データを検査しました。";
                if (jobName == "results" && EditorApplication.isPlaying && Adapter && !Adapter.CaptureActive)
                    EditorApplication.isPlaying = false;
            }
        }
        if (!EditorApplication.isPlayingOrWillChangePlaymode && !Pending && session == null && job == null
            && EditorPrefs.GetBool(Prefix + "Whisper", true) && !string.IsNullOrEmpty(Log)
            && SessionState.GetString(Prefix + "WhisperAttempt", "") != Log)
        {
            var folder = Path.GetDirectoryName(Log);
            if (File.Exists(Path.Combine(folder, "experiment-results.json")))
            {
                SessionState.SetString(Prefix + "WhisperAttempt", Log);
                if (!File.Exists(Path.Combine(folder, "experiment-whisper.jsonl")))
                    LaunchJob("whisper");
            }
        }
        Repaint();
    }

    string SupportArguments()
    {
        if (Condition != 2) return "";
        var arguments = Adapter && Adapter.eventFocusedCapture ? " --event-driven" : "";
        var learnerId = EditorPrefs.GetString(Prefix + "LearnerId").Trim();
        var policy = EditorPrefs.GetString(Prefix + "LearnedPolicy").Trim();
        if (!string.IsNullOrEmpty(learnerId)) arguments += " --learner-id " + Quote(learnerId);
        if (!string.IsNullOrEmpty(policy))
        {
            if (string.IsNullOrEmpty(learnerId) || !File.Exists(policy))
                throw new InvalidOperationException("???ID??????????JSON??????????");
            arguments += " --learned-policy " + Quote(policy);
        }
        var model = EditorPrefs.GetString(Prefix + "Model");
        var url = EditorPrefs.GetString(Prefix + "ModelUrl");
        if (string.IsNullOrEmpty(model) && string.IsNullOrEmpty(url)) return arguments;
        if (string.IsNullOrEmpty(model) || string.IsNullOrEmpty(url)) throw new InvalidOperationException("モデルURLとモデル名を設定してください。");
        return arguments + " --model " + Quote(model) + " --model-url " + Quote(url);
    }

    void LaunchJob(string action)
    {
        if (job != null) return;
        try
        {
            jobName = action;
            job = Run(action, action == "check-asr" ? "" : Log, "", false);
            if (action == "whisper") message = "Whisperで収録後の文字起こしを処理しています。";
        }
        catch (Exception error) { failing = true; message = error.Message; }
    }

    Process Run(string action, string path, string more, bool worker)
    {
        var info = new ProcessStartInfo
        {
            FileName = EditorPrefs.GetString(Prefix + "Python", "python"),
            Arguments = "-X utf8 -B " + Quote(Path.Combine(Root, "Tools", "scene_token_experiment.py")) +
                        " " + action + (string.IsNullOrEmpty(path) ? "" : " " + Quote(path)) + more,
            WorkingDirectory = Root, UseShellExecute = false, CreateNoWindow = true,
            RedirectStandardError = true, RedirectStandardOutput = true,
            StandardOutputEncoding = System.Text.Encoding.UTF8, StandardErrorEncoding = System.Text.Encoding.UTF8
        };
        if (worker) info.EnvironmentVariables["SCENE_TOKEN_PREVIEW_SECRET"] = secret;
        return Process.Start(info) ?? throw new InvalidOperationException("Pythonを起動できません。詳細設定を確認してください。");
    }

    static string Quote(string value)
    {
        if (value.Contains("\"")) throw new ArgumentException("入力値に引用符は使用できません。");
        return "\"" + value + "\"";
    }

    void DrawResults()
    {
        if (string.IsNullOrEmpty(Log)) return;
        var folder = Path.GetDirectoryName(Log);
        var path = Path.Combine(folder, "experiment-results.json");
        if (GUILayout.Button("ログ保存フォルダーを開く")) EditorUtility.RevealInFinder(Log);
        if (Adapter && Adapter.CaptureActive || session != null || job != null) return;
        if (GUILayout.Button("結果・ログ検査")) LaunchJob("results");
        if (!File.Exists(path)) return;
        var result = JsonUtility.FromJson<Results>(File.ReadAllText(path));
        EditorGUILayout.LabelField("実験結果", EditorStyles.boldLabel);
        EditorGUILayout.LabelField($"時間 {result.seconds:F1}秒   観測 {result.observations}   Token {result.tokens}");
        EditorGUILayout.LabelField($"発話 {result.utterances}   収録ログへの認識取込 {result.transcripts}   支援提示 {result.supports}   取付 {result.attachment_events}");
        var whisper = Path.Combine(folder, "experiment-whisper.jsonl");
        if (File.Exists(whisper) && GUILayout.Button("Whisperの文字起こしを開く"))
            Application.OpenURL(new Uri(whisper).AbsoluteUri);
        if (!EditorApplication.isPlayingOrWillChangePlaymode && result.utterances > 0
            && !File.Exists(whisper) && GUILayout.Button("Whisperで文字起こし"))
            LaunchJob("whisper");
        var report = Path.Combine(folder, "experiment-results.html");
        if (File.Exists(report) && GUILayout.Button("試行結果を開く"))
            Application.OpenURL(new Uri(report).AbsoluteUri);
        EditorGUILayout.LabelField($"空間 {result.pose} / 動作 {result.operation} / 工程 {result.process} / 関係 {result.relation}");
        EditorGUILayout.LabelField("独立注釈を使った採点は別途実施します。");
    }
}
