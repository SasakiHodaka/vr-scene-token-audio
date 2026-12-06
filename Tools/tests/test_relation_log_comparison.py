import copy
import tempfile
import unittest
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from offline_scene_token import encode,load_json
from relation_log_comparison import (FORMATS,PERIODS,Receiver,materialize,schedule,
                                     delivery,pack,unpack,evaluate)

ROOT=Path(__file__).resolve().parents[2]/'docs/fixtures/relation-lifecycle-v1'


class RelationLogTests(unittest.TestCase):
    def source(self,name):
        return load_json((ROOT/(name+'-source.json')).read_bytes())

    def packet(self,name='clear',fmt='token',period=None,contract='F',at=4):
        meta,frames=materialize(self.source(name))
        chosen,manifest=delivery(schedule(frames,period),contract,at)
        return pack(meta,chosen,fmt,manifest)

    def ask(self,p,kind='relevant'):
        return Receiver(encode(p)).query({'kind':kind,'speech':'S01','worker':'B',
                                         'at_s':p['delivery']['evaluation_index']})

    def test_no_checkpoint_full_history_matches_all_author_expectations(self):
        suite=load_json((ROOT/'suite.json').read_bytes())
        for case in suite['cases']:
            meta,frames=materialize(self.source(case['id']),case['missing_evidence_ids'])
            truth=load_json((ROOT/case['queries']).read_bytes())
            for at in range(5):
                fs,m=delivery(schedule(frames,None),'F',at)
                for fmt in FORMATS:
                    receiver=Receiver(encode(pack(meta,fs,fmt,m)))
                    for row in truth['questions']:
                        if row['query']['at_s']==at:
                            actual=receiver.query(row['query'])
                            self.assertEqual(row['expected'],{k:actual[k] for k in row['expected']},
                                             (case['id'],fmt,row['id']))

    def test_both_representations_preserve_identical_delivered_facts(self):
        for period in PERIODS:
            meta,frames=materialize(self.source('assignment-retract'))
            for contract in ('F','W','R'):
                fs,m=delivery(schedule(frames,period),contract,4)
                a,b=[unpack(pack(meta,fs,fmt,m)) for fmt in FORMATS]
                self.assertEqual(a,b)
                self.assertEqual((meta,fs),a)

    def test_lost_retraction_never_reuses_old_assignment_without_checkpoint(self):
        for fmt in FORMATS:
            p=self.packet('assignment-retract',fmt,None,'R',3)
            self.assertEqual(2,p['delivery']['dropped_index'])
            a=self.ask(p,'assigned')
            self.assertEqual('unavailable',a['status'])
            self.assertIsNone(a['value'])

    def test_checkpoint_restores_withdrawal_and_later_deltas(self):
        for fmt in FORMATS:
            a=self.ask(self.packet('assignment-retract',fmt,2,'R',4),'assigned')
            self.assertEqual('unknown',a['status'])
            self.assertIsNone(a['value'])
            a=self.ask(self.packet('assignment-change',fmt,5,'F',4),'assigned')
            self.assertEqual('P03',a['value'])

    def test_w_requires_base_except_bootstrap_or_checkpoint(self):
        for fmt in FORMATS:
            self.assertEqual('unavailable',self.ask(self.packet('clear',fmt,2,'W',3))['status'])
            self.assertTrue(self.ask(self.packet('clear',fmt,2,'W',4))['value'])
            self.assertTrue(self.ask(self.packet('clear',fmt,None,'W',0))['value'])

    def test_expiration_after_old_checkpoint_and_process_update(self):
        for fmt in FORMATS:
            self.assertEqual('stale',self.ask(self.packet('expired-target',fmt,5))['status'])
            self.assertIs(self.ask(self.packet('process-complete',fmt,None))['value'],False)

    def test_missing_evidence_keeps_assertion_but_not_proof_copy(self):
        meta,frames=materialize(self.source('clear'),['target-0'])
        self.assertTrue(any(e['event_id']=='target-0' for e in frames[0]['updates']))
        self.assertTrue(all('basis' not in e for f in frames for e in f['updates']))
        for fmt in FORMATS:
            fs,m=delivery(schedule(frames,None),'F',4)
            a=self.ask(pack(meta,fs,fmt,m))
            self.assertTrue(a['value'])
            self.assertFalse(a['trace_complete'])
            self.assertEqual(['target-0'],a['missing_evidence_ids'])

    def test_index_corruption_and_unindexed_events_are_rejected(self):
        p=self.packet(fmt='indexed_log')
        p['entity_index'][next(iter(p['entity_index']))]=[]
        with self.assertRaises(ValueError):Receiver(encode(p))
        p=self.packet(fmt='indexed_log')
        p['intervals'][0]['stop']+=1
        with self.assertRaises(ValueError):Receiver(encode(p))

    def test_manifest_future_query_and_input_mutation(self):
        source=self.source('clear');before=encode(source)
        meta,frames=materialize(source)
        schedule(frames,None)
        self.assertEqual(before,encode(source))
        self.assertTrue(all('checkpoint' in f for f in frames))
        p=self.packet()
        p['delivery']['received_indices']=[4]
        with self.assertRaises(ValueError):Receiver(encode(p))
        receiver=Receiver(encode(self.packet()))
        with self.assertRaises(ValueError):receiver.query({'kind':'target','speech':'S01','at_s':5})

    def test_report_denominators_no_wrong_claims_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'results'
            r=evaluate(ROOT/'suite.json',out,repeats=1)
            self.assertEqual(1352,len(r['artifact_sha256']))
            for key,v in r['variants'].items():
                self.assertEqual(78 if key.startswith('R/') else 195,v['questions'])
                self.assertEqual(0,v['false_assertions'])
            self.assertEqual(39,r['variants']['W/none/token']['correct'])
            self.assertEqual(0,r['variants']['R/none/token']['correct'])
            self.assertEqual(78,r['variants']['R/none/token']['unavailable'])
            self.assertEqual(39,r['variants']['R/2/token']['correct'])
            with self.assertRaises(ValueError):evaluate(ROOT/'suite.json',out,repeats=1)


if __name__=='__main__':unittest.main()
