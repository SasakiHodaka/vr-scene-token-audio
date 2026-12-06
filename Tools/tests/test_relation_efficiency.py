import copy
import tempfile
import unittest
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from offline_scene_token import encode,load_json
from relation_log_comparison import FORMATS,PERIODS,materialize,schedule,pack
from relation_efficiency import (Receiver,layout,expand,trials,choose,signature,
                                 matched_frontiers,run)

ROOT=Path(__file__).resolve().parents[2]/'docs/fixtures/relation-lifecycle-v1'


class RelationEfficiencyTests(unittest.TestCase):
    def source(self,name='clear'):
        return load_json((ROOT/(name+'-source.json')).read_bytes())

    def test_exact_lossless_roundtrip_for_all_scenarios_formats_and_policies(self):
        suite=load_json((ROOT/'suite.json').read_bytes())
        for case in suite['cases']:
            meta,frames=materialize(self.source(case['id']),case['missing_evidence_ids'])
            for period in PERIODS:
                fs=schedule(frames,period)
                for fmt in FORMATS:
                    original=pack(meta,fs,fmt)
                    before=encode(original)
                    compact=layout(original,'compact')
                    self.assertEqual(original,expand(compact))
                    self.assertEqual(before,encode(original))
                    self.assertLess(len(encode(compact)),len(encode(layout(original,'verbose'))))

    def test_evidence_references_preserve_missing_and_existing_proof(self):
        meta,frames=materialize(self.source(),['target-0'])
        allowed,m=choose(frames,'W',0,None)
        p=layout(pack(meta,allowed,'token',m),'compact')
        self.assertNotIn('evidence',p['frames'][0])
        self.assertIn('evidence_keys',p['frames'][0])
        receiver=Receiver(encode(p))
        a=receiver.query({'kind':'target','speech':'S01','at_s':0})
        self.assertEqual('P01',a['value'])
        self.assertFalse(a['trace_complete'])
        p['frames'][0]['evidence_keys'].append('missing-proof')
        with self.assertRaises(ValueError):expand(p)

    def test_private_in_place_expansion_matches_non_mutating_public_path(self):
        meta,frames=materialize(self.source())
        for fmt in FORMATS:
            original=pack(meta,frames,fmt)
            for style in ('verbose','compact'):
                p=copy.deepcopy(original)
                encoded=layout(p,style,in_place=True)
                self.assertIs(p,encoded)
                expected=expand(copy.deepcopy(encoded))
                restored=expand(encoded,in_place=True)
                self.assertIs(p,restored)
                self.assertEqual(original,restored)
                self.assertEqual(expected,restored)

    def test_catalog_values_are_only_elided_when_equal_to_defaults(self):
        meta,frames=materialize(self.source('unknown-dependencies'))
        p=pack(meta,frames,'token')
        compact=layout(p,'compact')
        self.assertEqual(p,expand(compact))
        p['frames'][0]['checkpoint']['snapshot']['catalog_complete']=True
        compact=layout(p,'compact')
        self.assertIs(compact['frames'][0]['checkpoint']['snapshot']['catalog_complete'],True)
        self.assertEqual(p,expand(compact))

    def test_all_strictly_interior_single_losses_and_no_forced_final_cache(self):
        self.assertEqual([('F',None),('W',None),('R',2),('R',3)],list(trials(4)))
        self.assertEqual([('F',None),('W',None),('R',2)],list(trials(3)))
        meta,frames=materialize(self.source('assignment-retract'))
        frames=schedule(frames,5)
        self.assertNotIn('checkpoint',frames[-1])
        for lost in (2,3):
            fs,m=choose(frames,'R',4,lost)
            for fmt in FORMATS:
                receiver=Receiver(encode(layout(pack(meta,fs,fmt,m),'compact')))
                self.assertEqual('unavailable',receiver.query({'kind':'assigned','worker':'B','at_s':4})['status'])
        with self.assertRaises(ValueError):choose(frames,'R',4,4)

    def test_quality_signature_detects_different_answers_despite_same_score(self):
        a=[{'case':'x','id':'q','lost':2,'actual':{'status':'known','value':'P01'}}]
        b=copy.deepcopy(a);b[0]['actual']['value']='P02'
        self.assertNotEqual(signature(a),signature(b))
        b=copy.deepcopy(a);b[0]['lost']=3
        self.assertNotEqual(signature(a),signature(b))

    def test_frontier_never_compares_different_quality_groups(self):
        variants={
            'F/1/token/compact':{'quality_sha256':'a','sum_receiver_median_ms':2,'sum_delivery_median_ms':1},
            'F/1/token/verbose':{'quality_sha256':'a','sum_receiver_median_ms':1,'sum_delivery_median_ms':1},
            'F/none/token/compact':{'quality_sha256':'b','sum_receiver_median_ms':0,'sum_delivery_median_ms':1}}
        sender={'1/token/compact':[{'issued_bytes':10,'median_ms':1}],
                '1/token/verbose':[{'issued_bytes':20,'median_ms':1}],
                'none/token/compact':[{'issued_bytes':1,'median_ms':1}]}
        g=matched_frontiers(variants,sender)
        self.assertEqual(2,len(g['F/a']['bytes_receiver_frontier']))
        self.assertEqual(['F/none/token/compact'],g['F/b']['bytes_receiver_frontier'])

    def test_invalid_layout_and_conflicting_evidence_encoding_rejected(self):
        meta,frames=materialize(self.source())
        p=layout(pack(meta,frames,'token'),'compact')
        p['frames'][0]['evidence']={}
        with self.assertRaises(ValueError):expand(p)
        p['layout']='unknown'
        with self.assertRaises(ValueError):expand(p)

    def test_full_report_quality_denominators_hashes_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'results'
            r=run(ROOT/'suite.json',out,repeats=1)
            self.assertEqual(2912,len(r['artifact_sha256']))
            for key,v in r['variants'].items():
                self.assertEqual(117 if key.startswith('R/') else 195,v['questions'])
                self.assertEqual(0,v['false_assertions'])
                self.assertEqual(v['trace_assessed'],v['trace_correct'])
            self.assertEqual(78,r['variants']['R/2/token/compact']['correct'])
            self.assertEqual(0,r['variants']['R/none/token/compact']['correct'])
            self.assertEqual(r['joint_quality_sha256']['5/token/compact'],
                             r['joint_quality_sha256']['none/token/verbose'])
            with self.assertRaises(ValueError):run(ROOT/'suite.json',out,repeats=1)


if __name__=='__main__':unittest.main()
