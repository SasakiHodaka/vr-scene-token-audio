using System;
using System.Collections;
using System.IO;
using NUnit.Framework;
using SceneTokenAudio.Capture;
using UnityEngine;
using UnityEngine.TestTools;

public sealed class SceneTokenWorkSupportViewTests
{
    [Test]
    public void SupportGuideRejectsUnnormalizableRotationWithoutRejectingTranslationOnly()
    {
        var now = DateTimeOffset.UtcNow;
        var message = new SceneTokenWorkSupportView.Message
        {
            schema = "scene-token-work-support/1", worker_id = "pc-loop", session_id = "pose-session",
            clock_id = "pose-session/unity-monotonic", support_id = "pose-guide", status = "guide",
            created_utc = now.ToString("o"), sequence = 1, has_positions = true,
            part_position = Vector3.zero, target_position = Vector3.right, evidence_ids = new[] { "pose-session/1" },
            has_rotations = true, part_rotation = new Quaternion(1e20f, 0, 0, 0), target_rotation = Quaternion.identity
        };
        Assert.That(SceneTokenWorkSupportView.IsCurrent(message, "pose-session", now), Is.False);
        message.part_rotation = Quaternion.identity;
        Assert.That(SceneTokenWorkSupportView.IsCurrent(message, "pose-session", now), Is.True);
        message.has_rotations = false;
        message.part_rotation = default;
        message.target_rotation = default;
        Assert.That(SceneTokenWorkSupportView.IsCurrent(message, "pose-session", now), Is.True);
    }

    [UnityTest]
    public IEnumerator PcLoopDirectInstructionAndRecovery()
    {
        return RunPcLoop(false);
    }

    [UnityTest]
    public IEnumerator PcLoopLocalModelBrowserAndRecovery()
    {
        if (Environment.GetEnvironmentVariable("SCENE_TOKEN_LOOP_BROWSER") != "1")
            Assert.Ignore("Opt in to local Qwen and Edge automation");
        return RunPcLoop(true);
    }

    IEnumerator RunPcLoop(bool browser)
    {
        string python = Environment.GetEnvironmentVariable("SCENE_TOKEN_SUPPORT_TEST_PYTHON");
        if (string.IsNullOrEmpty(python)) Assert.Ignore("Python bridge not configured");
        var directory = Path.Combine(Application.temporaryCachePath, Guid.NewGuid().ToString("N"));
        var host = new GameObject("PC loop");
        var camera = new GameObject("PC camera", typeof(Camera));
        camera.tag = "MainCamera";
        var recorder = host.AddComponent<SceneObservationRecorder>();
        var view = host.AddComponent<SceneTokenWorkSupportView>();
        view.recorder = recorder;
        System.Diagnostics.Process worker = null;
        try
        {
            recorder.Begin(directory, "unity_pc_automation", "proposed");
            recorder.Process("phase", "started");
            recorder.Pose("upper-board", "object", Vector3.left);
            var script = Path.GetFullPath(Path.Combine(Application.dataPath, "../Tools/pc_support_unity.py"));
            worker = System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(python,
                "-X utf8 -B \"" + script + "\" \"" + recorder.OutputPath + "\" " +
                    (browser ? "--browser-test" : "--scripted-test"))
                { UseShellExecute = false, CreateNoWindow = true, RedirectStandardError = true });
            if (browser)
            {
                var ready = Path.Combine(directory, "coach-ready");
                for (int i = 0; i < 150 && !worker.HasExited && !File.Exists(ready); i++)
                    yield return new WaitForSecondsRealtime(.1f);
                Assert.IsTrue(File.Exists(ready), worker.HasExited ? worker.StandardError.ReadToEnd() : "No browser");
            }
            recorder.Append(new SceneObservation { kind = "native", action = "attachment_rejected",
                object_id = "upper-board", target_id = "wrong", source = "assembly_callback", known = true });
            for (int i = 0; i < 50 && !worker.HasExited && view.DisplayedStatus != "hold"; i++)
                yield return new WaitForSecondsRealtime(.1f);
            Assert.That(view.DisplayedStatus, Is.EqualTo("hold"),
                worker.HasExited ? worker.StandardError.ReadToEnd() : view.PresentationError);
            StringAssert.Contains(browser ? "取付先" : "Check the socket", view.VisibleInstruction);
            var id = view.DisplayedSupportId;
            recorder.Operation("attach", "upper-board", target: "socket");
            for (int i = 0; i < 40 && view.DisplayedStatus != "complete"; i++)
                yield return new WaitForSecondsRealtime(.1f);
            Assert.That(view.DisplayedStatus, Is.EqualTo("complete"));
            recorder.End();
            for (int i = 0; i < 40 && !worker.HasExited; i++) yield return new WaitForSecondsRealtime(.1f);
            Assert.IsTrue(worker.HasExited);
            Assert.AreEqual(0, worker.ExitCode, worker.StandardError.ReadToEnd());
            StringAssert.Contains(id, File.ReadAllText(Path.Combine(directory, "support-presentations.jsonl")));
            var log = File.ReadAllText(Path.Combine(directory, "pc-loop", "events.jsonl"));
            StringAssert.Contains(id, log);
            StringAssert.Contains("\"action\":\"attach\"", log);
            if (browser)
            {
                StringAssert.Contains("\"action\":\"approve\"", log);
                StringAssert.Contains("\"choice\":\"check_socket\"", log);
                Debug.Log("PC coach browser evidence " + directory);
            }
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
            UnityEngine.Object.Destroy(camera);
        }
    }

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
                part_rotation = Quaternion.identity, target_rotation = Quaternion.Euler(0, 45, 0),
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
                has_part_origin_target = true, part_origin_target = new Vector3(.5f, 0, 0),
                coordinate_frame = "simulated_workbench", has_rotations = true,
                part_rotation = Quaternion.identity, target_rotation = Quaternion.Euler(0, 45, 0),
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
            Assert.That(host.transform.Find("Scene Token work support/Rotation correction").GetComponent<LineRenderer>().enabled, Is.True);
            var goal = host.transform.Find("Scene Token work support/Part target origin").GetComponent<LineRenderer>();
            Assert.That(goal.enabled, Is.True);
            Assert.That(goal.GetPosition(0).x, Is.EqualTo(.56f).Within(.0001f));
            var arrow = host.transform.Find("Scene Token work support/Socket direction").GetComponent<LineRenderer>();
            Assert.That(arrow.GetPosition(1).x, Is.EqualTo(.5f).Within(.0001f));
            Assert.That(host.transform.Find("Scene Token work support/Current step").GetComponent<TextMesh>().text,
                Does.Contain("Rotate 45°"));
            Assert.That(host.transform.Find("Scene Token work support/Current step").GetComponent<TextMesh>().text,
                Does.Contain("Move 1.500 m"));
            Assert.That(host.transform.Find("Scene Token work support/Current step").GetComponent<TextMesh>().text,
                Does.Contain("simulated_workbench"));
            StringAssert.Contains(message.dialogue_text,
                host.transform.Find("Scene Token work support/Current step").GetComponent<TextMesh>().text);
            message.support_id = "test-hold";
            message.status = "hold";
            message.reason = "missing";
            message.dialogue_action = "clarify";
            message.dialogue_text = "Which part and assembly step do you mean?";
            File.WriteAllText(latest, JsonUtility.ToJson(message));
            yield return new WaitForSecondsRealtime(.35f);
            Assert.That(view.DisplayedStatus, Is.EqualTo("hold"));
            Assert.That(host.transform.Find("Scene Token work support/Socket direction").GetComponent<LineRenderer>().enabled, Is.False);
            Assert.That(host.transform.Find("Scene Token work support/Rotation correction").GetComponent<LineRenderer>().enabled, Is.False);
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
