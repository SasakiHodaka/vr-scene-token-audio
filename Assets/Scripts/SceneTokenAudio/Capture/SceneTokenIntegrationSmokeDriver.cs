using UnityEngine;
using UnityEngine.InputSystem;

namespace SceneTokenAudio.Capture
{
    /// <summary>
    /// Keyboard-driven desktop fixture for exercising the generic observation/Scene Token bridge.
    /// This is not the missing Fusion drone-training interaction adapter.
    /// </summary>
    public sealed class SceneTokenIntegrationSmokeDriver : MonoBehaviour
    {
        public SceneObservationRecorder recorder;
        public Transform part;
        public Transform target;
        bool held;
        string lastAction = "Ready";

        void Start()
        {
            if (!recorder) recorder = GetComponent<SceneObservationRecorder>();
            if (!recorder || !part || !target)
            {
                enabled = false;
                Debug.LogError("Scene Token smoke fixture needs a recorder, part, and target.");
                return;
            }
            if (!recorder.Recording) recorder.Begin(executionMode: "unity_runtime_unverified", supportCondition: "proposed");
            ObservePart();
            recorder.Pose(target.name, "object", target.position, "integration_smoke_fixture");
            lastAction = "Capture started";
        }

        void Update()
        {
            if (!recorder || !recorder.Recording) return;
            var keyboard = Keyboard.current;
            if (keyboard == null) return;
            if (keyboard.gKey.wasPressedThisFrame && !held)
            {
                recorder.Operation("grab", part.name, "learner");
                held = true;
                lastAction = "Grabbed " + part.name;
            }
            if (keyboard.mKey.wasPressedThisFrame)
            {
                part.position = target.position + Vector3.left * .35f;
                ObservePart();
                lastAction = "Moved " + part.name;
            }
            if (keyboard.rKey.wasPressedThisFrame)
            {
                ObservePart();
                recorder.Pose(target.name, "object", target.position, "integration_smoke_fixture");
                recorder.Append(new SceneObservation { kind = "native", source = "integration_smoke_input",
                    action = "attachment_rejected", object_id = part.name, target_id = target.name, known = true });
                lastAction = "Recorded attachment rejection";
            }
            if (keyboard.aKey.wasPressedThisFrame)
            {
                part.position = target.position;
                ObservePart();
                if (!held) recorder.Operation("grab", part.name, "learner");
                recorder.Operation("attach", part.name, "learner", target.name);
                held = false;
                lastAction = "Attached " + part.name;
            }
            if (keyboard.uKey.wasPressedThisFrame && held)
            {
                recorder.Operation("release", part.name, "learner");
                held = false;
                lastAction = "Released " + part.name;
            }
        }

        void ObservePart()
        {
            recorder.Pose(part.name, "object", part.position, "integration_smoke_fixture");
        }

        void OnGUI()
        {
            GUI.Box(new Rect(12, 66, 370, 138),
                "Scene Token Integration Smoke\nG: grab   M: move   R: reject attach\nA: attach   U: release\n" + lastAction);
        }

        void OnApplicationQuit()
        {
            if (recorder && recorder.Recording) recorder.End();
        }
    }
}
