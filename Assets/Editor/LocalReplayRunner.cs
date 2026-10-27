using System.IO;
using System.Text;
using UnityEditor;
using UnityEngine;

namespace SceneTokenAudio.Editor
{
    public static class LocalReplayRunner
    {
        public static void RunAndCreatePreview()
        {
            Run();
            LocalResearchPreviewBuilder.Create();
        }

        [MenuItem("Scene Token Audio/Run Local Replay Evaluation")]
        public static void Run()
        {
            string root = Directory.GetParent(Application.dataPath).FullName;
            string fixtures = Path.Combine(root, "docs", "fixtures");
            string output = Path.Combine(root, "SceneTokenLogs", "local-replay");
            var warnings = JsonUtility.FromJson<WarningReplayDataset>(File.ReadAllText(Path.Combine(fixtures, "warning-replay.json")));
            var recipients = JsonUtility.FromJson<RecipientReplayDataset>(File.ReadAllText(Path.Combine(fixtures, "recipient-replay.json")));
            // Validate and finish both datasets in memory before replacing any output.
            var warningRows = new StringWriter(); var warningSummary = new StringWriter();
            var recipientRows = new StringWriter(); var recipientSummary = new StringWriter();
            LocalReplayEvaluation.WriteWarnings(warnings, warningRows, warningSummary);
            LocalReplayEvaluation.WriteRecipients(recipients, recipientRows, recipientSummary);
            Directory.CreateDirectory(output);
            Save(output, "warning-rows.csv", warningRows.ToString());
            Save(output, "warning-summary.csv", warningSummary.ToString());
            Save(output, "recipient-rows.csv", recipientRows.ToString());
            Save(output, "recipient-summary.csv", recipientSummary.ToString());
            Save(output, "warning-input.json", JsonUtility.ToJson(warnings, true));
            Save(output, "recipient-input.json", JsonUtility.ToJson(recipients, true));
            Save(output, "run-info.txt", "Synthetic fixture replay; not a participant study.\nUnity: " + Application.unityVersion +
                "\nPolicy CPU timings only; no network or audio measurement.\nWarning rows are repeated frame decisions, not distinct alarms.\n" +
                "decision_lead_s is hazard time minus sample time, not actual audio warning lead.\n" +
                "Recipient modes are legacy emphasis selection, not the planned four routing modes.\n");
            Debug.Log("Local replay CSV exported to " + output);
        }

        private static void Save(string directory, string name, string text) =>
            File.WriteAllText(Path.Combine(directory, name), text, new UTF8Encoding(false));
    }
}
