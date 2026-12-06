using System;
using System.Collections;
using System.IO;
using UnityEngine.Networking;
using UnityEngine.XR;
using Photon.Realtime;
using Photon.Voice.Unity;
using UnityEngine;

namespace SceneTokenAudio.Research
{
    [DisallowMultipleComponent]
    [RequireComponent(typeof(UnityVoiceClient))]
    public sealed class RemoteStudyVoice : MonoBehaviour
    {
        const string Conversation = "scene-token/conversation/1";
        const string Urgent = "scene-token/urgent/1";

        public Recorder conversationRecorder;
        public Recorder urgentRecorder;
        public bool facilitator;
        public string localActorId;
        public string remoteActorId;
        public string roomCode;
        public Transform remoteAudioAnchor;
        public Transform listener;
        public LayerMask occluders;
        public bool useQuestControls;
        public XRNode questHand = XRNode.LeftHand;
        public string contextServerOrigin;
        public string AdvicePath { get; private set; }
        string contextSecret;
        bool joinButtonWasDown;
        Coroutine contextPoll;

        [Serializable]
        sealed class LocalSettings
        {
            public string roomCode, localActorId, remoteActorId, contextServerOrigin, contextSecret;
        }

        [Serializable]
        sealed class ReceivedContext
        {
            public string speakerId, listenerId, utteranceId, processId, evidenceId;
            public bool relevant;
            public double remainingSeconds;
        }

        UnityVoiceClient voice;
        AudioSource conversationSpeaker;
        AudioSource urgentSpeaker;
        SpatialAudioRendererAdapter spatialRenderer;
        SemanticAudioContext context;
        bool started;
        bool urgent;
        bool talking;
        AudioClip advice;
        double adviceStarted;
        const int AdviceSeconds = 30;

        public event Action<float[], int, int> AdviceCaptured;

        public bool InRoom => voice && voice.Client.InRoom;
        public string Status { get; private set; }

        void Awake()
        {
            voice = GetComponent<UnityVoiceClient>();
            contextSecret = Environment.GetEnvironmentVariable("SCENE_TOKEN_PREVIEW_SECRET");
            LoadLocalSettings();
            Silence();
        }

        void LoadLocalSettings()
        {
            string path = Path.Combine(Application.persistentDataPath, "scene-token-voice.json");
            if (!File.Exists(path)) return;
            try
            {
                var settings = JsonUtility.FromJson<LocalSettings>(File.ReadAllText(path));
                if (settings == null) return;
                roomCode = settings.roomCode ?? roomCode;
                localActorId = settings.localActorId ?? localActorId;
                remoteActorId = settings.remoteActorId ?? remoteActorId;
                contextServerOrigin = settings.contextServerOrigin ?? contextServerOrigin;
                contextSecret = settings.contextSecret ?? contextSecret;
            }
            catch (Exception error) when (error is IOException || error is UnauthorizedAccessException || error is ArgumentException)
            {
                Status = "Could not read local voice settings.";
            }
        }

        void Start()
        {
            if (!conversationRecorder || !urgentRecorder || conversationRecorder == urgentRecorder ||
                voice.PrimaryRecorder || !voice.SpeakerPrefab)
            {
                Status = "Assign distinct recorders and a speaker prefab. Leave Primary Recorder empty.";
                enabled = false;
                return;
            }

            conversationRecorder.UserData = Conversation;
            urgentRecorder.UserData = Urgent;
            if (!voice.AddRecorder(conversationRecorder))
            {
                Status = "Could not register conversation recorder.";
                return;
            }
            if (facilitator && !voice.AddRecorder(urgentRecorder))
            {
                voice.RemoveRecorder(conversationRecorder);
                Status = "Could not register urgent recorder.";
                return;
            }
            started = true;
            voice.Client.StateChanged += OnVoiceState;
            voice.SpeakerLinked += Link;
        }

        public void Join()
        {
            if (!started || !isActiveAndEnabled || voice.ClientState != ClientState.Disconnected)
                return;
            string code = roomCode?.Trim();
            if (!Guid.TryParseExact(code, "N", out Guid room))
            {
                Status = "Enter the shared 32-character room code.";
                return;
            }
            roomCode = room.ToString("N");
            Status = voice.ConnectUsingSettings() ? "Connecting" : "Connection request failed";
        }

        public void Leave()
        {
            Silence();
            if (voice && voice.ClientState != ClientState.Disconnected)
                voice.Client.Disconnect();
        }

        void OnVoiceState(ClientState previous, ClientState current)
        {
            Status = current.ToString();
            if (current != ClientState.Joined)
                Silence();
            if (current != ClientState.ConnectedToMasterServer)
                return;
            if (previous == ClientState.DisconnectingFromGameServer)
                return;
            bool queued = voice.Client.OpJoinOrCreateRoom(new EnterRoomParams
            {
                RoomName = "scene-token-" + roomCode,
                RoomOptions = new RoomOptions { IsVisible = false, MaxPlayers = 2 }
            });
            if (!queued)
                Status = "Voice room request failed";
        }

        public void SetConversation(bool down)
        {
            down = down && InRoom && isActiveAndEnabled;
            if (talking == down) return;
            talking = down;
            ApplyTransmit();
        }

        public void SetUrgent(bool down)
        {
            down = down && facilitator && InRoom && isActiveAndEnabled;
            if (urgent == down) return;
            urgent = down;
            if (urgent) EndAdvice(false);
            ApplyTransmit();
        }

        void ApplyTransmit()
        {
            if (conversationRecorder) conversationRecorder.TransmitEnabled = talking && !urgent && !advice;
            if (urgentRecorder) urgentRecorder.TransmitEnabled = urgent && !advice;
        }

        public void BeginAdvice()
        {
            if (!facilitator || !InRoom || !isActiveAndEnabled || urgent || advice)
                return;
            talking = false;
            ApplyTransmit();
            conversationRecorder.RecordingEnabled = false;
            urgentRecorder.RecordingEnabled = false;
            advice = Microphone.Start(null, false, AdviceSeconds, 48000);
            if (!advice)
            {
                conversationRecorder.RecordingEnabled = urgentRecorder.RecordingEnabled = true;
                Status = "Could not start advice capture";
                return;
            }
            adviceStarted = Time.realtimeSinceStartupAsDouble;
        }

        public void SubmitAdvice() => EndAdvice(true);

        void EndAdvice(bool submit)
        {
            if (!advice) return;
            var clip = advice;
            int frames = Microphone.GetPosition(null);
            if (frames == 0 && Time.realtimeSinceStartupAsDouble - adviceStarted >= AdviceSeconds)
                frames = clip.samples;
            Microphone.End(null);
            advice = null;
            conversationRecorder.RecordingEnabled = urgentRecorder.RecordingEnabled = true;
            ApplyTransmit();
            try
            {
                if (!submit || frames <= 0) return;
                var samples = new float[frames * clip.channels];
                if (!clip.GetData(samples, 0)) return;
                WriteAdvice(samples, clip.channels, clip.frequency);
                AdviceCaptured?.Invoke(samples, clip.channels, clip.frequency);
            }
            finally { Destroy(clip); }
        }

        void WriteAdvice(float[] samples, int channels, int rate)
        {
            AdvicePath = null;
            try
            {
                string path = Path.Combine(Application.persistentDataPath, "SceneTokenAdvice",
                    Guid.NewGuid().ToString("N") + ".wav");
                Directory.CreateDirectory(Path.GetDirectoryName(path));
                using (var writer = new BinaryWriter(new FileStream(path, FileMode.CreateNew)))
                {
                    int bytes = samples.Length * sizeof(short);
                    writer.Write(new byte[] { 82, 73, 70, 70 }); // RIFF
                    writer.Write(36 + bytes);
                    writer.Write(new byte[] { 87, 65, 86, 69, 102, 109, 116, 32 }); // WAVEfmt
                    writer.Write(16);
                    writer.Write((short)1);
                    writer.Write((short)channels);
                    writer.Write(rate);
                    writer.Write(rate * channels * sizeof(short));
                    writer.Write((short)(channels * sizeof(short)));
                    writer.Write((short)16);
                    writer.Write(new byte[] { 100, 97, 116, 97 }); // data
                    writer.Write(bytes);
                    foreach (float sample in samples)
                        writer.Write((short)Mathf.RoundToInt(Mathf.Clamp(sample, -1, 1) * short.MaxValue));
                }
                AdvicePath = path;
                Status = "Advice saved locally";
            }
            catch (IOException error)
            {
                Status = error.Message;
            }
            catch (UnauthorizedAccessException error)
            {
                Status = error.Message;
            }
        }

        public void SetContextSecret(string secret)
        {
            contextSecret = secret;
            context = null;
        }

        IEnumerator PollContext(Uri origin)
        {
            string url = new Uri(origin, "/audio-context").AbsoluteUri +
                "?speaker=" + Uri.EscapeDataString(remoteActorId) + "&listener=" + Uri.EscapeDataString(localActorId);
            while (InRoom)
            {
                using (var request = UnityWebRequest.Get(url))
                {
                    string secret = contextSecret;
                    request.redirectLimit = 0;
                    request.timeout = 2;
                    request.SetRequestHeader("Authorization", "Bearer " + secret);
                    double startedAt = Time.realtimeSinceStartupAsDouble;
                    yield return request.SendWebRequest();
                    context = null;
                    if (InRoom && secret == contextSecret && request.result == UnityWebRequest.Result.Success)
                    {
                        ReceivedContext frame = null;
                        try { frame = JsonUtility.FromJson<ReceivedContext>(request.downloadHandler.text); }
                        catch (ArgumentException) { }
                        if (frame != null && frame.remainingSeconds > 0 && frame.remainingSeconds <= 1)
                            context = new SemanticAudioContext {
                                speakerId = frame.speakerId, listenerId = frame.listenerId,
                                utteranceId = frame.utteranceId, processId = frame.processId,
                                evidenceId = frame.evidenceId, relevant = frame.relevant,
                                observedAt = startedAt, validUntil = startedAt + frame.remainingSeconds
                            };
                    }
                }
                yield return new WaitForSecondsRealtime(0.2f);
            }
            contextPoll = null;
        }

        void Silence()
        {
            talking = urgent = false;
            context = null;
            EndAdvice(false);
            ApplyTransmit();
        }

        void Link(Speaker speaker)
        {
            var output = speaker.GetComponent<AudioSource>();
            if (!output || speaker.RemoteVoice == null) return;
            switch (speaker.RemoteVoice.VoiceInfo.UserData as string)
            {
                case Conversation when !conversationSpeaker:
                    conversationSpeaker = output;
                    output.spatialBlend = remoteAudioAnchor && listener ? 1 : 0;
                    if (output.spatialBlend == 1)
                    {
                        spatialRenderer = output.gameObject.AddComponent<SpatialAudioRendererAdapter>();
                        spatialRenderer.audioSource = output;
                    }
                    break;
                case Urgent when !facilitator && !urgentSpeaker:
                    urgentSpeaker = output;
                    output.spatialBlend = 0;
                    output.priority = 0;
                    var lowPass = output.GetComponent<AudioLowPassFilter>();
                    if (lowPass) lowPass.enabled = false;
                    break;
                default:
                    output.mute = true;
                    break;
            }
        }

        public bool TryReadRoomClock(out int milliseconds)
        {
            milliseconds = InRoom ? voice.Client.LoadBalancingPeer.ServerTimeInMilliSeconds : 0;
            return milliseconds != 0;
        }

        // Context must already have been resolved and its evidence checked by the Token receiver.
        public bool ApplyRoomContext(string sourceRoom, SemanticAudioContext resolved,
            int observedMilliseconds, int validForMilliseconds)
        {
            context = null;
            if (resolved == null || sourceRoom != roomCode || validForMilliseconds <= 0 ||
                !TryReadRoomClock(out int currentMilliseconds))
                return false;
            int ageMilliseconds = unchecked(currentMilliseconds - observedMilliseconds);
            if (ageMilliseconds < 0 || ageMilliseconds >= validForMilliseconds)
                return false;
            double now = Time.realtimeSinceStartupAsDouble;
            context = new SemanticAudioContext {
                utteranceId = resolved.utteranceId, speakerId = resolved.speakerId,
                listenerId = resolved.listenerId, processId = resolved.processId,
                evidenceId = resolved.evidenceId, relevant = resolved.relevant,
                observedAt = now - ageMilliseconds / 1000.0,
                validUntil = now + (validForMilliseconds - ageMilliseconds) / 1000.0
            };
            return true;
        }

        // Only pass context resolved for this route, using the receiver's monotonic clock.
        public void ApplyContext(SemanticAudioContext resolvedContext) => context = resolvedContext;

        void Update()
        {
            if (useQuestControls)
            {
                var controller = InputDevices.GetDeviceAtXRNode(questHand);
                bool joinDown = controller.TryGetFeatureValue(CommonUsages.secondaryButton, out bool pressed) && pressed;
                if (joinDown && !joinButtonWasDown)
                {
                    if (InRoom) Leave(); else Join();
                }
                joinButtonWasDown = joinDown;
                SetConversation(controller.TryGetFeatureValue(CommonUsages.primaryButton, out bool talkingDown) && talkingDown);
            }
            if (contextPoll == null && InRoom && !string.IsNullOrWhiteSpace(contextSecret) &&
                !string.IsNullOrWhiteSpace(localActorId) && !string.IsNullOrWhiteSpace(remoteActorId) &&
                Uri.TryCreate(contextServerOrigin, UriKind.Absolute, out Uri origin) &&
                string.IsNullOrEmpty(origin.UserInfo) &&
                (origin.Scheme == Uri.UriSchemeHttps || (origin.Scheme == Uri.UriSchemeHttp && origin.IsLoopback)))
                contextPoll = StartCoroutine(PollContext(origin));
            if (!conversationSpeaker)
                return;
            var priorityActive = urgentSpeaker &&
                urgentSpeaker.GetComponent<Speaker>().IsPlaying;
            conversationSpeaker.mute = priorityActive;
            if (!spatialRenderer || !remoteAudioAnchor || !listener)
                return;
            conversationSpeaker.transform.position = remoteAudioAnchor.position;
            float occlusion = Physics.Linecast(listener.position, remoteAudioAnchor.position,
                occluders, QueryTriggerInteraction.Ignore) ? 1 : 0;
            spatialRenderer.Apply(SemanticSpatialPolicy.Evaluate(occlusion, remoteActorId, localActorId,
                context, Time.realtimeSinceStartupAsDouble, SemanticSpatialMode.SemanticClarity).audio);
        }

        void OnGUI()
        {
            if (!started || !Application.isEditor) return;
            GUILayout.BeginArea(new Rect(12, 12, 360, 210), GUI.skin.box);
            GUILayout.Label(Status ?? "Remote study voice");
            if (!InRoom)
            {
                roomCode = GUILayout.TextField(roomCode ?? "");
                if (GUILayout.Button("Join voice room")) Join();
            }
            else
            {
                SetConversation(GUILayout.RepeatButton("Hold to talk"));
                if (facilitator)
                {
                    SetUrgent(GUILayout.RepeatButton("Hold for urgent voice"));
                    if (GUILayout.Button(advice ? "Submit advice" : "Record advice"))
                    {
                        if (advice) SubmitAdvice(); else BeginAdvice();
                    }
                }
                if (GUILayout.Button("Leave voice room")) Leave();
            }
            GUILayout.EndArea();
        }

        void OnApplicationFocus(bool focused)
        {
            if (!focused) Silence();
        }

        void OnApplicationPause(bool paused)
        {
            if (paused) Silence();
        }

        void OnDisable()
        {
            if (contextPoll != null)
            {
                StopCoroutine(contextPoll);
                contextPoll = null;
            }
            if (started) Leave();
        }

        void OnDestroy()
        {
            if (!started || !voice) return;
            voice.Client.StateChanged -= OnVoiceState;
            voice.SpeakerLinked -= Link;
        }
    }
}
