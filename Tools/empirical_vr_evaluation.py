"""Reviewed reference data -> matched-information capture Token/indexed-log evaluation.

Human operation and annotation independence are supplied attestations, not facts
this program can establish. No annotations are generated from receiver answers.
"""
import argparse
import copy
import hashlib
from pathlib import Path

from offline_scene_token import encode,load_json,number
from relation_scene_token import result
from unity_observation_pipeline import (TOKEN,Receiver as CaptureReceiver,read_observations,
                                         has_automation_markers,produce,deliver)
from run_relation_comparison import measure

LOG='indexed-unity-observation-log/1'


def file_hash(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()


def pack_log(packet):
    p={k:copy.deepcopy(v) for k,v in packet.items() if k not in ('schema','tokens')}
    p.update(schema=LOG,events=[],intervals=[],operation_index={'all':[],'by_object':{}})
    for t in packet['tokens']:
        start=len(p['events'])
        for e in t['events']:
            offset=len(p['events']);p['events'].append(copy.deepcopy(e))
            if e['kind']=='operation':
                p['operation_index']['all'].append(offset)
                p['operation_index']['by_object'].setdefault(e['object_id'],[]).append(offset)
        p['intervals'].append({**{k:copy.deepcopy(v) for k,v in t.items() if k!='events'},
                               'start':start,'stop':len(p['events'])})
    return p


def unpack_log(p):
    if p['schema']!=LOG:raise ValueError('Invalid indexed capture log')
    tokens=[];end=0
    for t in p['intervals']:
        a,b=t['start'],t['stop']
        if type(a) is not int or type(b) is not int or a!=end or not a<=b<=len(p['events']):
            raise ValueError('Invalid interval index')
        tokens.append({**{k:v for k,v in t.items() if k not in ('start','stop')},'events':p['events'][a:b]})
        end=b
    if end!=len(p['events']):raise ValueError('Unindexed observations')
    expected={'all':[],'by_object':{}}
    for i,e in enumerate(p['events']):
        if e['kind']=='operation':
            expected['all'].append(i);expected['by_object'].setdefault(e['object_id'],[]).append(i)
    if expected!=p['operation_index']:raise ValueError('Invalid operation index')
    return {**{k:v for k,v in p.items() if k not in ('schema','events','intervals','operation_index')},
            'schema':TOKEN,'tokens':tokens}


class LogReceiver(CaptureReceiver):
    def __init__(self,wire):
        self.log=load_json(wire);self.packet=unpack_log(self.log)
        self.tokens=self.packet['tokens'];self.meta=self.packet['metadata'];self.at=self.packet['delivery']['at_s']
        indices=[t['index'] for t in self.tokens]
        if indices!=self.packet['delivery']['indices'] or indices!=sorted(set(indices)) or indices[-1]!=self.at:
            raise ValueError('Invalid delivery manifest')
        if any(e['observed_at_s']>t['at_s'] for t in self.tokens for e in t['events']):
            raise ValueError('Future observations')
        self.snapshot=self.tokens[-1]['snapshot'];self.ready=not self.snapshot['observation_gap']
        self.complete=indices==list(range(self.at+1))
        self.evidence={e['event_id']:e for e in self.log['events']}
        self.evidence.update(self.snapshot['evidence']);self.evidence['catalog-declaration']={'basis':self.meta['catalog_basis']}

    def query(self,q):
        if q['kind'] not in ('history','count') or not self.ready or not self.complete:
            return super().query(q)
        offsets=(self.log['operation_index']['by_object'].get(q['object'],[]) if q.get('object')
                 else self.log['operation_index']['all'])
        events=[self.log['events'][i] for i in offsets]
        value=[e['action'] for e in events] if q['kind']=='history' else sum(e['action']==q['action'] for e in events)
        r=result('known',value,evidence=[e['event_id'] for e in events])
        missing=sorted(i for i in r['evidence_ids'] if i not in self.evidence)
        return {**r,'at_s':self.at,'execution_mode':self.meta['execution_mode'],
                'catalog_version':self.snapshot['catalog_version'],'trace_complete':not missing,'missing_evidence_ids':missing}


def equal_value(actual,expected,tolerance):
    if isinstance(actual,bool) or isinstance(expected,bool):return type(actual)==type(expected) and actual==expected
    if type(actual) in (int,float) and type(expected) in (int,float):return abs(actual-expected)<=tolerance
    if isinstance(actual,list) and isinstance(expected,list):
        return len(actual)==len(expected) and all(equal_value(a,b,tolerance) for a,b in zip(actual,expected))
    if isinstance(actual,dict) and isinstance(expected,dict):
        return actual.keys()==expected.keys() and all(equal_value(actual[k],expected[k],tolerance) for k in actual)
    return type(actual)==type(expected) and actual==expected


def validate_reference(capture,config_path,reference_path,session_path):
    capture,config_path,reference_path,session_path=map(Path,(capture,config_path,reference_path,session_path))
    session=load_json(session_path.read_bytes());reference=load_json(reference_path.read_bytes())
    if session.get('schema')!='empirical-vr-session/1' or session.get('review_status')!='reviewed':
        raise ValueError('Session is not reviewed; no empirical score generated')
    for k,p in (('capture_sha256',capture),('config_sha256',config_path),('reference_sha256',reference_path)):
        if session.get(k)!=file_hash(p):raise ValueError('Frozen input hash mismatch: '+k)
    participants=session.get('participants',{})
    if not participants.get('vr_operator') or not participants.get('pc_collaborator'):
        raise ValueError('Actual VR/PC participant identifiers required')
    if participants['vr_operator']==participants['pc_collaborator']:
        raise ValueError('A cooperative-session reference requires distinct VR/PC role identifiers')
    attestation=session.get('human_operation',{})
    if attestation.get('attested') is not True or not attestation.get('attested_by') or not attestation.get('evidence_refs'):
        raise ValueError('Human operation attestation and evidence required')
    if reference.get('schema')!='empirical-vr-reference/1' or reference.get('review_status')!='reviewed' or not reference.get('annotator'):
        raise ValueError('Reference is not reviewed')
    if reference.get('blinded_to_token_outputs') is not True:
        raise ValueError('Reference cannot be derived from receiver outputs')
    if reference.get('annotator_role') not in ('operator','system_author','external_reviewer'):
        raise ValueError('Declare the annotator relationship; do not imply external review')
    level=reference.get('reference_level')
    if level not in ('source_consistency','independent_observation'):
        raise ValueError('Explicit reference level required')
    evidence=session.get('evidence',{})
    if not evidence:raise ValueError('No frozen evidence')
    verified={}
    for eid,entry in evidence.items():
        if not entry.get('path') or entry.get('derived_from_token') is not False:
            raise ValueError('Evidence origin must exclude Token/reconstruction derivatives')
        p=(session_path.parent/entry['path']).resolve()
        if entry.get('sha256')!=file_hash(p):raise ValueError('Evidence hash mismatch: '+eid)
        if level=='independent_observation' and (p==capture.resolve() or entry['sha256']==session['capture_sha256']):
            raise ValueError('Capture itself is not independent world evidence')
        verified[eid]={**entry,'resolved_path':str(p)}
    if any(eid not in evidence for eid in attestation['evidence_refs']):raise ValueError('Unknown operation evidence')
    alignment=session.get('clock_alignment',{})
    if (not number(alignment.get('max_error_s')) or type(alignment.get('offset_s')) not in (int,float) or
        not number(abs(alignment['offset_s'])) or not alignment.get('basis') or alignment.get('evidence_ref') not in evidence):
        raise ValueError('Clock alignment with declared uncertainty required')
    ids=set()
    questions=reference.get('questions',[])
    if not questions:raise ValueError('Empty independent reference')
    for r in questions:
        if not r.get('id') or r['id'] in ids or r.get('review_status')!='reviewed':raise ValueError('Pending/duplicate reference question')
        ids.add(r['id'])
        if not r.get('evidence_refs') or any(e not in evidence for e in r['evidence_refs']):raise ValueError('Missing question evidence')
        if level=='independent_observation' and any(evidence[e].get('origin')!='independent_observation' for e in r['evidence_refs']):
            raise ValueError('Source logs alone are a consistency reference, not independent world evidence')
        if r.get('observability') not in ('observed','unobserved','ambiguous') or not r.get('observability_basis'):
            raise ValueError('Raw-observation observability review required')
        if r.get('at_s')!='final' and (type(r.get('at_s')) is not int or r['at_s']<0):raise ValueError('Evaluation boundary required')
        if not number(r.get('numeric_abs_tolerance',0)):raise ValueError('Invalid numeric tolerance')
        q=r.get('query',{});kind=q.get('kind')
        if kind not in ('state','count','history','target','assigned','relevant'):raise ValueError('Unsupported existing query')
        if kind=='count' and q.get('action') not in ('grab','release','attach','detach'):
            raise ValueError('Count refers to recorded supported actions, never uninstrumented failures')
        for name in ('expected_receiver','expected_world'):
            e=r.get(name,{})
            if e.get('status') not in ('known','unknown','stale','ambiguous') or 'value' not in e:
                raise ValueError('Unresolved reference values')
            if (e['status']=='known')==(e['value'] is None):raise ValueError('Invalid reference value/status')
    records=read_observations(capture)
    if records[0]['execution_mode']!='unity_runtime_unverified' or has_automation_markers(records):
        raise ValueError('Scripted/archived acquisitions are not a newly attested human VR session')
    if alignment.get('capture_clock_id')!=records[0]['clock_id']:raise ValueError('Clock identity mismatch')
    return records,load_json(config_path.read_bytes()),reference,{**session,'verified_evidence':verified}


def score(rows):
    n=len(rows);known=[r for r in rows if r['expected_receiver']['status']=='known']
    answered=[r for r in rows if r['actual']['status']=='known']
    def correct(r):return r['actual']['status']==r['expected_receiver']['status'] and equal_value(
        r['actual']['value'],r['expected_receiver']['value'],r.get('numeric_abs_tolerance',0))
    correct_count=sum(correct(r) for r in rows);known_correct=sum(correct(r) for r in known)
    unknown=[r for r in rows if r['expected_receiver']['status']=='unknown']
    unknown_correct=sum(r['actual']['status']=='unknown' for r in unknown)
    false_assertions=sum(not correct(r) for r in answered)
    return {'questions':n,'correct':correct_count,'accuracy':correct_count/n if n else None,
        'known_questions':len(known),'known_accuracy':known_correct/len(known) if known else None,
        'known_correct':sum(correct(r) for r in known),'answered':len(answered),'answer_rate':len(answered)/n if n else None,
        'selective_accuracy':sum(correct(r) for r in answered)/len(answered) if answered else None,
        'false_assertions':false_assertions,'false_assertion_rate':false_assertions/n if n else None,
        'unavailable':sum(r['actual']['status']=='unavailable' for r in rows),
        'unknown_reference':len(unknown),'unknown_correct':unknown_correct,
        'unknown_abstention_rate':unknown_correct/len(unknown) if unknown else None,
        'world_known_but_unobserved':sum(r['expected_world']['status']=='known' and r['observability']=='unobserved' for r in rows),
        'known_reference_lost':sum(r['expected_receiver']['status']=='known' and r['actual']['status']!='known' for r in rows)}


def evaluate(capture,config_path,reference_path,session_path,output,repeats=30):
    if type(repeats) is not int or repeats<1:raise ValueError('Positive repeats required')
    output=Path(output)
    if output.exists():raise ValueError('Refusing to overwrite empirical output')
    records,config,reference,session=validate_reference(capture,config_path,reference_path,session_path)
    packet=produce(records,config);log=pack_log(packet)
    if unpack_log(log)!=packet:raise ValueError('Representation lost source facts')
    report={'reference_level':reference['reference_level'],
        'score_target':'expected_receiver; world reference retained separately, no world accuracy inferred',
        'human_operation':'supplied attestation; not automatically verified',
        'annotation_independence':'declared blinded provenance; hashes cannot verify human conduct',
        'annotator_role':reference['annotator_role'],
        'clock_alignment':session['clock_alignment'],'participants':session['participants'],
        'repeats':repeats,'warmups':3,'checkpoint_policy':'every 1 second; identical state/relation/evidence snapshots',
        'variants':{},'sender':{},'not_applicable':[],
        'input_sha256':{str(Path(p)):file_hash(p) for p in (capture,config_path,reference_path,session_path)},
        'protocol_sha256':file_hash(Path(__file__).parents[1]/'docs/empirical-vr-protocol.md'),
        'evidence':session['verified_evidence'],
        'implementation_sha256':{name:file_hash(Path(__file__).parent/name) for name in
            ('empirical_vr_evaluation.py','unity_observation_pipeline.py','relation_scene_token.py','relation_log_comparison.py','offline_scene_token.py')}}
    artifacts={'token.json':encode(packet),'indexed-log.json':encode(log),
        'source-observations.jsonl':Path(capture).read_bytes(),'reference.json':Path(reference_path).read_bytes(),
        'session.json':Path(session_path).read_bytes(),'config.json':Path(config_path).read_bytes()}
    for fmt in ('token','indexed_log'):
        def build():
            p=produce(records,config)
            return encode(pack_log(p) if fmt=='indexed_log' else p)
        report['sender'][fmt]={'issued_bytes':len(artifacts['token.json' if fmt=='token' else 'indexed-log.json']),**measure(build,repeats)}
    for contract in ('F','W','R'):
        grouped={}
        for r in reference['questions']:
            at=len(packet['tokens'])-1 if r['at_s']=='final' else r['at_s']
            grouped.setdefault(at,[]).append(r)
        results={f:[] for f in ('token','indexed_log')};costs={f:[] for f in results}
        for at,questions in sorted(grouped.items()):
            chosen=deliver(packet,contract,at)
            if chosen is None:
                report['not_applicable'].extend({'contract':contract,'id':r['id'],'at_s':at} for r in questions);continue
            pair=pack_log(chosen)
            if unpack_log(pair)!=chosen:raise ValueError('Delivered facts differ')
            actuals=[]
            for fmt,p,cls in (('token',chosen,CaptureReceiver),('indexed_log',pair,LogReceiver)):
                wire=encode(p);reader=cls(wire);answers=[reader.query(r['query']) for r in questions];actuals.append(answers)
                results[fmt].extend({**r,'resolved_at_s':at,'actual':a} for r,a in zip(questions,answers))
                def restore():
                    current=cls(wire)
                    for r in questions:current.query(r['query'])
                timing=measure(restore,repeats)
                costs[fmt].append({'at_s':at,'delivered_bytes':len(wire),**timing})
                artifacts[f'delivered/{contract}/{at}-{fmt}.json']=wire
            if actuals[0]!=actuals[1]:raise ValueError('Shared-query semantics differ')
        for fmt,rows in results.items():
            report['variants'][contract+'/'+fmt]={**score(rows),'answers':rows,'costs':costs[fmt],
                'by_family':{family:score([r for r in rows if r.get('family','unspecified')==family])
                             for family in sorted({r.get('family','unspecified') for r in rows})},
                'sum_receiver_median_ms':sum(c['median_ms'] for c in costs[fmt])}
    report['artifact_sha256']={n:hashlib.sha256(w).hexdigest() for n,w in artifacts.items()}
    output.mkdir(parents=True)
    for name,wire in artifacts.items():
        path=output/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(wire)
        if file_hash(path)!=report['artifact_sha256'][name]:raise ValueError('Output hash mismatch')
    (output/'report.json').write_bytes(encode(report))
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(__doc__)
    p.add_argument('capture');p.add_argument('config');p.add_argument('reference');p.add_argument('session');p.add_argument('output')
    p.add_argument('--repeats',type=int,default=30)
    a=p.parse_args()
    r=evaluate(a.capture,a.config,a.reference,a.session,a.output,a.repeats)
    print({k:{f:v[f] for f in ('questions','correct','false_assertions')} for k,v in r['variants'].items()})
