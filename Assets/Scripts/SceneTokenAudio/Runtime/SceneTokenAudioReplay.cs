using System;
using System.Diagnostics;
using System.Security.Cryptography;
using System.Text;
using UnityEngine;

namespace SceneTokenAudio
{
    [Serializable]
    public sealed class SemanticAudioFrame
    {
        public string schema, sessionId, sourceSha256, speakerId, listenerId, utteranceId, processId, evidenceId, reason;
        public double at = double.NaN, validUntil = double.NaN;
        public int sequence = -1;
        public bool known, speaking, relevant, occlusionKnown, distanceKnown;
        public float occlusion = float.NaN, distance = float.NaN;
    }

    [Serializable]
    public sealed class SemanticAudioReplayData
    {
        public string schema, sessionId, sourceSha256, speakerId, listenerId;
        public SemanticAudioFrame[] frames;
    }

    // The Python receiver decodes the context wire. Unity consumes its derived view,
    // paired with the exact source Token bytes; this is not a C# context decoder.
    public sealed class SceneTokenAudioReplay : MonoBehaviour
    {
        public SemanticSpatialAudio route;
        public TextAsset tokenFile, replayFile;
        public bool autoReplay = true;
        public SemanticAudioReplayData Data { get; private set; }
        public string LastError { get; private set; }
        public double LoadMs { get; private set; }
        public double LastApplyMs { get; private set; }
        private double origin;
        private int applied = -1;

        private static bool Finite(double value) => !double.IsNaN(value) && !double.IsInfinity(value);
        private static bool Present(string value) => !string.IsNullOrWhiteSpace(value);
        private static string Hash(byte[] bytes)
        {
            using (var sha = SHA256.Create()) return BitConverter.ToString(sha.ComputeHash(bytes)).Replace("-", "").ToLowerInvariant();
        }

        public bool Load(byte[] source, string replayJson)
        {
            long start = Stopwatch.GetTimestamp();
            Data = null; applied = -1;
            if (route) route.ClearRestored();
            try
            {
                if (!route || !route.source || source == null) throw new ArgumentException("Missing route or source Token");
                var data = JsonUtility.FromJson<SemanticAudioReplayData>(replayJson);
                if (data == null || data.schema != "scene-token-audio-replay/1" || !Present(data.sessionId) ||
                    data.sourceSha256 != Hash(source) || data.speakerId != route.source.sourceId ||
                    data.listenerId != route.listenerId || data.frames == null || data.frames.Length == 0)
                    throw new ArgumentException("Invalid schema, source hash, session or route");
                double last = -1; int seq = -1;
                foreach (var f in data.frames)
                {
                    if (f == null || f.schema != "scene-token-audio-view/1" || f.sessionId != data.sessionId ||
                        f.sourceSha256 != data.sourceSha256 || f.speakerId != data.speakerId || f.listenerId != data.listenerId ||
                        !Finite(f.at) || f.at < 0 || f.at <= last || f.sequence < 0 || f.sequence < seq ||
                        !Finite(f.validUntil) || !Present(f.reason) ||
                        (f.occlusionKnown && (!Finite(f.occlusion) || f.occlusion < 0 || f.occlusion > 1)) ||
                        (f.distanceKnown && (!Finite(f.distance) || f.distance < 0)) ||
                        (f.known && (!f.occlusionKnown || f.validUntil <= f.at || !Present(f.evidenceId) ||
                            !Present(f.utteranceId) || !Present(f.processId))))
                        throw new ArgumentException("Invalid frame, evidence, freshness or ordering");
                    last = f.at; seq = f.sequence;
                }
                Data = data; LastError = null; origin = Time.realtimeSinceStartupAsDouble;
                return true;
            }
            catch (Exception e) { LastError = e.Message; return false; }
            finally { LoadMs = (Stopwatch.GetTimestamp() - start) * 1000d / Stopwatch.Frequency; }
        }

        public bool ApplyAt(double replayTime)
        {
            long start = Stopwatch.GetTimestamp();
            if (Data == null || !route || !Finite(replayTime) || replayTime < 0)
            { if (route) route.ClearRestored(); return false; }
            int index = -1;
            for (int i = 0; i < Data.frames.Length && Data.frames[i].at <= replayTime; i++) index = i;
            if (index < 0) { route.ClearRestored(); return false; }
            route.ApplyRestored(Data.frames[index], replayTime);
            applied = index;
            LastApplyMs = (Stopwatch.GetTimestamp() - start) * 1000d / Stopwatch.Frequency;
            return true;
        }

        private void Start()
        {
            if (tokenFile && replayFile) Load(tokenFile.bytes, replayFile.text);
        }
        private void Update()
        {
            if (!autoReplay || Data == null) return;
            double elapsed = Time.realtimeSinceStartupAsDouble - origin;
            if (applied + 1 < Data.frames.Length && Data.frames[applied + 1].at <= elapsed) ApplyAt(elapsed);
        }
        private void OnDisable() { if (route) route.ClearRestored(); }
    }
}
