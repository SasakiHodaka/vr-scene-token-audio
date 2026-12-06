"""Frozen F/W/R delivery contracts over existing author-draft ablation inputs.

Evaluation only. No retransmission, bootstrap in W, or hidden relation sidecar.
"""
import argparse
import copy
from pathlib import Path

from offline_scene_token import encode, load_json
from run_information_ablation import (PROFILES, PartialReceiver, answer, digest,
                                     generate_case, metrics, project)


def deliver(packet, contract):
    if contract not in ('F', 'W', 'R'):
        raise ValueError('Unknown reception contract')
    tokens = packet['context']['tokens']
    regular = list(range(1, len(tokens)))
    if contract == 'R' and len(regular) < 3:
        return None  # No strictly interior regular interval exists.
    dropped = regular[len(regular)//2] if contract == 'R' else None
    indices = ([len(tokens)-1] if contract == 'W' else
               [i for i in range(len(tokens)) if i != dropped])
    result = copy.deepcopy(packet)
    result['context']['tokens'] = [copy.deepcopy(tokens[i]) for i in indices]
    # Explicit application relations are issued in the interval containing their
    # observation time. They are not a shared catalog or a free session sidecar.
    def received(r):
        at = r['observed_at_s']
        return any((t['left_s'] is None and at <= t['right_s']) or
                   (t['left_s'] is not None and t['left_s'] < at <= t['right_s'])
                   for t in result['context']['tokens'])
    result['relations'] = [r for r in result.get('relations', []) if received(r)]
    result['delivery'] = {'contract': contract, 'received_indices': indices,
                          'issued_count': len(tokens), 'dropped_index': dropped,
                          'evaluation_index': len(tokens)-1, 'retransmissions': 0}
    return result


class ReceptionReceiver(PartialReceiver):
    """Only delivered bytes and an ordinal transport manifest are accessible."""
    def __init__(self, wire):
        super().__init__(wire)
        d = self.packet['delivery']
        indices = d['received_indices']
        self.complete = indices == list(range(d['issued_count']))
        # A pre-gap value is not necessarily the value at the evaluation point.
        # Without checkpoints, use only updates after the final unknown interval.
        if not any('state_end' in t for t in self.tokens) and not self.complete:
            suffix_start = len(indices)-1
            while suffix_start > 0 and indices[suffix_start-1]+1 == indices[suffix_start]:
                suffix_start -= 1
            suffix = copy.deepcopy(self.packet)
            suffix['context']['tokens'] = self.tokens[suffix_start:]
            self.latest = PartialReceiver(encode(suffix)).latest

    def query(self, q):
        if q['kind'] in ('count', 'history') and not self.complete:
            return answer(reason='session-history-incomplete')
        return super().query(q)


def run(suite_path, output):
    suite_path, output = Path(suite_path), Path(output)
    if output.exists():
        raise ValueError('Refusing to overwrite results')
    suite = load_json(suite_path.read_bytes())
    if suite['contract'] != 'F' or suite['annotation_status'] != 'author_draft':
        raise ValueError('Expected frozen F author-draft suite')
    report = {'annotation_status': 'author_draft', 'window_s': 1.0,
              'evaluation': 'final-issued-boundary; original query clocks retained',
              'history_queries': 'whole session, never silently narrowed to window',
              'catalog': 'same static catalog in all conditions',
              'R_selection': 'upper median regular interval; strictly interior',
              'W_selection': 'final regular interval, no bootstrap',
              'retransmissions': 0, 'variants': {}, 'not_applicable': [],
              'source_sha256': {str(suite_path): digest(suite_path.read_bytes())},
              'implementation_sha256': {n: digest((Path(__file__).parent/n).read_bytes()) for n in
                  ('run_reception_ablation.py', 'run_information_ablation.py',
                   'context_scene_token.py', 'offline_scene_token.py', 'scene_token_audio_bridge.py')}}
    artifacts, rows = {}, {(c,p): [] for c in ('F','W','R') for p in PROFILES}
    for case in suite['cases']:
        packet = generate_case(case, suite_path.parent)
        for key in ('input', 'catalog', 'queries'):
            if key in case:
                path = suite_path.parent/case[key]
                report['source_sha256'][str(path)] = digest(path.read_bytes())
        truth = load_json((suite_path.parent/case['queries']).read_bytes())
        for contract in ('F','W','R'):
            received = deliver(packet, contract)
            if received is None:
                report['not_applicable'].append({'contract': contract, 'case': case['id'],
                    'questions': len(truth['questions']), 'reason': 'no-interior-regular-interval'})
                continue
            for profile in PROFILES:
                wire = encode(project(received, profile))
                artifacts[f'{contract}/{case["id"]}/{profile}.json'] = wire
                reader = ReceptionReceiver(wire)
                for row in truth['questions']:
                    rows[contract,profile].append({**row, 'case': case['id'],
                        'actual': reader.query(row['query'])})
    for (contract, profile), answers in rows.items():
        m = metrics(answers)
        m['unanswerable_known'] = sum(r['expected']['status']=='known' and
            r['actual']['status']=='unknown' for r in answers)
        m['by_family'] = {f: metrics([r for r in answers if r['family']==f])
                          for f in sorted({r['family'] for r in answers})}
        m['answers'] = answers
        report['variants'][f'{contract}/{profile}'] = m
    if report['variants']['F/full']['correct'] != 87:
        raise ValueError('Frozen F baseline changed')
    report['artifact_sha256'] = {n: digest(w) for n,w in artifacts.items()}
    output.mkdir(parents=True)
    for name, wire in artifacts.items():
        path = output/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(wire)
        if digest(path.read_bytes()) != report['artifact_sha256'][name]:
            raise ValueError('Persisted artifact mismatch')
    (output/'report.json').write_bytes(encode(report))
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument('suite')
    parser.add_argument('output')
    args = parser.parse_args()
    report = run(args.suite, args.output)
    for key, m in report['variants'].items():
        print(key, {k: m[k] for k in ('questions','correct','known_correct',
              'unanswerable_known','unknown_abstained','false_assertions')})
