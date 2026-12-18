using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using UnityEngine;
using Stopwatch = System.Diagnostics.Stopwatch;

namespace SceneTokenAudio.Capture
{
    [Serializable]
    public sealed class SceneObservation
    {
        public string schema = "unity-scene-observation/1";
        public string session_id, clock_id, coordinate_frame = "unity_world", execution_mode;
        public string support_condition;
        public string event_id, kind, source, evidence_note, source_event_id;
        public long sequence;
        public double observed_at_s;
        public double audio_at_s;
        public string actor_id, object_id, process_id, utterance_id, action, process_state;
        public string relation_id, relation_kind, subject_id, target_id;
        public bool known, has_position;
        public Vector3 position;
        public string listener_id;
        public float distance_m, occlusion;
        public bool occlusion_known;
    }

    // Observation only. No inferred installer, ASR, process completion or semantic targets.
    public sealed class SceneObservationRecorder : MonoBehaviour
    {
        public event Action<string> ObservationWritten;
        public string OutputPath { get; private set; }
        public string LastError { get; private set; }
        public string SessionId { get; private set; }
        public bool Recording => writer != null;
        public int Count { get; private set; }
        public double ElapsedSeconds => elapsed.Elapsed.TotalSeconds;
        public string SupportCondition { get; private set; }
        StreamWriter writer;
        readonly Stopwatch elapsed = new Stopwatch();
        string mode;
        readonly Dictionary<string, bool> relationIds = new Dictionary<string, bool>();
        readonly Dictionary<string, string> relationIdentity = new Dictionary<string, string>();
        readonly HashSet<string> speech = new HashSet<string>();
        readonly Dictionary<string, int> speechStarts = new Dictionary<string, int>();
        readonly Dictionary<string, int> closedSpeech = new Dictionary<string, int>();
        readonly Dictionary<string, SceneObservation> transcripts = new Dictionary<string, SceneObservation>();
        readonly HashSet<string> confirmedReplies = new HashSet<string>();
        readonly HashSet<string> confirmedQuestions = new HashSet<string>();
        public static bool Present(string s) => !string.IsNullOrWhiteSpace(s) && s != "unknown" && s != "not_applicable";
        public bool HasRelation(string id) => relationIds.ContainsKey(id);
        public static void WritePcm16(string path, float[] samples, int channels, int rate)
        {
            using var writer = new BinaryWriter(new FileStream(path, FileMode.CreateNew));
            WritePcm16Header(writer, samples.Length * sizeof(short), channels, rate);
            foreach (float sample in samples) writer.Write(ToPcm16(sample));
        }

        public static short ToPcm16(float sample) =>
            (short)Mathf.RoundToInt(Mathf.Clamp(sample, -1, 1) * short.MaxValue);

        public static void WritePcm16Header(BinaryWriter writer, int bytes, int channels, int rate)
        {
            writer.Write(Encoding.ASCII.GetBytes("RIFF"));
            writer.Write(36 + bytes);
            writer.Write(Encoding.ASCII.GetBytes("WAVEfmt "));
            writer.Write(16);
            writer.Write((short)1);
            writer.Write((short)channels);
            writer.Write(rate);
            writer.Write(rate * channels * sizeof(short));
            writer.Write((short)(channels * sizeof(short)));
            writer.Write((short)16);
            writer.Write(Encoding.ASCII.GetBytes("data"));
            writer.Write(bytes);
        }

        public void Begin(string directory = null, string executionMode = "unity_runtime_unverified",
            string supportCondition = null)
        {
            if (Recording) throw new InvalidOperationException("Capture is already active");
            if (executionMode != "unity_runtime_unverified" && executionMode != "unity_pc_automation")
                throw new ArgumentException("An explicit supported execution mode is required");
            if (supportCondition != null && supportCondition != "none" && supportCondition != "proposed" && supportCondition != "baseline")
                throw new ArgumentException("Unsupported trial condition");
            SupportCondition = supportCondition;
            SessionId = Guid.NewGuid().ToString("N"); mode = executionMode;
            directory = directory ?? Path.Combine(Application.persistentDataPath, "SceneTokenObservations", SessionId);
            Directory.CreateDirectory(directory);
            OutputPath = Path.Combine(directory, "observations.jsonl");
            writer = new StreamWriter(new FileStream(OutputPath, FileMode.CreateNew, FileAccess.Write, FileShare.Read), new UTF8Encoding(false), 65536);
            elapsed.Restart(); Count = 0; LastError = null;
            relationIds.Clear(); relationIdentity.Clear(); speech.Clear();
            speechStarts.Clear(); closedSpeech.Clear(); transcripts.Clear(); confirmedReplies.Clear();
            confirmedQuestions.Clear();
            Append(new SceneObservation { kind = "session_start", source = "recorder", known = true });
        }

        public void Append(SceneObservation record) => Append(record, false);

        void Append(SceneObservation record, bool buffer)
        {
            if (!Recording) throw new InvalidOperationException("Start capture first");
            if (record == null || !Present(record.kind) || !Present(record.source)) throw new ArgumentException("Kind/source required");
            record.session_id = SessionId; record.clock_id = SessionId + "/unity-monotonic";
            record.execution_mode = mode; record.sequence = Count + 1;
            record.support_condition = SupportCondition;
            record.event_id = SessionId + "/" + record.sequence;
            record.observed_at_s = ElapsedSeconds;
            try
            {
                var json = JsonUtility.ToJson(record);
                writer.WriteLine(json);
                if (!buffer) writer.Flush();
                Count++;
                try { ObservationWritten?.Invoke(json); }
                catch (Exception e) { Debug.LogError("Observation transport enqueue failed: " + e.Message); }
            }
            catch (Exception e) { LastError = e.Message; writer.Dispose(); writer = null; throw; }
        }

        public void Pose(string entity, string category, Vector3 position, string source = "unity_transform", string sourceEvent = null,
            bool buffer = false)
        {
            if (!Present(entity) || (category != "actor" && category != "object") ||
                !float.IsFinite(position.x) || !float.IsFinite(position.y) || !float.IsFinite(position.z))
                throw new ArgumentException("Finite pose and declared identity required");
            Append(new SceneObservation { kind = "pose", actor_id = category == "actor" ? entity : null,
                object_id = category == "object" ? entity : null, position = position, has_position = true,
                known = true, source = source, source_event_id = sourceEvent }, buffer);
        }

        [Serializable]
        sealed class TrackingPose
        {
            public string frame = "xr_tracking_origin";
            public Vector3 position;
            public Quaternion rotation;
        }

        public void Orientation(string entity, string category, Quaternion rotation, string source, bool buffer = false)
        {
            if (!Present(entity) || (category != "actor" && category != "object") || !ValidRotation(rotation))
                throw new ArgumentException("Orientation needs a declared entity and a unit quaternion");
            Append(new SceneObservation {
                kind = "native", action = category + "_orientation", known = true, source = source,
                actor_id = category == "actor" ? entity : null, object_id = category == "object" ? entity : null,
                evidence_note = JsonUtility.ToJson(rotation)
            }, buffer);
        }

        public void HandTracking(string hand, bool tracked, Vector3 position, Quaternion rotation, bool buffer = false)
        {
            if (hand != "left" && hand != "right")
                throw new ArgumentException("Unknown XR hand");
            if (tracked && (!float.IsFinite(position.x) || !float.IsFinite(position.y) ||
                            !float.IsFinite(position.z) || !ValidRotation(rotation)))
                throw new ArgumentException("Invalid XR hand pose");
            Append(new SceneObservation {
                kind = "native", action = "hand_pose", source = "xr_controller_tracking",
                subject_id = hand, known = tracked,
                evidence_note = tracked ? JsonUtility.ToJson(new TrackingPose { position = position, rotation = rotation }) : null
            }, buffer);
        }

        static bool ValidRotation(Quaternion value) =>
            float.IsFinite(value.x) && float.IsFinite(value.y) && float.IsFinite(value.z) && float.IsFinite(value.w)
            && Mathf.Abs(Quaternion.Dot(value, value) - 1f) < .001f;

        public void Operation(string action, string obj, string actor = null, string target = null, string sourceEvent = null)
        {
            if (!Present(obj) || Array.IndexOf(new[] { "grab", "release", "attach", "detach" }, action) < 0)
                throw new ArgumentException("Observed operation/object required");
            Append(new SceneObservation { kind = "operation", action = action, object_id = obj,
                actor_id = Present(actor) ? actor : null, target_id = Present(target) ? target : null,
                known = true, source = "assembly_callback", source_event_id = sourceEvent });
        }

        public void SpatialPair(string speaker, string listener, float distance, float occlusion, string sourceEvent = null)
        {
            if (!Present(speaker) || !Present(listener) || !float.IsFinite(distance) || distance < 0 ||
                !float.IsFinite(occlusion) || occlusion < -1 || occlusion > 1) throw new ArgumentException("Invalid spatial pair");
            Append(new SceneObservation { kind = "spatial_pair", actor_id = speaker, listener_id = listener,
                distance_m = distance, occlusion = occlusion, occlusion_known = occlusion >= 0,
                known = true, source = "unity_spatial_collector", source_event_id = sourceEvent });
        }

        public void Process(string phase, string state, string source = "explicit_phase_marker", string sourceEvent = null, string detail = null)
        {
            if (!Present(phase) || state != null && Array.IndexOf(new[] { "not_started", "started", "completed" }, state) < 0)
                throw new ArgumentException("Phase and supported state required");
            Append(new SceneObservation { kind = "process", process_id = phase, process_state = state,
                known = state != null, source = source, source_event_id = sourceEvent, evidence_note = detail });
        }

        public void Speech(string actor, string utterance, bool start, double? audioAt = null)
        {
            if (!Present(actor) || !Present(utterance)) throw new ArgumentException("Speaker/utterance required");
            string key = actor + "\u001f" + utterance;
            if (start ? speech.Contains(key) : !speech.Contains(key)) throw new InvalidOperationException("Speech marker lifecycle mismatch");
            if (audioAt.HasValue && (!double.IsFinite(audioAt.Value) || audioAt.Value < 0 || audioAt.Value > ElapsedSeconds))
                throw new ArgumentException("Audio timing must use the current capture clock");
            Append(new SceneObservation { kind = "speech", actor_id = actor, utterance_id = utterance,
                action = start ? "start" : "end", source = audioAt.HasValue ? "microphone_vad" : "manual_speech_marker", known = true,
                audio_at_s = audioAt ?? 0,
                evidence_note = audioAt.HasValue ? "Local endpoint microphone; speaker identity is not inferred" : "Explicit start/end marker; no microphone/ASR claim" });
            if (start) speech.Add(key); else speech.Remove(key);
            if (start)
            {
                speechStarts[key] = Count;
                closedSpeech.Remove(key);
            }
            else closedSpeech[key] = Count;
        }

        public void Transcript(string actor, string utterance, string text, string audioHash = null)
        {
            if (!Present(actor) || !Present(utterance) || !Present(text) || text.Length > 2000
                || !closedSpeech.ContainsKey(actor + "\u001f" + utterance) || transcripts.ContainsKey(utterance))
                throw new ArgumentException("Transcript requires a unique completed utterance and declared speaker");
            if (audioHash != null)
            {
                if (audioHash.Length != 64) throw new ArgumentException("Invalid WAV hash");
                foreach (char c in audioHash)
                    if (!Uri.IsHexDigit(c)) throw new ArgumentException("Invalid WAV hash");
            }
            var record = new SceneObservation { kind = "native", action = "speech_transcript",
                actor_id = actor, utterance_id = utterance, source_event_id = audioHash, known = true,
                source = audioHash == null ? "manual_transcript" : "external_asr_transcript", evidence_note = text.Trim() };
            Append(record);
            transcripts.Add(utterance, record);
        }

        public void CorrectTranscript(string actor, string utterance, string text)
        {
            if (!Present(actor) || !Present(utterance) || !Present(text) || text.Length > 2000
                || !closedSpeech.ContainsKey(actor + "\u001f" + utterance)
                || !transcripts.TryGetValue(utterance, out SceneObservation previous) || previous.actor_id != actor
                || confirmedQuestions.Contains(utterance) || confirmedReplies.Contains(utterance))
                throw new ArgumentException("Correct an existing transcript from the declared speaker before target confirmation");
            var record = new SceneObservation { kind = "native", action = "speech_transcript_corrected",
                actor_id = actor, utterance_id = utterance, source_event_id = previous.event_id, known = true,
                source = "operator_transcript_correction", evidence_note = text.Trim() };
            Append(record);
            transcripts[utterance] = record;
        }

        public void ConfirmSpeechTarget(string actor, string question, string reply, string part, string phase, bool automatic = false)
        {
            string questionKey = actor + "\u001f" + question;
            string replyKey = actor + "\u001f" + reply;
            if (!Present(actor) || !Present(question) || !Present(reply) || !Present(part) || !Present(phase)
                || question == reply || confirmedReplies.Contains(reply)
                || !transcripts.TryGetValue(question, out SceneObservation questionTranscript)
                || !transcripts.TryGetValue(reply, out SceneObservation replyTranscript)
                || questionTranscript.actor_id != actor || replyTranscript.actor_id != actor
                || !closedSpeech.TryGetValue(questionKey, out int questionEnd) || !closedSpeech.ContainsKey(replyKey)
                || !speechStarts.TryGetValue(replyKey, out int replyStart) || questionEnd >= replyStart)
                throw new ArgumentException("Use two ordered, completed transcripts from the same declared speaker and a new reply");
            Append(new SceneObservation { kind = "native", action = "speech_target_confirmed",
                source = automatic ? "solo_auto_explicit_reply" : "operator_verified_reply", actor_id = actor, subject_id = question, utterance_id = reply,
                object_id = part, process_id = phase, known = true });
            confirmedReplies.Add(reply);
            confirmedQuestions.Add(question);
        }

        public void Relation(string action, string id, string kind = null, string subject = null, string target = null)
        {
            if (!Present(id) || Array.IndexOf(new[] { "add", "update", "retract" }, action) < 0) throw new ArgumentException("Relation action/ID required");
            bool exists = relationIds.TryGetValue(id, out bool active);
            if (action == "add" ? exists : !exists || !active) throw new InvalidOperationException("Relation lifecycle mismatch; use a new ID after withdrawal");
            if (action != "retract")
            {
                if (Array.IndexOf(new[] { "refers_to", "assigned_to", "requires", "refers_to_part", "uses_part" }, kind) < 0 || !Present(subject))
                    throw new ArgumentException("Relation kind/subject required");
                string identity = kind + "\u001f" + subject;
                if (exists && relationIdentity[id] != identity) throw new InvalidOperationException("Cannot change relation identity");
                relationIdentity[id] = identity;
            }
            Append(new SceneObservation { kind = "relation", action = action, relation_id = id,
                relation_kind = kind, subject_id = subject, target_id = Present(target) ? target : null,
                known = action == "retract" || Present(target), source = "explicit_relation_declaration" });
            relationIds[id] = action != "retract";
        }

        public void Flush() => writer?.Flush();

        public void Missing(string detail) => Append(new SceneObservation { kind = "gap", source = "capture_health", known = false, evidence_note = detail });
        public void End()
        {
            if (!Recording) return;
            Append(new SceneObservation { kind = "session_end", source = "recorder", known = true });
            writer.Dispose(); writer = null;
        }
        void OnDisable() { if (Recording) { Missing("component_disabled; capture interrupted"); End(); } }
    }
}
