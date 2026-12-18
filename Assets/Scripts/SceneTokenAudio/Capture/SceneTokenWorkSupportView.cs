using System;
using System.Globalization;
using System.IO;
using UnityEngine;
using UnityEngine.Rendering;

namespace SceneTokenAudio.Capture
{
    // Presentation only. The worker makes every work decision from a projected Token.
    public sealed class SceneTokenWorkSupportView : MonoBehaviour
    {
        [Serializable]
        public sealed class Message
        {
            public string schema, worker_id, session_id, clock_id, support_id, created_utc, status, reason;
            public string coordinate_frame;
            public string task_label, part_label, target_label, phase;
            public string dialogue_action, dialogue_text;
            public string[] evidence_ids;
            public double at_s;
            public long sequence;
            public bool has_positions, has_part_origin_target, has_rotations;
            public Vector3 part_position, target_position, part_origin_target;
            public Quaternion part_rotation, target_rotation;
        }

        [Serializable]
        sealed class Presentation
        {
            public string session_id, clock_id, support_id, event_type, displayed_utc, status, reason, method;
            public string displayed_text, dialogue_action;
            public string[] evidence_ids;
            public double unity_displayed_at_s, token_at_s;
            public long token_sequence;
        }

        const string Schema = "scene-token-work-support/1";
        public SceneObservationRecorder recorder;
        public string PresentationError { get; private set; }
        public string DisplayedSupportId { get; private set; }
        public string DisplayedStatus { get; private set; }
        public string VisibleInstruction => text && text.gameObject.activeInHierarchy ? text.text : null;
        public string WaitingInstruction { get; set; }
        float nextRead;
        GameObject content;
        TextMesh text;
        LineRenderer partRing, targetRing, partGoalRing, arrow, rotationArc;
        Material material;
        Font displayFont;
        Message displayed;
        Message lastAccepted;
        string activeSession;

        public static bool IsCurrent(Message message, string session, DateTimeOffset now)
        {
            return message != null && message.schema == Schema && !string.IsNullOrEmpty(session)
                && message.session_id == session && message.clock_id == session + "/unity-monotonic"
                && !string.IsNullOrEmpty(message.support_id) && message.sequence > 0
                && (message.status == "hold" || message.status == "complete" || message.status == "guide")
                && (message.status != "guide" || message.has_positions && message.evidence_ids != null && message.evidence_ids.Length > 0
                    && Finite(message.part_position) && Finite(message.target_position)
                    && (!message.has_part_origin_target || Finite(message.part_origin_target))
                    && (!message.has_rotations || Valid(message.part_rotation) && Valid(message.target_rotation)))
                && DateTimeOffset.TryParse(message.created_utc, CultureInfo.InvariantCulture, DateTimeStyles.None, out var created)
                && (now - created).TotalSeconds >= -1 && (now - created).TotalSeconds <= 3;
        }

        static bool Finite(Vector3 value) =>
            float.IsFinite(value.x) && float.IsFinite(value.y) && float.IsFinite(value.z);

        static bool Valid(Quaternion value)
        {
            if (!float.IsFinite(value.x) || !float.IsFinite(value.y)
                || !float.IsFinite(value.z) || !float.IsFinite(value.w)) return false;
            double normSquared = (double)value.x * value.x + (double)value.y * value.y
                + (double)value.z * value.z + (double)value.w * value.w;
            return normSquared >= .5 && normSquared <= 1.5;
        }

        void Update()
        {
            if (Time.unscaledTime >= nextRead)
            {
                nextRead = Time.unscaledTime + .2f;
                Poll();
            }
            if (content && content.activeSelf && text && Camera.main is Camera camera)
            {
                text.transform.position = camera.ViewportToWorldPoint(new Vector3(.10f, .86f, 1.2f));
                text.transform.rotation = camera.transform.rotation;
            }
        }

        void OnGUI()
        {
            if (UnityEngine.XR.XRSettings.isDeviceActive || string.IsNullOrEmpty(WaitingInstruction)
                || !recorder || !recorder.Recording || VisibleInstruction != null) return;
            GUI.Box(new Rect(12, 12, Mathf.Clamp(Screen.width - 24, 1, 380), 44), WaitingInstruction);
        }

        void Poll()
        {
            if (!recorder || !recorder.Recording) { Clear("capture-ended"); return; }
            if (recorder.SupportCondition == "none" || recorder.SupportCondition == "baseline")
            { Clear("condition-without-support"); return; }
            if (activeSession != recorder.SessionId)
            {
                Clear("session-changed");
                lastAccepted = null;
                activeSession = recorder.SessionId;
            }
            var folder = Path.GetDirectoryName(recorder.OutputPath);
            Message message = null;
            var workerPath = Path.Combine(folder, "support-worker.active");
            if (File.Exists(workerPath))
            {
                try
                {
                    var path = Path.Combine(folder, "support-latest.json");
                    if (File.Exists(path))
                    {
                        var worker = File.ReadAllText(workerPath);
                        using var stream = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete);
                        using var reader = new StreamReader(stream);
                        message = JsonUtility.FromJson<Message>(reader.ReadToEnd());
                        if (message == null || message.worker_id != worker || string.IsNullOrEmpty(worker))
                            message = null;
                    }
                }
                catch (IOException e) { PresentationError = e.Message; }
                catch (ArgumentException e) { PresentationError = e.Message; }
            }
            if (!IsCurrent(message, activeSession, DateTimeOffset.UtcNow)
                || message.sequence > recorder.Count || !double.IsFinite(message.at_s)
                || (message.worker_id == "pc-loop" ? message.sequence != recorder.Count
                    : recorder.ElapsedSeconds - message.at_s > 3)
                || message.at_s > recorder.ElapsedSeconds + 1
                || (lastAccepted != null && (message.sequence < lastAccepted.sequence ||
                    message.sequence == lastAccepted.sequence && message.at_s < lastAccepted.at_s)))
            { Clear("support-unavailable"); return; }
            lastAccepted = message;
            if (displayed != null && message.support_id == displayed.support_id
                && message.at_s == displayed.at_s && message.sequence == displayed.sequence) return;
            if (!Apply(message)) Clear("renderer-unavailable");
        }

        bool Apply(Message message)
        {
            if (!Camera.main) return false;
            if (!content && !CreateView()) return false;
            if (displayed != null && displayed.support_id != message.support_id) Clear("decision-replaced");
            content.SetActive(true);
            bool guide = message.status == "guide";
            partRing.enabled = targetRing.enabled = arrow.enabled = guide;
            partGoalRing.enabled = guide && message.has_part_origin_target;
            rotationArc.enabled = guide && message.has_rotations;
            var partGoalPosition = message.has_part_origin_target ? message.part_origin_target : message.target_position;
            if (guide)
            {
                DrawRing(partRing, message.part_position, .075f);
                DrawRing(targetRing, message.target_position, .045f);
                if (message.has_part_origin_target) DrawRing(partGoalRing, message.part_origin_target, .06f);
                Vector3 from = message.part_position + Vector3.up * .04f;
                Vector3 to = partGoalPosition + Vector3.up * .04f;
                Vector3 back = (from - to).normalized;
                Vector3 wing = Vector3.Cross(back, Vector3.up).normalized * .025f;
                if (wing.sqrMagnitude < .00001f) wing = Vector3.right * .025f;
                Vector3 basePoint = to + back * .06f;
                arrow.SetPositions(new[] { from, to, basePoint + wing, to, basePoint - wing });
                if (message.has_rotations)
                {
                    var delta = (message.target_rotation.normalized * Quaternion.Inverse(message.part_rotation.normalized)).normalized;
                    if (delta.w < 0f) delta = new Quaternion(-delta.x, -delta.y, -delta.z, -delta.w);
                    delta.ToAngleAxis(out var angle, out var axis);
                    if (axis.sqrMagnitude < .00001f) axis = Vector3.up;
                    var tangent = Vector3.Cross(axis.normalized, Vector3.up);
                    if (tangent.sqrMagnitude < .00001f) tangent = Vector3.right;
                    tangent.Normalize();
                    for (int i = 0; i < rotationArc.positionCount; i++)
                    {
                        float fraction = i / (float)(rotationArc.positionCount - 1);
                        rotationArc.SetPosition(i, message.part_position + Quaternion.AngleAxis(angle * fraction, axis.normalized) * tangent * .07f);
                    }
                }
            }
            var movement = partGoalPosition - message.part_position;
            var movementLabel = "Move " + movement.magnitude.ToString("F3", CultureInfo.InvariantCulture)
                + " m (X " + SignedMeters(movement.x) + ", Y " + SignedMeters(movement.y)
                + ", Z " + SignedMeters(movement.z) + ")";
            text.text = message.task_label + "  |  " + (message.phase ?? "unconfirmed") + "\n"
                + (guide ? message.part_label + "  →  " + message.target_label
                        + "\n" + movementLabel + (string.IsNullOrEmpty(message.coordinate_frame) ? "" : " [" + message.coordinate_frame + "]")
                        + (message.has_rotations ? "\nRotate " + Mathf.Abs(Quaternion.Angle(message.part_rotation, message.target_rotation)).ToString("F0") + "°" : "")
                        + (string.IsNullOrEmpty(message.dialogue_text) ? "" : "\n" + message.dialogue_text)
                    : message.status == "complete" ? "Step complete"
                    : message.dialogue_action == "status" && !string.IsNullOrEmpty(message.part_label)
                        ? message.part_label + "\n" + message.dialogue_text
                    : !string.IsNullOrEmpty(message.part_label)
                        ? message.part_label + (string.IsNullOrEmpty(message.target_label) ? "" : " → " + message.target_label)
                            + "\n" + (message.dialogue_text ?? "")
                    : message.dialogue_text ?? ("Confirm: " + message.reason));
            displayed = message;
            DisplayedSupportId = message.support_id;
            DisplayedStatus = message.status;
            Record(message, "presented", message.reason);
            return true;
        }

        bool CreateView()
        {
            Shader shader = Shader.Find("Universal Render Pipeline/Unlit") ?? Shader.Find("Sprites/Default");
            if (!shader) { PresentationError = "Unlit shader unavailable"; return false; }
            content = new GameObject("Scene Token work support");
            content.transform.SetParent(transform, false);
            material = new Material(shader);
            partRing = CreateLine("Observed part", 32, true, new Color(.1f, .8f, 1f));
            targetRing = CreateLine("Observed socket", 32, true, new Color(1f, .8f, .1f));
            partGoalRing = CreateLine("Part target origin", 32, true, new Color(.4f, 1f, .55f));
            arrow = CreateLine("Socket direction", 5, false, new Color(1f, .8f, .1f));
            rotationArc = CreateLine("Rotation correction", 25, false, new Color(.7f, .45f, 1f));
            var label = new GameObject("Current step");
            label.transform.SetParent(content.transform, false);
            text = label.AddComponent<TextMesh>();
            text.richText = false;
            if (Application.platform == RuntimePlatform.WindowsEditor || Application.platform == RuntimePlatform.WindowsPlayer)
            {
                displayFont = Font.CreateDynamicFontFromOSFont(new[] { "Yu Gothic", "Meiryo", "Arial" }, 48);
                if (displayFont)
                {
                    text.font = displayFont;
                    label.GetComponent<MeshRenderer>().sharedMaterial = displayFont.material;
                }
            }
            text.anchor = TextAnchor.UpperLeft;
            text.alignment = TextAlignment.Left;
            text.fontSize = 48;
            text.characterSize = .012f;
            return true;
        }

        LineRenderer CreateLine(string name, int points, bool loop, Color color)
        {
            var marker = new GameObject(name);
            marker.transform.SetParent(content.transform, false);
            var line = marker.AddComponent<LineRenderer>();
            line.sharedMaterial = material;
            var properties = new MaterialPropertyBlock();
            properties.SetColor("_BaseColor", color);
            properties.SetColor("_Color", color);
            line.SetPropertyBlock(properties);
            line.startColor = line.endColor = color;
            line.shadowCastingMode = ShadowCastingMode.Off;
            line.receiveShadows = false;
            line.widthMultiplier = .006f;
            line.useWorldSpace = true;
            line.positionCount = points;
            line.loop = loop;
            return line;
        }

        static void DrawRing(LineRenderer marker, Vector3 center, float radius)
        {
            for (int i = 0; i < marker.positionCount; i++)
            {
                float angle = i * 2f * Mathf.PI / marker.positionCount;
                marker.SetPosition(i, center + new Vector3(Mathf.Cos(angle) * radius, .015f, Mathf.Sin(angle) * radius));
            }
        }

        static string SignedMeters(float value) => value.ToString("+0.000;-0.000;0.000", CultureInfo.InvariantCulture) + " m";

        void Record(Message message, string kind, string reason)
        {
            try
            {
                if (!recorder || recorder.SessionId != message.session_id) return;
                var entry = new Presentation
                {
                    session_id = message.session_id, clock_id = message.clock_id, support_id = message.support_id,
                    event_type = kind, status = message.status, reason = reason, evidence_ids = message.evidence_ids,
                    method = message.status == "guide" ? "world_text_position_rotation_and_arrow" : "world_text",
                    displayed_text = text ? text.text : null, dialogue_action = message.dialogue_action,
                    displayed_utc = DateTimeOffset.UtcNow.ToString("o"),
                    unity_displayed_at_s = recorder.ElapsedSeconds, token_at_s = message.at_s,
                    token_sequence = message.sequence
                };
                File.AppendAllText(Path.Combine(Path.GetDirectoryName(recorder.OutputPath), "support-presentations.jsonl"),
                    JsonUtility.ToJson(entry) + "\n");
                PresentationError = null;
            }
            catch (IOException e) { PresentationError = e.Message; }
            catch (UnauthorizedAccessException e) { PresentationError = e.Message; }
        }

        void Clear(string reason)
        {
            if (displayed == null) return;
            if (content) content.SetActive(false);
            Record(displayed, "cleared", reason);
            displayed = null;
            DisplayedSupportId = DisplayedStatus = null;
        }

        void OnDisable() => Clear("view-disabled");
        void OnDestroy()
        {
            if (material) Destroy(material);
            if (displayFont) Destroy(displayFont);
        }
    }
}
