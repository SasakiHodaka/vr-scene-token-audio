using System.Collections;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.TestTools;

namespace SceneTokenAudio.Tests
{
    public sealed class LocalResearchPreviewTests
    {
        [UnityTest]
        public IEnumerator PreviewMovesMarkerAndSwitchesPredictiveModeWithoutStaleDecision()
        {
            var owner = new GameObject("preview-test");
            var marker = new GameObject("participant");
            try
            {
                var preview = owner.AddComponent<LocalResearchPreview>();
                preview.participantMarker = marker.transform;
                preview.warningData = new WarningReplayDataset
                {
                    samples = new[]
                    {
                        new WarningReplaySample { scenarioId = "approach", eventId = "e0", receiverId = "A",
                            operationActive = true, position = new Vector3(2, 0, 0), velocity = Vector3.left },
                        new WarningReplaySample { scenarioId = "clear", eventId = "e1", receiverId = "A",
                            operationActive = false, position = new Vector3(3, 0, 0) }
                    }
                };
                yield return null;
                Assert.That(preview.LatestDecision.stage, Is.EqualTo(WarningStage.PredictedApproach));
                Assert.That(marker.transform.localPosition, Is.EqualTo(new Vector3(2, 0, 0)));
                preview.predictive = false;
                preview.ShowSample(0);
                Assert.That(preview.LatestDecision, Is.Null);
                preview.predictive = true;
                preview.ShowSample(1);
                Assert.That(preview.LatestDecision, Is.Null);
                Assert.That(marker.transform.localPosition, Is.EqualTo(new Vector3(3, 0, 0)));
            }
            finally { Object.Destroy(owner); Object.Destroy(marker); }
            yield return null;
        }
    }
}
