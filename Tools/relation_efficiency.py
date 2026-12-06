"""Lossless layout compaction and matched-quality checkpoint/loss comparison."""
import argparse
import bisect
import copy
from pathlib import Path

from offline_scene_token import encode,load_json
from relation_log_comparison import (FORMATS,PERIODS,Receiver as BaseReceiver,
    apply,empty_snapshot,materialize,schedule,pack,unpack)
from run_information_ablation import digest
from run_relation_comparison import measure,summarize

LAYOUTS=('verbose','compact')


def layout(packet,name,*,in_place=False):
    if name not in LAYOUTS:
        raise ValueError('Unknown layout')
    p=packet if in_place else copy.deepcopy(packet)
    p['layout']=name
    if name=='verbose':
        return p
    previous_stop=0
    for f in p['frames'] if p['format']=='token' else p['intervals']:
        if f.get('at_s')==f['index']:
            del f['at_s']
        if f.get('updates')==[]:
            del f['updates']
        cp=f.get('checkpoint')
        proof=f.get('evidence',{})
        if not proof:
            f.pop('evidence',None)
        elif cp and all(k in cp['evidence'] and v==cp['evidence'][k] for k,v in proof.items()):
            f['evidence_keys']=list(proof)
            del f['evidence']
        if cp:
            s=cp['snapshot']
            for key,value in (('catalog_complete',p['metadata']['catalog_complete']),
                              ('catalog_version',p['metadata']['catalog_version']),
                              ('catalog_evidence_id','catalog-declaration')):
                if s.get(key)==value:
                    del s[key]
        if p['format']=='indexed_log':
            if f['start']!=previous_stop:
                raise ValueError('Non-contiguous interval index')
            previous_stop=f['stop']
            del f['start']
    return p


def expand(packet,*,in_place=False):
    name=packet.get('layout')
    if name not in LAYOUTS:
        raise ValueError('Unknown layout')
    if name=='verbose':
        if in_place:
            del packet['layout']
            return packet
        return {k:v for k,v in packet.items() if k!='layout'}
    p=packet if in_place else copy.deepcopy(packet)
    del p['layout']
    previous_stop=0
    for f in p['frames'] if p['format']=='token' else p['intervals']:
        f.setdefault('at_s',f['index'])
        if p['format']=='token':
            f.setdefault('updates',[])
        cp=f.get('checkpoint')
        if cp:
            s=cp['snapshot']
            s.setdefault('catalog_complete',p['metadata']['catalog_complete'])
            s.setdefault('catalog_version',p['metadata']['catalog_version'])
            s.setdefault('catalog_evidence_id','catalog-declaration')
        if 'evidence_keys' in f:
            keys=f.pop('evidence_keys')
            if not cp or len(keys)!=len(set(keys)) or 'evidence' in f or any(k not in cp['evidence'] for k in keys):
                raise ValueError('Invalid checkpoint evidence reference')
            f['evidence']={k:cp['evidence'][k] for k in keys}
        f.setdefault('evidence',{})
        if p['format']=='indexed_log':
            if 'start' in f:
                raise ValueError('Redundant compact start')
            f['start']=previous_stop
            previous_stop=f['stop']
    return p


class Receiver(BaseReceiver):
    """Same semantics as the baseline, with layout expansion cost included."""
    def __init__(self,wire):
        self.packet=expand(load_json(wire),in_place=True)
        self.meta,self.frames=unpack(self.packet)
        self.at=self.frames[-1]['index']
        start=0
        for i in range(1,len(self.frames)):
            if self.frames[i]['index']!=self.frames[i-1]['index']+1:
                start=i
        suffix=self.frames[start:]
        checkpoints=[f for f in suffix if 'checkpoint' in f]
        self.ready=bool(checkpoints) or suffix[0]['index']==0
        self.snapshot=empty_snapshot(self.meta)
        self.evidence={}
        after=-1
        if checkpoints:
            last=checkpoints[-1]
            self.snapshot=copy.deepcopy(last['checkpoint']['snapshot'])
            self.evidence=copy.deepcopy(last['checkpoint']['evidence'])
            after=last['index']
        tail=[f for f in suffix if f['index']>after]
        if not self.ready:
            return
        for f in tail:
            self.evidence.update(f['evidence'])
        if self.packet['format']=='token':
            for f in tail:
                for event in f['updates']:
                    apply(self.snapshot,event,f['index'],self.meta)
        else:
            intervals=self.packet['intervals']
            cutoff=next((r['start'] for r in intervals if r['index']>after),len(self.packet['events']))
            offsets=[]
            for history in self.packet['entity_index'].values():
                offsets.extend(history[bisect.bisect_left(history,cutoff):])
            times={i:r['index'] for r in intervals for i in range(r['start'],r['stop'])}
            for i in sorted(offsets):
                apply(self.snapshot,self.packet['events'][i],times[i],self.meta)


def trials(end):
    yield 'F',None
    yield 'W',None
    for lost in range(2,end):
        yield 'R',lost


def choose(frames,contract,end,lost):
    if contract not in ('F','W','R') or type(end) is not int or not 0<=end<len(frames):
        raise ValueError('Invalid trial')
    if contract=='R' and (type(lost) is not int or not 1<lost<end):
        raise ValueError('R requires strictly interior regular loss')
    if contract!='R' and lost is not None:
        raise ValueError('Unexpected loss')
    indices=[end] if contract=='W' else [i for i in range(end+1) if i!=lost]
    manifest={'contract':contract,'evaluation_index':end,'received_indices':indices,
              'dropped_index':lost,'retransmissions':0}
    return [copy.deepcopy(frames[i]) for i in indices],manifest


def signature(rows):
    return digest(encode([{'case':r['case'],'id':r['id'],'lost':r['lost'],'actual':r['actual']}
                          for r in rows]))


def matched_frontiers(variants,sender):
    groups={}
    for key,v in variants.items():
        contract,period,fmt,style=key.split('/')
        s=sender['/'.join((period,fmt,style))]
        cost={'variant':key,'issued_bytes':sum(c['issued_bytes'] for c in s),
              'receiver_ms':v['sum_receiver_median_ms'],
              'sender_ms':sum(c['median_ms'] for c in s),
              'delivery_ms':v['sum_delivery_median_ms']}
        groups.setdefault(contract+'/'+v['quality_sha256'],[]).append(cost)
    result={}
    for group,configs in groups.items():
        frontier=[]
        for c in configs:
            if not any(d['issued_bytes']<=c['issued_bytes'] and d['receiver_ms']<=c['receiver_ms']
                and (d['issued_bytes']<c['issued_bytes'] or d['receiver_ms']<c['receiver_ms']) for d in configs):
                frontier.append(c['variant'])
        result[group]={'configurations':configs,'bytes_receiver_frontier':frontier}
    return result


def run(suite_path,output,repeats=30):
    if type(repeats) is not int or repeats<1:
        raise ValueError('Positive repeat count required')
    suite_path,output=Path(suite_path),Path(output)
    if output.exists():
        raise ValueError('Refusing to overwrite results')
    suite=load_json(suite_path.read_bytes())
    if suite['annotation_status']!='author_draft' or suite['provenance']!='synthetic':
        raise ValueError('Expected frozen author-draft suite')
    root=Path(__file__).parents[1]
    report={'annotation_status':'author_draft','repeats':repeats,'warmups':3,
        'protocol_sha256':digest((root/'docs/relation-efficiency-protocol.md').read_bytes()),
        'source_sha256':{str(suite_path):digest(suite_path.read_bytes())},
        'implementation_sha256':{n:digest((Path(__file__).parent/n).read_bytes()) for n in
            ('relation_efficiency.py','relation_log_comparison.py','relation_scene_token.py',
             'run_relation_comparison.py','run_information_ablation.py','offline_scene_token.py')},
        'quality_definition':'full per-query response equality, including trace and unavailable; loss trials distinguished',
        'loss_trials':'all strictly interior single regular-interval losses for each evaluation boundary',
        'variants':{},'sender':{}}
    rows,costs,artifacts={},{},{}
    for case in suite['cases']:
        source_path=suite_path.parent/case['input']
        truth_path=suite_path.parent/case['queries']
        for path in (source_path,truth_path):
            report['source_sha256'][str(path)]=digest(path.read_bytes())
        source=load_json(source_path.read_bytes())
        truth=load_json(truth_path.read_bytes())
        if truth['annotation_status']!='author_draft':
            raise ValueError('Unexpected author truth label')
        meta,canonical=materialize(source,case['missing_evidence_ids'])
        for period in PERIODS:
            label=str(period) if period is not None else 'none'
            frames=schedule(canonical,period)
            for fmt in FORMATS:
                for style in LAYOUTS:
                    def build():
                        m,fs=materialize(source,case['missing_evidence_ids'])
                        return encode(layout(pack(m,schedule(fs,period),fmt),style,in_place=True))
                    timing=measure(build,repeats)
                    wire=encode(layout(pack(meta,frames,fmt),style,in_place=True))
                    report['sender'].setdefault(f'{label}/{fmt}/{style}',[]).append({
                        'case':case['id'],'issued_bytes':len(wire),**timing})
                    artifacts[f'issued/{case["id"]}/{label}-{fmt}-{style}.json']=wire
            for end in range(len(frames)):
                questions=[r for r in truth['questions'] if r['query']['at_s']==end]
                for contract,lost in trials(end):
                    allowed,manifest=choose(frames,contract,end,lost)
                    expected_facts=(meta,allowed)
                    for fmt in FORMATS:
                        plain=pack(meta,allowed,fmt,manifest)
                        baseline=BaseReceiver(encode(plain))
                        baseline_answers=[baseline.query(r['query']) for r in questions]
                        for style in LAYOUTS:
                            key=f'{contract}/{label}/{fmt}/{style}'
                            encoded=layout(plain,style)
                            if expand(encoded)!=plain:
                                raise ValueError('Layout not lossless')
                            wire=encode(encoded)
                            reader=Receiver(wire)
                            if (reader.meta,reader.frames)!=expected_facts:
                                raise ValueError('Allowed information differs')
                            actuals=[reader.query(r['query']) for r in questions]
                            if actuals!=baseline_answers:
                                raise ValueError('Baseline response changed')
                            for r,a in zip(questions,actuals):
                                rows.setdefault(key,[]).append({**r,'case':case['id'],'lost':lost,'actual':a})
                            artifacts[f'delivered/{case["id"]}/{contract}/{end}-{lost}-{label}-{fmt}-{style}.json']=wire
                            def receive():
                                current=Receiver(wire)
                                for r in questions:current.query(r['query'])
                            def transfer():
                                fs,m=choose(frames,contract,end,lost)
                                return encode(layout(pack(meta,fs,fmt,m),style,in_place=True))
                            timing=measure(receive,repeats)
                            transfer_timing=measure(transfer,repeats)
                            costs.setdefault(key,[]).append({'case':case['id'],'at_s':end,'lost':lost,
                                'delivered_bytes':len(wire),'receiver':timing,'delivery':transfer_timing})
    for key,answers in rows.items():
        stats=summarize(answers)
        assess=[r for r in answers if r['actual']['trace_complete'] is not None]
        stats.update(trace_assessed=len(assess),
            trace_correct=sum(r['actual']['trace_complete']==r['expected']['trace_complete'] for r in assess),
            unavailable=sum(r['actual']['status']=='unavailable' for r in answers),
            lost_known=sum(r['expected']['status']=='known' and r['actual']['status']!='known' for r in answers))
        if stats['false_assertions'] or any(r['actual']['status']!='unavailable' and
            any(r['actual'][k]!=r['expected'][k] for k in ('status','value','trace_complete')) for r in answers):
            raise ValueError('Incorrect non-abstaining response')
        report['variants'][key]={**stats,'quality_sha256':signature(answers),'answers':answers,'costs':costs[key],
            'sum_independent_delivery_bytes':sum(c['delivered_bytes'] for c in costs[key]),
            'sum_receiver_median_ms':sum(c['receiver']['median_ms'] for c in costs[key]),
            'sum_delivery_median_ms':sum(c['delivery']['median_ms'] for c in costs[key])}
    for contract in ('F','W','R'):
        for period in ('1','2','5','none'):
            signatures={report['variants'][f'{contract}/{period}/{fmt}/{style}']['quality_sha256']
                        for fmt in FORMATS for style in LAYOUTS}
            if len(signatures)!=1:
                raise ValueError('Formats/layouts differ in quality')
    report['joint_quality_sha256']={f'{period}/{fmt}/{style}':digest(encode([
        report['variants'][f'{c}/{period}/{fmt}/{style}']['quality_sha256'] for c in ('F','W','R')]))
        for period in ('1','2','5','none') for fmt in FORMATS for style in LAYOUTS}
    report['matched_quality_frontiers']=matched_frontiers(report['variants'],report['sender'])
    report['artifact_sha256']={n:digest(w) for n,w in artifacts.items()}
    output.mkdir(parents=True)
    for name,wire in artifacts.items():
        path=output/name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(wire)
        if digest(path.read_bytes())!=report['artifact_sha256'][name]:
            raise ValueError('Persisted artifact mismatch')
    (output/'report.json').write_bytes(encode(report))
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(__doc__)
    parser.add_argument('suite');parser.add_argument('output')
    parser.add_argument('--repeats',type=int,default=30)
    args=parser.parse_args()
    r=run(args.suite,args.output,args.repeats)
    for key,v in r['variants'].items():
        if key.endswith('/token/compact'):
            print(key,'correct',v['correct'],'/',v['questions'],'false',v['false_assertions'])
    for key,cs in r['sender'].items():
        print('sender',key,'bytes',sum(c['issued_bytes'] for c in cs),'ms',sum(c['median_ms'] for c in cs))
