using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.SceneManagement;
using SceneTokenAudio;
using SceneTokenAudio.Capture;

public static class SceneTokenIntegrationSmokeBuilder
{
    const string Output = "Assets/Scenes/SceneTokenIntegrationSmoke.unity";

    [MenuItem("Scene Token/Create Integration Smoke Scene")]
    public static void Create()
    {
        if (AssetDatabase.LoadAssetAtPath<SceneAsset>(Output))
            throw new System.InvalidOperationException(Output + " already exists; refusing to overwrite it.");

        var scene = EditorSceneManager.NewScene(NewSceneSetup.DefaultGameObjects, NewSceneMode.Single);
        scene.name = "SceneTokenIntegrationSmoke";
        var camera = Camera.main;
        if (camera)
        {
            camera.transform.position = new Vector3(1.3f, 2.8f, -7.5f);
            camera.transform.rotation = Quaternion.Euler(14f, -7f, 0f);
            camera.fieldOfView = 52f;
        }
        var light = Object.FindFirstObjectByType<Light>();
        if (light) light.transform.rotation = Quaternion.Euler(50f, -25f, 0f);

        MakePrimitive("Smoke Floor", PrimitiveType.Plane, new Vector3(1.5f, -.08f, .4f), new Vector3(12f, 1f, 4f), new Color(.24f, .28f, .32f));
        MakePrimitive("Learner Bench", PrimitiveType.Cube, new Vector3(-1.25f, .42f, 0f), new Vector3(2.4f, .16f, 1.4f), new Color(.33f, .25f, .18f));
        MakePrimitive("Expert View Bench", PrimitiveType.Cube, new Vector3(4.1f, .42f, 0f), new Vector3(2.4f, .16f, 1.4f), new Color(.22f, .3f, .38f));
        var part = MakePrimitive("magnetic-leg", PrimitiveType.Cube, new Vector3(-1.8f, .82f, -.15f), new Vector3(.34f, .34f, .34f), new Color(.85f, .38f, .18f));
        var target = MakePrimitive("leg-socket", PrimitiveType.Cylinder, new Vector3(-.65f, .78f, .2f), new Vector3(.42f, .12f, .42f), new Color(.25f, .72f, .4f));

        var capture = new GameObject("Scene Token Learner Capture");
        var recorder = capture.AddComponent<SceneObservationRecorder>();
        var support = capture.AddComponent<SceneTokenWorkSupportView>();
        var bridge = capture.AddComponent<SceneTokenHttpBridge>();
        var voiceOutput = capture.AddComponent<AudioSource>();
        voiceOutput.playOnAwake = false;
        voiceOutput.spatialBlend = 0f;
        var driver = capture.AddComponent<SceneTokenIntegrationSmokeDriver>();
        support.recorder = recorder;
        bridge.recorder = recorder;
        bridge.supportView = support;
        bridge.voiceOutput = voiceOutput;
        driver.recorder = recorder;
        driver.part = part.transform;
        driver.target = target.transform;

        var receiver = new GameObject("Scene Token Expert 3D Receiver");
        var view = receiver.AddComponent<PcReceiverView>();
        view.positionOffset = Vector3.right * 5.2f;
        bridge.receiverView = view;

        EditorSceneManager.SaveScene(scene, Output);
        AssetDatabase.Refresh();
        Selection.activeObject = AssetDatabase.LoadAssetAtPath<SceneAsset>(Output);
        Debug.Log("Created separate transport/support smoke fixture: " + Output +
                  ". It does not restore the Drone Training Capture scene.");
    }

    static GameObject MakePrimitive(string name, PrimitiveType type, Vector3 position, Vector3 scale, Color color)
    {
        var value = GameObject.CreatePrimitive(type);
        value.name = name;
        value.transform.position = position;
        value.transform.localScale = scale;
        var renderer = value.GetComponent<Renderer>();
        if (renderer && renderer.sharedMaterial)
        {
            var material = new Material(renderer.sharedMaterial) { color = color };
            renderer.sharedMaterial = material;
        }
        return value;
    }
}
