using System.Collections.Generic;

namespace SceneTokenAudio
{
    public sealed class RecipientMetrics
    {
        public int TruePositive { get; private set; }
        public int FalsePositive { get; private set; }
        public int FalseNegative { get; private set; }
        public double Precision => Ratio(TruePositive, TruePositive + FalsePositive);
        public double Recall => Ratio(TruePositive, TruePositive + FalseNegative);
        public double F1 => Ratio(2 * TruePositive, 2 * TruePositive + FalsePositive + FalseNegative);
        // Fraction of emphasized utterance-recipient pairs that are unnecessary.
        public double UnnecessaryEmphasisRate => Ratio(FalsePositive, TruePositive + FalsePositive);
        public void Add(IEnumerable<string> selected, IEnumerable<string> independentlyLabelledRequired)
        {
            var actual = new HashSet<string>(selected);
            var expected = new HashSet<string>(independentlyLabelledRequired);
            foreach (string id in actual) { if (expected.Contains(id)) TruePositive++; else FalsePositive++; }
            foreach (string id in expected) if (!actual.Contains(id)) FalseNegative++;
        }
        // Undefined ratios are reported as NaN, not silently scored as perfect or zero.
        private static double Ratio(int numerator, int denominator) => denominator == 0 ? double.NaN : (double)numerator / denominator;
    }
}
