"""Evaluation-only state_end cadence, with fixed F/W/R delivery and queries."""
import argparse
import copy
import statistics
import time
from pathlib import Path

from offline_scene_token import encode, entity, load_json
from run_information_ablation import digest, generate_case, metrics
from run_reception_ablation import deliver, ReceptionReceiver

PERIODS = (1, 2, 5, None)


def schedule(packet, period):
    if period not in PERIODS or isinstance(period, bool):
        raise ValueError('Expected 1, 2, 5, or None')
    result = copy.deepcopy(packet)
    for index, token in enumerate(result['context']['tokens']):
        if period is None or index % period:
            token.pop('state_end', None)
    return result


class CadenceReceiver(ReceptionReceiver):
    """Forward reconstruction from delivered snapshots and post-gap updates."""
    def __init__(self, wire):
        self.packet = load_json(wire)
        self.tokens = self.packet['context']['tokens']
        self.events_present = all('events' in t for t in self.tokens)
        self.events = [r['event'] for t in self.tokens for r in t.get('events', [])]
        indices = self.packet['delivery']['received_indices']
        self.complete = indices == list(range(self.packet['delivery']['issued_count']))
        start = 0
        if not self.complete:
            start = len(indices)-1
            while start > 0 and indices[start-1]+1 == indices[start]:
                start -= 1
        self.latest = {}
        for token in self.tokens[start:]:
            if 'state_end' in token:
                self.latest = copy.deepcopy(token['state_end'])
            else:
                for record in token.get('events', []):
                    e = record['event']
                    for field, value in e['facts'].items():
                        key = encode([e['domain'], entity(e), field]).decode()
                        self.latest[key] = {'value': value,
                            'observed_at_s': e.get('observed_at_s'),
                            'evidence_id': e.get('event_id')}


def run(suite_path, output, repeats=30):
    if type(repeats) is not int or repeats < 1:
        raise ValueError('Positive repeats required')
    suite_path, output = Path(suite_path), Path(output)
    if output.exists():
        raise ValueError('Refusing to overwrite results')
    suite = load_json(suite_path.read_bytes())
    if suite['contract'] != 'F' or suite['annotation_status'] != 'author_draft':
        raise ValueError('Expected frozen author-draft suite')
    report = {'annotation_status': 'author_draft', 'provenance': 'synthetic',
        'window_s': 1.0, 'repeats': repeats, 'warmups': 3,
        'schedule': 'state_end only; bootstrap and index multiples; none removes bootstrap too; no forced final snapshot',
        'fixed_fields': 'before_known, events, relations, catalog, query clocks',
        'delivery': 'same final-window W and single upper-median interior loss R as reception-ablation-v1',
        'timing': 'JSON decode + receiver reconstruction + all case queries; excludes generation, scheduling, encoding, I/O, network and waiting',
        'bytes': 'uncompressed canonical evaluation JSON, not deployed network traffic',
        'variants': {}, 'not_applicable': [], 'source_sha256': {},
        'implementation_sha256': {n: digest((Path(__file__).parent/n).read_bytes()) for n in
            ('run_cache_interval_comparison.py', 'run_reception_ablation.py',
             'run_information_ablation.py', 'offline_scene_token.py',
             'context_scene_token.py', 'scene_token_audio_bridge.py')}}
    report['source_sha256'][str(suite_path)] = digest(suite_path.read_bytes())
    artifacts, rows, costs = {}, {}, {}
    for case in suite['cases']:
        packet = generate_case(case, suite_path.parent)
        for field in ('input', 'catalog', 'queries'):
            if field in case:
                path = suite_path.parent/case[field]
                report['source_sha256'][str(path)] = digest(path.read_bytes())
        truth = load_json((suite_path.parent/case['queries']).read_bytes())
        if truth['annotation_status'] != 'author_draft':
            raise ValueError('Unexpected annotation status')
        for contract in ('F', 'W', 'R'):
            if deliver(packet, contract) is None:
                report['not_applicable'].append({'case':case['id'], 'contract':contract,
                    'questions':len(truth['questions']), 'reason':'no-interior-regular-interval'})
                continue
            for period in PERIODS:
                label = str(period) if period is not None else 'none'
                key = contract+'/'+label
                issued = schedule(packet, period)
                delivered = deliver(issued, contract)
                wire = encode(delivered)
                name = f'{contract}/{case["id"]}/{label}.json'
                artifacts[name] = wire
                reader = CadenceReceiver(wire)
                answers = [{**r, 'case':case['id'], 'actual':reader.query(r['query'])}
                           for r in truth['questions']]
                rows.setdefault(key, []).extend(answers)
                raw = []
                for iteration in range(repeats+3):
                    begin = time.perf_counter_ns()
                    current = CadenceReceiver(wire)
                    for row in truth['questions']:
                        current.query(row['query'])
                    elapsed = (time.perf_counter_ns()-begin)/1e6
                    if iteration >= 3:
                        raw.append(elapsed)
                costs.setdefault(key, []).append({'case':case['id'],
                    'issued_bytes':len(encode(issued)),
                    'delivered_bytes':len(wire),
                    'received_state_indices':[i for i,t in zip(delivered['delivery']['received_indices'],
                        delivered['context']['tokens']) if 'state_end' in t],
                    'final_index':len(packet['context']['tokens'])-1,
                    'raw_ms':raw, 'median_ms':statistics.median(raw)})
    for key, answers in rows.items():
        report['variants'][key] = {**metrics(answers),
            'unanswerable_known':sum(r['expected']['status']=='known' and
                r['actual']['status']=='unknown' for r in answers),
            'by_family':{f:metrics([r for r in answers if r['family']==f]) for f in
                sorted({r['family'] for r in answers})},
            'issued_bytes':sum(c['issued_bytes'] for c in costs[key]),
            'delivered_bytes':sum(c['delivered_bytes'] for c in costs[key]),
            'sum_case_median_ms':sum(c['median_ms'] for c in costs[key]),
            'costs':costs[key], 'answers':answers}
    if report['variants']['F/1']['correct'] != 87:
        raise ValueError('Frozen full baseline changed')
    # Same cases for a fair cross-contract quality comparison.
    common = {r['case'] for r in rows['R/1']}
    report['common_R_cases'] = {key: metrics([r for r in answers if r['case'] in common])
                              for key,answers in rows.items()}
    report['artifact_sha256'] = {n:digest(w) for n,w in artifacts.items()}
    output.mkdir(parents=True)
    for name, wire in artifacts.items():
        path = output/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(wire)
        if digest(path.read_bytes()) != report['artifact_sha256'][name]:
            raise ValueError('Artifact mismatch')
    (output/'report.json').write_bytes(encode(report))
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument('suite')
    parser.add_argument('output')
    parser.add_argument('--repeats', type=int, default=30)
    args = parser.parse_args()
    result = run(args.suite, args.output, args.repeats)
    for key,v in result['variants'].items():
        print(key, {k:v[k] for k in ('correct','questions','false_assertions',
            'issued_bytes','delivered_bytes','sum_case_median_ms')})
