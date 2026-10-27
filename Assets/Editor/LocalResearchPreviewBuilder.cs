using System.IO;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

namespace SceneTokenAudio.Editor
{
    public static class LocalResearchPreviewBuilder
    {
        [MenuItem("Scene Token Audio/Create Local Research Preview")]
        public static void Create()
        {
            if (!Application.isBatchMode && !EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return;
            var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
            var root = new GameObject("LocalResearchPreview").AddComponent<LocalResearchPreview>();
            string fixtures = Path.Combine(Directory.GetParent(Application.dataPath).FullName, "docs", "fixtures");
            root.warningData = JsonUtility.FromJson<WarningReplayDataset>(File.ReadAllText(Path.Combine(fixtures, "warning-replay.json")));
            root.recipientData = JsonUtility.FromJson<RecipientReplayDataset>(File.ReadAllText(Path.Combine(fixtures, "recipient-replay.json")));
            var camera = new GameObject("DesktopCamera", typeof(Camera), typeof(AudioListener));
            camera.tag = "MainCamera";
            camera.transform.position = new Vector3(0, 5, -9);
            camera.transform.LookAt(Vector3.zero);
            camera.GetComponent<Camera>().clearFlags = CameraClearFlags.SolidColor;
            camera.GetComponent<Camera>().backgroundColor = new Color(0.08f, 0.11f, 0.16f);
            camera.GetComponent<Camera>().rect = new Rect(0.52f, 0, 0.48f, 1);
            var light = new GameObject("Light", typeof(Light));
            light.GetComponent<Light>().type = LightType.Directional;
            light.transform.rotation = Quaternion.Euler(45, 30, 0);
            var hazard = GameObject.CreatePrimitive(PrimitiveType.Cube);
            hazard.name = "Rotor reference (not hazard volume)";
            hazard.transform.localScale = new Vector3(1.5f, 0.08f, 0.2f);
            var marker = GameObject.CreatePrimitive(PrimitiveType.Sphere);
            marker.name = "Sampled participant A";
            marker.transform.localScale = Vector3.one * 0.2f;
            root.participantMarker = marker.transform;
            root.warningAudio = root.gameObject.AddComponent<AudioSource>();
            root.warningAudio.playOnAwake = false;
            root.warningAudio.spatialBlend = 0;
            // Three great circles make the spherical hazard visible without external assets.
            for (int plane = 0; plane < 3; plane++)
            {
                var line = new GameObject("Hazard boundary " + plane).AddComponent<LineRenderer>();
                line.positionCount = 65; line.widthMultiplier = 0.02f;
                line.startColor = line.endColor = Color.yellow;
                line.sharedMaterial = AssetDatabase.GetBuiltinExtraResource<Material>("Default-Line.mat");
                for (int i = 0; i <= 64; i++)
                {
                    float angle = 2 * Mathf.PI * i / 64;
                    float a = root.warningData.radiusMetres * Mathf.Cos(angle), b = root.warningData.radiusMetres * Mathf.Sin(angle);
                    line.SetPosition(i, plane == 0 ? new Vector3(a, b, 0) : plane == 1 ? new Vector3(a, 0, b) : new Vector3(0, a, b));
                }
            }
            Directory.CreateDirectory("Assets/Scenes");
            EditorSceneManager.SaveScene(scene, "Assets/Scenes/LocalResearchPreview.unity");
            AssetDatabase.SaveAssets();
            Debug.Log("Created Assets/Scenes/LocalResearchPreview.unity. Desktop sampled preview only.");
        }
    }
}
