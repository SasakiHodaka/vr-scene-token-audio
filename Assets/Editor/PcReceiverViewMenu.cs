using SceneTokenAudio;
using UnityEditor;
using UnityEngine;

public static class PcReceiverViewMenu
{
    [MenuItem("GameObject/Scene Token/PC Receiver View", false, 10)]
    static void Create()
    {
        var root = new GameObject("PC Receiver View");
        Undo.RegisterCreatedObjectUndo(root, "Create PC Receiver View");
        root.AddComponent<PcReceiverView>();
        Selection.activeGameObject = root;
    }
}
