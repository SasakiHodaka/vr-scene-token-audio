import copy
import tempfile
import unittest
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from offline_scene_token import encode, load_json
from relation_scene_token import generate, deliver, RelationReceiver
from run_relation_comparison import remove_evidence, run

ROOT=Path(__file__).resolve().parents[2]/'docs/fixtures/relation-lifecycle-v1'


class RelationLifecycleTests(unittest.TestCase):
    def source(self,name):
        return load_json((ROOT/(name+'-source.json')).read_bytes())

    def reader(self,name,at=4,mode='derive',contract='F'):
        return RelationReceiver(encode(deliver(generate(self.source(name),mode),contract,at)))

    def query(self,reader,kind='relevant'):
        return reader.query({'kind':kind,'at_s':reader.token['at_s'],
                             'speech':'S01','worker':'B'})

    def test_independent_assignment_update_and_retraction(self):
        for name in ('assignment-change','assignment-retract'):
            self.assertTrue(self.query(self.reader(name,1))['value'])
            r=self.reader(name,2)
            self.assertEqual('P01',self.query(r,'target')['value'])
            self.assertEqual('P03' if name=='assignment-change' else None,
                             self.query(r,'assigned')['value'])
            self.assertEqual(False if name=='assignment-change' else None,self.query(r)['value'])

    def test_independent_target_update_and_retraction(self):
        for name in ('target-change','target-retract'):
            r=self.reader(name,2)
            self.assertEqual('P02',self.query(r,'assigned')['value'])
            self.assertEqual('P03' if name=='target-change' else None,self.query(r,'target')['value'])

    def test_missing_or_ambiguous_target_never_becomes_false(self):
        for name,status in (('unknown-target','unknown'),('ambiguous-target','ambiguous')):
            a=self.query(self.reader(name))
            self.assertEqual(status,a['status'])
            self.assertIsNone(a['value'])

    def test_unknown_dependencies_and_direction(self):
        self.assertEqual('unknown',self.query(self.reader('unknown-dependencies'))['status'])
        self.assertIs(self.query(self.reader('clear'))['value'],True)
        self.assertIs(self.query(self.reader('dependency-change'))['value'],False)
        self.assertIs(self.query(self.reader('dependency-retract'))['value'],False)
        self.assertNotEqual(self.reader('dependency-change',1).snapshot['catalog_version'],
                            self.reader('dependency-change',2).snapshot['catalog_version'])

    def test_lost_evidence_separates_value_and_trace(self):
        p=remove_evidence(generate(self.source('clear')),['target-0'])
        for t in p['tokens']:
            self.assertNotIn('target-0',t['evidence'])
            self.assertTrue(all(e['event_id']!='target-0' for e in t['updates']))
        a=self.query(RelationReceiver(encode(deliver(p,'F',4))))
        self.assertIs(a['value'],True)
        self.assertFalse(a['trace_complete'])
        self.assertEqual(['target-0'],a['missing_evidence_ids'])

    def test_missing_checkpoint_does_not_reuse_old_assignment(self):
        p=deliver(generate(self.source('assignment-change')),'R',3)
        self.assertEqual(2,p['delivery']['dropped_index'])
        self.assertEqual('P03',self.query(RelationReceiver(encode(p)),'assigned')['value'])
        p['tokens'][-1]['snapshot_complete']=False
        self.assertEqual('unavailable',self.query(RelationReceiver(encode(p)))['status'])

    def test_expiry_boundary_and_old_direct_cache(self):
        self.assertTrue(self.query(self.reader('expired-target',1))['value'])
        self.assertEqual('stale',self.query(self.reader('expired-target',2))['status'])
        p=generate(self.source('expired-target'),'direct')
        p['tokens'][2]['relevance_cache']=copy.deepcopy(p['tokens'][1]['relevance_cache'])
        with self.assertRaises(ValueError):
            RelationReceiver(encode(deliver(p,'W',2)))

    def test_direct_cache_stale_after_basic_relation_change(self):
        p=deliver(generate(self.source('clear'),'direct'),'F',4)
        p['tokens'][-1]['snapshot']['relations']['assignment']['target']='P03'
        with self.assertRaises(ValueError):
            RelationReceiver(encode(p))

    def test_generation_has_no_oracle_and_does_not_mutate_source(self):
        s=self.source('clear');before=encode(s)
        p=generate(s,'derive')
        self.assertEqual(before,encode(s))
        self.assertNotIn('expected',encode(p).decode())
        s['questions']=[]
        with self.assertRaises(ValueError):generate(s)

    def test_invalid_lifecycle_scope_and_cycle_rejected(self):
        for event in (
            {'action':'retract','relation_id':'nonexistent'},
            {'action':'add','relation_id':'assignment','kind':'assigned_to','source':'B','target':'P02'},
            {'action':'update','relation_id':'assignment','kind':'assigned_to','source':'B','target':'outside'},
            {'action':'add','relation_id':'cycle','kind':'requires','source':'P01','target':'P02'}):
            s=self.source('clear')
            s['frames'][2]['updates']=[dict(event,event_id='new',basis='test')]
            with self.assertRaises(ValueError):generate(s)

    def test_duplicate_event_and_manifest_mismatch_rejected(self):
        s=self.source('clear')
        s['frames'][1]['updates']=[s['frames'][0]['updates'][0]]
        with self.assertRaises(ValueError):generate(s)
        p=deliver(generate(self.source('clear')),'W',4)
        p['delivery']['received_indices']=[3]
        with self.assertRaises(ValueError):RelationReceiver(encode(p))

    def test_fixed_suite_all_modes_contracts_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'results'
            r=run(ROOT/'suite.json',out,repeats=1)
            self.assertEqual(312,len(r['artifact_sha256']))
            for k,v in r['variants'].items():
                self.assertEqual(78 if k.startswith('R/') else 195,v['questions'])
                self.assertEqual(v['questions'],v['correct'])
                self.assertEqual(v['questions'],v['trace_correct'])
                self.assertEqual(0,v['false_assertions'])
            with self.assertRaises(ValueError):run(ROOT/'suite.json',out,repeats=1)


if __name__=='__main__':unittest.main()
