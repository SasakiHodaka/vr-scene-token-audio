using System;
using System.IO;
using System.Globalization;
using System.Security.Cryptography;
using System.Linq;
using System.Collections;
using System.Collections.Generic;
using SceneTokenAudio.Capture;
using SceneTokenAudio;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace SceneTokenAudio.Research
{
    // Install ONLY beside the existing AssemblyCaptureRecorder in the Fusion project.
    // The SDK, native callbacks and audio algorithms remain unchanged.
    public sealed partial class SceneTokenCaptureAdapter : MonoBehaviour
    {
        public AssemblyCaptureRecorder assembly;
        public SceneObservationRecorder observations;
        public string executionMode = "unity_runtime_unverified";
        public string speakerId = "", utteranceId = "", targetPhase = "", workerId = "", assignedPhase = "";
        public string targetRelationId = "speech-target-1", assignmentRelationId = "assignment-1";
        public string dependencyId = "dependency-1", dependentPhase = "", prerequisitePhase = "";
        public string speechPartId = "", speechPartRelationId = "speech-part-1";
        public string partPhaseId = "", phasePartId = "", phasePartRelationId = "phase-part-1";
        public string phaseId = "";
        public string transcript = "";
        public string questionToConfirm = "";
        public string microphoneName = "";
        AudioClip speechClip;
        TranscriptInbox activeSpeech;
        string speechDevice;
        float nextTranscriptCheck;
        double speechStarted;
        [Serializable]
        sealed class TranscriptInbox
        {
            public string session_id, actor_id, utterance_id, text, audio_sha256;
        }
        [Serializable]
        sealed class CoachConfirmation
        {
            public string id, worker_id, session_id, revision, created_utc;
            public string actor_id, question_id, reply_id, part, phase, approval_origin;
            public bool accepted;
            public CoachScope confirmation_scope;
        }
        [Serializable]
        sealed class CoachScope { public string part, phase; }
        Vector2 markerScroll;
        bool showAdvancedMarkers, confirmFinish, copiedLogPath;
        string lastRecordedSpeech;
        public bool showManualMarkers;
        public bool captureEnabled = true;
        public enum TrialCondition { None, Proposed, Baseline }
        [SerializeField] TrialCondition trialCondition;
        public TrialCondition Condition => trialCondition;
        public string LastError { get; private set; }
        public bool CaptureActive => observations && observations.Recording;
        public string CapturePath => observations ? observations.OutputPath : null;
        public void EndManagedCapture()
        {
            if (!CaptureActive || drainingAudio) return;
            EndSpeechRecording(true);
            StopAutomaticMicrophone();
            if (expectRecognition && pendingAudio.Count > 0)
            {
                captureEnabled = false;
                drainingAudio = true;
                drainDeadline = Time.unscaledTime + 65f;
            }
            else FinishRecording();
        }

        AudioClip automaticClip;
        SpeechActivityDetector detector;
        string automaticDevice, vadUtterance;
        float[] interleaved, mono;
        BinaryWriter sessionAudio;
        byte[] pcmBuffer;
        int audioSegments;
        int microphoneCursor;
        double lastAudioPoll;
        bool audioMuted, drainingAudio;
        float drainDeadline;
        readonly System.Collections.Generic.HashSet<string> pendingAudio =
            new System.Collections.Generic.HashSet<string>();
        bool automaticAudio, expectRecognition, automaticSupport, sceneTrial;
        DateTime speechDirectoryChanged;
        bool observeSceneScope, finishOnWorkflowCompletion;
        const string endpointActor = "learner";

        public bool AudioMuted => audioMuted;
        public bool UsesAutomaticAudio => automaticAudio;
        public bool IsFinishing => drainingAudio;
        public bool AutomaticFinishReady => finishOnWorkflowCompletion && finalActivities.Count > 0;
        public bool MicrophoneRunning => automaticClip != null;
        public string ActiveMicrophone => MicrophoneRunning ? automaticDevice : null;
        public float InputLevel => (float)(detector?.InputRms ?? 0);
        public int SavedUtterances { get; private set; }
        public int ImportedTranscripts { get; private set; }
        public bool RecognitionEnabled => expectRecognition;
        public string MicrophoneError { get; private set; }
        public float FrameTimeMs { get; private set; }
        public string AudioStatus => drainingAudio ? "終了処理中・音声を保存しています" :
            !automaticAudio ? "手動録音モード" :
            audioMuted ? "マイク ミュート中" : !automaticClip ? "マイク未起動" :
            detector != null && detector.Speaking ? "発話中" :
            pendingAudio.Count > 0 && expectRecognition ? "認識中" :
            hasRecognizedSpeech ? "認識完了" : "発話待ち";

        public void ToggleMicrophone()
        {
            if (!automaticAudio || !CaptureActive || drainingAudio) return;
            if (automaticClip)
            {
                StopAutomaticMicrophone();
                audioMuted = true;
            }
            else
            {
                audioMuted = false;
                StartAutomaticMicrophone();
            }
        }

        void StartAutomaticMicrophone()
        {
            if (!automaticAudio || audioMuted || automaticClip || !CaptureActive) return;
            try
            {
                var devices = Microphone.devices;
                if (!string.IsNullOrEmpty(microphoneName) && !devices.Contains(microphoneName))
                    throw new InvalidOperationException("選択したマイクがありません。接続を確認してください。");
                automaticDevice = string.IsNullOrEmpty(microphoneName)
                    ? devices.FirstOrDefault(name => name.IndexOf("Quest", StringComparison.OrdinalIgnoreCase) >= 0
                        || name.IndexOf("Oculus", StringComparison.OrdinalIgnoreCase) >= 0) ?? devices.FirstOrDefault()
                    : microphoneName;
                if (automaticDevice == null) throw new InvalidOperationException("入力マイクがありません。");
                automaticClip = Microphone.Start(automaticDevice, true, 4, 16000);
                if (!automaticClip) throw new InvalidOperationException("入力マイクを起動できませんでした。");
                microphoneCursor = 0;
                lastAudioPoll = Time.realtimeSinceStartupAsDouble;
                mono = new float[automaticClip.frequency / 50];
                interleaved = new float[mono.Length * automaticClip.channels];
                pcmBuffer = new byte[mono.Length * sizeof(short)];
                string file = audioSegments == 0 ? "session-audio.wav" : $"session-audio-{audioSegments + 1}.wav";
                string path = Path.Combine(Path.GetDirectoryName(observations.OutputPath), file);
                sessionAudio = new BinaryWriter(new FileStream(path, FileMode.CreateNew, FileAccess.Write, FileShare.Read, 65536));
                audioSegments++;
                SceneObservationRecorder.WritePcm16Header(sessionAudio, 0, 1, automaticClip.frequency);
                detector = new SpeechActivityDetector(mono.Length, BeginVadUtterance, SaveVadUtterance);
                observations.Append(new SceneObservation { kind = "native", source = "capture_health",
                    action = "microphone_started", evidence_note = automaticDevice, known = true });
                MicrophoneError = null;
            }
            catch (Exception error)
            {
                StopAutomaticMicrophone(false);
                MicrophoneError = error.Message;
                if (CaptureActive) observations.Missing("microphone_start_failed: " + error.Message);
            }
        }

        void PollAutomaticMicrophone(bool flush = false)
        {
            if (!automaticClip) return;
            int position = Microphone.GetPosition(automaticDevice);
            double now = Time.realtimeSinceStartupAsDouble;
            if (position < 0 || !Microphone.IsRecording(automaticDevice))
                throw new IOException("マイク入力が停止しました。");
            int capacity = automaticClip.samples;
            if (now - lastAudioPoll >= (double)capacity / automaticClip.frequency - .10)
            {
                detector.Flush();
                microphoneCursor = position;
                observations.Missing("microphone_ring_overrun");
            }
            lastAudioPoll = now;
            int available = (position - microphoneCursor + capacity) % capacity;
            double observed = observations.ElapsedSeconds;
            while (available >= mono.Length || flush && available > 0)
            {
                if (!automaticClip.GetData(interleaved, microphoneCursor))
                    throw new IOException("マイクのデータを読み取れませんでした。");
                int channels = automaticClip.channels;
                int validSamples = Math.Min(available, mono.Length);
                Array.Clear(mono, 0, mono.Length);
                for (int i = 0; i < validSamples; i++)
                {
                    float sum = 0;
                    for (int channel = 0; channel < channels; channel++) sum += interleaved[i * channels + channel];
                    mono[i] = sum / channels;
                    short sample = SceneObservationRecorder.ToPcm16(mono[i]);
                    pcmBuffer[i * 2] = unchecked((byte)sample);
                    pcmBuffer[i * 2 + 1] = unchecked((byte)(sample >> 8));
                }
                sessionAudio.Write(pcmBuffer, 0, validSamples * sizeof(short));
                microphoneCursor = (microphoneCursor + validSamples) % capacity;
                available -= validSamples;
                detector.Push(mono, Math.Max(0, observed - (double)available / automaticClip.frequency));
            }
        }

        void StopAutomaticMicrophone(bool flush = true)
        {
            if (!automaticClip) return;
            try
            {
                if (flush && CaptureActive) PollAutomaticMicrophone(true);
            }
            catch (Exception error) { LastError = error.Message; }
            finally
            {
                if (flush && CaptureActive)
                {
                    try { detector?.Flush(); }
                    catch (Exception error) { LastError = error.Message; }
                }
                if (sessionAudio != null)
                {
                    try
                    {
                        using (sessionAudio)
                        {
                            int bytes = checked((int)(sessionAudio.BaseStream.Position - 44));
                            sessionAudio.BaseStream.Position = 0;
                            SceneObservationRecorder.WritePcm16Header(sessionAudio, bytes, 1, automaticClip.frequency);
                        }
                    }
                    catch (Exception error) { LastError = error.Message; }
                    finally { sessionAudio = null; }
                }
                Microphone.End(automaticDevice);
                Destroy(automaticClip);
                automaticClip = null;
                detector = null;
            }
        }

        void BeginVadUtterance(double at)
        {
            vadUtterance = "speech-" + Guid.NewGuid().ToString("N");
            observations.Speech(endpointActor, vadUtterance, true, at);
        }

        void SaveVadUtterance(float[] samples, double end)
        {
            string utterance = vadUtterance;
            vadUtterance = null;
            observations.Speech(endpointActor, utterance, false, end);
            var folder = Path.Combine(Path.GetDirectoryName(observations.OutputPath), "speech-audio");
            Directory.CreateDirectory(folder);
            var stem = Path.Combine(folder, observations.Count.ToString("D10", CultureInfo.InvariantCulture) + "-" + utterance);
            SceneObservationRecorder.WritePcm16(stem + ".wav", samples, 1, automaticClip.frequency);
            var speech = new TranscriptInbox { session_id = observations.SessionId, actor_id = endpointActor,
                utterance_id = utterance };
            File.WriteAllText(stem + ".capture.tmp", JsonUtility.ToJson(speech));
            File.Move(stem + ".capture.tmp", stem + ".capture.json");
            SavedUtterances++;
            if (expectRecognition) pendingAudio.Add(stem + ".recognized.json");
        }

        void UpdateAudio()
        {
            if (automaticClip)
            {
                try { PollAutomaticMicrophone(); }
                catch (Exception error)
                {
                    StopAutomaticMicrophone();
                    MicrophoneError = error.Message;
                    if (CaptureActive) observations.Missing("microphone_read_failed: " + error.Message);
                }
            }
            if (!CaptureActive || Time.unscaledTime < nextTranscriptCheck) return;
            nextTranscriptCheck = Time.unscaledTime + .25f;
            ImportRecognizedSpeech();
            if (drainingAudio)
            {
                if (pendingAudio.Count == 0 || Time.unscaledTime >= drainDeadline)
                {
                    if (pendingAudio.Count > 0)
                        observations.Missing("asr_result_not_imported_before_capture_end");
                    drainingAudio = false;
                    FinishRecording();
                }
                return;
            }
            ImportCoachConfirmation();
            if (speechClip && !Microphone.IsRecording(speechDevice)) EndSpeechRecording(true);
        }
        float xrFinishHeld;
        bool hasRecognizedSpeech;
        string latestPhase;
        TextMesh xrStatus;
        SceneTokenWorkSupportView supportView;

        void UpdateXrControls()
        {
            var hand = UnityEngine.XR.InputDevices.GetDeviceAtXRNode(UnityEngine.XR.XRNode.RightHand);
            bool b = hand.isValid && hand.TryGetFeatureValue(UnityEngine.XR.CommonUsages.secondaryButton, out bool secondary) && secondary;
            bool grip = hand.isValid && hand.TryGetFeatureValue(UnityEngine.XR.CommonUsages.gripButton, out bool held) && held;
            xrFinishHeld = CaptureActive && b && grip ? xrFinishHeld + Time.unscaledDeltaTime : 0;
            if (xrFinishHeld >= 2f) EndManagedCapture();
            if (!xrStatus && Camera.main && UnityEngine.XR.XRSettings.isDeviceActive)
            {
                var label = new GameObject("Scene Token XR status");
                label.transform.SetParent(Camera.main.transform, false);
                label.transform.localPosition = new Vector3(0, .17f, .8f);
                xrStatus = label.AddComponent<TextMesh>();
                xrStatus.anchor = TextAnchor.UpperCenter;
                xrStatus.alignment = TextAlignment.Center;
                xrStatus.fontSize = 42;
                xrStatus.characterSize = .018f;
                var japanese = Font.CreateDynamicFontFromOSFont(new[] { "Yu Gothic", "Meiryo", "Arial" }, 42);
                if (japanese)
                {
                    xrStatus.font = japanese;
                    label.GetComponent<MeshRenderer>().sharedMaterial = japanese.material;
                }
            }
            if (xrStatus)
            {
                bool waiting = CaptureActive && supportView && supportView.VisibleInstruction == null
                    && !string.IsNullOrEmpty(supportView.WaitingInstruction) && xrFinishHeld == 0;
                xrStatus.anchor = waiting ? TextAnchor.UpperLeft : TextAnchor.UpperCenter;
                xrStatus.alignment = waiting ? TextAlignment.Left : TextAlignment.Center;
                var camera = xrStatus.GetComponentInParent<Camera>();
                if (camera)
                    xrStatus.transform.position = camera.ViewportToWorldPoint(
                        waiting ? new Vector3(.10f, .86f, 1.2f) : new Vector3(.5f, .68f, .8f));
                xrStatus.text = !CaptureActive ? "収録終了" : xrFinishHeld > 0 ? "終了するにはそのまま長押し" :
                    waiting ? supportView.WaitingInstruction :
                    AudioStatus;
                if (CaptureActive && !string.IsNullOrEmpty(latestPhase)) xrStatus.text += "\n工程: " + latestPhase;
            }
        }
        float nextPose;
        float nextDetailedPose;
        public bool captureDetailedPoses;
        readonly Dictionary<(string, string), Vector3> eventPositions = new();
        readonly Dictionary<(string, string), Quaternion> eventRotations = new();
        readonly HashSet<string> activeEventPhases = new();
        readonly HashSet<(string, string)> nearTargets = new();
        LiveScope[] eventScopes = Array.Empty<LiveScope>();
        double lastWorkAt;
        bool stalled;
        [Tooltip("Monitor locally and record initial state and meaningful changes as events.")]
        public bool eventFocusedCapture;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void InstallInCaptureScene()
        {
            SceneManager.sceneLoaded -= SceneLoaded;
            SceneManager.sceneLoaded += SceneLoaded;
            AttachToCaptureScene();
        }
        static void SceneLoaded(Scene scene, LoadSceneMode mode) => AttachToCaptureScene();
        static void AttachToCaptureScene()
        {
            var scene = SceneManager.GetActiveScene().name;
            bool assessment = scene == "Drone Assessment";
            bool education = scene == "Drone Education";
            if (!assessment && !education && scene != "Drone Training Capture") return;
            foreach (var recorder in FindObjectsByType<AssemblyCaptureRecorder>(FindObjectsInactive.Exclude, FindObjectsSortMode.None))
                if (!recorder.GetComponent<SceneTokenCaptureAdapter>())
                {
                    var adapter = recorder.gameObject.AddComponent<SceneTokenCaptureAdapter>();
                    if (Array.IndexOf(Environment.GetCommandLineArgs(), "-pcAssemblyOutput") >= 0)
                        adapter.executionMode = "unity_pc_automation";
#if UNITY_EDITOR
                    adapter.showManualMarkers = true;
                    const string experiment = "SceneToken.Experiment.";
                    adapter.sceneTrial = assessment || education;
                    adapter.eventFocusedCapture = adapter.executionMode == "unity_runtime_unverified"
                        && UnityEditor.EditorPrefs.GetBool(experiment + "EventDriven", false);
                    adapter.automaticAudio = true;
                    adapter.finishOnWorkflowCompletion = adapter.automaticAudio;
                    if (adapter.automaticAudio)
                        adapter.microphoneName = UnityEditor.EditorPrefs.GetString(experiment + "Microphone", "");

                    adapter.SelectCondition(education ? TrialCondition.Proposed : assessment ? TrialCondition.None :
                        (TrialCondition)UnityEditor.EditorPrefs.GetInt(TrialConditionPreference));
                    adapter.expectRecognition = adapter.automaticAudio &&
                        UnityEditor.EditorPrefs.GetBool(RecognitionPreference(adapter.Condition), adapter.Condition != TrialCondition.None);
                    adapter.automaticSupport = adapter.automaticAudio && adapter.trialCondition == TrialCondition.Proposed;
                    adapter.observeSceneScope = adapter.trialCondition != TrialCondition.Baseline;
                    adapter.captureDetailedPoses = adapter.executionMode == "unity_runtime_unverified"
                        && UnityEditor.EditorPrefs.GetBool(DetailedPosePreference);
#endif
                }
        }
        public void SelectCondition(TrialCondition condition)
        {
            if (observations && observations.SessionId != null)
                throw new InvalidOperationException("Select the trial condition before starting a new capture");
            if (!Enum.IsDefined(typeof(TrialCondition), condition))
                throw new ArgumentOutOfRangeException(nameof(condition));
            trialCondition = condition;
        }
#if UNITY_EDITOR
        public static string RecognitionPreference(TrialCondition condition) =>
            condition == TrialCondition.None ? "SceneToken.Experiment.AsrNoSupport" : "SceneToken.Experiment.Asr";

        const string TrialConditionPreference = "SceneToken.DroneTraining.TrialCondition";
        const string DetailedPosePreference = "SceneToken.DroneTraining.DetailedPoses";
        const string DetailedPoseMenu = "Scene Token/Trial/Record detailed poses (1 Hz)";
        [UnityEditor.MenuItem(DetailedPoseMenu)]
        static void ToggleDetailedPoses() => UnityEditor.EditorPrefs.SetBool(DetailedPosePreference,
            !UnityEditor.EditorPrefs.GetBool(DetailedPosePreference));
        [UnityEditor.MenuItem(DetailedPoseMenu, true)]
        static bool ValidateDetailedPoses()
        {
            UnityEditor.Menu.SetChecked(DetailedPoseMenu, UnityEditor.EditorPrefs.GetBool(DetailedPosePreference));
            return !UnityEditor.EditorApplication.isPlayingOrWillChangePlaymode;
        }
        [UnityEditor.MenuItem("Scene Token/Trial/No support")]
        static void SelectNoSupport() => SetTrialPreference(TrialCondition.None);
        [UnityEditor.MenuItem("Scene Token/Trial/Proposed support")]
        static void SelectProposedSupport() => SetTrialPreference(TrialCondition.Proposed);
        [UnityEditor.MenuItem("Scene Token/Trial/Video and voice without Scene Token")]
        static void SelectBaselineSupport() => SetTrialPreference(TrialCondition.Baseline);
        [UnityEditor.MenuItem("Scene Token/Trial/No support", true)]
        [UnityEditor.MenuItem("Scene Token/Trial/Proposed support", true)]
        [UnityEditor.MenuItem("Scene Token/Trial/Video and voice without Scene Token", true)]
        static bool CanSelectTrialCondition() => !UnityEditor.EditorApplication.isPlayingOrWillChangePlaymode;
        static void SetTrialPreference(TrialCondition condition)
        {
            UnityEditor.EditorPrefs.SetInt(TrialConditionPreference, (int)condition);
            Debug.Log("Scene Token trial condition for next Play: " + condition);
        }
#endif
        void OnEnable()
        {
            if (!assembly) assembly = GetComponent<AssemblyCaptureRecorder>();
            if (!observations) observations = GetComponent<SceneObservationRecorder>();
            if (!observations) observations = gameObject.AddComponent<SceneObservationRecorder>();
            if (assembly) assembly.Captured += Captured;
#if UNITY_EDITOR
            UnityEditor.EditorApplication.playModeStateChanged += PlayModeChanged;
#endif
        }
        public void Begin()
        {
            captureEnabled = true;
            if (observations.Recording) return;
            eventPositions.Clear();
            eventRotations.Clear();
            activeEventPhases.Clear();
            nearTargets.Clear();
            eventScopes = Array.Empty<LiveScope>();
            lastWorkAt = 0;
            stalled = false;
            observations.Begin(executionMode: executionMode,
                supportCondition: trialCondition == TrialCondition.Proposed ? "proposed"
                    : trialCondition == TrialCondition.Baseline ? "baseline" : "none");
        }
        void Start()
        {
            if (!assembly || !captureEnabled) return;
            Begin();
            var support = GetComponent<SceneTokenWorkSupportView>();
            if (!support) support = gameObject.AddComponent<SceneTokenWorkSupportView>();
            support.recorder = observations;
            supportView = support;
            var receiver = GetComponent<PcReceiverView>();
            if (receiver) receiver.recorder = observations;
            if (finishOnWorkflowCompletion) ReadSceneCatalog();
            if (trialCondition == TrialCondition.Proposed)
                support.WaitingInstruction = sceneCatalog?.entries?.Length > 0
                    ? "ヒント：作業工程と部品・取付先の照合を待っています"
                    : "ヒント：作業対応表が未登録です";
            StartAutomaticMicrophone();
            if (trialCondition == TrialCondition.Baseline) StartCoroutine(CaptureFixedCamera());
        }
        IEnumerator CaptureFixedCamera()
        {
            var cameras = FindObjectsByType<Camera>(FindObjectsInactive.Exclude, FindObjectsSortMode.None)
                .Where(candidate => candidate.gameObject.name == "SceneTokenBaselineCamera").ToArray();
            if (cameras.Length != 1 || cameras[0] == Camera.main || cameras[0].GetComponent<AudioListener>())
            {
                LastError = "Add one active SceneTokenBaselineCamera object without MainCamera tag or AudioListener";
                yield break;
            }
            var camera = cameras[0];
            var originalTarget = camera.targetTexture;
            var originalEye = camera.stereoTargetEye;
            var originalEnabled = camera.enabled;
            var target = new RenderTexture(640, 360, 24);
            var pixels = new Texture2D(640, 360, TextureFormat.RGB24, false);
            camera.targetTexture = target;
            camera.stereoTargetEye = StereoTargetEyeMask.None;
            camera.enabled = false;
            var path = Path.Combine(Path.GetDirectoryName(observations.OutputPath), "baseline-camera.jpg");
            var pendingFrame = path + ".tmp";
            try
            {
                while (camera && observations.Recording)
                {
                    camera.enabled = true;
                    yield return new WaitForEndOfFrame();
                    if (!camera) yield break;
                    camera.enabled = false;
                    if (!observations.Recording) yield break;
                    try
                    {
                        var previous = RenderTexture.active;
                        try
                        {
                            RenderTexture.active = target;
                            pixels.ReadPixels(new Rect(0, 0, target.width, target.height), 0, 0);
                        }
                        finally { RenderTexture.active = previous; }
                        File.WriteAllBytes(pendingFrame, pixels.EncodeToJPG(65));
                        if (File.Exists(path)) File.Replace(pendingFrame, path, null);
                        else File.Move(pendingFrame, path);
                    }
                    catch (IOException error) { LastError = error.Message; }
                    yield return new WaitForSecondsRealtime(.2f);
                }
            }
            finally
            {
                if (camera)
                {
                    camera.enabled = originalEnabled;
                    camera.targetTexture = originalTarget;
                    camera.stereoTargetEye = originalEye;
                }
                target.Release();
                Destroy(target);
                Destroy(pixels);
            }
        }
        static bool Present(string id) => SceneObservationRecorder.Present(id);
        static string PhaseState(string detail)
        {
            string status = (detail ?? "").Split(';').FirstOrDefault(s => s.StartsWith("status=", StringComparison.Ordinal));
            switch (status)
            {
                case "status=ReadyToStart": return "not_started";
                case "status=Started": return "started";
                case "status=Succeeded": return "completed";
                default: return null; // Disabled/Paused/Finished do not prove completion.
            }
        }
        void Captured(AssemblyObservation item, RelationFrame ignored)
        {
            if (!captureEnabled) return;
            try
            {
                Begin();
                observations.Append(new SceneObservation { kind = "native", source = item.origin,
                    source_event_id = item.eventId, actor_id = item.actorId, object_id = item.objectId,
                    process_id = item.taskId, target_id = item.targetId, action = item.eventKind,
                    evidence_note = "actor_evidence=" + item.actorEvidence + ";" + item.evidenceDetail, known = true });
                if (item.hasObjectPose && Present(item.objectId))
                    observations.Pose(item.objectId, "object", item.objectPosition, "assembly_callback_pose", item.eventId);
                foreach (var context in item.audioContexts ?? new CapturedAudioContext[0])
                    if (context.sourceKind == "tracked_head_pose" && Present(context.token.sourceId))
                        observations.Pose(context.token.sourceId, "actor", context.sourcePosition, "tracked_head_pose", item.eventId);
                foreach (var context in item.audioContexts ?? new CapturedAudioContext[0])
                    if (Present(context.token.sourceId) && Present(context.listenerId))
                        observations.SpatialPair(context.token.sourceId, context.listenerId, context.token.distance, context.token.occlusion, item.eventId);
                string action = item.eventKind == "grab_confirmed" ? "grab" : item.eventKind == "release_observed" ? "release" :
                    item.eventKind == "attachment_registered" ? "attach" : item.eventKind == "attachment_unregistered" ? "detach" : null;
                if (action != null && Present(item.objectId))
                {
                    if (eventFocusedCapture) NoteWork();
                    observations.Operation(action, item.objectId, action == "grab" &&
                        (item.actorEvidence == "grabber_callback_identity" || item.actorEvidence == "grabber_state_authority") ? item.actorId : null,
                        item.targetId, item.eventId);
                    if (eventFocusedCapture && action == "attach" && Present(item.targetId))
                    {
                        var scope = EventScope(item.objectId);
                        if (scope != null && scope.target != item.targetId)
                            RecordCaptureEvent("attachment_unexpected", "declared_target_mismatch", item.objectId,
                                note: scope.target, targetId: item.targetId, processId: scope.task);
                    }
                }
                if ((item.eventKind == "activity_snapshot" || item.eventKind == "activity_status_changed") && Present(item.taskId))
                {
                    var phase = PhaseState(item.evidenceDetail);
                    if (eventFocusedCapture)
                    {
                        bool changed = phase == "started" ? activeEventPhases.Add(item.taskId)
                            : activeEventPhases.Remove(item.taskId);
                        if (changed) NoteWork();
                    }
                    observations.Process(item.taskId, phase, "learner_activity_tracker", item.eventId, item.evidenceDetail);
                    if (finishOnWorkflowCompletion && phase == "started") observedActive.Add(item.taskId);
                    if (finishOnWorkflowCompletion && phase == "completed" && finalActivities.Contains(item.taskId) && observedActive.Contains(item.taskId))
                        EndManagedCapture();
                    latestPhase = phase == "completed" ? "完了" : phase == "started" ? "作業中"
                        : phase == "not_started" ? "開始前" : "未確認";
                }
            }
            catch (Exception e)
            {
                LastError = e.Message;
                if (observations && observations.Recording) observations.Missing("adapter_conversion_failed: " + e.Message);
                Debug.LogError("[SceneTokenObservation] " + e.Message, this);
            }
        }
        void Update()
        {
            float frameMs = Time.unscaledDeltaTime * 1000;
            FrameTimeMs = FrameTimeMs > 0 ? Mathf.Lerp(FrameTimeMs, frameMs, .05f) : frameMs;
            if (assembly && Application.isEditor) UpdateXrControls();
            UpdateAudio();
            if (!captureEnabled || !observations || !observations.Recording || Time.unscaledTime < nextPose) return;
            nextPose = Time.unscaledTime + (eventFocusedCapture ? .1f : trialCondition == TrialCondition.None ? 1f : .25f);
            bool details = captureDetailedPoses && Time.unscaledTime >= nextDetailedPose;
            if (details) nextDetailedPose = Time.unscaledTime + 1f;
            var bridges = FindObjectsByType<DroneAssemblyEventBridge>(FindObjectsInactive.Exclude, FindObjectsSortMode.None);
            ObserveSceneScope(bridges);
            foreach (var bridge in bridges)
                if (bridge.recorder == assembly && bridge.networkGrabbable && bridge.partIdentity && Present(bridge.partIdentity.entityId))
                {
                    if (eventFocusedCapture)
                    {
                        ObserveSpatialChange(bridge.partIdentity.entityId, "object", bridge.transform, "unity_part");
                        continue;
                    }
                    observations.Pose(bridge.partIdentity.entityId, "object", bridge.transform.position, buffer: true);
                    if (details) observations.Orientation(bridge.partIdentity.entityId, "object",
                        bridge.transform.rotation, "unity_part_orientation", buffer: true);
                }
            var points = bridges.Where(b => b.recorder == assembly)
                .SelectMany(b => b.attachmentPoints ?? Array.Empty<Component>()).Where(p => p).Distinct()
                .GroupBy(DroneAssemblyEventBridge.Identity).ToArray();
            foreach (var point in points)
                if (Present(point.Key) && point.Select(p => p.transform).Distinct().Count() == 1)
                {
                    if (eventFocusedCapture)
                    {
                        ObserveSpatialChange(point.Key, "object", point.First().transform, "attachment_point");
                        continue;
                    }
                    observations.Pose(point.Key, "object", point.First().transform.position, "attachment_point_pose", buffer: true);
                    if (details) observations.Orientation(point.Key, "object",
                        point.First().transform.rotation, "attachment_point_orientation", buffer: true);
                }
            foreach (var collector in GetComponentsInChildren<SceneStateCollector>())
                if (collector.sourceTransform && Present(collector.sourceId))
                {
                    if (eventFocusedCapture)
                    {
                        ObserveSpatialChange(collector.sourceId, "actor", collector.sourceTransform, "tracked_head");
                        continue;
                    }
                    observations.Pose(collector.sourceId, "actor", collector.sourceTransform.position, "tracked_head_pose", buffer: true);
                    if (details) observations.Orientation(collector.sourceId, "actor",
                        collector.sourceTransform.rotation, "head_transform_orientation", buffer: true);
                }
            if (eventFocusedCapture)
            {
                ObserveApproach(bridges, points);
                if (!stalled && activeEventPhases.Count != 0 && observations.ElapsedSeconds - lastWorkAt >= 10)
                {
                    stalled = true;
                    RecordCaptureEvent("work_stalled", "elapsed_since_sdk_work",
                        note: (observations.ElapsedSeconds - lastWorkAt).ToString("F3", CultureInfo.InvariantCulture),
                        processId: activeEventPhases.Count == 1 ? activeEventPhases.First() : null);
                }
                return;
            }
            if (details)
            {
                CaptureHand(UnityEngine.XR.XRNode.LeftHand, "left");
                CaptureHand(UnityEngine.XR.XRNode.RightHand, "right");
            }
            observations.Flush();
        }
        void ObserveSpatialChange(string id, string category, Transform subject, string source)
        {
            var identity = (category, id);
            var position = subject.position;
            var rotation = subject.rotation;
            bool initial = !eventPositions.TryGetValue(identity, out var lastPosition);
            bool moved = initial || (position - lastPosition).sqrMagnitude >= .05f * .05f;
            bool rotated = initial || Quaternion.Angle(eventRotations[identity], rotation) >= 10f;
            if (!moved && !rotated) return;

            if (moved)
            {
                observations.Pose(id, category, position, source + "_pose", buffer: true);
                eventPositions[identity] = position;
            }
            if (rotated)
            {
                observations.Orientation(id, category, rotation, source + "_orientation", buffer: true);
                eventRotations[identity] = rotation;
            }
            bool actor = category == "actor";
            string action = initial ? "spatial_initialized" : moved
                ? (actor ? "head_moved" : "part_moved")
                : (actor ? "head_direction_changed" : "part_rotated");
            RecordCaptureEvent(action, "pose_threshold", actor ? null : id, actor ? id : null);
        }

        LiveScope EventScope(string part)
        {
            var matches = eventScopes.Where(scope => scope.part == part && activeEventPhases.Contains(scope.task))
                .Take(2).ToArray();
            return matches.Length == 1 ? matches[0] : null;
        }

        void ObserveApproach(DroneAssemblyEventBridge[] bridges, IGrouping<string, Component>[] points)
        {
            if (eventScopes.Length == 0 || activeEventPhases.Count == 0) return;
            foreach (var bridge in bridges)
            {
                if (bridge.recorder != assembly || !bridge.partIdentity) continue;
                string part = bridge.partIdentity.entityId;
                var scope = EventScope(part);
                if (scope == null) continue;
                var targets = points.FirstOrDefault(point => point.Key == scope.target);
                if (targets == null || targets.Select(point => point.transform).Distinct().Count() != 1) continue;
                var displacement = targets.First().transform.position - bridge.transform.position;
                float distance = displacement.magnitude;
                var key = (part, scope.target);
                string action = distance <= .12f && nearTargets.Add(key) ? "part_approached_target"
                    : distance >= .18f && nearTargets.Remove(key) ? "part_left_target" : null;
                if (action == null) continue;
                observations.Pose(part, "object", bridge.transform.position, "proximity_pose", buffer: true);
                var note = distance.ToString("F4", CultureInfo.InvariantCulture) + "," +
                    displacement.normalized.ToString("F4");
                RecordCaptureEvent(action, "declared_target_proximity", part,
                    note: note, targetId: scope.target, processId: scope.task);
            }
        }

        void NoteWork()
        {
            lastWorkAt = observations.ElapsedSeconds;
            if (!stalled) return;
            stalled = false;
            RecordCaptureEvent("work_resumed", "sdk_work_observed");
        }

        void RecordCaptureEvent(string action, string source, string objectId = null, string actorId = null,
                                string note = null, string targetId = null, string processId = null)
        {
            observations.Append(new SceneObservation { kind = "native", action = action, source = source,
                object_id = objectId, actor_id = actorId, target_id = targetId, process_id = processId,
                evidence_note = note, known = true });
        }

        void CaptureHand(UnityEngine.XR.XRNode node, string hand)
        {
            var device = UnityEngine.XR.InputDevices.GetDeviceAtXRNode(node);
            Vector3 position = default;
            Quaternion rotation = default;
            bool tracked = device.isValid
                && device.TryGetFeatureValue(UnityEngine.XR.CommonUsages.isTracked, out bool isTracked) && isTracked
                && device.TryGetFeatureValue(UnityEngine.XR.CommonUsages.devicePosition, out position)
                && device.TryGetFeatureValue(UnityEngine.XR.CommonUsages.deviceRotation, out rotation);
            observations.HandTracking(hand, tracked, position, rotation, buffer: true);
        }
        void FinishRecording()
        {
            StopAutomaticMicrophone();
            EndSpeechRecording(false);
            captureEnabled = false;
            if (observations && observations.Recording) observations.End();
        }
#if UNITY_EDITOR
        void PlayModeChanged(UnityEditor.PlayModeStateChange state)
        {
            if (state == UnityEditor.PlayModeStateChange.ExitingPlayMode) FinishRecording();
        }
#endif
        void OnApplicationQuit() => FinishRecording();
        void OnDisable()
        {
            StopAutomaticMicrophone();
            EndSpeechRecording(false);
#if UNITY_EDITOR
            UnityEditor.EditorApplication.playModeStateChanged -= PlayModeChanged;
#endif
            if (assembly) assembly.Captured -= Captured;
            if (observations && observations.Recording) { observations.Missing("capture_adapter_disabled; interrupted"); observations.End(); }
        }
        void Command(Action action)
        {
            try { Begin(); action(); LastError = null; }
            catch (Exception e) { LastError = e.Message; }
        }
        void ImportTranscript()
        {
            var input = Path.Combine(Path.GetDirectoryName(observations.OutputPath), "speech-transcript.json");
            var item = JsonUtility.FromJson<TranscriptInbox>(File.ReadAllText(input));
            if (item == null || item.session_id != observations.SessionId || string.IsNullOrEmpty(item.audio_sha256))
                throw new InvalidOperationException("ASR transcript does not match the current session");
            observations.Transcript(item.actor_id, item.utterance_id, item.text, item.audio_sha256);
            File.Move(input, Path.Combine(Path.GetDirectoryName(input), "speech-transcript-" + Guid.NewGuid().ToString("N") + ".json"));
        }
        void BeginSpeechRecording()
        {
            if (automaticAudio || speechClip) throw new InvalidOperationException("手動録音は自動音声取得と同時に使用できません。");
            speechDevice = Microphone.devices.FirstOrDefault(name => name == microphoneName);
            if (speechDevice == null) throw new InvalidOperationException("Enter the exact capture microphone name");
            speechClip = Microphone.Start(speechDevice, false, 12, 16000);
            if (!speechClip) throw new InvalidOperationException("Could not start the microphone");
            try
            {
                observations.Speech(speakerId, utteranceId, true);
                speechStarted = Time.realtimeSinceStartupAsDouble;
                activeSpeech = new TranscriptInbox { session_id = observations.SessionId, actor_id = speakerId,
                    utterance_id = utteranceId };
            }
            catch
            {
                Microphone.End(speechDevice);
                Destroy(speechClip);
                speechClip = null;
                throw;
            }
        }

        void EndSpeechRecording(bool submit)
        {
            if (!speechClip) return;
            var clip = speechClip;
            var speech = activeSpeech;
            speechClip = null;
            activeSpeech = null;
            int frames = Microphone.IsRecording(speechDevice) ? Microphone.GetPosition(speechDevice) :
                Time.realtimeSinceStartupAsDouble - speechStarted >= 11.5 ? clip.samples : 0;
            Microphone.End(speechDevice);
            try
            {
                if (!observations || !observations.Recording) return;
                observations.Speech(speech.actor_id, speech.utterance_id, false);
                if (!submit) return;
                if (frames <= 0) throw new IOException("音声を取得できませんでした。入力マイクを確認して再録音してください。");
                var samples = new float[frames * clip.channels];
                if (!clip.GetData(samples, 0)) throw new IOException("Microphone samples unavailable");
                var folder = Path.Combine(Path.GetDirectoryName(observations.OutputPath), "speech-audio");
                Directory.CreateDirectory(folder);
                var stem = Path.Combine(folder, Guid.NewGuid().ToString("N"));
                SceneObservationRecorder.WritePcm16(stem + ".wav", samples, clip.channels, clip.frequency);
                File.WriteAllText(stem + ".capture.tmp", JsonUtility.ToJson(speech));
                File.Move(stem + ".capture.tmp", stem + ".capture.json");
                lastRecordedSpeech = speech.utterance_id;
            }
            catch (Exception error) { LastError = error.Message; }
            finally { Destroy(clip); }
        }

        void ImportRecognizedSpeech()
        {
            var folder = Path.Combine(Path.GetDirectoryName(observations.OutputPath), "speech-audio");
            if (!Directory.Exists(folder)) return;
            // Capture the timestamp before reading so arrivals during the scan trigger another pass.
            var changed = Directory.GetLastWriteTimeUtc(folder);
            if (changed == speechDirectoryChanged) return;
            speechDirectoryChanged = changed;
            foreach (string path in Directory.EnumerateFiles(folder, "*.recognized.json"))
            {
                try
                {
                    var result = JsonUtility.FromJson<TranscriptInbox>(File.ReadAllText(path));
                    var stem = path.Substring(0, path.Length - ".recognized.json".Length);
                    var capture = JsonUtility.FromJson<TranscriptInbox>(File.ReadAllText(stem + ".capture.json"));
                    if (result == null || capture == null || result.session_id != observations.SessionId
                        || capture.session_id != result.session_id || capture.actor_id != result.actor_id
                        || capture.utterance_id != result.utterance_id)
                        throw new InvalidOperationException("ASR result belongs to another capture");
                    using (var algorithm = SHA256.Create())
                    using (var audio = File.OpenRead(stem + ".wav"))
                    {
                        var hash = BitConverter.ToString(algorithm.ComputeHash(audio)).Replace("-", "").ToLowerInvariant();
                        if (hash != result.audio_sha256) throw new InvalidOperationException("Recorded audio hash mismatch");
                    }
                    observations.Transcript(result.actor_id, result.utterance_id, result.text, result.audio_sha256);
                    hasRecognizedSpeech = true;
                    ImportedTranscripts++;
                    File.Move(path, path + ".imported");
                    pendingAudio.Remove(path);
                }
                catch (Exception error)
                {
                    LastError = error.Message;
                    try { File.Move(path, path + ".rejected"); }
                    catch (IOException) { }
                }
            }
            int failures = pendingAudio.RemoveWhere(path => File.Exists(path + ".error") || File.Exists(path + ".rejected"));
            if (failures > 0) LastError = "文字起こしできなかった発話があります。音声は保存されています。";
        }
        void ImportCoachConfirmation()
        {
            if (observations.SupportCondition != "proposed") return;
            var directory = Path.GetDirectoryName(observations.OutputPath);
            var path = Path.Combine(directory, "coach-confirmation.json");
            if (!File.Exists(path)) return;
            CoachConfirmation request = null;
            try
            {
                request = JsonUtility.FromJson<CoachConfirmation>(File.ReadAllText(path));
                if (request != null) request.accepted = false;
                var preview = JsonUtility.FromJson<CoachConfirmation>(File.ReadAllText(Path.Combine(directory, "coach-preview.json")));
                var worker = File.ReadAllText(Path.Combine(directory, "support-worker.active"));
                if (request == null || preview == null || request.session_id != observations.SessionId
                    || request.session_id != preview.session_id || request.worker_id != worker
                    || request.worker_id != preview.worker_id || request.revision != preview.revision
                    || preview.confirmation_scope == null || request.part != preview.confirmation_scope.part
                    || request.phase != preview.confirmation_scope.phase
                    || !DateTimeOffset.TryParse(request.created_utc, CultureInfo.InvariantCulture,
                            DateTimeStyles.None, out var created)
                    || (DateTimeOffset.UtcNow - created).TotalSeconds is < -1 or > 10)
                    throw new InvalidOperationException("Coaching confirmation expired or belongs to another situation");
                bool automatic = request.approval_origin == "solo-auto-explicit-reply";
                if (automatic != automaticSupport)
                    throw new InvalidOperationException("Confirmation origin does not match the trial mode");
                observations.ConfirmSpeechTarget(request.actor_id, request.question_id, request.reply_id, request.part, request.phase, automatic);
                request.accepted = true;
            }
            catch (Exception error) { LastError = error.Message; }
            try
            {
                if (request != null)
                    File.WriteAllText(Path.Combine(directory, "coach-confirmation-result.json"), JsonUtility.ToJson(request));
                File.Move(path, Path.Combine(directory, "coach-confirmation-" + Guid.NewGuid().ToString("N") + ".json"));
            }
            catch (IOException error) { LastError = error.Message; }
        }
#if UNITY_EDITOR
        void OnGUI()
        {
            if (!showManualMarkers || !Application.isEditor) return;
            float width = Mathf.Min(390, Mathf.Max(1, Screen.width - 24));
            GUILayout.BeginArea(new Rect(Screen.width - width - 12, 12, width, Mathf.Max(1, Screen.height - 24)), GUI.skin.box);
            markerScroll = GUILayout.BeginScrollView(markerScroll);
            GUILayout.Label("実験記録", GUI.skin.box);
            string condition = trialCondition == TrialCondition.Proposed ? "提案手法"
                : trialCondition == TrialCondition.Baseline ? "Scene Tokenなし（映像・音声）" : "支援なし";
            bool recording = observations && observations.Recording;
            GUILayout.Label(condition + (recording ? "  /  収録中" : "  /  収録終了"));

            if (recording && automaticAudio)
            {
                GUILayout.Label(AudioStatus);
                if (!drainingAudio && GUILayout.Button(automaticClip ? "マイクをミュート" : "マイクを起動・解除")) ToggleMicrophone();
            }
            else if (recording)
            {
                GUILayout.Label(speechClip ? "録音中。話し終えたら停止してください。" :
                    "部品を操作できます。発話を残すときは録音してください。");
                if (speechClip)
                {
                    GUILayout.Label("発話ID  " + activeSpeech?.utterance_id);
                    if (GUILayout.Button("発話の録音を停止", GUILayout.Height(36)))
                        EndSpeechRecording(true);
                }
                else
                {
                    var devices = Microphone.devices;
                    var currentDevice = Array.IndexOf(devices, microphoneName);
                    if (currentDevice < 0 && devices.Length > 0)
                    {
                        currentDevice = Array.FindIndex(devices, name =>
                            name.IndexOf("Oculus", StringComparison.OrdinalIgnoreCase) >= 0
                            || name.IndexOf("Quest", StringComparison.OrdinalIgnoreCase) >= 0);
                        if (currentDevice < 0) currentDevice = 0;
                        microphoneName = devices[currentDevice];
                    }
                    if (devices.Length == 0) GUILayout.Label("利用できるマイクがありません。");
                    else if (GUILayout.Button("マイク  " + microphoneName + (devices.Length > 1 ? "  ▾" : "")))
                        microphoneName = devices[(currentDevice + 1) % devices.Length];

                    using (new UnityEditor.EditorGUI.DisabledScope(devices.Length == 0))
                        if (GUILayout.Button("発話を録音", GUILayout.Height(36)))
                            Command(() =>
                            {
                                if (!Present(speakerId)) speakerId = "learner";
                                if (!showAdvancedMarkers || !Present(utteranceId))
                                    utteranceId = "speech-" + Guid.NewGuid().ToString("N");
                                BeginSpeechRecording();
                                lastRecordedSpeech = null;
                                hasRecognizedSpeech = false;
                            });
                }
                if (!speechClip && lastRecordedSpeech != null)
                    GUILayout.Label(hasRecognizedSpeech ? "認識完了" : "発話を保存しました。認識結果を待っています。");
            }

            if (observations && !string.IsNullOrEmpty(observations.OutputPath) &&
                GUILayout.Button("ログのパスをコピー"))
            {
                GUIUtility.systemCopyBuffer = observations.OutputPath;
                copiedLogPath = true;
            }
            if (copiedLogPath) GUILayout.Label("ログのパスをコピーしました。");
            if (!string.IsNullOrEmpty(LastError)) GUILayout.Label("エラー  " + LastError);

            if (recording && !speechClip && !drainingAudio)
            {
                if (!confirmFinish)
                    confirmFinish = GUILayout.Button("収録を終了…");
                else
                {
                    GUILayout.Label("このセッションの収録を閉じます。");
                    using (new GUILayout.HorizontalScope())
                    {
                        if (GUILayout.Button("続ける")) confirmFinish = false;
                        if (GUILayout.Button("終了して保存"))
                        {
                            EndManagedCapture();
                            confirmFinish = false;
                        }
                    }
                }
            }

            if (recording && !speechClip && !confirmFinish && !drainingAudio)
            {
                showAdvancedMarkers = GUILayout.Toggle(showAdvancedMarkers, "詳細操作（訂正・対象指定・手動マーカー）");
                if (showAdvancedMarkers) DrawAdvancedMarkers();
            }
            GUILayout.EndScrollView();
            GUILayout.EndArea();
        }

        void DrawAdvancedMarkers()
        {
            GUILayout.Label("話者ID / 発話ID / 対象工程ID");
            speakerId = GUILayout.TextField(speakerId);
            utteranceId = GUILayout.TextField(utteranceId);
            targetPhase = GUILayout.TextField(targetPhase);
            if (GUILayout.Button("Speech start")) Command(() => observations.Speech(speakerId, utteranceId, true));
            if (GUILayout.Button("Speech end")) Command(() => observations.Speech(speakerId, utteranceId, false));
            transcript = GUILayout.TextField(transcript);
            if (GUILayout.Button("Record transcript (manual text)"))
                Command(() => observations.Transcript(speakerId, utteranceId, transcript));
            if (GUILayout.Button("Correct recorded transcript"))
                Command(() => observations.CorrectTranscript(speakerId, utteranceId, transcript));
            if (GUILayout.Button("Import transcript from ASR inbox")) Command(ImportTranscript);
            GUILayout.Label("Original question ID (current utterance is the recorded reply)");
            questionToConfirm = GUILayout.TextField(questionToConfirm);
            if (GUILayout.Button("Confirm target from reply (uses part and phase fields)"))
                Command(() => observations.ConfirmSpeechTarget(speakerId, questionToConfirm, utteranceId, speechPartId, targetPhase));
            targetRelationId = GUILayout.TextField(targetRelationId);
            if (GUILayout.Button("Declare/update speech target")) Command(() => observations.Relation(observations.HasRelation(targetRelationId) ? "update" : "add", targetRelationId, "refers_to", utteranceId, targetPhase));
            if (GUILayout.Button("Withdraw speech target")) Command(() => observations.Relation("retract", targetRelationId));
            GUILayout.Label("Speech target part / relation ID (uses utterance above)");
            speechPartId = GUILayout.TextField(speechPartId);
            speechPartRelationId = GUILayout.TextField(speechPartRelationId);
            if (GUILayout.Button("Declare/update speech target part"))
                Command(() => observations.Relation(observations.HasRelation(speechPartRelationId) ? "update" : "add",
                    speechPartRelationId, "refers_to_part", utteranceId, speechPartId));
            if (GUILayout.Button("Withdraw speech target part"))
                Command(() => observations.Relation("retract", speechPartRelationId));
            GUILayout.Label("Phase / part used by phase / relation ID");
            partPhaseId = GUILayout.TextField(partPhaseId);
            phasePartId = GUILayout.TextField(phasePartId);
            phasePartRelationId = GUILayout.TextField(phasePartRelationId);
            if (GUILayout.Button("Declare/update phase part"))
                Command(() => observations.Relation(observations.HasRelation(phasePartRelationId) ? "update" : "add",
                    phasePartRelationId, "uses_part", partPhaseId, phasePartId));
            if (GUILayout.Button("Withdraw phase part"))
                Command(() => observations.Relation("retract", phasePartRelationId));
            if (GUILayout.Button("Record verified unattached state for phase part"))
                Command(() =>
                {
                    if (!Present(phasePartId)) throw new ArgumentException("Supply the observed part ID");
                    observations.Append(new SceneObservation { kind = "native", action = "unattached_snapshot",
                        object_id = phasePartId, source = "explicit_connection_marker", known = true });
                });
            GUILayout.Label("Worker / assigned phase / relation ID");
            workerId = GUILayout.TextField(workerId); assignedPhase = GUILayout.TextField(assignedPhase); assignmentRelationId = GUILayout.TextField(assignmentRelationId);
            if (GUILayout.Button("Declare/update assignment")) Command(() => observations.Relation(observations.HasRelation(assignmentRelationId) ? "update" : "add", assignmentRelationId, "assigned_to", workerId, assignedPhase));
            if (GUILayout.Button("Withdraw assignment")) Command(() => observations.Relation("retract", assignmentRelationId));
            GUILayout.Label("Dependent phase / prerequisite / relation ID");
            dependentPhase = GUILayout.TextField(dependentPhase); prerequisitePhase = GUILayout.TextField(prerequisitePhase); dependencyId = GUILayout.TextField(dependencyId);
            if (GUILayout.Button("Declare/update dependency")) Command(() => observations.Relation(observations.HasRelation(dependencyId) ? "update" : "add", dependencyId, "requires", dependentPhase, prerequisitePhase));
            if (GUILayout.Button("Withdraw dependency")) Command(() => observations.Relation("retract", dependencyId));
            GUILayout.Label("Explicit phase state (independent of speech)"); phaseId = GUILayout.TextField(phaseId);
            foreach (string state in new[] { "not_started", "started", "completed" })
                if (GUILayout.Button(state)) Command(() => observations.Process(phaseId, state));
        }
#endif
    }
}
