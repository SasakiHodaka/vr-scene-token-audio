using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;
using SceneTokenAudio.Capture;

namespace SceneTokenAudio
{
    [Serializable] public class PcReceiverPart { public string id, target; public float x, y, z; public bool has_rotation, attached, held; public Quaternion rotation; }
    [Serializable] public class PcReceiverOrderSpine { public string id; public string[] targets, evidence_ids; }
    [Serializable] public class PcReceiverHeldPart { public string id, event_id; }
    [Serializable] public class PcReceiverRejection { public string part, target_id, event_id; public double at_s; }
    [Serializable] public class PcReceiverSpeechContext { public PcReceiverHeldPart[] held_parts; public PcReceiverRejection latest_rejection; public PcReceiverRejection[] recent_rejections; }
    [Serializable] public class PcReceiverSummaryEvent { public string part, event_id; public double at_s; }
    [Serializable] public class PcReceiverSpeechSummary { public string schema; public bool failure_ambiguous; public PcReceiverSummaryEvent current_target; public PcReceiverHeldPart[] held_parts; public PcReceiverSummaryEvent[] recent_rejections; }
    [Serializable] public class PcReceiverProcessState { public string name, value; }
    [Serializable] public class PcReceiverAssemblyDefinitionReference { public string definition_id, version; }
    [Serializable] public class PcReceiverReadyStep { public string phase, part, mount; public bool repeatable; public string[] required_tools, tool_evidence_ids; }
    [Serializable] public class PcReceiverBlockedStep { public string phase, observed_target; public string[] missing_prerequisites, required_tools; public bool physical_attachment_present; }
    [Serializable] public class PcReceiverToolBlockedStep { public string phase, part, reason; public string[] required_tools, missing_tools, unknown_tools, evidence_ids; }
    [Serializable] public class PcReceiverInvalidatedStep { public string phase, part, target_id; public string[] missing_prerequisites, evidence_ids; public bool physical_attachment_preserved; }
    [Serializable] public class PcReceiverMisattachedStep { public string phase, part, observed_target; public string[] expected_targets, evidence_ids; }
    [Serializable] public class PcReceiverAssemblyProgress
    {
        public string schema, status, reason, frame, derivation, definition_id, definition_version, active_phase;
        public string[] completed_phases;
        public PcReceiverReadyStep[] ready_steps;
        public PcReceiverBlockedStep[] blocked_steps;
        public PcReceiverToolBlockedStep[] tool_blocked_steps;
        public PcReceiverInvalidatedStep[] invalidated_steps;
        public PcReceiverMisattachedStep[] misattached_steps;
    }
    [Serializable] public class PcReceiverSnapshot
    {
        public string schema, session_id, version;
        public int sequence;
        public PcReceiverPart[] parts;
        public PcReceiverOrderSpine[] operation_target_order;
        public PcReceiverSpeechContext speech_context;
        public PcReceiverSpeechSummary speech_summary;
        public PcReceiverProcessState[] observed_process_states;
        public PcReceiverAssemblyDefinitionReference assembly_definition_ref;
        public PcReceiverAssemblyProgress assembly_progress;
    }
    [Serializable] public class PcReceiverMesh { public string id; public GameObject prefab; }

    public class PcReceiverView : MonoBehaviour
    {
        public string path = "SceneTokenLogs/receiver-unity.json";
        public SceneObservationRecorder recorder;
        [Tooltip("State arrives through SceneTokenHttpBridge instead of the file watcher.")]
        public bool remoteUpdates;
        public Vector3 positionOffset;
        public PcReceiverMesh[] meshes;
        readonly Dictionary<string, GameObject> objects = new Dictionary<string, GameObject>();
        readonly HashSet<string> retiredSessions = new HashSet<string>();
        readonly Queue<string> retiredSessionOrder = new Queue<string>();
        string session;
        string version;
        int sequence;
        public int Sequence => sequence;
        public string Version => version;
        public string SessionId => session;
        public int TrackedObjectCount => objects.Count;
        public PcReceiverOrderSpine[] OperationTargetOrder { get; private set; } = Array.Empty<PcReceiverOrderSpine>();
        public PcReceiverSpeechContext SpeechContext { get; private set; } = new PcReceiverSpeechContext();
        public PcReceiverSpeechSummary SpeechSummary { get; private set; } = new PcReceiverSpeechSummary();
        public PcReceiverProcessState[] ObservedProcessStates { get; private set; } = Array.Empty<PcReceiverProcessState>();
        public PcReceiverAssemblyDefinitionReference AssemblyDefinitionRef { get; private set; }
        public PcReceiverAssemblyProgress AssemblyProgress { get; private set; }
        public bool Apply(string json)
        {
            var data = JsonUtility.FromJson<PcReceiverSnapshot>(json);
            if (data == null || (data.schema != "pc-receiver-unity/1" && data.schema != "pc-receiver-unity/2") || string.IsNullOrEmpty(data.session_id) || data.parts == null || data.sequence <= 0 || (data.schema == "pc-receiver-unity/2" && data.speech_summary == null) || retiredSessions.Contains(data.session_id) || (session == data.session_id && data.sequence <= sequence)) return false;
            if (data.assembly_progress != null && data.assembly_progress.status == "available"
                && !string.IsNullOrEmpty(data.assembly_progress.definition_id)
                && (data.assembly_definition_ref == null
                    || data.assembly_definition_ref.definition_id != data.assembly_progress.definition_id
                    || data.assembly_definition_ref.version != data.assembly_progress.definition_version)) return false;
            var ids = new HashSet<string>();
            bool sessionChanged = session != null && session != data.session_id;
            foreach (var part in data.parts)
                if (part == null || string.IsNullOrEmpty(part.id) || !ids.Add(part.id) || !Finite(part.x) || !Finite(part.y) || !Finite(part.z) || (part.has_rotation && (!Finite(part.rotation.x) || !Finite(part.rotation.y) || !Finite(part.rotation.z) || !Finite(part.rotation.w) || Quaternion.Dot(part.rotation, part.rotation) < 0.000001f))) return false;
            // Validate the complete incoming snapshot before retiring or clearing the
            // current session. A malformed replacement must not destroy good state.
            if (sessionChanged)
            {
                RetireSession(session);
                ClearView();
            }
            foreach (var part in data.parts)
            {
                if (!objects.TryGetValue(part.id, out var obj))
                {
                    GameObject prefab = null;
                    if (meshes != null) foreach (var entry in meshes) if (entry != null && entry.id == part.id) { prefab = entry.prefab; break; }
                    obj = prefab != null ? Instantiate(prefab, transform) : GameObject.CreatePrimitive(PrimitiveType.Cube);
                    obj.transform.SetParent(transform, false);
                    if (prefab == null) obj.transform.localScale = Vector3.one * .15f;
                    obj.name = prefab != null ? "mesh" : "proxy";
                    objects.Add(part.id, obj);
                }
                bool proxy = obj.name.EndsWith("[proxy]") || obj.name == "proxy";
                obj.name = part.id + (part.attached ? " [attached: " + part.target + "]" : " [unattached/unknown]")
                    + (part.held ? " [held]" : "") + (proxy ? " [proxy]" : " [mesh prefab]");
                obj.transform.localPosition = new Vector3(part.x, part.y, part.z) + positionOffset;
                obj.transform.localRotation = part.has_rotation ? part.rotation.normalized : Quaternion.identity;
            }
            var removed = new List<string>();
            foreach (var pair in objects) if (!ids.Contains(pair.Key)) { Destroy(pair.Value); removed.Add(pair.Key); }
            foreach (var id in removed) objects.Remove(id);
            session = data.session_id; version = data.version; sequence = data.sequence;
            OperationTargetOrder = data.operation_target_order ?? Array.Empty<PcReceiverOrderSpine>();
            SpeechContext = data.speech_context ?? new PcReceiverSpeechContext();
            SpeechSummary = data.speech_summary ?? new PcReceiverSpeechSummary();
            ObservedProcessStates = data.observed_process_states ?? Array.Empty<PcReceiverProcessState>();
            AssemblyDefinitionRef = data.assembly_definition_ref;
            AssemblyProgress = data.assembly_progress;
            if (AssemblyProgress != null)
            {
                AssemblyProgress.completed_phases = AssemblyProgress.completed_phases ?? Array.Empty<string>();
                AssemblyProgress.ready_steps = AssemblyProgress.ready_steps ?? Array.Empty<PcReceiverReadyStep>();
                AssemblyProgress.blocked_steps = AssemblyProgress.blocked_steps ?? Array.Empty<PcReceiverBlockedStep>();
                AssemblyProgress.tool_blocked_steps = AssemblyProgress.tool_blocked_steps ?? Array.Empty<PcReceiverToolBlockedStep>();
                AssemblyProgress.invalidated_steps = AssemblyProgress.invalidated_steps ?? Array.Empty<PcReceiverInvalidatedStep>();
                AssemblyProgress.misattached_steps = AssemblyProgress.misattached_steps ?? Array.Empty<PcReceiverMisattachedStep>();
                foreach (var step in AssemblyProgress.ready_steps)
                {
                    if (step == null) continue;
                    step.required_tools = step.required_tools ?? Array.Empty<string>();
                    step.tool_evidence_ids = step.tool_evidence_ids ?? Array.Empty<string>();
                }
                foreach (var step in AssemblyProgress.tool_blocked_steps)
                {
                    if (step == null) continue;
                    step.required_tools = step.required_tools ?? Array.Empty<string>();
                    step.missing_tools = step.missing_tools ?? Array.Empty<string>();
                    step.unknown_tools = step.unknown_tools ?? Array.Empty<string>();
                    step.evidence_ids = step.evidence_ids ?? Array.Empty<string>();
                }
            }
            return true;
        }
        static bool Finite(float value) => !float.IsNaN(value) && !float.IsInfinity(value);
        void RetireSession(string retired)
        {
            if (!retiredSessions.Add(retired)) return;
            retiredSessionOrder.Enqueue(retired);
            while (retiredSessionOrder.Count > 32)
                retiredSessions.Remove(retiredSessionOrder.Dequeue());
        }
        void Update()
        {
            if (remoteUpdates) return;
            string snapshotPath = recorder && !string.IsNullOrEmpty(recorder.OutputPath)
                ? Path.Combine(Path.GetDirectoryName(recorder.OutputPath), "receiver-unity.json") : path;
            try
            {
                if (File.Exists(snapshotPath)) Apply(File.ReadAllText(snapshotPath));
                else if (session != null) ClearView();
            }
            catch (IOException) { }
            catch (ArgumentException) { }
        }
        void ClearView()
        {
            foreach (var obj in objects.Values) Destroy(obj);
            objects.Clear(); session = null; version = null; sequence = 0;
            OperationTargetOrder = Array.Empty<PcReceiverOrderSpine>();
            SpeechContext = new PcReceiverSpeechContext();
            SpeechSummary = new PcReceiverSpeechSummary();
            ObservedProcessStates = Array.Empty<PcReceiverProcessState>();
            AssemblyDefinitionRef = null;
            AssemblyProgress = null;
        }
    }
}
