import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from offline_scene_token import encode, load_json
from run_information_ablation import generate_case
from run_reception_ablation import deliver
from run_cache_interval_comparison import CadenceReceiver, schedule, run, PERIODS

ROOT = Path(__file__).resolve().parents[2]/'docs/fixtures/information-ablation-v1'


class CacheIntervalTests(unittest.TestCase):
    def setUp(self):
        self.suite = load_json((ROOT/'suite.json').read_bytes())

    def test_schedule_keeps_other_information_and_never_forces_final(self):
        p = generate_case(self.suite['cases'][1], ROOT)
        original = encode(p)
        scheduled = schedule(p, 5)
        self.assertNotIn('state_end', scheduled['context']['tokens'][-1])
        for i,(a,b) in enumerate(zip(p['context']['tokens'], scheduled['context']['tokens'])):
            self.assertEqual({k:v for k,v in a.items() if k!='state_end'},
                             {k:v for k,v in b.items() if k!='state_end'})
            self.assertEqual(i % 5 == 0, 'state_end' in b)
        self.assertEqual(original, encode(p))

    def test_all_f_periods_replay_to_frozen_answers(self):
        for case in self.suite['cases']:
            p = generate_case(case, ROOT)
            truth = load_json((ROOT/case['queries']).read_bytes())
            for period in PERIODS:
                reader = CadenceReceiver(encode(deliver(schedule(p, period), 'F')))
                for row in truth['questions']:
                    actual = reader.query(row['query'])
                    self.assertEqual(row['expected'], {k:actual[k] for k in ('status','value')},
                                     (case['id'], period, row['id']))

    def test_old_snapshot_is_updated_by_later_events(self):
        p = generate_case(self.suite['cases'][1], ROOT)
        full = CadenceReceiver(encode(deliver(p, 'F')))
        sparse = CadenceReceiver(encode(deliver(schedule(p, 5), 'F')))
        def facts(reader):
            return {k:{f:c.get(f) for f in ('value','observed_at_s','evidence_id')}
                    for k,c in reader.latest.items()}
        self.assertEqual(facts(full), facts(sparse))

    def test_pre_gap_checkpoint_does_not_certify_unupdated_attribute(self):
        p = generate_case(self.suite['cases'][0], ROOT)
        p['context']['tokens'][0]['state_end']['["process","assembly","marker"]'] = {
            'value':'old', 'observed_at_s':0, 'evidence_id':'old'}
        r = deliver(schedule(p, 5), 'R')
        # Remove post-gap checkpoints: a checkpoint before the gap is unsafe.
        for index, token in zip(r['delivery']['received_indices'],r['context']['tokens']):
            if index > r['delivery']['dropped_index']:
                token.pop('state_end', None)
        reader = CadenceReceiver(encode(r))
        self.assertEqual('unknown', reader.query({'kind':'state','domain':'process',
            'entity':'assembly','field':'marker'})['status'])

    def test_w_has_snapshot_only_if_final_index_is_scheduled(self):
        p = generate_case(self.suite['cases'][1], ROOT)
        w = deliver(schedule(p, 5), 'W')
        self.assertEqual(1, len(w['context']['tokens']))
        self.assertNotIn('state_end', w['context']['tokens'][0])
        self.assertEqual([], w['relations'])

    def test_report_denominators_timing_and_overwrite_protection(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/'run'
            r = run(ROOT/'suite.json', out, repeats=1)
            self.assertEqual(116, len(r['artifact_sha256']))
            self.assertEqual(4, len(r['not_applicable']))
            for key,v in r['variants'].items():
                self.assertEqual(63 if key.startswith('R/') else 87, v['questions'])
                self.assertEqual(0, v['false_assertions'])
                self.assertTrue(all(len(c['raw_ms'])==1 for c in v['costs']))
            with self.assertRaises(ValueError):
                run(ROOT/'suite.json', out, repeats=1)


if __name__ == '__main__':
    unittest.main()
