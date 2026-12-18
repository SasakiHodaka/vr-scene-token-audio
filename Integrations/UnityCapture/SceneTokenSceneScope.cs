using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEngine;

namespace SceneTokenAudio.Research
{
    public sealed partial class SceneTokenCaptureAdapter
    {
        [Serializable] sealed class SceneCatalog { public CatalogEntry[] entries; }
        [Serializable] sealed class CatalogEntry
        {
            public string activity, partPath, targetPath, partLabel, targetLabel;
            public string[] partAliases;
            public bool finishOnCompletion;
        }
        [Serializable] sealed class LiveEntity { public string kind, id, path, name; }
        [Serializable] sealed class LiveScope
        {
            public string session_id, task, task_label, part, part_label, target, target_label, basis;
            public string[] part_aliases;
        }
        [Serializable] sealed class ScopeFile { public LiveEntity[] entities; public LiveScope[] scopes; }
        public const string CatalogFileName = "SceneTokenResearchCatalog.json";
        SceneCatalog sceneCatalog;
        float nextScopePoll;
        string lastScopeJson;
        readonly HashSet<string> initialConnection = new HashSet<string>();
        readonly HashSet<string> registeredScope = new HashSet<string>();
        readonly HashSet<string> finalActivities = new HashSet<string>();
        readonly HashSet<string> observedActive = new HashSet<string>();

        static string ScenePath(Component component)
        {
            var parts = new Stack<string>();
            for (var item = component.transform; item; item = item.parent) parts.Push(item.name);
            return string.Join("/", parts);
        }

        static LiveEntity Entity(string kind, Component component, string label)
        {
            if (!component || !(DroneAssemblyEventBridge.Read(
                DroneAssemblyEventBridge.Read(component, "Object"), "IsValid") is true)) return null;
            string id = DroneAssemblyEventBridge.Identity(component);
            return Present(id) ? new LiveEntity { kind = kind, id = id, path = ScenePath(component), name = label } : null;
        }

        static string SdkActivityName(Component tracker)
        {
            var description = DroneAssemblyEventBridge.Read(tracker, "learningActivityDescription");
            return DroneAssemblyEventBridge.Read(description, "activityName") as string ?? tracker.name;
        }

        void ReadSceneCatalog()
        {
            try
            {
                string path = Path.Combine(Application.dataPath, "..", CatalogFileName);
                if (File.Exists(path)) sceneCatalog = JsonUtility.FromJson<SceneCatalog>(File.ReadAllText(path));
            }
            catch (Exception error) { LastError = "作業対応表を読み込めません。 " + error.Message; }
        }

        void ObserveSceneScope(DroneAssemblyEventBridge[] all)
        {
            if ((!observeSceneScope && sceneCatalog == null) || Time.unscaledTime < nextScopePoll) return;
            nextScopePoll = Time.unscaledTime + .5f;
            try
            {
                var bridges = all.Where(b => b.recorder == assembly).ToArray();
                var activities = bridges.Select(b => b.activityTracker).Where(t => t).Distinct()
                    .Select(t => (component: t, entity: Entity("activity", t, SdkActivityName(t))))
                    .Where(t => t.entity != null).ToArray();
                foreach (var entry in sceneCatalog?.entries ?? Array.Empty<CatalogEntry>())
                {
                    if (entry == null || !entry.finishOnCompletion) continue;
                    var matches = activities.Where(t => t.entity.name == entry.activity).ToArray();
                    if (matches.Length == 1) finalActivities.Add(matches[0].entity.id);
                }
                if (!observeSceneScope) return;

                var parts = bridges.Where(b => b.networkGrabbable)
                    .Select(b => (bridge: b, entity: Entity("part", b.networkGrabbable, b.networkGrabbable.name)))
                    .Where(t => t.entity != null).ToArray();
                var points = bridges.SelectMany(b => b.attachmentPoints ?? Array.Empty<Component>()).Where(p => p).Distinct()
                    .Select(p => Entity("attachment-point", p, p.name)).Where(p => p != null).ToArray();
                foreach (var item in parts)
                {
                    var local = (item.bridge.attachmentPoints ?? Array.Empty<Component>()).Where(p => p).ToArray();
                    if (local.Length == 0 || initialConnection.Contains(item.entity.id)) continue;
                    if (local.Any(p => Entity("attachment-point", p, p.name) == null)) continue;
                    var links = local.Select(p => DroneAssemblyEventBridge.Read(p, "RelatedPoint") as Component)
                        .Where(p => p).Distinct().ToArray();
                    if (local.Any(p => DroneAssemblyEventBridge.Read(p, "IncomingAttachedPoint") is Component pending && pending
                        || DroneAssemblyEventBridge.Read(p, "PendingAttachedToPoint") is Component incoming && incoming
                            && !(DroneAssemblyEventBridge.Read(p, "RelatedPoint") is Component actual && actual))) continue;
                    if (links.Length > 1) continue;
                    string target = links.Length == 1 ? DroneAssemblyEventBridge.Identity(links[0]) : null;
                    if (links.Length == 1 && !Present(target)) continue;
                    observations.Append(new SceneTokenAudio.Capture.SceneObservation { kind = "native",
                        action = links.Length == 0 ? "unattached_snapshot" : "attached_snapshot",
                        source = "sdk_connection_snapshot", object_id = item.entity.id, target_id = target, known = true });
                    initialConnection.Add(item.entity.id);
                }
                var scopes = new List<LiveScope>();
                var scopeEntries = sceneTrial || Condition == TrialCondition.Proposed ? sceneCatalog?.entries : null;
                foreach (var entry in scopeEntries ?? Array.Empty<CatalogEntry>())
                {
                    if (entry == null) continue;
                    var tasks = activities.Where(t => t.entity.name == entry.activity).ToArray();
                    var objects = parts.Where(p => p.entity.path == entry.partPath).ToArray();
                    var targets = points.Where(p => p.path == entry.targetPath).ToArray();
                    if (tasks.Length != 1 || objects.Length != 1 || targets.Length != 1
                        || !Present(entry.partLabel) || !Present(entry.targetLabel)) continue;
                    var task = tasks[0].entity;
                    var part = objects[0].entity;
                    var target = targets[0];
                    if (new[] { task.id, part.id, target.id }.Distinct().Count() != 3) continue;
                    string scopeKey = task.id + "/" + part.id;
                    if (registeredScope.Add(scopeKey))
                        observations.Relation("add", "scene-catalog/" + scopeKey, "uses_part", task.id, part.id);
                    scopes.Add(new LiveScope { session_id = observations.SessionId, task = task.id, task_label = task.name,
                        part = part.id, part_label = entry.partLabel, target = target.id, target_label = entry.targetLabel,
                        part_aliases = entry.partAliases ?? Array.Empty<string>(), basis = "verified project catalog + live SDK identities" });

                }
                if (eventFocusedCapture) eventScopes = scopes.ToArray();
                var data = new ScopeFile { entities = activities.Select(t => t.entity).Concat(parts.Select(p => p.entity))
                    .Concat(points).OrderBy(p => p.kind).ThenBy(p => p.id).ThenBy(p => p.path).ToArray(), scopes = scopes.ToArray() };
                string json = JsonUtility.ToJson(data);
                if (lastScopeJson == json) return;
                string path = Path.Combine(Path.GetDirectoryName(observations.OutputPath), "scene-scope.json");
                string temp = path + ".tmp";
                File.WriteAllText(temp, json);
                if (File.Exists(path)) File.Replace(temp, path, null); else File.Move(temp, path);
                lastScopeJson = json;
            }
            catch (Exception error) { LastError = "SDKの作業範囲を確認中。 " + error.Message; }
        }
    }
}
