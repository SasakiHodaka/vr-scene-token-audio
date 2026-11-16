using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.IO;
using System.Text;
using System.Threading.Tasks;
using UnityEngine;

namespace SceneTokenAudio
{
    // Serialization/deserialization on caller thread; bounded background disk writer.
    // One journal per file. CloseAsync must be awaited by the owner before process shutdown.
    public sealed class SupportAttemptJournal
    {
        private sealed class Write
        {
            public string json;
            public TaskCompletionSource<bool> completion;
        }
        private readonly BlockingCollection<Write> queue;
        private readonly Task worker;
        private readonly List<SupportAttempt> records = new List<SupportAttempt>();
        private readonly HashSet<string> ids = new HashSet<string>();
        private readonly Dictionary<string, ResearchSplit> sessionSplits = new Dictionary<string, ResearchSplit>();
        private volatile string error;
        private readonly int maxRecords;
        public string Error => error;
        public string Path { get; }
        public SupportAttemptJournal(string path, int capacity = 128, int maxRecords = 10000)
        {
            if (capacity < 1 || maxRecords < 1) throw new ArgumentOutOfRangeException(nameof(capacity));
            this.maxRecords = maxRecords;
            Path = System.IO.Path.GetFullPath(path);
            // Fail on damaged logs; never silently learn from a partially parsed file.
            if (File.Exists(Path))
                foreach (string line in File.ReadLines(Path))
                {
                    if (string.IsNullOrWhiteSpace(line)) continue;
                    var record = JsonUtility.FromJson<SupportAttempt>(line);
                    SupportLearning.Validate(record);
                    if (sessionSplits.TryGetValue(record.sessionId, out var prior) && prior != record.split)
                        throw new InvalidDataException("Session spans training and evaluation splits.");
                    sessionSplits[record.sessionId] = record.split;
                    if (!ids.Add(record.attemptId)) throw new InvalidDataException("Duplicate attempt ID.");
                    records.Add(record);
                    if (records.Count > maxRecords) throw new InvalidDataException("Journal record limit exceeded; archive explicitly.");
                }
            queue = new BlockingCollection<Write>(capacity);
            worker = Task.Run(() => RunWriter());
        }
        private void RunWriter()
        {
            StreamWriter writer = null;
            try
            {
                foreach (var item in queue.GetConsumingEnumerable())
                {
                    try
                    {
                        if (error != null) { item.completion?.TrySetResult(false); continue; }
                        if (writer == null)
                        {
                            Directory.CreateDirectory(System.IO.Path.GetDirectoryName(Path));
                            writer = new StreamWriter(new FileStream(Path, FileMode.Append, FileAccess.Write,
                                FileShare.Read), new UTF8Encoding(false));
                        }
                        if (item.json != null) writer.WriteLine(item.json);
                        writer.Flush();
                        item.completion?.TrySetResult(true);
                    }
                    catch (Exception exception)
                    { error = exception.Message; item.completion?.TrySetResult(false); }
                }
            }
            finally { writer?.Dispose(); }
        }
        // Main thread only. Accepted means queued, not yet flushed; FlushAsync is the checkpoint.
        public bool TryAppend(SupportAttempt item)
        {
            SupportLearning.Validate(item);
            if (error != null || ids.Contains(item.attemptId) || queue.IsAddingCompleted || records.Count >= maxRecords) return false;
            if (sessionSplits.TryGetValue(item.sessionId, out var prior) && prior != item.split) return false;
            string json = JsonUtility.ToJson(item);
            if (!queue.TryAdd(new Write { json = json })) return false;
            ids.Add(item.attemptId);
            sessionSplits[item.sessionId] = item.split;
            records.Add(JsonUtility.FromJson<SupportAttempt>(json));
            return true;
        }
        public SupportAttempt[] Snapshot()
        {
            var copy = new SupportAttempt[records.Count];
            for (int i = 0; i < copy.Length; i++) copy[i] = JsonUtility.FromJson<SupportAttempt>(JsonUtility.ToJson(records[i]));
            return copy;
        }
        // Copy only the bounded matching tail during live training, not the entire journal.
        public SupportAttempt[] RecentTrainingHistory(string learner, string process, string taskVersion,
            int level, bool synthetic, string tokenSchemaVersion, int limit)
        {
            if (limit < 1 || limit > 100) throw new ArgumentOutOfRangeException(nameof(limit));
            var matching = new List<SupportAttempt>();
            for (int i = records.Count - 1; i >= 0 && matching.Count < limit; i--)
            {
                var item = records[i];
                if (item.split != ResearchSplit.Training || item.outcome == AttemptOutcome.Undetermined ||
                    item.learnerId != learner || item.processId != process || item.taskVersion != taskVersion ||
                    item.level != level || item.synthetic != synthetic || item.tokenSchemaVersion != tokenSchemaVersion) continue;
                matching.Add(JsonUtility.FromJson<SupportAttempt>(JsonUtility.ToJson(item)));
            }
            matching.Reverse();
            return matching.ToArray();
        }
        public Task<bool> FlushAsync()
        {
            var checkpoint = new TaskCompletionSource<bool>(TaskCreationOptions.RunContinuationsAsynchronously);
            if (queue.IsAddingCompleted || !queue.TryAdd(new Write { completion = checkpoint })) checkpoint.SetResult(false);
            return checkpoint.Task;
        }
        public async Task<bool> CloseAsync()
        {
            queue.CompleteAdding();
            await worker.ConfigureAwait(false);
            return error == null;
        }
    }
}
