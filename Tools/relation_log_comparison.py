"""Same relation facts/checkpoints in interval Tokens and a temporal indexed log."""
import argparse
import bisect
import copy
from pathlib import Path

from offline_scene_token import encode, load_json
from relation_scene_token import RULE, generate, result, select, derive
from run_information_ablation import digest
from run_relation_comparison import measure, summarize

FORMATS=('token','indexed_log')
PERIODS=(1,2,5,None)
SCHEMA='relation-representation-comparison/1'


def materialize(source, missing_evidence=()):
    original=generate(source,'derive')
    meta={'session_id':source['session_id'],'scope':copy.deepcopy(source['scope']),
          'catalog_complete':source['catalog_complete'],'catalog_version':source['catalog_version'],
          'rule_version':RULE,'provenance':'synthetic'}
    seen=set()
    frames=[]
    for t in original['tokens']:
        available={k:v for k,v in t['evidence'].items() if k not in missing_evidence}
        updates=[{k:copy.deepcopy(v) for k,v in e.items() if k!='basis'} for e in t['updates']]
        frames.append({'index':t['index'],'at_s':t['at_s'],'updates':updates,
            'evidence':{k:copy.deepcopy(v) for k,v in available.items() if k not in seen},
            'checkpoint':{'snapshot':copy.deepcopy(t['snapshot']),'evidence':copy.deepcopy(available)}})
        seen.update(available)
    return meta,frames


def schedule(frames,period):
    if period not in PERIODS or isinstance(period,bool):
        raise ValueError('Invalid checkpoint interval')
    out=copy.deepcopy(frames)
    for f in out:
        if period is None or f['index']%period:
            del f['checkpoint']
    return out


def delivery(frames,contract,at):
    if contract not in ('F','W','R') or type(at) is not int or not 0<=at<len(frames):
        raise ValueError('Invalid delivery')
    if contract=='R' and at<3:
        return None
    dropped=1+at//2 if contract=='R' else None
    indices=[at] if contract=='W' else [i for i in range(at+1) if i!=dropped]
    manifest={'contract':contract,'evaluation_index':at,'received_indices':indices,
              'dropped_index':dropped,'retransmissions':0}
    return [copy.deepcopy(frames[i]) for i in indices],manifest


def entity_key(event):
    return encode(['process',event['process']] if event['action']=='state'
                  else ['relation',event['relation_id']]).decode()


def pack(meta,frames,fmt,manifest=None):
    if fmt not in FORMATS:
        raise ValueError('Unknown format')
    packet={'schema':SCHEMA,'format':fmt,'metadata':copy.deepcopy(meta)}
    if manifest is not None:
        packet['delivery']=copy.deepcopy(manifest)
    if fmt=='token':
        packet['frames']=copy.deepcopy(frames)
    else:
        events,intervals,index=[],[],{}
        for f in frames:
            start=len(events)
            for event in f['updates']:
                index.setdefault(entity_key(event),[]).append(len(events))
                events.append(copy.deepcopy(event))
            intervals.append({**{k:copy.deepcopy(v) for k,v in f.items() if k!='updates'},
                              'start':start,'stop':len(events)})
        packet.update(events=events,intervals=intervals,entity_index=index)
    return packet


def unpack(packet):
    if packet['schema']!=SCHEMA or packet['format'] not in FORMATS:
        raise ValueError('Unsupported comparison packet')
    if packet['metadata']['rule_version']!=RULE or packet['metadata']['provenance']!='synthetic':
        raise ValueError('Incompatible rules/provenance')
    if packet['format']=='token':
        frames=packet['frames']
    else:
        frames=[]
        end=0
        for interval in packet['intervals']:
            a,b=interval['start'],interval['stop']
            if type(a) is not int or type(b) is not int or a!=end or not a<=b<=len(packet['events']):
                raise ValueError('Invalid interval index')
            frames.append({**{k:v for k,v in interval.items() if k not in ('start','stop')},
                           'updates':packet['events'][a:b]})
            end=b
        if end!=len(packet['events']):
            raise ValueError('Unindexed records')
        expected={}
        for offset,e in enumerate(packet['events']):
            expected.setdefault(entity_key(e),[]).append(offset)
        if expected!=packet['entity_index']:
            raise ValueError('Incorrect entity history index')
    indices=[f['index'] for f in frames]
    if not indices or indices!=sorted(set(indices)) or any(f['at_s']!=f['index'] for f in frames):
        raise ValueError('Invalid frame boundaries')
    if 'delivery' in packet and (indices!=packet['delivery']['received_indices'] or
                                 indices[-1]!=packet['delivery']['evaluation_index']):
        raise ValueError('Frame/manifest mismatch')
    return packet['metadata'],frames


def empty_snapshot(meta):
    return {'relations':{},'process_states':{},'catalog_complete':meta['catalog_complete'],
            'catalog_version':meta['catalog_version'],'catalog_evidence_id':'catalog-declaration'}


def apply(snapshot,event,at,meta):
    """Shared fact reducer, never consults the full session or author answers."""
    eid=event['event_id']
    if event['action']=='state':
        snapshot['process_states'][event['process']]={'value':event['value'],
                                                     'evidence_id':eid,'observed_at_s':at}
        return
    rid=event['relation_id']
    old=snapshot['relations'].get(rid)
    action=event['action']
    if action=='add' and old is not None or action in ('update','retract') and (old is None or old['retracted']):
        raise ValueError('Invalid relation lifecycle in continuous replay')
    if action=='retract':
        snapshot['relations'][rid]={**old,'retracted':True,'evidence_id':eid,'observed_at_s':at}
        kind=old['kind']
    elif action in ('add','update'):
        kind=event['kind']
        snapshot['relations'][rid]={'kind':kind,'source':event['source'],'target':event['target'],
            'evidence_id':eid,'observed_at_s':at,'valid_until_s':event.get('valid_until_s'),'retracted':False}
    else:
        raise ValueError('Invalid action')
    if kind=='requires':
        snapshot['catalog_version']=meta['catalog_version']+'/revision-'+str(at)


class Receiver:
    def __init__(self,wire):
        self.packet=load_json(wire)
        self.meta,self.frames=unpack(self.packet)
        self.at=self.frames[-1]['index']
        # Only the suffix after the last lost interval can certify current state.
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
            latest=checkpoints[-1]
            self.snapshot=copy.deepcopy(latest['checkpoint']['snapshot'])
            self.evidence=copy.deepcopy(latest['checkpoint']['evidence'])
            after=latest['index']
        tail=[f for f in suffix if f['index']>after]
        if self.ready:
            for f in tail:
                self.evidence.update(f['evidence'])
            if self.packet['format']=='token':
                for f in tail:
                    for event in f['updates']:
                        apply(self.snapshot,event,f['index'],self.meta)
            else:
                # Use the transported per-entity history index to select updates
                # after the chosen checkpoint. All relevant entities are restored.
                intervals=self.packet['intervals']
                cutoff=next((r['start'] for r in intervals if r['index']>after),len(self.packet['events']))
                offsets=[]
                for history in self.packet['entity_index'].values():
                    offsets.extend(history[bisect.bisect_left(history,cutoff):])
                boundary_by_offset={offset:r['index'] for r in intervals
                                    for offset in range(r['start'],r['stop'])}
                for offset in sorted(offsets):
                    apply(self.snapshot,self.packet['events'][offset],boundary_by_offset[offset],self.meta)

    def query(self,q):
        if q['at_s']!=self.at or q['kind'] not in ('target','assigned','relevant'):
            raise ValueError('Invalid evaluation query')
        for field,group in (('speech','speech'),('worker','workers')):
            if field in q and q[field] not in self.meta['scope'][group]:
                raise ValueError('Query outside scope')
        if not self.ready:
            return {**result('unavailable',reason='complete-base-or-checkpoint-unavailable'),
                    'at_s':self.at,'catalog_version':None,'trace_complete':None,'missing_evidence_ids':[]}
        if q['kind']=='target':
            r=select(self.snapshot,'refers_to',q['speech'],self.at)
        elif q['kind']=='assigned':
            r=select(self.snapshot,'assigned_to',q['worker'],self.at)
        else:
            r=derive(self.snapshot,q['speech'],q['worker'],self.at)
        missing=sorted(e for e in r['evidence_ids'] if e not in self.evidence)
        return {**r,'at_s':self.at,'catalog_version':self.snapshot['catalog_version'],
                'trace_complete':not missing,'missing_evidence_ids':missing}


def evaluate(suite_path,output,repeats=30):
    if type(repeats) is not int or repeats<1:
        raise ValueError('Positive repeats required')
    suite_path,output=Path(suite_path),Path(output)
    if output.exists():
        raise ValueError('Refusing to overwrite results')
    suite=load_json(suite_path.read_bytes())
    if suite['annotation_status']!='author_draft' or suite['provenance']!='synthetic':
        raise ValueError('Expected frozen author-draft suite')
    report={'annotation_status':'author_draft','repeats':repeats,'warmups':3,
        'source_sha256':{str(suite_path):digest(suite_path.read_bytes())},
        'implementation_sha256':{n:digest((Path(__file__).parent/n).read_bytes()) for n in
            ('relation_log_comparison.py','relation_scene_token.py','run_relation_comparison.py',
             'run_information_ablation.py','offline_scene_token.py')},
        'protocol_sha256':digest((Path(__file__).parents[1]/'docs/relation-log-comparison-protocol.md').read_bytes()),
        'variants':{},'sender':{},'not_applicable':[],
        'interpretation':'same assertions, roots, catalog, rules, checkpoints and delivery; shared semantic reducer',
        'receiver_timing':'decode+validate indexes+reconstruct+three queries; sum boundary medians',
        'sender_timing':'source materialization+checkpoint selection+representation/index build+encode',
        'delivery_timing':'select allowed frames+rebuild representation/index+encode per independent trial'}
    artifacts,rows,costs={},{},{}
    for case in suite['cases']:
        source_path=suite_path.parent/case['input']
        truth_path=suite_path.parent/case['queries']
        for path in (source_path,truth_path):
            report['source_sha256'][str(path)]=digest(path.read_bytes())
        source=load_json(source_path.read_bytes())
        truth=load_json(truth_path.read_bytes())
        if truth['annotation_status']!='author_draft':
            raise ValueError('Invalid annotation status')
        meta,canonical=materialize(source,case['missing_evidence_ids'])
        for period in PERIODS:
            label=str(period) if period is not None else 'none'
            frames=schedule(canonical,period)
            for fmt in FORMATS:
                def build():
                    m,fs=materialize(source,case['missing_evidence_ids'])
                    return encode(pack(m,schedule(fs,period),fmt))
                sender=measure(build,repeats)
                issued=encode(pack(meta,frames,fmt))
                artifacts[f'issued/{case["id"]}/{label}-{fmt}.json']=issued
                report['sender'].setdefault(label+'/'+fmt,[]).append({
                    'case':case['id'],'issued_json_bytes':len(issued),**sender})
            for at in range(len(frames)):
                group=[r for r in truth['questions'] if r['query']['at_s']==at]
                for contract in ('F','W','R'):
                    chosen=delivery(frames,contract,at)
                    if chosen is None:
                        if period==1:
                            report['not_applicable'].append({'case':case['id'],'at_s':at,
                                'questions':len(group),'contract':contract})
                        continue
                    allowed,manifest=chosen
                    decoded=[]
                    for fmt in FORMATS:
                        key=f'{contract}/{label}/{fmt}'
                        wire=encode(pack(meta,allowed,fmt,manifest))
                        artifacts[f'delivered/{case["id"]}/{contract}/{at}-{label}-{fmt}.json']=wire
                        current=Receiver(wire)
                        decoded.append((current.meta,current.frames))
                        for r in group:
                            rows.setdefault(key,[]).append({**r,'case':case['id'],'actual':current.query(r['query'])})
                        def receive():
                            receiver=Receiver(wire)
                            for r in group:
                                receiver.query(r['query'])
                        def transfer():
                            fs,m=delivery(frames,contract,at)
                            return encode(pack(meta,fs,fmt,m))
                        timing=measure(receive,repeats)
                        transfer_timing=measure(transfer,repeats)
                        costs.setdefault(key,[]).append({'case':case['id'],'at_s':at,
                            'delivered_json_bytes':len(wire),'receiver':timing,'delivery':transfer_timing})
                    if decoded[0]!=decoded[1]:
                        raise ValueError('Representations carry different allowed facts')
    for key,answers in rows.items():
        stats=summarize(answers)
        trace_rows=[r for r in answers if r['actual']['trace_complete'] is not None]
        stats.update(unavailable=sum(r['actual']['status']=='unavailable' for r in answers),
            trace_assessed=len(trace_rows),
            trace_correct=sum(r['actual']['trace_complete']==r['expected']['trace_complete'] for r in trace_rows),
            lost_known=sum(r['expected']['status']=='known' and r['actual']['status']!='known' for r in answers))
        if stats['false_assertions'] or any(r['actual']['status']!='unavailable' and
            any(r['actual'][k]!=r['expected'][k] for k in ('status','value','trace_complete')) for r in answers):
            raise ValueError('Incorrect non-abstaining result: '+key)
        if (key.startswith('F/') or '/1/' in key) and stats['correct']!=stats['questions']:
            raise ValueError('Complete history/checkpoint baseline changed: '+key)
        report['variants'][key]={**stats,'answers':answers,'costs':costs[key],
            'sum_independent_delivery_bytes':sum(c['delivered_json_bytes'] for c in costs[key]),
            'sum_receiver_median_ms':sum(c['receiver']['median_ms'] for c in costs[key]),
            'sum_delivery_median_ms':sum(c['delivery']['median_ms'] for c in costs[key])}
    for contract in ('F','W','R'):
        for period in ('1','2','5','none'):
            a,b=(rows[f'{contract}/{period}/{fmt}'] for fmt in FORMATS)
            if [r['actual'] for r in a]!=[r['actual'] for r in b]:
                raise ValueError('Representation responses disagree')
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
    r=evaluate(args.suite,args.output,args.repeats)
    for k,v in r['variants'].items():
        print(k,{n:v[n] for n in ('correct','questions','lost_known','unavailable','false_assertions','sum_receiver_median_ms')})
    for k,cs in r['sender'].items():
        print('sender',k,'bytes',sum(c['issued_json_bytes'] for c in cs),
              'ms',sum(c['median_ms'] for c in cs))
