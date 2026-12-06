"""Isolated experimental relation Token; existing context/audio schemas unchanged.

Independent relation IDs, ordered assert/update/retract, complete checkpoints.
Direct mode adds a sender-computed relevance cache to the SAME basic facts.
"""
import copy
import hashlib

from offline_scene_token import encode, load_json, number

SCHEMA = 'scene-token-relations/1'
RULE = 'workflow-relevance/1'
KINDS = ('refers_to', 'assigned_to', 'requires')


def fingerprint(snapshot):
    return hashlib.sha256(encode(snapshot)).hexdigest()


def result(status, value=None, reason='', evidence=()):
    return {'status':status, 'value':value, 'reason':reason,
            'evidence_ids':sorted(set(evidence)), 'rule_version':RULE}


def select(snapshot, kind, subject, at):
    rows = [r for r in snapshot['relations'].values()
            if r['kind']==kind and r['source']==subject]
    active = [r for r in rows if not r['retracted']]
    evidence = [r['evidence_id'] for r in rows]
    if not active:
        return result('unknown', reason='withdrawn-or-unobserved', evidence=evidence)
    if any(r['valid_until_s'] is not None and at >= r['valid_until_s'] for r in active):
        return result('stale', reason='relation-expired', evidence=evidence)
    values = {r['target'] for r in active}
    if None in values:
        return result('unknown', reason='explicit-unknown', evidence=evidence)
    if len(values)!=1:
        return result('ambiguous', reason='multiple-targets', evidence=evidence)
    return result('known', next(iter(values)), evidence=evidence)


def derive(snapshot, speech, worker, at):
    target, assigned = (select(snapshot,k,s,at) for k,s in
                        (('refers_to',speech),('assigned_to',worker)))
    evidence = target['evidence_ids']+assigned['evidence_ids']
    for r in (target, assigned):
        if r['status']!='known':
            return result(r['status'], reason=r['reason'], evidence=evidence)
    state = snapshot['process_states'].get(assigned['value'])
    if not state or state['value'] is None:
        return result('unknown', reason='process-state-unknown', evidence=evidence)
    evidence.append(state['evidence_id'])
    if not snapshot['catalog_complete']:
        return result('unknown', reason='dependency-catalog-incomplete', evidence=evidence)
    evidence.append(snapshot['catalog_evidence_id'])
    edges = [r for r in snapshot['relations'].values()
             if r['kind']=='requires' and not r['retracted']]
    evidence.extend(r['evidence_id'] for r in snapshot['relations'].values() if r['kind']=='requires')
    if any(r['target'] is None for r in edges):
        return result('unknown', reason='dependency-unknown', evidence=evidence)
    if any(r['valid_until_s'] is not None and at >= r['valid_until_s'] for r in edges):
        return result('stale', reason='dependency-expired', evidence=evidence)
    def reaches(start, goal, seen):
        if start==goal:
            return True
        if start in seen:
            return False
        return any(r['source']==start and reaches(r['target'], goal, seen|{start}) for r in edges)
    value = reaches(assigned['value'],target['value'],set()) and state['value']!='completed'
    return result('known', value, evidence=evidence)


def validate_scope(scope):
    if set(scope)!= {'speech','workers','processes'}:
        raise ValueError('Invalid scope')
    for ids in scope.values():
        if not isinstance(ids,list) or not ids or any(not isinstance(s,str) or not s for s in ids) or len(ids)!=len(set(ids)):
            raise ValueError('Invalid scope IDs')


def generate(source, mode='derive'):
    """Source-only producer; author questions/expectations are not accepted."""
    if set(source)!= {'session_id','scope','catalog_complete','catalog_version','frames'} or mode not in ('derive','direct'):
        raise ValueError('Invalid source or mode')
    validate_scope(source['scope'])
    if type(source['catalog_complete']) is not bool:
        raise ValueError('Catalog completeness must be explicit')
    snapshot = {'relations':{}, 'process_states':{},
                'catalog_complete':source['catalog_complete'],
                'catalog_version':source['catalog_version'], 'catalog_evidence_id':'catalog-declaration'}
    evidence = {'catalog-declaration':{'basis':'author-declared synthetic catalog completeness'}}
    tokens, seen_events = [], set()
    for index, frame in enumerate(source['frames']):
        if frame['at_s']!=index:
            raise ValueError('Expected bootstrap and consecutive one-second boundaries')
        for event in frame['updates']:
            eid=event['event_id']
            if eid in seen_events:
                raise ValueError('Duplicate event ID')
            seen_events.add(eid)
            evidence[eid] = {'observed_at_s':index, 'basis':event['basis']}
            action = event['action']
            if action=='state':
                if event['process'] not in source['scope']['processes'] or event['value'] not in ('started','completed',None):
                    raise ValueError('Invalid process state')
                snapshot['process_states'][event['process']]={'value':event['value'], 'evidence_id':eid,
                    'observed_at_s':index}
                continue
            if action not in ('add','update','retract'):
                raise ValueError('Invalid relation action')
            rid = event['relation_id']
            old = snapshot['relations'].get(rid)
            if action=='add' and old is not None or action in ('update','retract') and (old is None or old['retracted']):
                raise ValueError('Relation lifecycle mismatch')
            if action=='retract':
                snapshot['relations'][rid]={**old,'retracted':True,'evidence_id':eid,'observed_at_s':index}
                if old['kind']=='requires':
                    snapshot['catalog_version']=source['catalog_version']+'/revision-'+str(index)
                continue
            kind, subject, target = event['kind'], event['source'], event['target']
            group = {'refers_to':'speech','assigned_to':'workers','requires':'processes'}.get(kind)
            if group is None or subject not in source['scope'][group] or target is not None and target not in source['scope']['processes']:
                raise ValueError('Relation endpoint outside scope')
            if old and (old['kind'],old['source'])!=(kind,subject):
                raise ValueError('An update cannot change relation identity')
            until = event.get('valid_until_s')
            if until is not None and (not number(until) or until<=index):
                raise ValueError('Invalid validity interval')
            snapshot['relations'][rid]={'kind':kind,'source':subject,'target':target,
                'evidence_id':eid,'observed_at_s':index,'valid_until_s':until,'retracted':False}
            if kind=='requires':
                snapshot['catalog_version']=source['catalog_version']+'/revision-'+str(index)
        graph=[r for r in snapshot['relations'].values() if r['kind']=='requires' and not r['retracted']]
        def visit(node, path):
            if node in path:
                raise ValueError('Cyclic dependency graph')
            for r in graph:
                if r['source']==node and r['target'] is not None:
                    visit(r['target'],path|{node})
        for node in source['scope']['processes']:
            visit(node,set())
        token={'index':index,'at_s':index,'updates':copy.deepcopy(frame['updates']),
               'snapshot':copy.deepcopy(snapshot),'snapshot_complete':True,'evidence':copy.deepcopy(evidence)}
        if mode=='direct':
            token['relevance_cache']={'input_sha256':fingerprint(snapshot),'rule_version':RULE,'at_s':index,
                'entries':{encode([s,w]).decode():derive(snapshot,s,w,index)
                           for s in source['scope']['speech'] for w in source['scope']['workers']}}
        tokens.append(token)
    if not tokens:
        raise ValueError('At least one frame required')
    return {'schema':SCHEMA,'provenance':'synthetic','session_id':source['session_id'],
            'scope':copy.deepcopy(source['scope']),'mode':mode,'rule_version':RULE,'tokens':tokens}


def deliver(packet, contract, end_index):
    if contract not in ('F','W','R') or type(end_index) is not int or not 0<=end_index<len(packet['tokens']):
        raise ValueError('Invalid delivery')
    if contract=='R' and end_index<3:
        return None
    dropped = 1+end_index//2 if contract=='R' else None
    indices = [end_index] if contract=='W' else [i for i in range(end_index+1) if i!=dropped]
    p=copy.deepcopy(packet)
    p['tokens']=[copy.deepcopy(packet['tokens'][i]) for i in indices]
    p['delivery']={'contract':contract,'evaluation_index':end_index,'received_indices':indices,
                   'dropped_index':dropped,'retransmissions':0}
    return p


class RelationReceiver:
    def __init__(self, wire):
        self.packet=load_json(wire)
        p=self.packet
        if p['schema']!=SCHEMA or p['provenance']!='synthetic' or p['rule_version']!=RULE or p['mode'] not in ('derive','direct'):
            raise ValueError('Unsupported relation Token')
        validate_scope(p['scope'])
        indices=p['delivery']['received_indices']
        if indices!=sorted(set(indices)) or not indices or indices[-1]!=p['delivery']['evaluation_index']:
            raise ValueError('Invalid delivery indices')
        if [t['index'] for t in p['tokens']]!=indices:
            raise ValueError('Token/manifest mismatch')
        self.token=p['tokens'][-1]
        if self.token['at_s']!=indices[-1]:
            raise ValueError('Clock/index mismatch')
        self.snapshot=self.token['snapshot']
        self.ready=self.token['snapshot_complete'] is True
        self.cache=self.token.get('relevance_cache')
        if p['mode']=='direct' and (not self.cache or self.cache['rule_version']!=RULE or
                                    self.cache.get('at_s')!=self.token['at_s'] or
                                    self.cache['input_sha256']!=fingerprint(self.snapshot)):
            raise ValueError('Stale or incompatible direct cache')

    def query(self, q):
        if q['kind'] not in ('target','assigned','relevant'):
            raise ValueError('Unknown query kind')
        if q['at_s']!=self.token['at_s']:
            raise ValueError('Query must use delivered evaluation boundary')
        if q.get('speech') is not None and q['speech'] not in self.packet['scope']['speech'] or q.get('worker') is not None and q['worker'] not in self.packet['scope']['workers']:
            raise ValueError('Query outside scope')
        at=q['at_s']
        if not self.ready:
            r=result('unavailable',reason='complete-checkpoint-unavailable')
        elif q['kind']=='target':
            r=select(self.snapshot,'refers_to',q['speech'],at)
        elif q['kind']=='assigned':
            r=select(self.snapshot,'assigned_to',q['worker'],at)
        elif self.packet['mode']=='direct':
            r=copy.deepcopy(self.cache['entries'][encode([q['speech'],q['worker']]).decode()])
        else:
            r=derive(self.snapshot,q['speech'],q['worker'],at)
        missing=sorted(e for e in r['evidence_ids'] if e not in self.token['evidence'])
        return {**r,'at_s':at,'catalog_version':self.snapshot['catalog_version'],
                'trace_complete':not missing,'missing_evidence_ids':missing}
