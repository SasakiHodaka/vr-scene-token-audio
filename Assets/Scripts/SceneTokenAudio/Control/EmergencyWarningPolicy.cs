using System;
using UnityEngine;

namespace SceneTokenAudio
{
    public enum WarningStage { None, PredictedApproach, InsideHazard }

    // A decision DTO, not yet a network packet or proof of audio delivery.
    [Serializable]
    public sealed class EmergencyWarningToken
    {
        public string eventId;
        public string hazardId;
        public string receiverId;
        public string warningCode;
        public double detectedAtSeconds;
        public double deadlineAtSeconds;
        public double predictedEntryInSeconds;
        public WarningStage stage;
    }

    public static class EmergencyWarningPolicy
    {
        // Fixed spherical hazard; constant relative velocity over the prediction horizon.
        // Call for every participant, including the operator and any warning speaker.
        public static EmergencyWarningToken Evaluate(string eventId, string hazardId, string receiverId,
            bool operationActive, Vector3 positionRelativeToHazard, Vector3 relativeVelocity,
            float hazardRadiusMetres, double predictionHorizonSeconds, double nowSeconds,
            double warningBudgetSeconds)
        {
            if (string.IsNullOrWhiteSpace(eventId) || string.IsNullOrWhiteSpace(hazardId) ||
                string.IsNullOrWhiteSpace(receiverId)) throw new ArgumentException("IDs must be nonempty.");
            if (!Finite(positionRelativeToHazard) || !Finite(relativeVelocity) ||
                !Finite(hazardRadiusMetres) || hazardRadiusMetres <= 0 ||
                !Finite(predictionHorizonSeconds) || predictionHorizonSeconds < 0 ||
                !Finite(nowSeconds) || nowSeconds < 0 ||
                !Finite(warningBudgetSeconds) || warningBudgetSeconds < 0 ||
                !Finite(nowSeconds + warningBudgetSeconds))
                throw new ArgumentOutOfRangeException("Hazard geometry and timing must be finite and valid.");
            if (!operationActive) return null;

            double px = positionRelativeToHazard.x, py = positionRelativeToHazard.y, pz = positionRelativeToHazard.z;
            double vx = relativeVelocity.x, vy = relativeVelocity.y, vz = relativeVelocity.z;
            double c = px * px + py * py + pz * pz - (double)hazardRadiusMetres * hazardRadiusMetres;
            double entry = 0;
            var stage = WarningStage.InsideHazard;
            if (c > 0)
            {
                double speedSquared = vx * vx + vy * vy + vz * vz;
                double dot = px * vx + py * vy + pz * vz;
                if (speedSquared == 0 || dot >= 0) return null;
                double discriminant = dot * dot - speedSquared * c;
                if (discriminant < 0) return null;
                // Stable equivalent of (-dot - sqrt(discriminant)) / speedSquared.
                entry = c / (-dot + Math.Sqrt(discriminant));
                if (entry > predictionHorizonSeconds) return null;
                stage = WarningStage.PredictedApproach;
            }
            return new EmergencyWarningToken
            {
                eventId = eventId, hazardId = hazardId, receiverId = receiverId,
                warningCode = "STOP_AND_CLEAR_ROTOR", detectedAtSeconds = nowSeconds,
                deadlineAtSeconds = nowSeconds + warningBudgetSeconds,
                predictedEntryInSeconds = entry, stage = stage
            };
        }

        private static bool Finite(Vector3 value) => Finite(value.x) && Finite(value.y) && Finite(value.z);
        private static bool Finite(double value) => !double.IsNaN(value) && !double.IsInfinity(value);
    }
}
