using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

namespace SceneTokenAudio.Editor
{
    public static class SemanticSpatialPreviewBuilder
    {
        [MenuItem("Scene Token Audio/Create Semantic Spatial Audio Preview")]
        public static void Create()
        {
            Build(false);
        }

        [MenuItem("Scene Token Audio/Create Token Connected Audio Preview")]
        public static void CreateConnected()
        {
            Build(true);
        }

        private static void Build(bool connected)
        {
            if (!Application.isBatchMode && !EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return;
            var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
            var listener = new GameObject("Listener B", typeof(Camera), typeof(AudioListener));
            listener.transform.position = new Vector3(0, 1, -4);
            var speaker = new GameObject("Speaker A", typeof(AudioSource));
            speaker.transform.position = new Vector3(2, 1, 2);
            var audio = speaker.GetComponent<AudioSource>();
            audio.spatialBlend = 1; audio.volume = 0.5f; audio.loop = true; audio.playOnAwake = false;
            audio.minDistance = 2; audio.maxDistance = 30;
            var renderer = speaker.AddComponent<SpatialAudioRendererAdapter>(); renderer.audioSource = audio;
            var collector = speaker.AddComponent<SceneStateCollector>();
            collector.sourceId = "A"; collector.listener = listener.transform; collector.audioSource = audio;
            collector.rendererAdapter = renderer; collector.occlusionDetector = speaker.AddComponent<OcclusionDetector>();
            var route = speaker.AddComponent<SemanticSpatialAudio>(); route.source = collector;
            var preview = speaker.AddComponent<SemanticSpatialPreview>(); preview.route = route;
            if (connected)
            {
                var replay = speaker.AddComponent<SceneTokenAudioReplay>(); replay.route = route;
                replay.tokenFile = AssetDatabase.LoadAssetAtPath<TextAsset>("Assets/Tests/Fixtures/AudioBridge/token.json");
                replay.replayFile = AssetDatabase.LoadAssetAtPath<TextAsset>("Assets/Tests/Fixtures/AudioBridge/replay.json");
                preview.tokenReplay = replay;
            }
            var wall = GameObject.CreatePrimitive(PrimitiveType.Cube);
            wall.name = "Occluding wall"; wall.transform.position = new Vector3(1, 1, -1);
            wall.transform.localScale = new Vector3(5, 3, 0.2f);
            EditorSceneManager.SaveScene(scene, connected ? "Assets/Scenes/TokenConnectedAudioPreview.unity" : "Assets/Scenes/SemanticSpatialPreview.unity");
            AssetDatabase.SaveAssets();
        }
    }
}
