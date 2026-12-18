using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Fusion.Addons.StructureCohesion;
using Fusion.XR.Shared.Grabbing;
using Fusion.XR.Shared.Rig;
using SceneTokenAudio.Capture;
using SceneTokenAudio.Research;
using UnityEngine;

namespace SceneTokenPcAutomation
{
    public sealed partial class PcAssemblyExperiment
    {
        static bool PersonaMode => Environment.GetCommandLineArgs().Contains("-pcAssemblyPersona");

        [Serializable] sealed class PersonaCommand
        {
            public string id, action, partId, pointId, actor, text, replyTo;
            public Vector3 vector;
            public float seconds;
        }

        [Serializable] sealed class PersonaResult
        {
            public string id, action, status, sessionId;
            public double startedAt, finishedAt;
            public string[] evidenceIds;
            public Vector3 head, forward;
            public List<VisiblePart> visibleParts = new List<VisiblePart>();
            public List<VisiblePoint> visiblePoints = new List<VisiblePoint>();
            public List<ActivityState> phases = new List<ActivityState>();
            public string heldPart;
            public bool attached;
        }

        [Serializable] sealed class VisiblePart
        {
            public string id, label;
            public Vector3 position;
            public Quaternion rotation;
        }

        [Serializable] sealed class VisiblePoint
        {
            public string id, partId;
            public Vector3 position;
            public Quaternion rotation;
            public string[] tags, accepts;
            public bool occupied;
        }

        static void PublishPersona(string path, object value)
        {
            File.WriteAllText(path + ".tmp", JsonUtility.ToJson(value));
            File.Move(path + ".tmp", path);
        }

        IEnumerator ExecutePersona(Trial trial, AssemblyCaptureRecorder recorder)
        {
            var parts = FindObjectsByType<GrabbableStructurePart>(FindObjectsSortMode.None)
                .Where(p => p.Object && p.Object.IsValid && SceneObservationRecorder.Present(Id(p)))
                .ToDictionary(Id);
            var points = parts.Values.SelectMany(p => p.attachmentPoints).OfType<MagnetStructureAttachmentPoint>()
                .Where(p => p.Object && p.Object.IsValid && SceneObservationRecorder.Present(Id(p))).Distinct().ToDictionary(Id);
            var tasks = FindObjectsByType<Fusion.Addons.Learning.LearnerActivityTracker>(FindObjectsInactive.Include,
                    FindObjectsSortMode.None)
                .Where(p => p.Object && p.Object.IsValid && SceneObservationRecorder.Present(Id(p))).ToArray();
            if (parts.Count == 0 || points.Count == 0) throw new InvalidOperationException("No assembly parts and points observed");
            var grabber = FindObjectsByType<Grabber>(FindObjectsSortMode.None)
                .First(g => g.networkGrabber && g.networkGrabber.Object && g.networkGrabber.Object.IsValid);
            var hand = grabber.GetComponentInParent<HardwareHand>();
            var rig = hand.GetComponentInParent<HardwareRig>();
            var head = rig.headset.transform;
            Vector3 centre = parts.Values.Select(p => p.transform.position).Aggregate(Vector3.zero, (a, b) => a + b) / parts.Count;
            rig.transform.position += centre + new Vector3(0, .35f, -.95f) - head.position;
            Vector3 lookDirection = (centre - head.position).normalized;
            head.rotation = Quaternion.LookRotation(lookDirection);
            var identity = grabber.networkGrabber.GetComponent<ResearchEntityIdentity>() ??
                grabber.networkGrabber.gameObject.AddComponent<ResearchEntityIdentity>();
            identity.entityId = "persona-learner";
            grabber.enabled = false;

            var log = gameObject.AddComponent<SceneObservationRecorder>();
            log.Begin(outputPath, "unity_pc_automation");
            trial.actorId = identity.entityId;
            trial.progressBefore = tasks.Sum(t => t.Progress);
            string held = null;
            MagnetStructureAttachmentPoint selectedSource = null, attemptedTarget = null;
            Operation attempt = null;
            var visiblePartIds = new HashSet<string>();
            var visiblePointIds = new HashSet<string>();
            Action<AssemblyObservation, RelationFrame> observe = (observation, _) =>
            {
                var action = observation.eventKind switch
                {
                    "grab_confirmed" => "grab",
                    "release_observed" => "release",
                    "attachment_registered" => "attach",
                    "attachment_unregistered" => "detach",
                    _ => null
                };
                if (action == null || !parts.ContainsKey(observation.objectId)) return;
                string partId = observation.objectId;
                log.Operation(action, partId, action == "grab" ? identity.entityId : null,
                              observation.targetId, observation.eventId);
                trial.evidenceEventIds.Add(observation.eventId);
                if (action == "grab" && attempt?.objectId == partId) { held = partId; trial.grabEvents++; }
                if (action == "release" && held == partId) { held = null; trial.releaseEvents++; }
                if (action == "attach") trial.attachmentEvents++;
            };
            recorder.Captured += observe;
            try
            {
                var priorPhases = new Dictionary<string, string>();
                PublishPersona(Path.Combine(outputPath, "ready.json"), new PersonaResult {
                    status = "ready", sessionId = log.SessionId
                });
                for (int index = 1; index <= 200; index++)
                {
                    string id = index.ToString("D3");
                    string request = Path.Combine(outputPath, "request-" + id + ".json");
                    // A model decision can include two quota waits and HTTP calls after a format retry.
                    yield return WaitFor(() => File.Exists(request), 180, "persona request " + id);
                    var command = JsonUtility.FromJson<PersonaCommand>(File.ReadAllText(request));
                    if (command == null || command.id != id) throw new InvalidOperationException("Invalid persona command ID");
                    var answer = new PersonaResult {
                        id = id, action = command.action, status = "executed", sessionId = log.SessionId,
                        startedAt = log.ElapsedSeconds
                    };
                    int first = log.Count;
                    if (!float.IsFinite(command.vector.x) || !float.IsFinite(command.vector.y) ||
                        !float.IsFinite(command.vector.z) || command.vector.magnitude > 100 ||
                        !float.IsFinite(command.seconds))
                        throw new InvalidOperationException("Invalid vector or wait duration");
                    switch (command.action)
                    {
                        case "Observe": break;
                        case "Move":
                            if (command.vector.magnitude > 2) throw new InvalidOperationException("Move exceeds pilot range");
                            rig.transform.position += command.vector;
                            yield return null;
                            break;
                        case "Look":
                            if (command.vector.sqrMagnitude < .0001f) throw new InvalidOperationException("Look needs a direction");
                            lookDirection = command.vector.normalized;
                            head.rotation = Quaternion.FromToRotation(Vector3.forward, lookDirection);
                            yield return null;
                            break;
                        case "Grab":
                            if (held != null || !visiblePartIds.Contains(command.partId ?? "") ||
                                !parts.TryGetValue(command.partId, out var part) ||
                                !visiblePointIds.Contains(command.pointId ?? "") ||
                                !points.TryGetValue(command.pointId, out selectedSource) ||
                                selectedSource.StructurePart != part)
                                throw new InvalidOperationException("Grab requires a visible part and one of its points");
                            attemptedTarget = null;
                            attempt = new Operation { index = trial.operations.Count, objectId = command.partId,
                                sourcePointId = command.pointId, stepId = id, partPath = PathOf(part.transform),
                                initiallyDetached = !selectedSource.RelatedPoint };
                            trial.operations.Add(attempt);
                            grabber.Grab(part.GetComponent<Grabbable>());
                            yield return WaitFor(() => held == command.partId, 8, "persona grab callback");
                            break;
                        case "MoveHand":
                            if (held == null || !visiblePointIds.Contains(command.pointId ?? "") ||
                                !points.TryGetValue(command.pointId, out attemptedTarget) ||
                                attemptedTarget.StructurePart == selectedSource.StructurePart ||
                                Vector3.Distance(selectedSource.transform.position, attemptedTarget.transform.position) > 3)
                                throw new InvalidOperationException("MoveHand requires a held part and reachable destination");
                            double deadline = Time.realtimeSinceStartupAsDouble + 8;
                            while (Vector3.Distance(selectedSource.transform.position, attemptedTarget.transform.position + command.vector) > .003f)
                            {
                                if (Time.realtimeSinceStartupAsDouble > deadline) throw new TimeoutException("persona hand motion");
                                hand.transform.position += attemptedTarget.transform.position + command.vector - selectedSource.transform.position;
                                yield return null;
                            }
                            break;
                        case "Release":
                            if (held == null) throw new InvalidOperationException("Release requires a held part");
                            Physics.SyncTransforms();
                            grabber.Ungrab(parts[held].GetComponent<Grabbable>());
                            yield return WaitFor(() => held == null, 8, "persona release callback");
                            yield return new WaitForSecondsRealtime(.5f);
                            attempt.targetPointId = attemptedTarget ? Id(attemptedTarget) : null;
                            attempt.targetId = attemptedTarget ? Id(attemptedTarget.StructurePart) : null;
                            attempt.attachedToRequestedTarget = attemptedTarget && selectedSource.RelatedPoint == attemptedTarget;
                            attempt.passed = attempt.attachedToRequestedTarget;
                            answer.attached = attempt.attachedToRequestedTarget;
                            break;
                        case "Detach":
                            if (held != null || !visiblePointIds.Contains(command.pointId ?? "") ||
                                !points.TryGetValue(command.pointId, out var detachPoint) || !detachPoint.RelatedPoint)
                                throw new InvalidOperationException("Detach requires a visible attached point and free hands");
                            detachPoint.RequestAttachmentDeletion();
                            yield return WaitFor(() => !detachPoint.RelatedPoint, 8, "persona SDK detach");
                            break;
                        case "Speak":
                            if ((command.actor != identity.entityId && command.actor != "persona-expert") ||
                                string.IsNullOrWhiteSpace(command.text) || command.text.Length > 500)
                                throw new InvalidOperationException("Invalid persona utterance");
                            string utterance = "persona-" + id;
                            log.Speech(command.actor, utterance, true);
                            yield return null;
                            log.Speech(command.actor, utterance, false);
                            log.Transcript(command.actor, utterance, command.text);
                            if (SceneObservationRecorder.Present(command.replyTo))
                                log.Append(new SceneObservation { kind = "native", action = "persona_reply",
                                    source = "persona_command", utterance_id = utterance, subject_id = command.replyTo,
                                    object_id = command.partId, known = true });
                            break;
                        case "Wait":
                            if (command.seconds < 0 || command.seconds > 2) throw new InvalidOperationException("Invalid wait duration");
                            yield return new WaitForSecondsRealtime(command.seconds);
                            break;
                        case "Finish":
                            trial.attachedToRequestedTarget = trial.operations.Any(operation => operation.attachedToRequestedTarget);
                            trial.progressAfter = tasks.Sum(t => t.Progress);
                            trial.passed = held == null;
                            break;
                        default: throw new InvalidOperationException("Unsupported persona action");
                    }
                    log.Pose(identity.entityId, "actor", head.position, "persona_head_transform");
                    answer.phases = ObserveTasks();
                    foreach (var phase in answer.phases)
                    {
                        if (priorPhases.TryGetValue(phase.taskId, out string prior) && prior == phase.status) continue;
                        log.Process(phase.taskId, phase.status switch {
                            "Started" => "started", "Succeeded" => "completed", "ReadyToStart" => "not_started", _ => null
                        }, "persona_sdk_phase_sample");
                        priorPhases[phase.taskId] = phase.status;
                    }
                    answer.head = head.position;
                    answer.forward = lookDirection;
                    answer.heldPart = held;
                    visiblePartIds.Clear();
                    visiblePointIds.Clear();
                    foreach (var entry in parts)
                    {
                        var transform = entry.Value.transform;
                        Vector3 delta = transform.position - head.position;
                        if (entry.Key != held && (delta.magnitude > 3 || Vector3.Angle(lookDirection, delta) > 55)) continue;
                        visiblePartIds.Add(entry.Key);
                        log.Pose(entry.Key, "object", transform.position, "persona_part_transform");
                        log.Append(new SceneObservation { kind = "native", action = "object_orientation",
                            source = "persona_part_transform", object_id = entry.Key,
                            evidence_note = JsonUtility.ToJson(transform.rotation), known = true });
                        answer.visibleParts.Add(new VisiblePart { id = entry.Key, label = entry.Value.name,
                            position = transform.position, rotation = transform.rotation });
                        foreach (var point in entry.Value.attachmentPoints.OfType<MagnetStructureAttachmentPoint>())
                        {
                            string pointId = Id(point);
                            if (!points.ContainsKey(pointId)) continue;
                            visiblePointIds.Add(pointId);
                            answer.visiblePoints.Add(new VisiblePoint { id = pointId, partId = entry.Key,
                                position = point.transform.position, rotation = point.transform.rotation,
                                tags = point.attachmentPointTags.ToArray(), accepts = point.compatibleAttachmentPointTags.ToArray(),
                                occupied = point.RelatedPoint != null });
                        }
                    }
                    answer.finishedAt = log.ElapsedSeconds;
                    answer.evidenceIds = Enumerable.Range(first + 1, log.Count - first)
                        .Select(sequence => log.SessionId + "/" + sequence).ToArray();
                    PublishPersona(Path.Combine(outputPath, "result-" + id + ".json"), answer);
                    if (command.action == "Finish") yield break;
                }
                throw new InvalidOperationException("Persona command limit reached");
            }
            finally
            {
                recorder.Captured -= observe;
                log.End();
            }
        }
    }
}
