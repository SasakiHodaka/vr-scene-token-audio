"""Read-only analysis of one assembly capture and its matching performance run."""
import argparse
import csv
import json
import statistics
from collections import Counter
from pathlib import Path


def analyze(capture, performance):
    info = json.loads((capture / 'capture-info.json').read_text(encoding='utf-8-sig'))
    observations = [json.loads(line) for line in (capture / 'observations.ndjson').read_text(encoding='utf-8-sig').splitlines()]
    frames = [json.loads(line) for line in (capture / 'sender-frames.ndjson').read_text(encoding='utf-8-sig').splitlines()]
    with (capture / 'events-audio.csv').open(encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    with (performance / 'performance.csv').open(encoding='utf-8-sig', newline='') as f:
        samples = list(csv.DictReader(f))
    assert all(s['research_clock_id'] == info['clockId'] for s in samples), 'Clock mismatch'
    assert all(s['session_id'] == info['sessionId'] for s in samples), 'Session mismatch'
    assert len({o['eventId'] for o in observations}) == len(observations), 'Duplicate event ID'
    assert [o['sequence'] for o in observations] == list(range(1, len(observations) + 1)), 'Sequence gap'
    assert {r['event_id'] for r in rows} == {o['eventId'] for o in observations}, 'CSV mismatch'
    assert len(frames) == len(observations) == info['recordsWritten'], 'Count mismatch'
    assert all(f['availableAt'] >= o['observedAt'] and all(r['id'].startswith(o['eventId'] + '/') for r in f['relations'])
               for o, f in zip(observations, frames)), 'Frame identity/time mismatch'
    def summarize(start, end):
        selected = [s for s in samples if s['kind'] == 'sample' and start <= float(s['observed_at_s']) <= end]
        def median(key):
            values = [float(s[key]) for s in selected if s[key]]
            return statistics.median(values) if values else None
        return dict(samples=len(selected), fps=sum(int(s['frames']) for s in selected) / sum(float(s['interval_s']) for s in selected),
                    median_cpu_ms=median('cpu_frame_ms'), median_gpu_ms=median('gpu_frame_ms'),
                    median_gc_bytes_per_sample=median('gc_allocated_bytes_observed'),
                    gc_bytes_per_observed_frame=sum(int(s['gc_allocated_bytes_observed'] or 0) for s in selected) / sum(int(s['gc_allocation_frames']) for s in selected),
                    median_observer_ms=median('observer_update_ms'), median_previous_write_ms=median('previous_sample_write_ms'))
    latencies = [(f['availableAt'] - o['observedAt']) * 1000 for o, f in zip(observations, frames)]
    return dict(capture=str(capture), performance=str(performance), info=info,
                event_counts=dict(Counter(o['eventKind'] for o in observations)), csv_rows=len(rows),
                unknown_actors=sum(o['actorId'] == 'unknown' for o in observations),
                unknown_utterances=sum(o['utteranceId'] == 'unknown' for o in observations),
                initial_snapshots=sum(o['eventKind'].endswith('_snapshot') for o in observations),
                callback_to_frame_available_ms=dict(median=statistics.median(latencies), maximum=max(latencies)),
                before_parts=summarize(7, 10.5), after_parts=summarize(12, 94),
                note='Intervals include boundary frames. Latest CPU/GPU counters are not interval averages. Callback times cannot measure input-to-callback latency or Quest Link delay.')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('capture', type=Path)
    p.add_argument('performance', type=Path)
    p.add_argument('--output', type=Path)
    args = p.parse_args()
    result = json.dumps(analyze(args.capture, args.performance), ensure_ascii=False, indent=2)
    if args.output:
        args.output.write_text(result + '\n', encoding='utf-8')
    else:
        print(result)
