using System.Collections;
using NUnit.Framework;
using UnityEngine.TestTools;

namespace SceneTokenAudio.Tests
{
    public sealed class CommunicationPipelinePlayTests
    {
        [UnityTest] public IEnumerator LiveAssignmentAndClarificationDoNotRetainRecipients()
        {
            var input = new CommunicationInput { utteranceId = "runtime", speakerId = "A", text = "配線をお願いします",
                participants = new[] { "A", "B", "C" }, processes = DependencyModel.DroneAssembly().Processes };
            var pipeline = new CommunicationPipeline(new RuleSpeechInterpreter(), new RuleCommunicationSelector());
            Assert.That(pipeline.Run(input, false).recipients, Is.EqualTo(new[] { "B" }));
            yield return null;
            foreach (var process in input.processes) if (process.id == "wiring") process.assignee = "C";
            Assert.That(pipeline.Run(input, false).recipients, Is.EqualTo(new[] { "C" }));
            input.text = "それ、待って";
            Assert.That(pipeline.Run(input, true).presentation, Is.EqualTo(PresentationDecision.Clarify));
            Assert.That(pipeline.Run(input, true).recipients, Is.Empty);
            Assert.That(new CommunicationPipeline(new AiSpeechInterpreterAdapter(), new RuleCommunicationSelector())
                .Run(input, true).presentation, Is.EqualTo(PresentationDecision.Unavailable));
        }
    }
}
