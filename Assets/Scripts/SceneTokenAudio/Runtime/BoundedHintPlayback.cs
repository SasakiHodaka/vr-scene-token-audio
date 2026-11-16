using System;
using System.Collections.Generic;
using UnityEngine;

namespace SceneTokenAudio
{
    // Main-thread-only, dedicated source for local recorded/TTS hints; never use the voice-call source.
    public sealed class BoundedHintPlayback : MonoBehaviour
    {
        public AudioSource output;
        [Range(1, 32)] public int capacity = 4;
        private sealed class Hint
        {
            public string id;
            public AudioClip clip;
            public double deadline;
            public int revision;
        }
        private readonly List<Hint> pending = new List<Hint>();
        private Hint playing;
        private int revision;
        public int PendingCount => pending.Count;
        public int RejectedCount { get; private set; }
        public int ExpiredCount { get; private set; }
        public int StartedCount { get; private set; }
        public double LastQueueWaitMs { get; private set; }
        private readonly Dictionary<string, double> queuedAt = new Dictionary<string, double>();

        public bool Enqueue(string id, AudioClip clip, int stateRevision, double validForSeconds)
        {
            if (!isActiveAndEnabled || !output || !clip || string.IsNullOrWhiteSpace(id) ||
                stateRevision != revision || double.IsNaN(validForSeconds) ||
                double.IsInfinity(validForSeconds) || validForSeconds <= 0)
                return Reject();
            double now = Time.realtimeSinceStartupAsDouble;
            Prune(now);
            if ((playing != null && playing.id == id) || pending.Exists(h => h.id == id) ||
                pending.Count >= Mathf.Clamp(capacity, 1, 32)) return Reject();
            pending.Add(new Hint { id = id, clip = clip, revision = stateRevision,
                deadline = now + validForSeconds });
            queuedAt.Add(id, now);
            return true;
        }

        // The authoritative task-state owner must call this for every relevant state change.
        public void SetStateRevision(int value)
        {
            if (value < revision) throw new ArgumentException("State revisions must be monotonic.");
            if (value == revision) return;
            revision = value;
            CancelAll();
        }

        private bool Reject() { RejectedCount++; return false; }
        private void Prune(double now)
        {
            for (int i = pending.Count - 1; i >= 0; i--)
                if (!pending[i].clip || pending[i].deadline <= now || pending[i].revision != revision)
                {
                    queuedAt.Remove(pending[i].id);
                    pending.RemoveAt(i);
                    ExpiredCount++;
                }
        }
        private void Update()
        {
            double now = Time.realtimeSinceStartupAsDouble;
            Prune(now);
            if (!output) { CancelAll(); return; }
            if (playing != null)
            {
                if (playing.deadline <= now || playing.revision != revision)
                { output.Stop(); ExpiredCount++; playing = null; }
                else if (output.isPlaying) return;
                else playing = null;
            }
            if (pending.Count == 0 || output.isPlaying) return;
            playing = pending[0];
            pending.RemoveAt(0);
            LastQueueWaitMs = (now - queuedAt[playing.id]) * 1000;
            queuedAt.Remove(playing.id);
            output.loop = false;
            output.clip = playing.clip;
            output.Play();
            StartedCount++;
        }
        public void CancelAll()
        {
            if (playing != null && output) { output.Stop(); output.clip = null; }
            playing = null;
            pending.Clear();
            queuedAt.Clear();
        }
        private void OnDisable() => CancelAll();
    }
}
