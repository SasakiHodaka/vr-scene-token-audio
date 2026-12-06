using System;
using System.Collections.Generic;

namespace SceneTokenAudio.Research
{
    // Adaptive energy detector for 20 ms mono frames. No speaker classification.
    public sealed class SpeechActivityDetector
    {
        const int PreRoll = 15, Attack = 3, Release = 18, Tail = 12, MaxFrames = 600;
        readonly int frameSize;
        readonly Queue<float[]> lead = new Queue<float[]>();
        readonly List<float[]> segment = new List<float[]>();
        readonly Action<double> started;
        readonly Action<float[], double> ended;
        double noise = .002, lastVoice;
        int consecutive, quiet;
        bool continuing;
        public bool Speaking => segment.Count != 0;
        public double InputRms { get; private set; }

        public SpeechActivityDetector(int frameSize, Action<double> started, Action<float[], double> ended)
        {
            if (frameSize < 1) throw new ArgumentOutOfRangeException(nameof(frameSize));
            this.frameSize = frameSize;
            this.started = started;
            this.ended = ended;
        }

        public void Push(float[] frame, double frameEnd)
        {
            if (frame.Length != frameSize) throw new ArgumentException("Unexpected audio frame size");
            double power = 0, sum = 0;
            foreach (var sample in frame)
            {
                power += sample * sample;
                sum += sample;
            }
            double mean = sum / frameSize;
            double rms = InputRms = Math.Sqrt(Math.Max(0, power / frameSize - mean * mean));
            double threshold = Speaking ? Math.Max(.0004, noise * 2.0) : Math.Max(.00075, noise * 3.0);
            bool voice = rms >= threshold;

            if (!Speaking)
            {
                lead.Enqueue((float[])frame.Clone());
                if (lead.Count > PreRoll) lead.Dequeue();
                consecutive = voice ? consecutive + 1 : 0;
                if (!voice) noise += (rms - noise) * (rms < noise ? .15 : .05);
                int required = continuing ? 1 : Attack;
                continuing = false;
                if (consecutive < required) return;
                segment.AddRange(lead);
                lead.Clear();
                quiet = 0;
                lastVoice = frameEnd;
                started(Math.Max(0, frameEnd - required * .020));
                return;
            }

            segment.Add((float[])frame.Clone());
            quiet = voice ? 0 : quiet + 1;
            if (voice) lastVoice = frameEnd;
            if (quiet >= Release || segment.Count >= MaxFrames)
            {
                bool splitSpeech = quiet == 0;
                Flush();
                continuing = splitSpeech;
            }
        }

        public void Flush()
        {
            continuing = false;
            if (!Speaking)
            {
                lead.Clear();
                consecutive = 0;
                return;
            }
            int frames = segment.Count - Math.Max(0, quiet - Tail);
            var samples = new float[frames * frameSize];
            for (int i = 0; i < frames; i++)
                Array.Copy(segment[i], 0, samples, i * frameSize, frameSize);
            segment.Clear();
            lead.Clear();
            consecutive = quiet = 0;
            ended(samples, lastVoice);
        }
    }
}
