using UnityEditor;
using UnityEngine;

namespace SceneTokenAudio.Editor
{
    public static class TrainingSupportPreviewBuilder
    {
        [MenuItem("Scene Token Audio/Create Training Support Preview")]
        public static void Create()
        {
            var root = new GameObject("Training Support Preview");
            Undo.RegisterCreatedObjectUndo(root, "Create training support preview");
            var audio = root.AddComponent<AudioSource>();
            audio.playOnAwake = false;
            var queue = root.AddComponent<BoundedHintPlayback>();
            queue.output = audio;
            var controller = root.AddComponent<TrainingSupportController>();
            controller.playback = queue;
            var learning = root.AddComponent<TrainingLearningRecorder>();
            learning.controller = controller;
            controller.showDesktopMonitor = true;
            controller.knowledge = new[] { new SupportKnowledge { id = "draft-frame-next", processId = "frame",
                questionKey = "next", text = "作業台のフレーム部品を確認してください。",
                source = "開発用サンプル・熟練者未確認", version = "draft-1", expertReviewed = false } };
            Selection.activeGameObject = root;
        }
    }
}
