using System;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEngine;

// Optional local preview only. Normalized geometry is never part of a Scene Token.
public static class PcCoachMeshExport
{
    [Serializable] class Geometry { public Vector3[] points; public int[] indices; public Vector3 center, size; }
    [Serializable] class Pair { public Geometry leg, board; }

    static Geometry Read(string file)
    {
        string path = "Assets/CoachPreview_" + Guid.NewGuid().ToString("N") + ".fbx";
        File.Copy(file, path, false);
        try
        {
            AssetDatabase.ImportAsset(path, ImportAssetOptions.ForceSynchronousImport);
            var sourceMeta = File.ReadAllLines(file + ".meta");
            var scaleLine = sourceMeta.First(l => l.StartsWith("    globalScale:"));
            var importer = (ModelImporter)AssetImporter.GetAtPath(path);
            importer.globalScale = float.Parse(scaleLine.Split(':')[1], System.Globalization.CultureInfo.InvariantCulture);
            importer.SaveAndReimport();
            var root = AssetDatabase.LoadAssetAtPath<GameObject>(path);
            var filters = root.GetComponentsInChildren<MeshFilter>(true);
            if (filters.Length == 0) throw new InvalidDataException(file);
            var points = new System.Collections.Generic.List<Vector3>();
            var indices = new System.Collections.Generic.List<int>();
            foreach (var filter in filters)
            {
                var mesh = filter.sharedMesh;
                int offset = points.Count;
                indices.AddRange(mesh.triangles.Select(i => i + offset).ToArray());
                points.AddRange(mesh.vertices.Select(v => filter.transform.TransformPoint(v)));
            }
            var bounds = new Bounds(points[0], Vector3.zero);
            foreach (var v in points) bounds.Encapsulate(v);
            if (bounds.size.magnitude <= 0 || indices.Count == 0) throw new InvalidDataException(file);
            Debug.Log(Path.GetFileName(file) + " triangles=" + indices.Count / 3 + " bounds=" + bounds.size.ToString("F5"));
            return new Geometry { points = points.ToArray(), center = bounds.center, size = bounds.size,
                                  indices = indices.ToArray() };
        }
        finally { AssetDatabase.DeleteAsset(path); }
    }

    [MenuItem("Tools/Scene Token/Prepare local PC coach meshes")]
    public static void Export()
    {
        string root = Environment.GetEnvironmentVariable("SCENE_TOKEN_PARTS");
        if (string.IsNullOrEmpty(root)) throw new InvalidOperationException("Set SCENE_TOKEN_PARTS to the local Parts folder.");
        var pair = new Pair { leg = Read(Path.Combine(root, "Leg/Leg.fbx")),
                              board = Read(Path.Combine(root, "Frame/Top_board.fbx")) };
        Directory.CreateDirectory("SceneTokenLogs");
        var drone = Read(Path.GetFullPath(Path.Combine(root, "../drone.fbx")));
        File.WriteAllText("SceneTokenLogs/pc-coach-airframe.json", JsonUtility.ToJson(drone));
        File.WriteAllText("SceneTokenLogs/pc-coach-metric.json", JsonUtility.ToJson(pair));
    }
}
