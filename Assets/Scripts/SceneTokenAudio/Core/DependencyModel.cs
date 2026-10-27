using System;
using System.Collections.Generic;

namespace SceneTokenAudio
{
    public enum RecipientMode { Baseline, Priority, TaskAware, Dependency, Proposed }
    public enum ProcessState { Pending, InProgress, Completed, Blocked }
    public enum SpeechIntent { Information, Completion, Warning, Request }

    // Pre-labelled speech semantics for the initial experiment; no speech recognition implied.
    [Serializable]
    public sealed class DependencySceneToken
    {
        public string utteranceId;
        public string speakerId;
        public string targetProcessId;
        public SpeechIntent intent;
        public bool hasStateChange;
        public ProcessState before;
        public ProcessState after;
        public float priority;
        public SceneToken spatialObservation;
    }

    [Serializable]
    public sealed class WorkProcess
    {
        public string id;
        public string assignee;
        public ProcessState state;
        public string[] prerequisites = new string[0];
    }

    public sealed class DependencyModel
    {
        public readonly WorkProcess[] Processes;
        private readonly Dictionary<string, WorkProcess> byId = new Dictionary<string, WorkProcess>();

        public DependencyModel(WorkProcess[] processes)
        {
            if (processes == null) throw new ArgumentNullException(nameof(processes));
            Processes = processes;
            foreach (var process in processes)
            {
                if (process == null || string.IsNullOrWhiteSpace(process.id) || byId.ContainsKey(process.id))
                    throw new ArgumentException("Process IDs must be nonempty and unique.");
                if (!Enum.IsDefined(typeof(ProcessState), process.state) || process.prerequisites == null)
                    throw new ArgumentException("Invalid process state or prerequisites.");
                byId.Add(process.id, process);
            }
            foreach (var process in processes)
                foreach (string prerequisite in process.prerequisites)
                    if (prerequisite == null || !byId.ContainsKey(prerequisite))
                        throw new ArgumentException("Unknown prerequisite.");
            foreach (var process in processes) Visit(process.id, new HashSet<string>(), new HashSet<string>());
        }

        private void Visit(string id, HashSet<string> visiting, HashSet<string> visited)
        {
            if (visited.Contains(id)) return;
            if (!visiting.Add(id)) throw new ArgumentException("Process dependencies must be acyclic.");
            foreach (string prerequisite in byId[id].prerequisites) Visit(prerequisite, visiting, visited);
            visiting.Remove(id);
            visited.Add(id);
        }

        public WorkProcess Find(string id) => id != null && byId.TryGetValue(id, out var process) ? process : null;

        public HashSet<string> Descendants(string id)
        {
            var result = new HashSet<string>();
            if (Find(id) == null) return result;
            var queue = new Queue<string>();
            queue.Enqueue(id);
            while (queue.Count > 0)
            {
                string parent = queue.Dequeue();
                foreach (var process in Processes)
                    if (Array.IndexOf(process.prerequisites, parent) >= 0 && result.Add(process.id))
                        queue.Enqueue(process.id);
            }
            return result;
        }

        public static DependencyModel DroneAssembly() => new DependencyModel(new[]
        {
            New("frame", "A"), New("motors", "A", "frame"),
            New("controller", "B", "frame"), New("wiring", "B", "motors", "controller"),
            New("propellers", "A", "motors"), New("safety", "C", "wiring", "propellers"),
            New("power", "C", "safety"), New("operation", "C", "power")
        });

        private static WorkProcess New(string id, string assignee, params string[] prerequisites) =>
            new WorkProcess { id = id, assignee = assignee, prerequisites = prerequisites };
    }
}
