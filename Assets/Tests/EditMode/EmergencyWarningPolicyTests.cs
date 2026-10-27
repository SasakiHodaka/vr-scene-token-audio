using System;
using NUnit.Framework;
using UnityEngine;

namespace SceneTokenAudio.Tests
{
    public sealed class EmergencyWarningPolicyTests
    {
        private static EmergencyWarningToken Evaluate(Vector3 position, Vector3 velocity,
            bool active = true, double horizon = 2) => EmergencyWarningPolicy.Evaluate(
                "trial-01", "rotor-01", "C", active, position, velocity, 1, horizon, 10, 0.2);

        [Test]
        public void InactiveRotorDoesNotWarnEvenInside()
        {
            Assert.That(Evaluate(Vector3.zero, Vector3.zero, false), Is.Null);
        }

        [Test]
        public void InsideAndBoundaryWarnWithoutPredictionOrMotion()
        {
            foreach (var position in new[] { Vector3.zero, Vector3.right })
            {
                var token = Evaluate(position, Vector3.zero, horizon: 0);
                Assert.That(token.stage, Is.EqualTo(WarningStage.InsideHazard));
                Assert.That(token.predictedEntryInSeconds, Is.Zero);
                Assert.That(token.receiverId, Is.EqualTo("C"));
                Assert.That(token.deadlineAtSeconds, Is.EqualTo(10.2).Within(1e-9));
            }
        }

        [Test]
        public void ApproachAtHorizonWarnsButOutsideHorizonDoesNot()
        {
            var token = Evaluate(new Vector3(3, 0, 0), Vector3.left);
            Assert.That(token.stage, Is.EqualTo(WarningStage.PredictedApproach));
            Assert.That(token.predictedEntryInSeconds, Is.EqualTo(2).Within(1e-9));
            Assert.That(Evaluate(new Vector3(3, 0, 0), Vector3.left, horizon: 1.9), Is.Null);
        }

        [Test]
        public void StationaryRecedingAndMissingTrajectoriesDoNotWarn()
        {
            Assert.That(Evaluate(new Vector3(3, 0, 0), Vector3.zero), Is.Null);
            Assert.That(Evaluate(new Vector3(3, 0, 0), Vector3.right), Is.Null);
            Assert.That(Evaluate(new Vector3(3, 2, 0), Vector3.left), Is.Null);
        }

        [Test]
        public void TangentialContactIsIncluded()
        {
            var token = Evaluate(new Vector3(2, 1, 0), Vector3.left);
            Assert.That(token.predictedEntryInSeconds, Is.EqualTo(2).Within(1e-9));
        }

        [Test]
        public void InvalidGeometryAndTimeAreRejectedEvenWhenInactive()
        {
            Assert.Throws<ArgumentOutOfRangeException>(() => Evaluate(new Vector3(float.NaN, 0, 0), Vector3.zero, false));
            Assert.Throws<ArgumentOutOfRangeException>(() => Evaluate(Vector3.zero, Vector3.zero, horizon: -1));
            Assert.Throws<ArgumentOutOfRangeException>(() => EmergencyWarningPolicy.Evaluate(
                "e", "h", "A", true, Vector3.zero, Vector3.zero, 0, 2, 0, 0.2));
            Assert.Throws<ArgumentException>(() => EmergencyWarningPolicy.Evaluate(
                "e", "h", "", true, Vector3.zero, Vector3.zero, 1, 2, 0, 0.2));
        }
    }
}
