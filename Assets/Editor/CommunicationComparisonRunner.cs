using System.IO;
using System.Text;
using UnityEditor;
using UnityEngine;

namespace SceneTokenAudio.Editor
{
    public static class CommunicationComparisonRunner
    {
        [MenuItem("Scene Token Audio/Run Communication Comparison")]
        public static void Run()
        {
            string root = Directory.GetParent(Application.dataPath).FullName;
            string folder = Path.Combine(root, "SceneTokenLogs", "communication-comparison");
            foreach (string scope in new[] { "development", "research" })
            {
                string input = File.ReadAllText(Path.Combine(folder, scope + "-input.json"));
                var data = JsonUtility.FromJson<CommunicationComparisonDataset>(input);
                if (data.scope != scope) throw new System.ArgumentException("Comparison scope mismatch.");
                var rows = new StringWriter(); var decisions = new StringWriter(); var summary = new StringWriter();
                CommunicationComparison.Write(data, new RuleSpeechInterpreter(), rows, decisions, summary);
                File.WriteAllText(Path.Combine(folder, scope + "-rows.csv"), rows.ToString(), new UTF8Encoding(false));
                File.WriteAllText(Path.Combine(folder, scope + "-decisions.csv"), decisions.ToString(), new UTF8Encoding(false));
                File.WriteAllText(Path.Combine(folder, scope + "-summary.csv"), summary.ToString(), new UTF8Encoding(false));
            }
            Debug.Log("Communication comparison exported. Development is not a research result; AI is not connected.");
        }
    }
}
