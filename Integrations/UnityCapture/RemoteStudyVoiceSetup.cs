using System.IO;
using Photon.Voice.Unity;
using SceneTokenAudio.Research;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.XR;

static class RemoteStudyVoiceSetup
{
    const string SpeakerPath = "Assets/SceneTokenRemoteVoice/RemoteStudySpeaker.prefab";

    [MenuItem("GameObject/Scene Token/Remote Voice (PC)", false, 10)]
    static void AddPc() => Add(true);

    [MenuItem("GameObject/Scene Token/Remote Voice (Quest)", false, 11)]
    static void AddQuest() => Add(false);

    static void Add(bool facilitator)
    {
        GameObject speaker = AssetDatabase.LoadAssetAtPath<GameObject>(SpeakerPath);
        if (!speaker)
        {
            if (File.Exists(SpeakerPath))
                throw new IOException("The existing Speaker path does not contain a prefab.");
            var temporary = new GameObject("RemoteStudySpeaker", typeof(AudioSource), typeof(Speaker));
            try { speaker = PrefabUtility.SaveAsPrefabAsset(temporary, SpeakerPath); }
            finally { Object.DestroyImmediate(temporary); }
            if (!speaker) throw new IOException("Could not create the Speaker prefab.");
        }
        if (!speaker.GetComponent<Speaker>() || !speaker.GetComponent<AudioSource>())
            throw new IOException("The existing Speaker prefab requires a Speaker and an AudioSource.");

        var root = new GameObject(facilitator ? "Remote Study Voice (PC)" : "Remote Study Voice (Quest)");
        Undo.RegisterCreatedObjectUndo(root, "Create Remote Study Voice");
        var connection = root.AddComponent<UnityVoiceClient>();
        connection.SpeakerPrefab = speaker;
        connection.UseVoiceAppSettings = true;
        var voice = root.AddComponent<RemoteStudyVoice>();
        voice.facilitator = facilitator;
        voice.useQuestControls = !facilitator;
        voice.questHand = XRNode.LeftHand;
        voice.conversationRecorder = AddRecorder(root, "Conversation");
        voice.urgentRecorder = AddRecorder(root, "Urgent");
        EditorSceneManager.MarkSceneDirty(root.scene);
        Selection.activeGameObject = root;
    }

    static Recorder AddRecorder(GameObject parent, string name)
    {
        var child = new GameObject(name);
        child.transform.SetParent(parent.transform, false);
        var recorder = child.AddComponent<Recorder>();
        recorder.TransmitEnabled = false;
        return recorder;
    }
}
