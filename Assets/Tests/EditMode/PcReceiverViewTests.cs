using System.Diagnostics;
using System.IO;
using NUnit.Framework;
using SceneTokenAudio;
using UnityEngine;

public class PcReceiverViewTests
{
    [Test] public void Recorded32PartsApplyBothFrames()
    {
        var folder = Path.Combine(Directory.GetParent(Application.dataPath).FullName, "SceneTokenLogs/placement-32");
        var first = Path.Combine(folder, "first.json"); var last = Path.Combine(folder, "last.json");
        if (!File.Exists(first) || !File.Exists(last)) Assert.Ignore("recorded frames are not installed");
        var a = JsonUtility.FromJson<PcReceiverSnapshot>(File.ReadAllText(first));
        var b = JsonUtility.FromJson<PcReceiverSnapshot>(File.ReadAllText(last));
        Assert.AreEqual(32, a.parts.Length); Assert.AreEqual(32, b.parts.Length);
        var root = new GameObject();
        try
        {
            var view = root.AddComponent<PcReceiverView>();
            Assert.IsTrue(view.Apply(File.ReadAllText(first)));
            Assert.AreEqual(32, root.transform.childCount);
            Assert.IsTrue(view.Apply(File.ReadAllText(last)));
            Assert.AreEqual(32, root.transform.childCount);
            int attached = 0;
            foreach (var part in b.parts)
            {
                Transform found = null;
                foreach (Transform child in root.transform) if (child.name.StartsWith(part.id + " [")) { found = child; break; }
                Assert.IsNotNull(found, part.id);
                Assert.That(Vector3.Distance(found.localPosition, new Vector3(part.x, part.y, part.z)), Is.LessThan(.0001f));
                if (part.has_rotation) Assert.That(Quaternion.Angle(found.localRotation, part.rotation), Is.LessThan(.1f));
                if (part.attached) { attached++; StringAssert.Contains("[attached: " + part.target + "]", found.name); }
            }
            Assert.AreEqual(7, attached);
            Assert.IsFalse(view.Apply(File.ReadAllText(first)));
        }
        finally { Object.DestroyImmediate(root); }
    }
    [Test] public void PythonCaptureReachesUnityAndRejectsOldVersion()
    {
        string file = Path.Combine(Path.GetTempPath(), "pc-receiver-" + System.Guid.NewGuid() + ".json");
        var process = Process.Start(new ProcessStartInfo("python", "-B Tools/pc_receiver_unity_fixture.py \"" + file + "\"") { WorkingDirectory = Directory.GetParent(Application.dataPath).FullName, UseShellExecute = false, CreateNoWindow = true });
        Assert.IsTrue(process.WaitForExit(30000));
        Assert.AreEqual(0, process.ExitCode);
        var go = new GameObject();
        try
        {
            var view = go.AddComponent<PcReceiverView>();
            var data = File.ReadAllText(file);
            Assert.IsTrue(view.Apply(data));
            Assert.Greater(go.transform.childCount, 0);
            var snapshot = JsonUtility.FromJson<PcReceiverSnapshot>(data);
            var board = System.Array.Find(snapshot.parts, item => item.id == "upper-board");
            Assert.IsNotNull(board);
            Assert.IsTrue(board.held);
            Assert.IsNotEmpty(view.OperationTargetOrder);
            var leg = System.Array.Find(view.OperationTargetOrder, item => item.id == "magnetic-leg");
            Assert.IsNotNull(leg);
            CollectionAssert.Contains(leg.targets, "leg-socket");
            Assert.IsNotEmpty(leg.evidence_ids);
            Assert.IsNotEmpty(view.SpeechContext.held_parts);
            Assert.AreEqual("upper-board", view.SpeechContext.held_parts[0].id);
            Assert.IsNotNull(view.SpeechSummary);
            Assert.AreEqual("scene-token-speech-summary/1", view.SpeechSummary.schema);
            Assert.IsNotEmpty(view.SpeechSummary.held_parts);
            Assert.IsFalse(view.Apply(data));
        }
        finally { Object.DestroyImmediate(go); File.Delete(file); }
    }

    [Test] public void NewSessionResetsReceiverAndRetiredSessionCannotReplay()
    {
        const string first = "{\"schema\":\"pc-receiver-unity/2\",\"session_id\":\"session-a\",\"sequence\":9,\"version\":\"a9\",\"parts\":[{\"id\":\"old-part\",\"x\":1,\"y\":0,\"z\":0,\"has_rotation\":false,\"rotation\":{\"x\":0,\"y\":0,\"z\":0,\"w\":1}}],\"speech_summary\":{\"schema\":\"scene-token-speech-summary/1\"}}";
        const string second = "{\"schema\":\"pc-receiver-unity/2\",\"session_id\":\"session-b\",\"sequence\":2,\"version\":\"b2\",\"parts\":[{\"id\":\"new-part\",\"x\":2,\"y\":0,\"z\":0,\"has_rotation\":false,\"rotation\":{\"x\":0,\"y\":0,\"z\":0,\"w\":1}}],\"speech_summary\":{\"schema\":\"scene-token-speech-summary/1\"}}";
        var root = new GameObject();
        try
        {
            var view = root.AddComponent<PcReceiverView>();
            Assert.IsTrue(view.Apply(first));
            Assert.AreEqual("session-a", view.SessionId);
            Assert.AreEqual(1, view.TrackedObjectCount);
            Assert.IsTrue(view.Apply(second));
            Assert.AreEqual("session-b", view.SessionId);
            Assert.AreEqual(2, view.Sequence);
            Assert.AreEqual(1, view.TrackedObjectCount);
            Assert.IsFalse(view.Apply(first));
        }
        finally { Object.DestroyImmediate(root); }
    }

    [Test] public void MalformedReplacementSessionDoesNotClearCurrentState()
    {
        const string current = "{\"schema\":\"pc-receiver-unity/2\",\"session_id\":\"current\",\"sequence\":4,\"version\":\"c4\",\"parts\":[{\"id\":\"kept\",\"x\":1,\"y\":2,\"z\":3,\"has_rotation\":false,\"rotation\":{\"x\":0,\"y\":0,\"z\":0,\"w\":1}}],\"speech_summary\":{\"schema\":\"scene-token-speech-summary/1\"}}";
        const string currentNext = "{\"schema\":\"pc-receiver-unity/2\",\"session_id\":\"current\",\"sequence\":5,\"version\":\"c5\",\"parts\":[{\"id\":\"kept\",\"x\":1.5,\"y\":2,\"z\":3,\"has_rotation\":false,\"rotation\":{\"x\":0,\"y\":0,\"z\":0,\"w\":1}}],\"speech_summary\":{\"schema\":\"scene-token-speech-summary/1\"}}";
        const string malformedReplacement = "{\"schema\":\"pc-receiver-unity/2\",\"session_id\":\"replacement\",\"sequence\":1,\"version\":\"r1\",\"parts\":[{\"id\":\"bad\",\"x\":0,\"y\":0,\"z\":0,\"has_rotation\":true,\"rotation\":{\"x\":0,\"y\":0,\"z\":0,\"w\":0}}],\"speech_summary\":{\"schema\":\"scene-token-speech-summary/1\"}}";
        const string validReplacement = "{\"schema\":\"pc-receiver-unity/2\",\"session_id\":\"replacement\",\"sequence\":1,\"version\":\"r1\",\"parts\":[{\"id\":\"new\",\"x\":2,\"y\":0,\"z\":0,\"has_rotation\":false,\"rotation\":{\"x\":0,\"y\":0,\"z\":0,\"w\":1}}],\"speech_summary\":{\"schema\":\"scene-token-speech-summary/1\"}}";
        var root = new GameObject();
        try
        {
            var view = root.AddComponent<PcReceiverView>();
            Assert.IsTrue(view.Apply(current));
            Assert.IsFalse(view.Apply(malformedReplacement));
            Assert.AreEqual("current", view.SessionId);
            Assert.AreEqual(4, view.Sequence);
            Assert.AreEqual(1, view.TrackedObjectCount);
            Assert.IsTrue(view.Apply(currentNext));
            Assert.AreEqual(5, view.Sequence);
            Assert.IsTrue(view.Apply(validReplacement));
            Assert.AreEqual("replacement", view.SessionId);
            Assert.AreEqual(1, view.TrackedObjectCount);
        }
        finally { Object.DestroyImmediate(root); }
    }

    [Test] public void AssemblyToolReadinessSurvivesReceiverJsonProjection()
    {
        const string json = "{\"schema\":\"pc-receiver-unity/2\",\"session_id\":\"tool-session\",\"sequence\":1,\"version\":\"t1\",\"parts\":[],\"speech_summary\":{\"schema\":\"scene-token-speech-summary/1\"},\"assembly_definition_ref\":{\"definition_id\":\"kit\",\"version\":\"2\"},\"assembly_progress\":{\"schema\":\"scene-token-assembly-progress/1\",\"status\":\"available\",\"definition_id\":\"kit\",\"definition_version\":\"2\",\"ready_steps\":[{\"phase\":\"fit\",\"part\":\"part\",\"mount\":\"socket\",\"required_tools\":[\"driver\"],\"tool_evidence_ids\":[\"tool-event-4\"]}],\"tool_blocked_steps\":[{\"phase\":\"secure\",\"part\":\"bolt\",\"reason\":\"required_tool_state_unobserved\",\"required_tools\":[\"wrench\"],\"unknown_tools\":[\"wrench\"]}]}}";
        var root = new GameObject();
        try
        {
            var view = root.AddComponent<PcReceiverView>();
            Assert.IsTrue(view.Apply(json));
            Assert.AreEqual("driver", view.AssemblyProgress.ready_steps[0].required_tools[0]);
            Assert.AreEqual("tool-event-4", view.AssemblyProgress.ready_steps[0].tool_evidence_ids[0]);
            Assert.AreEqual("wrench", view.AssemblyProgress.tool_blocked_steps[0].unknown_tools[0]);
        }
        finally { Object.DestroyImmediate(root); }
    }
}
