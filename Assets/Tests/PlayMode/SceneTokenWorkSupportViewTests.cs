using System;
using System.Collections;
using System.IO;
using NUnit.Framework;
using SceneTokenAudio.Capture;
using UnityEngine;
using UnityEngine.TestTools;

public sealed class SceneTokenWorkSupportViewTests
{
    [UnityTest]
    public IEnumerator NoSupportCapturesObservationsAndIgnoresEvenAValidProposal()
    {
        var directory = Path.Combine(Application.temporaryCachePath, Guid.NewGuid().ToString("N"));
        var host = new GameObject("Unassisted trial");
        var cameraObject = new GameObject("Trial camera", typeof(Camera));
        cameraObject.tag = "MainCamera";
        var recorder = host.AddComponent<SceneObservationRecorder>();
        host.AddComponent<SceneTokenWorkSupportView>().recorder = recorder;
        try
        {
            recorder.Begin(directory, "unity_pc_automation", "none");
            recorder.Process("phase", "started");
            File.WriteAllText(Path.Combine(directory, "support-worker.active"), "test-worker");
            var message = new SceneTokenWorkSupportView.Message
            {
                schema = "scene-token-work-support/1", worker_id = "test-worker", status = "guide",
                session_id = recorder.SessionId, clock_id = recorder.SessionId + "/unity-monotonic",
                support_id = "unexpected-guide", sequence = recorder.Count, has_positions = true,
                target_position = Vector3.right, evidence_ids = new[] { recorder.SessionId + "/2" },
                created_utc = DateTimeOffset.UtcNow.ToString("o")
            };
            Assert.That(SceneTokenWorkSupportView.IsCurrent(message, recorder.SessionId, DateTimeOffset.UtcNow), Is.True);
            File.WriteAllText(Path.Combine(directory, "support-latest.json"), JsonUtility.ToJson(message));
            yield return new WaitForSecondsRealtime(.4f);
            recorder.Operation("attach", "board", target: "socket");
            recorder.Process("phase", "completed");
            recorder.End();
            Assert.That(host.transform.Find("Scene Token work support"), Is.Null);
            Assert.That(File.Exists(Path.Combine(directory, "support-presentations.jsonl")), Is.False);
            var rows = Array.ConvertAll(File.ReadAllLines(recorder.OutputPath), JsonUtility.FromJson<SceneObservation>);
            Assert.That(Array.TrueForAll(rows, row => row.support_condition == "none"), Is.True);
            Assert.That(Array.Exists(rows, row => row.action == "attach"), Is.True);
            Assert.That(Array.Exists(rows, row => row.process_state == "completed"), Is.True);
        }
        finally
        {
            if (recorder.Recording) recorder.End();
            UnityEngine.Object.Destroy(host);
            UnityEngine.Object.Destroy(cameraObject);
        }
    }

    [UnityTest]
    public IEnumerator UnityCaptureFeedsPythonGuidanceAndRecordsTheFollowingAttachment()
    {
        string python = Environment.GetEnvironmentVariable("SCENE_TOKEN_SUPPORT_TEST_PYTHON");
        if (string.IsNullOrEmpty(python)) Assert.Ignore("Set SCENE_TOKEN_SUPPORT_TEST_PYTHON to run the Python bridge test");
        var directory = Path.Combine(Application.temporaryCachePath, Guid.NewGuid().ToString("N"));
        var host = new GameObject("Support loop test");
        var cameraObject = new GameObject("Support camera", typeof(Camera));
        cameraObject.tag = "MainCamera";
        var recorder = host.AddComponent<SceneObservationRecorder>();
        var view = host.AddComponent<SceneTokenWorkSupportView>();
        view.recorder = recorder;
        System.Diagnostics.Process worker = null;
        try
        {
            recorder.Begin(directory, "unity_pc_automation", "proposed");
            recorder.Process("phase", "started");
            recorder.Relation("add", "phase-part", "uses_part", "phase", "board");
            recorder.Append(new SceneObservation { kind = "native", action = "unattached_snapshot",
                object_id = "board", source = "explicit_connection_marker", known = true });
            var config = Path.Combine(directory, "knowledge.json");
            File.WriteAllText(config, "{\"session_id\":\"" + recorder.SessionId
                + "\",\"task\":\"phase\",\"part\":\"board\",\"target\":\"socket\",\"task_label\":\"Mount\","
                + "\"part_label\":\"Board\",\"target_label\":\"Socket\",\"basis\":\"Synthetic automation scene\"}");
            var script = Path.GetFullPath(Path.Combine(Application.dataPath, "../Tools/scene_token_work_support.py"));
            worker = System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(python,
                "-X utf8 -B \"" + script + "\" follow \"" + recorder.OutputPath + "\" \"" + config + "\"")
            {
                UseShellExecute = false, CreateNoWindow = true, RedirectStandardError = true
            });
            for (int i = 0; i < 35 && view.DisplayedStatus != "guide"; i++)
            {
                recorder.Pose("board", "object", Vector3.left);
                recorder.Pose("socket", "object", Vector3.right);
                yield return new WaitForSecondsRealtime(.2f);
            }
            Assert.That(view.DisplayedStatus, Is.EqualTo("guide"),
                worker.HasExited ? worker.StandardError.ReadToEnd() : view.PresentationError);
            string supportId = view.DisplayedSupportId;
            recorder.Operation("attach", "board", target: "socket");
            recorder.Process("phase", "completed");
            for (int i = 0; i < 35 && view.DisplayedStatus != "complete"; i++)
            {
                recorder.Pose("board", "object", Vector3.right);
                yield return new WaitForSecondsRealtime(.2f);
            }
            Assert.That(view.DisplayedStatus, Is.EqualTo("complete"));
            Assert.That(host.transform.Find("Scene Token work support/Socket direction").GetComponent<LineRenderer>().enabled, Is.False);
            recorder.End();
            for (int i = 0; i < 25 && !worker.HasExited; i++)
                yield return new WaitForSecondsRealtime(.2f);
            Assert.That(worker.HasExited, Is.True);
            Assert.That(worker.ExitCode, Is.Zero, worker.StandardError.ReadToEnd());
            var journal = File.ReadAllLines(Directory.GetFiles(directory, "support-events-*.jsonl")[0]);
            Assert.That(Array.Exists(journal, row => row.Contains(supportId) && row.Contains("\"action\":\"attach\"")), Is.True);
            var presentation = File.ReadAllText(Path.Combine(directory, "support-presentations.jsonl"));
            StringAssert.Contains(supportId, presentation);
        }
        finally
        {
            if (recorder.Recording) recorder.End();
            if (worker != null)
            {
                if (!worker.HasExited && !worker.WaitForExit(1500)) worker.Kill();
                worker.Dispose();
            }
            UnityEngine.Object.Destroy(host);
            UnityEngine.Object.Destroy(cameraObject);
        }
    }

    [UnityTest]
    public IEnumerator UsesWorkerDecisionAndRecordsPresentationThenClearsMarkers()
    {
        var directory = Path.Combine(Application.temporaryCachePath, Guid.NewGuid().ToString("N"));
        var host = new GameObject("Support test");
        var cameraObject = new GameObject("Support camera", typeof(Camera));
        cameraObject.tag = "MainCamera";
        var recorder = host.AddComponent<SceneObservationRecorder>();
        var view = host.AddComponent<SceneTokenWorkSupportView>();
        view.recorder = recorder;
        try
        {
            recorder.Begin(directory, "unity_pc_automation");
            recorder.Process("phase", "started");
            File.WriteAllText(Path.Combine(directory, "support-worker.active"), "test-worker");
            var message = new SceneTokenWorkSupportView.Message
            {
                schema = "scene-token-work-support/1", worker_id = "test-worker", session_id = recorder.SessionId,
                clock_id = recorder.SessionId + "/unity-monotonic", status = "guide", has_positions = true,
                support_id = "test-guide", phase = "started", task_label = "Mount", part_label = "Board",
                dialogue_text = "基板の向きを確認してください",
                target_label = "Socket", evidence_ids = new[] { recorder.SessionId + "/2" },
                sequence = recorder.Count, created_utc = DateTimeOffset.UtcNow.ToString("o"),
                part_position = Vector3.left, target_position = Vector3.right
            };
            string latest = Path.Combine(directory, "support-latest.json");
            File.WriteAllText(latest, JsonUtility.ToJson(message));
            yield return new WaitForSecondsRealtime(.35f);
            Assert.That(view.DisplayedStatus, Is.EqualTo("guide"), view.PresentationError);
            Assert.That(host.transform.Find("Scene Token work support/Socket direction").GetComponent<LineRenderer>().enabled, Is.True);
            Assert.That(host.transform.Find("Scene Token work support/Current step").GetComponent<TextMesh>().text,
                Does.Contain(message.dialogue_text));
            message.support_id = "test-hold";
            message.status = "hold";
            message.reason = "missing";
            message.dialogue_action = "clarify";
            message.dialogue_text = "Which part and assembly step do you mean?";
            File.WriteAllText(latest, JsonUtility.ToJson(message));
            yield return new WaitForSecondsRealtime(.35f);
            Assert.That(view.DisplayedStatus, Is.EqualTo("hold"));
            Assert.That(host.transform.Find("Scene Token work support/Socket direction").GetComponent<LineRenderer>().enabled, Is.False);
            Assert.That(host.transform.Find("Scene Token work support/Current step").GetComponent<TextMesh>().text,
                Does.Contain(message.dialogue_text));
            recorder.End();
            yield return new WaitForSecondsRealtime(.35f);
            Assert.That(view.DisplayedSupportId, Is.Null);
            var records = File.ReadAllText(Path.Combine(directory, "support-presentations.jsonl"));
            StringAssert.Contains("test-guide", records);
            StringAssert.Contains("test-hold", records);
            StringAssert.Contains("capture-ended", records);
        }
        finally
        {
            if (recorder.Recording) recorder.End();
            UnityEngine.Object.Destroy(host);
            UnityEngine.Object.Destroy(cameraObject);
        }
    }
}
