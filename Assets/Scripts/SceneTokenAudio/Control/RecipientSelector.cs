using System;
using System.Collections.Generic;

namespace SceneTokenAudio
{
    public static class RecipientSelector
    {
        // State has already been committed to the shared model when selection is evaluated.
        public static HashSet<string> Select(DependencySceneToken token, DependencyModel model,
            RecipientMode mode, IEnumerable<string> participants, float priorityThreshold = 0.6f)
        {
            if (token == null || model == null || participants == null) throw new ArgumentNullException();
            if (!Enum.IsDefined(typeof(RecipientMode), mode)) throw new ArgumentOutOfRangeException(nameof(mode));
            if (string.IsNullOrWhiteSpace(token.utteranceId) || string.IsNullOrWhiteSpace(token.speakerId) ||
                model.Find(token.targetProcessId) == null ||
                !Enum.IsDefined(typeof(SpeechIntent), token.intent) ||
                !Enum.IsDefined(typeof(ProcessState), token.before) || !Enum.IsDefined(typeof(ProcessState), token.after) ||
                float.IsNaN(token.priority) || token.priority < 0 || token.priority > 1 ||
                float.IsNaN(priorityThreshold) || priorityThreshold < 0 || priorityThreshold > 1)
                throw new ArgumentException("Invalid labelled Scene Token or threshold.");
            var eligible = new HashSet<string>(participants);
            eligible.RemoveWhere(string.IsNullOrWhiteSpace);
            eligible.Remove(token.speakerId);
            var result = new HashSet<string>();
            if (mode == RecipientMode.Baseline) return result;
            if (mode == RecipientMode.Priority)
                return token.priority >= priorityThreshold ? eligible : result;

            if (mode == RecipientMode.TaskAware)
            {
                var target = model.Find(token.targetProcessId);
                if (target.state == ProcessState.InProgress && eligible.Contains(target.assignee)) result.Add(target.assignee);
                return result;
            }

            var affected = model.Descendants(token.targetProcessId);
            if (mode == RecipientMode.Proposed && (!token.hasStateChange || token.before == token.after)) return result;
            bool regression = token.before == ProcessState.Completed && token.after != ProcessState.Completed;
            bool blocking = token.after == ProcessState.Blocked || regression;
            foreach (var process in model.Processes)
            {
                if (!affected.Contains(process.id) || !eligible.Contains(process.assignee)) continue;
                // Static Dependency deliberately ignores execution state. Proposed prunes completed
                // branches unless an anomaly invalidates previous work and requires rechecking.
                if (mode == RecipientMode.Proposed && !blocking && process.state == ProcessState.Completed) continue;
                result.Add(process.assignee);
            }
            return result;
        }
    }
}
