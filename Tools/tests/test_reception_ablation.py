import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from run_reception_ablation import deliver, ReceptionReceiver
from run_information_ablation import generate_case, project, PartialReceiver
from offline_scene_token import encode, load_json

ROOT = Path(__file__).resolve().parents[2]/'docs/fixtures/information-ablation-v1'


class ReceptionTests(unittest.TestCase):
    def setUp(self):
        self.cases = {c['id']: c for c in load_json((ROOT/'suite.json').read_bytes())['cases']}

    def packet(self, case):
        return generate_case(self.cases[case], ROOT)

    def test_f_preserves_all_frozen_answers(self):
        for case in self.cases.values():
            packet = generate_case(case, ROOT)
            reader = ReceptionReceiver(encode(deliver(packet, 'F')))
            for row in load_json((ROOT/case['queries']).read_bytes())['questions']:
                actual = reader.query(row['query'])
                self.assertEqual(row['expected'], {k:actual[k] for k in ('status','value')})

    def test_w_has_no_bootstrap_or_old_application_relations(self):
        packet = self.packet('audio-motors')
        original = encode(packet)
        w = deliver(packet, 'W')
        self.assertEqual([packet['context']['tokens'][-1]], w['context']['tokens'])
        self.assertEqual([], w['relations'])
        self.assertEqual(original, encode(packet))

    def test_r_drops_one_strictly_interior_regular_interval(self):
        packet = self.packet('failed-retry')
        r = deliver(packet, 'R')
        d = r['delivery']
        self.assertGreater(d['dropped_index'], 1)
        self.assertLess(d['dropped_index'], len(packet['context']['tokens'])-1)
        self.assertEqual(len(packet['context']['tokens'])-1, len(r['context']['tokens']))
        self.assertIsNone(deliver(self.packet('dense-two'), 'R'))

    def test_gap_never_becomes_a_complete_count_or_history(self):
        for contract in ('W','R'):
            reader = ReceptionReceiver(encode(deliver(self.packet('failed-retry'), contract)))
            for kind in ('count','history'):
                self.assertEqual('unknown', reader.query({'kind':kind,'domain':'operation',
                    'field':'event','equals':'grab'})['status'])

    def test_checkpoint_restores_state_but_not_missing_history(self):
        r = deliver(self.packet('failed-retry'), 'R')
        q = {'kind':'state','domain':'process','entity':'assembly','field':'state'}
        self.assertEqual(PartialReceiver(encode(self.packet('failed-retry'))).query(q)['value'],
                         ReceptionReceiver(encode(r)).query(q)['value'])

    def test_no_state_does_not_reuse_pre_gap_value(self):
        r = project(deliver(self.packet('failed-retry'), 'R'), 'no_state')
        # An attribute only seen before the gap cannot be asserted as current.
        r['context']['tokens'][0]['events'] = [{'event': {'domain':'process',
            'facts': {'process_id':'assembly','marker':'old'}, 'sequence':0}}]
        q = {'kind':'state','domain':'process','entity':'assembly','field':'marker'}
        self.assertEqual('unknown', ReceptionReceiver(encode(r)).query(q)['status'])


if __name__ == '__main__':
    unittest.main()
