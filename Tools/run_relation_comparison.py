"""Fixed author-draft lifecycle evaluation; expectations never enter producer."""
import argparse
import copy
import statistics
import time
from pathlib import Path

from offline_scene_token import encode, load_json
from relation_scene_token import RelationReceiver, generate, deliver
from run_information_ablation import digest


def remove_evidence(packet, ids):
    p=copy.deepcopy(packet)
    for t in p['tokens']:
        t['evidence']={k:v for k,v in t['evidence'].items() if k not in ids}
        # Do not leave a second copy of the supposedly lost observation.
        t['updates']=[e for e in t['updates'] if e['event_id'] not in ids]
    return p


def summarize(rows):
    n=len(rows)
    known=[r for r in rows if r['expected']['status']=='known']
    answered=[r for r in rows if r['actual']['status']=='known']
    def correct(r):
        return all(r['expected'][k]==r['actual'][k] for k in ('status','value'))
    return {'questions':n,'correct':sum(correct(r) for r in rows),
        'known_questions':len(known),'known_correct':sum(correct(r) for r in known),
        'answered':len(answered),'answer_rate':len(answered)/n if n else None,
        'selective_accuracy':sum(correct(r) for r in answered)/len(answered) if answered else None,
        'false_assertions':sum(not correct(r) for r in answered),
        'unknown_expected':sum(r['expected']['status']=='unknown' for r in rows),
        'unknown_correct':sum(r['expected']['status']==r['actual']['status']=='unknown' for r in rows),
        'trace_correct':sum(r['expected']['trace_complete']==r['actual']['trace_complete'] for r in rows),
        'status_confusion':{e:{a:sum(r['expected']['status']==e and r['actual']['status']==a for r in rows)
            for a in ('known','unknown','stale','ambiguous','unavailable')}
            for e in ('known','unknown','stale','ambiguous','unavailable')}}


def measure(fn,repeats):
    raw=[]
    for i in range(repeats+3):
        start=time.perf_counter_ns()
        fn()
        if i>=3:
            raw.append((time.perf_counter_ns()-start)/1e6)
    return {'raw_ms':raw,'median_ms':statistics.median(raw)}


def run(suite_path,output,repeats=30):
    if type(repeats) is not int or repeats<1:
        raise ValueError('Positive repeat count required')
    suite_path,output=Path(suite_path),Path(output)
    if output.exists():
        raise ValueError('Refusing to overwrite results')
    suite=load_json(suite_path.read_bytes())
    if suite['annotation_status']!='author_draft' or suite['provenance']!='synthetic':
        raise ValueError('Expected author-draft synthetic suite')
    report={'annotation_status':'author_draft','repeats':repeats,'warmups':3,
        'comparison':'identical basic facts; direct additionally carries sender-computed relevance cache',
        'delivery':'1s; complete checkpoints every boundary; W one boundary; R one strictly interior interval; no retransmission',
        'trace_policy':'missing evidence record changes trace completeness, not retained assertion value',
        'variants':{},'sender':{},'not_applicable':[],
        'source_sha256':{str(suite_path):digest(suite_path.read_bytes())},
        'implementation_sha256':{n:digest((Path(__file__).parent/n).read_bytes()) for n in
            ('relation_scene_token.py','run_relation_comparison.py','offline_scene_token.py')}}
    artifacts,rows,costs={}, {}, {}
    for case in suite['cases']:
        src_path=suite_path.parent/case['input']
        truth_path=suite_path.parent/case['queries']
        for path in (src_path,truth_path):
            report['source_sha256'][str(path)]=digest(path.read_bytes())
        source=load_json(src_path.read_bytes())
        truth=load_json(truth_path.read_bytes())
        if truth['annotation_status']!='author_draft':
            raise ValueError('Unexpected truth provenance')
        questions=truth['questions']
        for mode in ('derive','direct'):
            packet=remove_evidence(generate(source,mode),case['missing_evidence_ids'])
            sender=measure(lambda:generate(source,mode),repeats)
            report['sender'].setdefault(mode,[]).append({'case':case['id'],
                'issued_json_bytes':len(encode(packet)),**sender})
            for at in range(len(packet['tokens'])):
                group=[r for r in questions if r['query']['at_s']==at]
                for contract in ('F','W','R'):
                    p=deliver(packet,contract,at)
                    if p is None:
                        if mode=='derive':
                            report['not_applicable'].append({'case':case['id'],'at_s':at,
                                'contract':contract,'questions':len(group),'reason':'no-interior-regular-interval'})
                        continue
                    key=contract+'/'+mode
                    wire=encode(p)
                    artifacts[f'{contract}/{case["id"]}/{at}-{mode}.json']=wire
                    reader=RelationReceiver(wire)
                    for r in group:
                        rows.setdefault(key,[]).append({**r,'case':case['id'],'actual':reader.query(r['query'])})
                    def receive():
                        current=RelationReceiver(wire)
                        for r in group:
                            current.query(r['query'])
                    timing=measure(receive,repeats)
                    costs.setdefault(key,[]).append({'case':case['id'],'at_s':at,
                        'delivered_json_bytes':len(wire),**timing})
    for key,answers in rows.items():
        stats=summarize(answers)
        if stats['correct']!=stats['questions'] or stats['trace_correct']!=stats['questions']:
            failures=[r for r in answers if any(r['expected'][k]!=r['actual'][k]
                      for k in ('status','value','trace_complete'))]
            raise ValueError('Frozen expectations disagree: '+str(failures))
        report['variants'][key]={**stats,'answers':answers,'costs':costs[key],
            'sum_independent_delivery_bytes':sum(c['delivered_json_bytes'] for c in costs[key]),
            'sum_query_group_median_ms':sum(c['median_ms'] for c in costs[key])}
    # Full response equality includes roots, missing evidence IDs, reasons and versions.
    for contract in ('F','W','R'):
        a,b=rows[contract+'/derive'],rows[contract+'/direct']
        if [r['actual'] for r in a]!=[r['actual'] for r in b]:
            raise ValueError('Modes differ in recovered semantics')
    report['artifact_sha256']={n:digest(w) for n,w in artifacts.items()}
    output.mkdir(parents=True)
    for name,wire in artifacts.items():
        path=output/name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(wire)
        if digest(path.read_bytes())!=report['artifact_sha256'][name]:
            raise ValueError('Persisted artifact hash mismatch')
    (output/'report.json').write_bytes(encode(report))
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(__doc__)
    parser.add_argument('suite');parser.add_argument('output')
    parser.add_argument('--repeats',type=int,default=30)
    args=parser.parse_args()
    r=run(args.suite,args.output,args.repeats)
    for key,v in r['variants'].items():
        print(key,{k:v[k] for k in ('questions','correct','known_correct','false_assertions',
              'trace_correct','sum_independent_delivery_bytes','sum_query_group_median_ms')})
    for mode,cs in r['sender'].items():
        print('sender',mode,'bytes',sum(c['issued_json_bytes'] for c in cs),
              'sum median ms',sum(c['median_ms'] for c in cs))
