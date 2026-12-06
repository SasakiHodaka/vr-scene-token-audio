using NUnit.Framework;

namespace SceneTokenAudio.Tests
{
    public sealed class SemanticSpatialPolicyTests
    {
        private static SemanticAudioContext Context() => new SemanticAudioContext {
            utteranceId = "u1", speakerId = "A", listenerId = "B", processId = "motors",
            evidenceId = "event-1", relevant = true, observedAt = 10, validUntil = 12
        };
        [Test]
        public void SameGeometryOnlyRelevantListenerReceivesClarity()
        {
            var c = Context();
            var selected = SemanticSpatialPolicy.Evaluate(1, "A", "B", c, 11, SemanticSpatialMode.SemanticClarity);
            var other = SemanticSpatialPolicy.Evaluate(1, "A", "C", c, 11, SemanticSpatialMode.SemanticClarity);
            Assert.That(selected.audio.occlusionGain, Is.GreaterThan(other.audio.occlusionGain));
            Assert.That(selected.audio.lowPassHz, Is.GreaterThan(other.audio.lowPassHz));
            Assert.That(other.contextUsed, Is.False);
        }
        [TestCase(9)] [TestCase(12)] [TestCase(13)]
        public void FutureAndExpiredMetadataDoNotChangeAudio(double now)
        {
            var d = SemanticSpatialPolicy.Evaluate(1, "A", "B", Context(), now, SemanticSpatialMode.SemanticClarity);
            Assert.That(d.contextUsed, Is.False);
            Assert.That(d.audio.occlusionGain, Is.EqualTo(0.2f).Within(0.0001f));
        }
        [Test]
        public void MissingEvidenceAndUnknownContextFallBack()
        {
            var c = Context(); c.evidenceId = null;
            Assert.That(SemanticSpatialPolicy.Evaluate(1, "A", "B", c, 11, SemanticSpatialMode.SemanticClarity).contextUsed, Is.False);
            Assert.That(SemanticSpatialPolicy.Evaluate(1, "A", "B", null, 11, SemanticSpatialMode.SemanticClarity).contextUsed, Is.False);
        }
        [Test]
        public void AblationsSeparateGeometryFromSemanticSelection()
        {
            var c = Context(); c.relevant = false;
            var baseline = SemanticSpatialPolicy.Evaluate(1, "A", "B", c, 11, SemanticSpatialMode.SpatialOnly);
            var semantic = SemanticSpatialPolicy.Evaluate(1, "A", "B", c, 11, SemanticSpatialMode.SemanticClarity);
            var uniform = SemanticSpatialPolicy.Evaluate(1, "A", "B", c, 11, SemanticSpatialMode.UniformClarity);
            Assert.That(semantic.audio.occlusionGain, Is.EqualTo(baseline.audio.occlusionGain));
            Assert.That(uniform.audio.occlusionGain, Is.GreaterThan(baseline.audio.occlusionGain));
        }
    }
}
