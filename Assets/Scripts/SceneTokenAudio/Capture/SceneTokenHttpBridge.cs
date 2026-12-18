using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using UnityEngine;
using UnityEngine.Networking;

namespace SceneTokenAudio.Capture
{
    /// <summary>
    /// HTTP bridge for Unity capture. LAN use requires an endpoint and access key
    /// printed by pc_support_loop.py; observations remain ordered and voice uses
    /// the separate voice/listen routes.
    /// </summary>
    public sealed class SceneTokenHttpBridge : MonoBehaviour
    {
        [Serializable]
        public sealed class SupportPlan
        {
            public string schema, assistance_need, instruction_type, target_part, target_location;
            public string warning, confirmation_question;
            public string[] steps, missing_information, evidence_ids;
            public bool has_positions;
            public Vector3 part_position, target_position;
            public AssemblyDefinitionReference assembly_definition_ref;
            public PoseCorrection pose_correction;
        }

        [Serializable]
        public sealed class AssemblyDefinitionReference
        {
            public string definition_id, version;
        }

        [Serializable]
        public sealed class PoseCorrection
        {
            public string status, frame, unit, part_id, mount_id;
            public string definition_id, definition_version;
            public float[] translation_delta_m, part_origin_target_m, target_socket_position_m;
            public float[] part_rotation_target_xyzw, rotation_axis;
            public float rotation_angle_deg, socket_error_m, socket_error_deg, as_of_age_s;
            public PoseTolerances tolerances;
            public bool within_tolerance;
            public string[] evidence_ids;
        }

        [Serializable]
        public sealed class PoseTolerances
        {
            public float position_m, rotation_deg;
        }

        [Serializable]
        sealed class SupportDelivery
        {
            public string schema, status, worker_id, session_id, clock_id, created_utc, coordinate_frame;
            public string support_id, target_part, reason, task_label, part_label, target_label, phase;
            public string dialogue_action, dialogue_text;
            public SupportPlan support_plan;
            public AssemblyDefinitionReference assembly_definition_ref;
            public PoseCorrection pose_correction;
            public string[] evidence_ids;
            public double at_s;
            public long sequence;
            public bool has_positions, has_part_origin_target, has_rotations;
            public Vector3 part_position, target_position, part_origin_target;
            public Quaternion part_rotation, target_rotation;
        }

        [Serializable]
        sealed class ReceiverVersion
        {
            public string schema, session_id, version;
            public int sequence;
        }

        [Serializable]
        sealed class VoicePacket
        {
            public string pcm, version, role, stream_id, kind, compatible_version;
            public bool state_compatible;
            public long sequence;
            public int gap_before;
        }

        sealed class QueuedVoicePacket
        {
            public VoicePacket packet;
            public float receivedAt;
        }

        public SceneObservationRecorder recorder;
        public SceneTokenWorkSupportView supportView;
        public SceneTokenAudio.PcReceiverView receiverView;
        [Tooltip("Use unity_endpoint printed by Start-SceneTokenSystem.ps1 (the LAN IP for another device)")]
        public string endpoint = "http://127.0.0.1:8765";
        [Tooltip("Copy the session access key when connecting to a LAN-bound PC session.")]
        public string accessKey;
        public AudioSource voiceOutput;
        public bool receiveLearnerVoice = true;
        [Tooltip("Microphone capture is opt-in. Enable only after microphone permission and privacy are confirmed.")]
        public bool transmitMicrophone;
        public bool recognizeMicrophoneSpeech = true;
        public string microphoneDeviceName;
        [Range(.1f, .3f)] public float microphonePacketSeconds = .2f;
        [Range(2, 32)] public int maxQueuedVoicePackets = 12;
        public float supportPollSeconds = .5f;
        [Min(.01f)] public float poseBatchIntervalSeconds = .05f;
        [Range(1, 128)] public int maxObservationBatch = 64;
        public string LastTransportError { get; private set; }

        readonly Queue<string> pending = new Queue<string>();
        readonly Queue<string> pendingVoiceSend = new Queue<string>();
        readonly Queue<QueuedVoicePacket> pendingVoicePlayback = new Queue<QueuedVoicePacket>();
        readonly Dictionary<string, long> playedVoiceSequence = new Dictionary<string, long>();
        Coroutine pump;
        Coroutine voicePump, voicePlaybackPump, microphonePump, voiceUploadPump;
        bool pumping;
        bool importantPending;
        AudioClip microphoneClip;
        string activeMicrophoneDevice, microphoneStreamId;
        string latestTokenVersion;
        long microphonePacketSequence, microphoneSampleOffset;
        AudioClip activeVoiceClip;
        bool microphonePermissionRejected;
        float retryMicrophoneAt;

        void ReleaseMicrophone()
        {
            if (!string.IsNullOrEmpty(activeMicrophoneDevice) && Microphone.IsRecording(activeMicrophoneDevice))
                Microphone.End(activeMicrophoneDevice);
            if (microphoneClip) Destroy(microphoneClip);
            microphoneClip = null;
            activeMicrophoneDevice = null;
            microphonePump = null;
            retryMicrophoneAt = Time.realtimeSinceStartup + 2f;
        }

        void OnEnable()
        {
            microphonePermissionRejected = false;
            if (!recorder) recorder = GetComponent<SceneObservationRecorder>();
            if (!supportView) supportView = GetComponent<SceneTokenWorkSupportView>();
            if (!receiverView) receiverView = GetComponentInChildren<SceneTokenAudio.PcReceiverView>(true);
            if (receiverView) receiverView.remoteUpdates = true;
            if (recorder) recorder.ObservationWritten += Enqueue;
            pump = StartCoroutine(Pump());
            if (receiveLearnerVoice)
            {
                if (!voiceOutput)
                {
                    voiceOutput = gameObject.AddComponent<AudioSource>();
                    voiceOutput.playOnAwake = false;
                    voiceOutput.spatialBlend = 0f;
                }
                voicePump = StartCoroutine(VoicePump());
                voicePlaybackPump = StartCoroutine(VoicePlaybackPump());
            }
            if (transmitMicrophone) microphonePump = StartCoroutine(MicrophonePump());
        }

        void OnDisable()
        {
            if (recorder) recorder.ObservationWritten -= Enqueue;
            if (pump != null) StopCoroutine(pump);
            if (voicePump != null) StopCoroutine(voicePump);
            if (voicePlaybackPump != null) StopCoroutine(voicePlaybackPump);
            if (microphonePump != null) StopCoroutine(microphonePump);
            if (voiceUploadPump != null) StopCoroutine(voiceUploadPump);
            pumping = false;
            ReleaseMicrophone();
            if (voiceOutput)
            {
                voiceOutput.Stop();
                if (voiceOutput.clip == activeVoiceClip) voiceOutput.clip = null;
            }
            if (activeVoiceClip) Destroy(activeVoiceClip);
            activeVoiceClip = null;
            pendingVoiceSend.Clear();
            pendingVoicePlayback.Clear();
            pump = null;
            voicePump = voicePlaybackPump = microphonePump = voiceUploadPump = null;
        }

        void Enqueue(string json)
        {
            if (string.IsNullOrEmpty(json)) return;
            lock (pending)
            {
                pending.Enqueue(json);
                if (!IsPoseObservation(json)) importantPending = true;
            }
        }

        void Update()
        {
            if (transmitMicrophone && recorder && recorder.Recording && microphonePump == null
                && !microphonePermissionRejected && Time.realtimeSinceStartup >= retryMicrophoneAt)
                microphonePump = StartCoroutine(MicrophonePump());
            else if (!transmitMicrophone && microphonePump != null)
            {
                StopCoroutine(microphonePump);
                ReleaseMicrophone();
                pendingVoiceSend.Clear();
                if (voiceUploadPump != null) StopCoroutine(voiceUploadPump);
                voiceUploadPump = null;
            }
        }

        IEnumerator Pump()
        {
            var nextSupportPoll = 0f;
            var nextReceiverPoll = 0f;
            var nextPoseBatch = 0f;
            while (enabled)
            {
                string[] batch = null;
                lock (pending)
                {
                    if (pending.Count > 0)
                    {
                        if (importantPending || Time.unscaledTime >= nextPoseBatch)
                        {
                            var rows = pending.ToArray();
                            var count = Math.Min(Math.Max(1, maxObservationBatch), rows.Length);
                            batch = new string[count];
                            Array.Copy(rows, batch, count);
                        }
                    }
                }
                if (batch != null && !pumping)
                {
                    pumping = true;
                    bool failed = false;
                    using (var request = Post("unity-observations", BuildBatch(batch)))
                    {
                        yield return request.SendWebRequest();
                        if (request.result == UnityWebRequest.Result.Success)
                        {
                            lock (pending)
                            {
                                foreach (var row in batch)
                                    if (pending.Count > 0 && pending.Peek() == row) pending.Dequeue();
                                importantPending = false;
                                foreach (var queued in pending)
                                    if (!IsPoseObservation(queued)) { importantPending = true; break; }
                            }
                            LastTransportError = null;
                            nextPoseBatch = Time.unscaledTime + Mathf.Max(.01f, poseBatchIntervalSeconds);
                        }
                        else { LastTransportError = request.error; failed = true; }
                    }
                    pumping = false;
                    if (failed) yield return new WaitForSecondsRealtime(1f);
                }

                if (recorder && recorder.Recording && Time.unscaledTime >= nextSupportPoll)
                {
                    nextSupportPoll = Time.unscaledTime + Mathf.Max(.1f, supportPollSeconds);
                    using (var request = Post("unity-support-poll", "{}"))
                    {
                        yield return request.SendWebRequest();
                        if (request.result == UnityWebRequest.Result.Success)
                        {
                            try { ApplyDelivery(request.downloadHandler.text); }
                            catch (IOException e) { LastTransportError = e.Message; }
                            catch (UnauthorizedAccessException e) { LastTransportError = e.Message; }
                        }
                        else LastTransportError = request.error;
                    }
                }
                if (recorder && recorder.Recording && Time.unscaledTime >= nextReceiverPoll)
                {
                    nextReceiverPoll = Time.unscaledTime + Mathf.Max(.1f, supportPollSeconds);
                    using (var request = Post("unity-view", "{}"))
                    {
                        yield return request.SendWebRequest();
                        if (request.result == UnityWebRequest.Result.Success)
                        {
                            try
                            {
                                var state = JsonUtility.FromJson<ReceiverVersion>(request.downloadHandler.text);
                                if (state != null && state.schema == "pc-receiver-unity/2"
                                    && !string.IsNullOrEmpty(state.session_id) && !string.IsNullOrEmpty(state.version))
                                {
                                    bool receiverChanged = receiverView
                                        && (state.session_id != receiverView.SessionId
                                            || state.sequence > receiverView.Sequence);
                                    if (receiverChanged && !receiverView.Apply(request.downloadHandler.text))
                                        LastTransportError = "Receiver rejected invalid state";
                                    else
                                    {
                                        latestTokenVersion = state.version;
                                        LastTransportError = null;
                                    }
                                }
                            }
                            catch (ArgumentException e) { LastTransportError = e.Message; }
                        }
                        else LastTransportError = request.error;
                    }
                }
                yield return null;
            }
        }

        IEnumerator VoicePump()
        {
            while (enabled)
            {
                if (!recorder || !recorder.Recording || !voiceOutput)
                {
                    yield return new WaitForSecondsRealtime(.25f);
                    continue;
                }
                using (var request = Post("listen", "{\"role\":\"learner\",\"timeout_s\":0.1}"))
                {
                    yield return request.SendWebRequest();
                    if (request.result == UnityWebRequest.Result.Success)
                    {
                        try
                        {
                            var packet = JsonUtility.FromJson<VoicePacket>(request.downloadHandler.text);
                            if (packet != null && !string.IsNullOrEmpty(packet.pcm))
                            {
                                if (packet.kind == "support" && !string.IsNullOrEmpty(latestTokenVersion)
                                    && packet.version != latestTokenVersion)
                                {
                                    if (packet.state_compatible && packet.compatible_version == latestTokenVersion)
                                        packet.version = packet.compatible_version;
                                    else
                                    {
                                        LastTransportError = "Stale support audio dropped";
                                        continue;
                                    }
                                }
                                if (!string.IsNullOrEmpty(packet.stream_id) && packet.sequence > 0)
                                {
                                    var previous = playedVoiceSequence.TryGetValue(packet.stream_id, out var last)
                                        ? last : 0;
                                    if (packet.sequence <= previous) continue;
                                    if (packet.gap_before > 0 || packet.sequence > previous + 1)
                                        LastTransportError = "Voice packet gap: " + packet.stream_id;
                                    playedVoiceSequence[packet.stream_id] = packet.sequence;
                                }
                                if (pendingVoicePlayback.Count >= Mathf.Max(2, maxQueuedVoicePackets))
                                {
                                    pendingVoicePlayback.Dequeue();
                                    LastTransportError = "Voice playback buffer overflow; oldest packet dropped";
                                }
                                pendingVoicePlayback.Enqueue(new QueuedVoicePacket {
                                    packet = packet, receivedAt = Time.realtimeSinceStartup
                                });
                            }
                        }
                        catch (Exception e) { LastTransportError = "Voice receive failed: " + e.Message; }
                    }
                    else if (request.responseCode != 409) LastTransportError = request.error;
                }
                yield return null;
            }
        }

        IEnumerator VoicePlaybackPump()
        {
            while (enabled)
            {
                if (!voiceOutput || pendingVoicePlayback.Count == 0)
                {
                    yield return null;
                    continue;
                }
                var queued = pendingVoicePlayback.Dequeue();
                if (queued.packet.kind == "support" && !string.IsNullOrEmpty(latestTokenVersion)
                    && queued.packet.version != latestTokenVersion)
                {
                    LastTransportError = "Stale support audio dropped before playback";
                    continue;
                }
                if (Time.realtimeSinceStartup - queued.receivedAt > 1f)
                {
                    LastTransportError = queued.packet.kind == "support"
                        ? "Stale support audio dropped" : "Expired conversation audio dropped";
                    continue;
                }
                AudioClip clip = null;
                try
                {
                    var bytes = Convert.FromBase64String(queued.packet.pcm);
                    if (bytes.Length == 0 || bytes.Length % 2 != 0 || bytes.Length > 16000)
                        throw new FormatException("Expected at most 500 ms of PCM16");
                    var samples = new float[bytes.Length / 2];
                    for (var i = 0; i < samples.Length; i++)
                    {
                        short value = (short)(bytes[i * 2] | bytes[i * 2 + 1] << 8);
                        samples[i] = value / 32768f;
                    }
                    clip = AudioClip.Create("Scene Token remote voice", samples.Length, 1, 16000, false);
                    clip.SetData(samples, 0);
                    activeVoiceClip = clip;
                    voiceOutput.Stop();
                    voiceOutput.clip = clip;
                    voiceOutput.Play();
                }
                catch (Exception e) { LastTransportError = "Voice playback failed: " + e.Message; }
                if (clip)
                {
                    var duration = clip.length / Mathf.Max(.1f, Mathf.Abs(voiceOutput.pitch));
                    yield return new WaitForSecondsRealtime(duration);
                    voiceOutput.Stop();
                    if (activeVoiceClip == clip) activeVoiceClip = null;
                    if (voiceOutput.clip == clip) voiceOutput.clip = null;
                    Destroy(clip);
                    LastTransportError = null;
                }
            }
        }

        IEnumerator MicrophonePump()
        {
            yield return null; // Assign the coroutine handle before any early exit.
            retryMicrophoneAt = Time.realtimeSinceStartup + 2f;
            if (!Application.HasUserAuthorization(UserAuthorization.Microphone))
            {
                yield return Application.RequestUserAuthorization(UserAuthorization.Microphone);
                if (!Application.HasUserAuthorization(UserAuthorization.Microphone))
                {
                    LastTransportError = "Microphone permission was not granted";
                    microphonePermissionRejected = true;
                    microphonePump = null;
                    yield break;
                }
            }
            while (enabled && (!recorder || !recorder.Recording)) yield return null;
            var devices = Microphone.devices;
            if (devices == null || devices.Length == 0)
            {
                LastTransportError = "No microphone device is available";
                microphonePump = null;
                yield break;
            }
            activeMicrophoneDevice = string.IsNullOrWhiteSpace(microphoneDeviceName)
                ? devices[0] : microphoneDeviceName.Trim();
            if (Array.IndexOf(devices, activeMicrophoneDevice) < 0)
            {
                LastTransportError = "Configured microphone device was not found";
                activeMicrophoneDevice = null;
                microphonePump = null;
                yield break;
            }
            microphoneStreamId = Guid.NewGuid().ToString("N");
            microphonePacketSequence = 0;
            microphoneSampleOffset = 0;
            microphoneClip = Microphone.Start(activeMicrophoneDevice, true, 2, 16000);
            if (!microphoneClip)
            {
                LastTransportError = "Unity microphone did not start";
                Microphone.End(activeMicrophoneDevice);
                activeMicrophoneDevice = null;
                microphonePump = null;
                yield break;
            }
            var deadline = Time.realtimeSinceStartup + 5f;
            while (Microphone.GetPosition(activeMicrophoneDevice) <= 0)
            {
                if (Time.realtimeSinceStartup >= deadline || !recorder || !recorder.Recording)
                {
                    LastTransportError = "Microphone did not produce samples";
                    ReleaseMicrophone();
                    yield break;
                }
                yield return null;
            }
            var inputRate = microphoneClip.frequency;
            var channels = microphoneClip.channels;
            var packetSeconds = Mathf.Clamp(microphonePacketSeconds, .1f, .3f);
            var inputFramesPerPacket = Mathf.Max(1, Mathf.RoundToInt(inputRate * packetSeconds));
            var outputFramesPerPacket = Mathf.Max(1, Mathf.RoundToInt(16000 * packetSeconds));
            var readPosition = Microphone.GetPosition(activeMicrophoneDevice);
            while (enabled && transmitMicrophone && recorder && recorder.Recording
                   && Microphone.IsRecording(activeMicrophoneDevice))
            {
                var writePosition = Microphone.GetPosition(activeMicrophoneDevice);
                var available = (writePosition - readPosition + microphoneClip.samples) % microphoneClip.samples;
                if (available < inputFramesPerPacket) { yield return null; continue; }
                if (available > microphoneClip.samples - inputFramesPerPacket)
                {
                    var droppedFrames = available - inputFramesPerPacket;
                    readPosition = (writePosition - inputFramesPerPacket + microphoneClip.samples)
                        % microphoneClip.samples;
                    microphoneSampleOffset += Mathf.RoundToInt(droppedFrames * 16000f / inputRate);
                    LastTransportError = "Microphone ring buffer overran; a sample gap was recorded";
                }
                var input = new float[inputFramesPerPacket * channels];
                if (!ReadMicrophoneFrames(microphoneClip, readPosition, inputFramesPerPacket, input))
                {
                    LastTransportError = "Unable to read microphone ring buffer";
                    yield return null;
                    continue;
                }
                readPosition = (readPosition + inputFramesPerPacket) % microphoneClip.samples;
                var pcm = ResampleToPcm16(input, inputFramesPerPacket, channels, outputFramesPerPacket);
                var startSample = microphoneSampleOffset;
                microphoneSampleOffset += outputFramesPerPacket;
                var capture = "{\"clock\":\"unity-microphone-sample-clock/16000-hz\",\"sample_rate_hz\":16000,"
                    + "\"duration_s\":" + (outputFramesPerPacket / 16000.0).ToString("R", System.Globalization.CultureInfo.InvariantCulture)
                    + ",\"start_sample\":" + startSample + ",\"end_sample\":" + microphoneSampleOffset
                    + ",\"observation_clock_id\":\"" + recorder.SessionId + "/unity-monotonic\","
                    + "\"observed_at_s\":" + recorder.ElapsedSeconds.ToString("R", System.Globalization.CultureInfo.InvariantCulture)
                    + ",\"mapping\":\"chunk-read-completion; mic-to-observation offset uncalibrated\"}";
                var currentVersion = receiverView && !string.IsNullOrEmpty(receiverView.Version)
                    ? receiverView.Version : latestTokenVersion;
                if (string.IsNullOrEmpty(currentVersion))
                {
                    LastTransportError = "Waiting for the current Scene Token before sending microphone audio";
                    yield return null;
                    continue;
                }
                var body = "{\"role\":\"learner\",\"stream_id\":\"" + microphoneStreamId
                    + "\",\"sequence\":" + (++microphonePacketSequence)
                    + ",\"version\":\"" + currentVersion + "\",\"pcm\":\""
                    + Convert.ToBase64String(pcm) + "\",\"asr\":" + (recognizeMicrophoneSpeech ? "true" : "false")
                    + ",\"capture\":" + capture + "}";
                if (pendingVoiceSend.Count >= Mathf.Max(2, maxQueuedVoicePackets))
                {
                    pendingVoiceSend.Dequeue();
                    LastTransportError = "Voice send buffer overflow; oldest packet dropped";
                }
                pendingVoiceSend.Enqueue(body);
                if (voiceUploadPump == null) voiceUploadPump = StartCoroutine(VoiceUploadPump());
                yield return null;
            }
            ReleaseMicrophone();
        }

        IEnumerator VoiceUploadPump()
        {
            while (enabled && pendingVoiceSend.Count > 0)
            {
                var body = pendingVoiceSend.Dequeue();
                var accepted = false;
                for (var attempt = 0; attempt < 3 && enabled; attempt++)
                {
                    using (var request = Post("voice", body))
                    {
                        yield return request.SendWebRequest();
                        if (request.result == UnityWebRequest.Result.Success)
                        {
                            accepted = true;
                            LastTransportError = null;
                            break;
                        }
                        LastTransportError = "Voice send failed: " + request.error;
                        if (request.responseCode == 409) break;
                    }
                    yield return new WaitForSecondsRealtime(.25f * (attempt + 1));
                }
                if (!accepted)
                {
                    yield return new WaitForSecondsRealtime(.25f);
                }
            }
            voiceUploadPump = null;
        }

        static bool ReadMicrophoneFrames(AudioClip clip, int start, int frames, float[] destination)
        {
            var first = Math.Min(frames, clip.samples - start);
            var channels = clip.channels;
            var firstData = new float[first * channels];
            if (!clip.GetData(firstData, start)) return false;
            Array.Copy(firstData, destination, firstData.Length);
            var remaining = frames - first;
            if (remaining <= 0) return true;
            var secondData = new float[remaining * channels];
            if (!clip.GetData(secondData, 0)) return false;
            Array.Copy(secondData, 0, destination, firstData.Length, secondData.Length);
            return true;
        }

        static byte[] ResampleToPcm16(float[] input, int inputFrames, int channels, int outputFrames)
        {
            var bytes = new byte[outputFrames * 2];
            for (var i = 0; i < outputFrames; i++)
            {
                var position = outputFrames == 1 ? 0f : i * (inputFrames - 1f) / (outputFrames - 1f);
                var left = Mathf.FloorToInt(position);
                var right = Math.Min(inputFrames - 1, left + 1);
                var blend = position - left;
                var sample = 0f;
                for (var channel = 0; channel < channels; channel++)
                    sample += Mathf.Lerp(input[left * channels + channel], input[right * channels + channel], blend);
                sample /= Math.Max(1, channels);
                var pcm = SceneObservationRecorder.ToPcm16(sample);
                bytes[i * 2] = (byte)(pcm & 0xff);
                bytes[i * 2 + 1] = (byte)((pcm >> 8) & 0xff);
            }
            return bytes;
        }

        static bool IsPoseObservation(string json)
        {
            try
            {
                var row = JsonUtility.FromJson<SceneObservation>(json);
                return row != null && row.kind == "pose";
            }
            catch { return false; }
        }

        static string BuildBatch(string[] rows)
        {
            var json = new StringBuilder("{\"schema\":\"unity-scene-observation-batch/1\",\"observations\":[");
            for (var i = 0; i < rows.Length; i++)
            {
                if (i > 0) json.Append(',');
                json.Append(rows[i]);
            }
            return json.Append("]}").ToString();
        }

        UnityWebRequest Post(string route, string json)
        {
            var request = UnityWebRequest.Post(endpoint.TrimEnd('/') + "/" + route, json, "application/json");
            request.timeout = 5;
            request.SetRequestHeader("Accept", "application/json");
            if (!string.IsNullOrWhiteSpace(accessKey)) request.SetRequestHeader("X-Scene-Token-Key", accessKey.Trim());
            return request;
        }

        void ApplyDelivery(string json)
        {
            SupportDelivery delivery;
            try { delivery = JsonUtility.FromJson<SupportDelivery>(json); }
            catch (ArgumentException e) { LastTransportError = e.Message; return; }
            if (delivery == null || delivery.schema != "scene-token-support-delivery/1" || !recorder) return;
            var folder = Path.GetDirectoryName(recorder.OutputPath);
            if (string.IsNullOrEmpty(folder)) return;
            var activePath = Path.Combine(folder, "support-worker.active");
            var messagePath = Path.Combine(folder, "support-latest.json");
            if ((delivery.status != "hold" && delivery.status != "guide")
                || delivery.session_id != recorder.SessionId
                || delivery.clock_id != recorder.SessionId + "/unity-monotonic"
                || delivery.sequence <= 0 || delivery.sequence != recorder.Count)
            {
                if (File.Exists(activePath)) File.Delete(activePath);
                return;
            }
            delivery.schema = "scene-token-work-support/1";
            delivery.worker_id = "pc-loop";
            var text = JsonUtility.ToJson(delivery);
            AtomicWrite(activePath, "pc-loop");
            AtomicWrite(messagePath, text);
        }

        static void AtomicWrite(string path, string content)
        {
            var temporary = path + ".bridge.tmp";
            File.WriteAllText(temporary, content, new UTF8Encoding(false));
            if (File.Exists(path)) File.Replace(temporary, path, null);
            else File.Move(temporary, path);
        }
    }
}
