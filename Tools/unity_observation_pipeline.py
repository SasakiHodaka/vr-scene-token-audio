"""Unity observations -> state/event/independent-relation Tokens -> F/W/R.

No fabricated speech/actors, no automatic independent ground truth. Archived
callbacks and scripted Unity executions keep distinct provenance labels.
"""
import argparse
import copy
import math
import re
from collections import Counter
from pathlib import Path

from offline_scene_token import encode,load_json,number
from relation_scene_token import select,derive,result,RULE
from relation_log_comparison import apply as apply_relation
from run_information_ablation import digest

SCHEMA='unity-scene-observation/1'
TOKEN='scene-token-unity-observations/1'
MODES={'unity_runtime_unverified','unity_pc_automation','unity_callback_archive_unverified'}
SIMULATION_MODE = 'python_persona_simulation'
SIMULATION_FRAME = 'simulated_workbench'


def present(value):
    return isinstance(value,str) and value.strip() and value not in ('unknown','not_applicable')


def normalize_target_id(value):
    """Return a target identifier only when the observation actually provides one."""
    return value if present(value) else None


def status_mapping(detail):
    match=re.search(r'(?:^|;)status=([^;]+)',detail or '')
    return {'ReadyToStart':'not_started','Started':'started','Succeeded':'completed'}.get(match.group(1)) if match else None


def import_archive(raw):
    """Preserves native records; does not assert that the operator was a human."""
    if not raw:
        raise ValueError('Empty observation archive')
    start=raw[0]['observedAt']
    result=[]
    for i,r in enumerate(raw):
        if r['sequence']!=i+1 or r['sessionId']!=raw[0]['sessionId'] or r['clockId']!=raw[0]['clockId']:
            raise ValueError('Mixed session/clock or missing archive sequence')
        def emit(kind,**data):
            result.append({'schema':SCHEMA,'session_id':r['sessionId'],'clock_id':r['clockId'],
                'coordinate_frame':'unity_world','execution_mode':'unity_callback_archive_unverified',
                'sequence':len(result)+1,'event_id':r['eventId']+'/import-'+str(len(result)+1),
                'observed_at_s':r['observedAt']-start,'source_event_id':r['eventId'],
                'kind':kind,'source':r['origin'],'known':True,**data})
        emit('native',native_record=r,action=r['eventKind'])
        if r['hasObjectPose'] and present(r['objectId']):
            emit('pose',object_id=r['objectId'],has_position=True,position=r['objectPosition'])
        for c in r.get('audioContexts',[]):
            if c.get('sourceKind')=='tracked_head_pose' and present(c['token']['sourceId']):
                emit('pose',actor_id=c['token']['sourceId'],has_position=True,position=c['sourcePosition'])
            if present(c['token']['sourceId']) and present(c['listenerId']):
                emit('spatial_pair',actor_id=c['token']['sourceId'],listener_id=c['listenerId'],
                    distance_m=c['token']['distance'],occlusion=c['token']['occlusion'],
                    occlusion_known=c['token']['occlusion']>=0)
        action={'grab_confirmed':'grab','release_observed':'release',
                'attachment_registered':'attach','attachment_unregistered':'detach'}.get(r['eventKind'])
        if action and present(r['objectId']):
            emit('operation',action=action,object_id=r['objectId'],
                actor_id=r['actorId'] if r['eventKind']=='grab_confirmed' and
                    r.get('actorEvidence') in ('grabber_callback_identity','grabber_state_authority') and present(r['actorId']) else None,
                target_id=r['targetId'] if present(r['targetId']) else None)
        if r['eventKind'] in ('activity_snapshot','activity_status_changed') and present(r['taskId']):
            state=status_mapping(r['evidenceDetail'])
            emit('process',process_id=r['taskId'],process_state=state,known=state is not None,
                 evidence_note=r['evidenceDetail'])
    return result


class ObservationValidation:
    def __init__(self):
        self.first = None
        self.seen = set()
        self.last = -1

    def add(self, r):
        if self.first is None:
            self.first = r
        mode = r['execution_mode']
        expected_frame = SIMULATION_FRAME if mode == SIMULATION_MODE else 'unity_world'
        if (r['schema'] != SCHEMA or mode not in MODES | {SIMULATION_MODE}
                or r['coordinate_frame'] != expected_frame):
            raise ValueError('Unsupported observation contract')
        if any(r[k]!=self.first[k] for k in ('session_id','clock_id','execution_mode')):
            raise ValueError('Mixed capture identity or execution provenance')
        condition = r.get('support_condition') or None
        if condition not in (None, 'none', 'proposed', 'baseline'):
            raise ValueError('Unsupported assistance condition')
        if condition != (self.first.get('support_condition') or None):
            raise ValueError('Mixed assistance condition within capture')
        if r['sequence']!=len(self.seen)+1 or not present(r['event_id']) or r['event_id'] in self.seen:
            raise ValueError('Duplicate/missing observation sequence')
        if not number(r['observed_at_s']) or r['observed_at_s']<self.last:
            raise ValueError('Invalid/nonmonotonic observation clock')
        self.last=r['observed_at_s']
        self.seen.add(r['event_id'])


def read_observations(path):
    raw=[load_json(line) for line in Path(path).read_text(encoding='utf-8-sig').splitlines() if line.strip()]
    if raw and 'schemaVersion' in raw[0] and 'observedAt' in raw[0]:
        raw=import_archive(raw)
    if not raw:
        raise ValueError('Empty capture')
    validation = ObservationValidation()
    for record in raw:
        validation.add(record)
    return raw


def has_automation_markers(records):
    """Legacy adapter logs may carry the default runtime mode during PC automation."""
    for event in records:
        actor = event.get("actor_id") or ""
        source = event.get("source") or ""
        if (actor in ("persona-learner", "persona-expert")
                or actor.startswith("unity-pc-automation/") or source.startswith("persona_")):
            return True
    return False


def key(domain,subject,field):
    return encode([domain,subject,field]).decode()


def attachment_snapshot_point(event):
    if event.get('source') != 'attachment_point' or event.get('action') != 'attachment_snapshot':
        return None
    match = re.search(r'(?:^|;)point=([^;]+)', event.get('evidence_note') or '')
    return match[1] if match and present(match[1]) else None


def finite_components(value, keys):
    return (isinstance(value, dict) and set(value) == keys
            and all(type(component) in (int, float) and math.isfinite(component) for component in value.values()))


def valid_rotation(value):
    return finite_components(value, {'x', 'y', 'z', 'w'}) and math.isclose(
        math.hypot(*value.values()), 1, abs_tol=1e-3
    )


def reduce(snapshot,e,meta):
    kind=e['kind'];at=e['observed_at_s'];eid=e['event_id']
    def cell(domain,subject,field,value,condition=None):
        entry={'value':value,'observed_at_s':at,'evidence_id':eid}
        if condition:
            entry['observation_status']=condition
        snapshot['state_end'][key(domain,subject,field)]=entry
        return entry
    if kind=='pose':
        actor=e.get('actor_id');obj=e.get('object_id')
        if bool(present(actor))==bool(present(obj)) or e.get('has_position') is not True:
            raise ValueError('Pose needs exactly one known entity and an actual sample')
        v=e['position']
        if set(v)!= {'x','y','z'} or any(type(x) not in (int,float) or not math.isfinite(x) for x in v.values()):
            raise ValueError('Invalid position')
        cell('actor' if present(actor) else 'object',actor if present(actor) else obj,'position',v)
    elif kind == 'native' and e.get('action') in ('object_orientation', 'actor_orientation'):
        domain = 'actor' if e['action'] == 'actor_orientation' else 'object'
        entity = e.get(domain + '_id')
        if not present(entity) or e.get('known') is not True:
            raise ValueError('Orientation needs an observed entity')
        rotation = load_json(e.get('evidence_note') or '{}')
        if not valid_rotation(rotation):
            raise ValueError('Invalid orientation quaternion')
        cell(domain, entity, 'rotation', rotation)
    elif kind == 'native' and e.get('action') == 'hand_pose':
        hand = e.get('subject_id')
        if hand not in ('left', 'right') or type(e.get('known')) is not bool:
            raise ValueError('Hand tracking needs a known side and tracking status')
        pose = None
        if e['known']:
            pose = load_json(e.get('evidence_note') or '{}')
            if (not isinstance(pose, dict) or pose.get('frame') != 'xr_tracking_origin'
                    or not finite_components(pose.get('position'), {'x', 'y', 'z'})
                    or not valid_rotation(pose.get('rotation'))):
                raise ValueError('Invalid XR hand pose or coordinate frame')
        cell('xr_hand', hand, 'pose', pose)
    elif kind=='spatial_pair':
        if not present(e['actor_id']) or not present(e['listener_id']) or not number(e['distance_m']):
            raise ValueError('Invalid spatial route')
        subject=encode([e['actor_id'],e['listener_id']]).decode()
        cell('spatial',subject,'distance_m',e['distance_m'])
        occlusion=e['occlusion'] if e.get('occlusion_known') is True else None
        if occlusion is not None and not number(occlusion,0,1):
            raise ValueError('Invalid occlusion')
        cell('spatial',subject,'occlusion',occlusion)
    elif kind=='process':
        if not present(e['process_id']):raise ValueError('Missing phase')
        value=e['process_state'] if e.get('known') is True else None
        if value not in ('not_started','started','completed',None):raise ValueError('Invalid phase state')
        condition='not_applicable' if e.get('known') is False and e.get('process_state')=='not_applicable' else None
        snapshot['process_states'][e['process_id']]=cell('process',e['process_id'],'state',value,condition)
    elif kind=='speech':
        if not present(e['actor_id']) or not present(e['utterance_id']) or e['action'] not in ('start','end'):
            raise ValueError('Invalid speech marker')
        audio_at = e.get("audio_at_s") if e.get("source") == "microphone_vad" else at
        if not number(audio_at) or not 0 <= audio_at <= at:
            raise ValueError("Invalid microphone speech timing")
        speaking = cell('audio',e['actor_id']+'/'+e['utterance_id'],'speaking',e['action']=='start')
        if e.get("source") == "microphone_vad":
            speaking["audio_at_s"] = audio_at
        if e['action']=='start':
            started = cell('audio',e['actor_id']+'/'+e['utterance_id'],'started',True)
            if e.get("source") == "microphone_vad":
                started["audio_at_s"] = audio_at
    elif kind=='native' and e.get('action')=='speech_transcript':
        actor, utterance = e.get('actor_id'), e.get('utterance_id')
        transcript = e.get('evidence_note')
        ended = snapshot['state_end'].get(key('audio',f'{actor}/{utterance}','speaking'))
        started = snapshot['state_end'].get(key('audio',f'{actor}/{utterance}','started'))
        if (not present(actor) or not present(utterance) or not present(transcript) or len(transcript)>2000
            or not started or not ended or ended['value'] is not False
            or key('audio',utterance,'transcript') in snapshot['state_end']):
            raise ValueError('Transcript requires a unique closed utterance and declared speaker')
        cell('audio',utterance,'transcript',{'text':transcript,'actor_id':actor,
             'start_s':started.get('audio_at_s', started['observed_at_s']),
             'end_s':ended.get('audio_at_s', ended['observed_at_s']),
             'marker_time_basis':'observation_event_clock',
             'audio_capture_interval':e.get('audio_capture_interval'),
             'source':e['source'],'audio_sha256':e.get('source_event_id')})
    elif kind=='native' and e.get('action')=='speech_transcript_corrected':
        actor, utterance, text = e.get('actor_id'), e.get('utterance_id'), e.get('evidence_note')
        previous = snapshot['state_end'].get(key('audio',utterance,'transcript'))
        confirmed = key('audio',utterance,'confirmation') in snapshot['state_end'] or any(
            address.endswith(',"confirmation"]') and entry['value'].get('question_id') == utterance
            for address, entry in snapshot['state_end'].items() if address.startswith('["audio",'))
        if (e['source'] != 'operator_transcript_correction' or e.get('known') is not True or confirmed
            or not present(text) or len(text)>2000 or not previous or previous['value']['actor_id']!=actor
            or previous['evidence_id']!=e.get('source_event_id')):
            raise ValueError('Transcript correction requires the current unconfirmed transcript and declared speaker')
        updated = cell('audio',utterance,'transcript', {**previous['value'], 'text':text, 'source':e['source']})
        updated['previous_evidence_ids'] = state_roots(previous)
    elif kind=='native' and e.get('action')=='speech_target_confirmed':
        actor, question, reply = e.get('actor_id'), e.get('subject_id'), e.get('utterance_id')
        part, phase = e.get('object_id'), e.get('process_id')
        question_cell = snapshot['state_end'].get(key('audio',question,'transcript'))
        reply_cell = snapshot['state_end'].get(key('audio',reply,'transcript'))
        if (e.get('source') not in ('operator_verified_reply', 'solo_auto_explicit_reply') or e.get('known') is not True
            or not all(map(present,(actor,question,reply,part,phase))) or question==reply
            or not question_cell or not reply_cell or
            any(c['value']['actor_id']!=actor for c in (question_cell,reply_cell))
            or question_cell['value']['end_s']>reply_cell['value']['start_s']
            or key('audio',reply,'confirmation') in snapshot['state_end']):
            raise ValueError('Target confirmation requires ordered utterances from the same speaker')
        cell('audio',reply,'confirmation',{'question_id':question, 'origin':e.get('source')})
        for relation_kind, target in (('refers_to_part',part),('refers_to',phase)):
            rid = f"operator-confirmation/{question}/{relation_kind}"
            apply_relation(snapshot,{'event_id':eid,'action':'update' if rid in snapshot['relations'] else 'add',
                           'relation_id':rid,'kind':relation_kind,'source':question,'target':target},at,meta)
    elif kind=='operation':
        if not present(e['object_id']) or e['action'] not in ('grab','release','attach','detach'):
            raise ValueError('Invalid operation')
        cell('operation',e['object_id'],'last_action',e['action'])
        if e['action'] in ('attach','detach'):
            target=e.get('target_id')
            prior=snapshot['state_end'].get(key('attachment',e['object_id'],'connection'),{})
            previous=prior.get('value')
            attached=e['action']=='attach'
            conflicting_detach=(not attached and present(target) and previous and previous['attached']
                                and present(previous['target_id']) and previous['target_id']!=target)
            value=None if conflicting_detach else {'attached':attached,'target_id':target if attached and present(target) else None}
            entry=cell('attachment',e['object_id'],'connection',value,'conflict' if conflicting_detach else None)
            if conflicting_detach:
                entry['conflicting_evidence_id']=prior['evidence_id']
    elif kind == 'native' and (e.get('source'), e.get('action')) in {
        ('attachment_point', 'attachment_snapshot'), ('sdk_connection_snapshot', 'attached_snapshot'),
        ('sdk_connection_snapshot', 'unattached_snapshot'), ('explicit_connection_marker', 'unattached_snapshot'),
    }:
        attached = e['action'] != 'unattached_snapshot'
        target = e.get('target_id') if attached else None
        if e.get('known') is True and present(e.get('object_id')) and (not attached or present(target)):
            field=key('attachment',e['object_id'],'connection')
            prior=snapshot['state_end'].get(field)
            value = {'attached': attached, 'target_id': target}
            point = attachment_snapshot_point(e)
            if point:
                prefix = key('attachment', e['object_id'], 'observed_point:')[:-2]
                points = [entry for address, entry in snapshot['state_end'].items()
                          if address.startswith(prefix) and address != key('attachment', e['object_id'], 'observed_point:' + point)]
                cell('attachment', e['object_id'], 'observed_point:' + point, value)
                if any(entry['value']['target_id'] != target for entry in points):
                    entry = cell('attachment', e['object_id'], 'connection', None, 'multiple_connections')
                    entry['previous_evidence_ids'] = [entry['evidence_id'] for entry in points]
                    return
            previous = prior['value'] if prior else None
            disagreement = previous is not None and (
                previous['attached'] != attached
                or (attached and present(previous['target_id']) and previous['target_id'] != target)
            )
            if disagreement or (prior and prior.get('observation_status') == 'conflict'):
                entry=cell('attachment',e['object_id'],'connection',None,'conflict')
                entry['conflicting_evidence_id']=prior['evidence_id']
                entry['previous_evidence_ids'] = [eid for eid in state_roots(prior) if eid != prior['evidence_id']]
            else:
                cell('attachment',e['object_id'],'connection',value)
    elif kind=='relation':
        action=e['action'];rid=e['relation_id']
        if action not in ('add','update','retract') or not present(rid):raise ValueError('Invalid relation update')
        if action!='retract':
            if e['relation_kind'] not in ('refers_to','assigned_to','requires','refers_to_part','uses_part') or not present(e['subject_id']):
                raise ValueError('Invalid relation identity')
            previous=snapshot['relations'].get(rid)
            if previous and (previous['kind'],previous['source'])!=(e['relation_kind'],e['subject_id']):
                raise ValueError('Changed relation identity')
        update={'event_id':eid,'action':action,'relation_id':rid}
        if action!='retract':
            expiry = e.get('valid_until_s')
            if expiry is not None and (not number(expiry) or expiry <= e['observed_at_s']):
                raise ValueError('Relation expiry must follow its observation')
            update.update(kind=e['relation_kind'], source=e['subject_id'], valid_until_s=expiry,
                          target=e.get('target_id') if e.get('known') is True and present(e.get('target_id')) else None)
        apply_relation(snapshot,update,at,meta)
        edges=[r for r in snapshot['relations'].values() if r['kind']=='requires' and not r['retracted']]
        def visit(node,path):
            if node in path:raise ValueError('Cyclic declared workflow')
            for edge in edges:
                if edge['source']==node and edge['target'] is not None:visit(edge['target'],path|{node})
        for edge in edges:visit(edge['source'],set())
    elif kind=='gap':
        snapshot['observation_gap']=True
    elif kind not in ('native','session_start','session_end'):
        raise ValueError('Unsupported observation kind')
    snapshot['last_sequence']=e['sequence']


class ObservationTokenBuilder:
    def __init__(self, first, config):
        if type(config.get('catalog_complete',False)) is not bool:
            raise ValueError('Catalog completeness must be explicit')
        if config.get('catalog_complete') and not present(config.get('catalog_basis')):
            raise ValueError('A complete catalog needs its explicit declaration basis')
        self.meta={k:first[k] for k in ('session_id','clock_id','coordinate_frame','execution_mode')}
        if first.get('support_condition'):
            self.meta['support_condition'] = first['support_condition']
        self.meta.update(rule_version=RULE,catalog_complete=config.get('catalog_complete',False),
            catalog_version=config.get('catalog_version','unreviewed-capture/1'),
            catalog_basis=config.get('catalog_basis','Catalog completeness not declared'),
            physical_event_times_available=False)
        self.snapshot={'state_end':{},'process_states':{},'relations':{},'last_sequence':0,
            'observation_gap':False,'catalog_complete':self.meta['catalog_complete'],
            'catalog_version':self.meta['catalog_version'],'catalog_evidence_id':'catalog-declaration'}
        self.observed={}

    def frame(self, index, events):
        snapshot=self.snapshot
        for e in events:
            reduce(snapshot,e,self.meta)
            self.observed[e['event_id']]=e
        roots={eid for c in snapshot['state_end'].values() for eid in state_roots(c)}
        roots.update(r['evidence_id'] for r in snapshot['relations'].values())
        snapshot['evidence']={eid:copy.deepcopy(self.observed[eid]) for eid in roots}
        self.observed=snapshot['evidence'].copy()
        return {'index':index,'at_s':index,'events':copy.deepcopy(events),'snapshot':copy.deepcopy(snapshot)}


def produce(records,config):
    # A blank/sentinel target is unavailable evidence, not an observed target ID.
    # Normalize on the producer boundary so every event kind and evidence view agrees.
    records = [copy.deepcopy(event) for event in records]
    for event in records:
        if 'target_id' in event:
            event['target_id'] = normalize_target_id(event['target_id'])
    builder=ObservationTokenBuilder(records[0],config)
    events_by_frame={}
    for e in records:
        events_by_frame.setdefault(math.ceil(e['observed_at_s']),[]).append(e)
    tokens=[builder.frame(index,events_by_frame.get(index,[]))
            for index in range(math.ceil(records[-1]['observed_at_s'])+1)]
    return {'schema':TOKEN,'metadata':builder.meta,'tokens':tokens}


def deliver(packet,contract,at):
    if contract not in ('F','W','R') or type(at) is not int or not 0<=at<len(packet['tokens']):
        raise ValueError('Invalid delivery')
    if contract=='R' and at<3:return None
    lost=1+at//2 if contract=='R' else None
    indices=[at] if contract=='W' else [i for i in range(at+1) if i!=lost]
    return {'schema':TOKEN,'metadata':packet['metadata'],
        'tokens':[packet['tokens'][i] for i in indices],
        'delivery':{'contract':contract,'at_s':at,'indices':indices,'lost':lost,'retransmissions':0}}


def observation_status(cell):
    if cell is None:
        return 'unobserved'
    return cell.get('observation_status', 'unknown' if cell['value'] is None else 'known')


def state_roots(cell):
    if cell is None:
        return []
    return [cell[k] for k in ('evidence_id','conflicting_evidence_id') if k in cell] + cell.get('previous_evidence_ids', [])


STATE_REASONS = {'unobserved':'not-observed', 'unknown':'observed-value-unknown',
                 'not_applicable':'declared-not-applicable', 'conflict':'observations-conflict',
                 'multiple_connections':'multiple-observed-attachment-points'}


class Receiver:
    def __init__(self,wire):
        self._initialize(load_json(wire))

    @classmethod
    def from_packet(cls, packet):
        receiver = cls.__new__(cls)
        receiver._initialize(packet)
        return receiver

    def _initialize(self,packet):
        self.packet=packet
        if self.packet['schema']!=TOKEN:raise ValueError('Invalid capture Token')
        self.tokens=self.packet['tokens'];self.meta=self.packet['metadata']
        self.at=self.packet['delivery']['at_s']
        indices=[t['index'] for t in self.tokens]
        if indices!=self.packet['delivery']['indices'] or indices!=sorted(set(indices)) or indices[-1]!=self.at:
            raise ValueError('Invalid delivery manifest')
        if any(e['observed_at_s']>t['at_s'] for t in self.tokens for e in t['events']):
            raise ValueError('Future observations')
        self.snapshot=self.tokens[-1]['snapshot']
        self.ready=not self.snapshot['observation_gap']
        self.complete=indices==list(range(self.at+1))
        if 'update_sequence' in self.tokens[-1]:
            self.complete = False
            self.at = self.tokens[-1]['at_s']
        self.evidence={e['event_id']:e for t in self.tokens for e in t['events']}
        self.evidence.update(self.snapshot['evidence'])
        self.evidence['catalog-declaration']={'basis':self.meta['catalog_basis']}
    def query(self,q):
        kind=q['kind'];s=self.snapshot
        condition=None
        if not self.ready:r=result('unavailable',reason='declared-observation-gap')
        elif kind in ('count','history','reattachments'):
            if not self.complete:r=result('unavailable',reason='whole-recorded-history-unavailable')
            else:
                events=[e for t in self.tokens for e in t['events'] if e['kind']=='operation' and
                    (not q.get('object') or e['object_id']==q['object'])]
                if kind=='reattachments':
                    detached={}
                    cycles=[]
                    for e in events:
                        obj=e['object_id']
                        if e['action']=='detach':
                            detached[obj]=e
                        elif e['action']=='attach' and obj in detached:
                            before=detached.pop(obj)
                            cycles.append({'object_id':obj,'detach_id':before['event_id'],'attach_id':e['event_id'],
                                           'previous_target_id':before.get('target_id'),'target_id':e.get('target_id')})
                    r=result('known',cycles,evidence=[eid for c in cycles for eid in (c['detach_id'],c['attach_id'])])
                else:
                    value=[e['action'] for e in events] if kind=='history' else sum(e['action']==q['action'] for e in events)
                    r=result('known',value,evidence=[e['event_id'] for e in events])
        elif kind=='state':
            c=s['state_end'].get(key(q['domain'],q['entity'],q['field']))
            target_query=(q['domain'],q['field'])==('attachment','target_id')
            if target_query:
                c=s['state_end'].get(key('attachment',q['entity'],'connection'))
            condition=observation_status(c)
            if target_query and condition=='known':
                if not c['value']['attached']:
                    condition='not_applicable'
                elif c['value']['target_id'] is None:
                    condition='unknown'
            roots=state_roots(c)
            if condition=='known':
                value=c['value']['target_id'] if target_query else c['value']
                r=result('known',value,evidence=roots)
            else:
                r=result('unknown',reason=STATE_REASONS[condition],evidence=roots)
        elif kind=='attachment_count':
            objects=q['objects']
            if not isinstance(objects,list) or not objects or not all(present(obj) for obj in objects) or len(set(objects))!=len(objects):
                raise ValueError('Attachment count requires an explicit unique part scope')
            cells=[s['state_end'].get(key('attachment',obj,'connection')) for obj in objects]
            roots=[eid for c in cells for eid in state_roots(c)]
            states={observation_status(c) for c in cells}
            condition=next((state for state in ('conflict','multiple_connections','unobserved','unknown','not_applicable')
                            if state in states),'known')
            if condition!='known':
                r=result('unknown',reason=STATE_REASONS[condition],evidence=roots)
            else:
                r=result('known',sum(c['value']['attached'] for c in cells),evidence=roots)
        elif kind=='target':r=select(s,'refers_to',q['speech'],self.at)
        elif kind=='speech_part':r=speech_part(s,q['speech'],self.at)
        elif kind=='speech_context':
            utterance=q['speech']
            part=speech_part(s,utterance,self.at)
            phase=select(s,'refers_to',utterance,self.at)
            roots=part['evidence_ids']+phase['evidence_ids']
            markers=[e for e in self.evidence.values() if e.get('kind')=='speech' and e.get('utterance_id')==utterance]
            speakers={e['actor_id'] for e in markers}
            roots.extend(e['event_id'] for e in markers)
            if part['status']!='known' or phase['status']!='known' or len(speakers)!=1 or not all(map(present,speakers)):
                r=result('unavailable',reason='speech-context-incomplete-or-ambiguous',evidence=sorted(set(roots)))
            else:
                operation=s['state_end'].get(key('operation',part['value'],'last_action'))
                process=s['process_states'].get(phase['value'])
                if process:
                    roots.append(process['evidence_id'])
                if operation:
                    roots.append(operation['evidence_id'])
                r=result('known',{'speaker_id':next(iter(speakers)),'part_id':part['value'],'process_id':phase['value'],
                         'current_process_state':process['value'] if process else None,
                         'part_last_observed_action':operation['value'] if operation else None},evidence=sorted(set(roots)))
        elif kind=='assigned':r=select(s,'assigned_to',q['worker'],self.at)
        elif kind=='relevant':r=derive(s,q['speech'],q['worker'],self.at)
        else:raise ValueError('Unknown query kind')
        # Root observation references are retained in the source session, not fetched silently.
        missing=sorted(eid for eid in r['evidence_ids'] if eid not in self.evidence)
        if kind=='speech_context' and missing and r['status']=='known':
            r=result('unavailable',reason='speech-context-root-missing',evidence=r['evidence_ids'])
        detail={'observation_status':condition} if condition else {}
        return {**r,**detail,'at_s':self.at,'execution_mode':self.meta['execution_mode'],
                'catalog_version':s['catalog_version'],'trace_complete':not missing if self.ready else None,
                'missing_evidence_ids':missing}


def speech_part(snapshot, utterance, at):
    part = select(snapshot, 'refers_to_part', utterance, at)
    if part['evidence_ids']:
        return part
    phase = select(snapshot, 'refers_to', utterance, at)
    if phase['status'] != 'known':
        return phase
    part = select(snapshot, 'uses_part', phase['value'], at)
    return result(part['status'], part['value'], part['reason'],
                  phase['evidence_ids'] + part['evidence_ids'])


def audio_view(packet,route):
    speaker,listener,utterance=(route[k] for k in ('speaker','listener','utterance'))
    max_age=route.get('spatial_max_age_s',3.0);speech_age=route.get('speech_max_age_s',3.0)
    if not number(max_age) or max_age==0 or not number(speech_age) or speech_age==0:raise ValueError('Positive freshness required')
    sha=digest(encode(packet));meta=packet['metadata'];frames=[]
    for at in range(len(packet['tokens'])):
        receiver=Receiver(encode(deliver(packet,'F',at)));s=receiver.snapshot
        relevant=receiver.query({'kind':'relevant','speech':utterance,'worker':listener})
        target=receiver.query({'kind':'target','speech':utterance})
        speaking=s['state_end'].get(key('audio',speaker+'/'+utterance,'speaking'))
        subject=encode([speaker,listener]).decode()
        occlusion=s['state_end'].get(key('spatial',subject,'occlusion'))
        distance=s['state_end'].get(key('spatial',subject,'distance_m'))
        f={'schema':'scene-token-audio-view/1','sessionId':meta['session_id'],'sourceSha256':sha,
            'speakerId':speaker,'listenerId':listener,'utteranceId':'','processId':'','evidenceId':'',
            'reason':'required-observation-or-relation-unavailable','at':at,'sequence':s['last_sequence'],
            'known':False,'speaking':False,'relevant':False,'occlusionKnown':False,'distanceKnown':False,
            'occlusion':0.0,'distance':0.0,'validUntil':at}
        if distance and distance['value'] is not None:
            f.update(distanceKnown=True,distance=distance['value'])
        until=min(at+1,occlusion['observed_at_s']+max_age if occlusion else at,
                  speaking['observed_at_s']+speech_age if speaking else at)
        if (receiver.ready and relevant['status']=='known' and relevant['trace_complete'] and target['status']=='known' and speaking and
            speaking['value'] is not None and occlusion and occlusion['value'] is not None and at<until):
            roots=sorted(set(relevant['evidence_ids']+[speaking['evidence_id'],occlusion['evidence_id']]))
            f.update(known=True,speaking=speaking['value'],relevant=relevant['value'],
                utteranceId=utterance,processId=target['value'],evidenceId='|'.join(roots),
                occlusionKnown=True,occlusion=occlusion['value'],validUntil=until,reason='restored-independent-relations')
        frames.append(f)
    return {'schema':'scene-token-audio-replay/1','sessionId':meta['session_id'],'sourceSha256':sha,
            'speakerId':speaker,'listenerId':listener,'frames':frames}


def run(input_path,output,config=None,queries_path=None):
    input_path,output=Path(input_path),Path(output)
    if output.exists():raise ValueError('Refusing to overwrite capture results')
    config={} if config is None else config
    records=read_observations(input_path)
    packet=produce(records,config)
    flat=[e for t in packet['tokens'] for e in t['events']]
    if flat!=records:raise ValueError('Observation roundtrip mismatch')
    original=[load_json(line) for line in input_path.read_text(encoding='utf-8-sig').splitlines() if line.strip()]
    preserved=[e['native_record'] for e in records if 'native_record' in e] if 'schemaVersion' in original[0] else records
    if preserved!=original:raise ValueError('Original record preservation mismatch')
    final=len(packet['tokens'])-1
    if queries_path:
        truth=load_json(Path(queries_path).read_bytes())
        if truth['annotation_status']!='author_draft':raise ValueError('Expected declared author-draft questions')
        questions=truth['questions']
    else:
        questions=[{'id':'state/'+k,'at_s':'final','query':{'kind':'state','domain':d,'entity':entity,'field':field}}
            for k in packet['tokens'][-1]['snapshot']['state_end'] for d,entity,field in [load_json(k)]]
        questions.append({'id':'recorded-operations','at_s':'final','query':{'kind':'history'}})
        for r in packet['tokens'][-1]['snapshot']['relations'].values():
            if r['kind']=='refers_to':questions.append({'id':'target/'+r['source'],'at_s':'final','query':{'kind':'target','speech':r['source']}})
            if r['kind']=='assigned_to':questions.append({'id':'assigned/'+r['source'],'at_s':'final','query':{'kind':'assigned','worker':r['source']}})
    report={'schema':'unity-observation-evaluation/1','execution_mode':records[0]['execution_mode'],
        'source_sha256':digest(input_path.read_bytes()),'config_sha256':digest(encode(config)),
        'queries_sha256':digest(Path(queries_path).read_bytes()) if queries_path else None,
        'annotation_status':'author_draft' if queries_path else 'none; restoration outputs only',
        'observations':len(records),'tokens':len(packet['tokens']),'observation_roundtrip_exact':True,
        'original_observation_records_preserved_exact':True,
        'kind_counts':dict(Counter(e['kind'] for e in records)),
        'unknown_operation_actors':sum(e['kind']=='operation' and not present(e.get('actor_id')) for e in records),
        'physical_event_times_available':False,'unity_human_operation_verified':False,
        'implementation_sha256':{n:digest((Path(__file__).parent/n).read_bytes()) for n in
            ('unity_observation_pipeline.py','relation_scene_token.py','relation_log_comparison.py','offline_scene_token.py')},
        'variants':{},'not_applicable':[]}
    artifacts={'token.json':encode(packet),'normalized-observations.json':encode(records),'config.json':encode(config),
               'source-observations.jsonl':input_path.read_bytes()}
    if queries_path:artifacts['author-queries.json']=Path(queries_path).read_bytes()
    for contract in ('F','W','R'):
        answers=[]
        for row in questions:
            at=final if row.get('at_s','final')=='final' else row['at_s']
            p=deliver(packet,contract,at)
            if p is None:
                report['not_applicable'].append({'contract':contract,'id':row['id'],'at_s':at});continue
            artifacts[f'delivered/{contract}/{at}.json']=encode(p)
            actual=Receiver(encode(p)).query(row['query'])
            answers.append({**row,'at_s':at,'actual':actual})
        known=[r for r in answers if r.get('expected',{}).get('status')=='known']
        evaluated=[r for r in answers if 'expected' in r]
        report['variants'][contract]={'questions':len(answers),'answers':answers,
            'correct':sum(all(r['actual'][k]==r['expected'][k] for k in ('status','value')) for r in evaluated) if evaluated else None,
            'known_questions':len(known) if evaluated else None,
            'known_correct':sum(r['actual']['status']=='known' and r['actual']['value']==r['expected']['value'] for r in known) if evaluated else None,
            'false_assertions':sum(r['actual']['status']=='known' and (r['expected']['status']!='known' or r['actual']['value']!=r['expected']['value']) for r in evaluated) if evaluated else None,
            'unavailable':sum(r['actual']['status']=='unavailable' for r in answers)}
    if config.get('audio_route'):artifacts['replay.json']=encode(audio_view(packet,config['audio_route']))
    report['artifact_sha256']={n:digest(w) for n,w in artifacts.items()}
    output.mkdir(parents=True)
    for name,wire in artifacts.items():
        p=output/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(wire)
        if digest(p.read_bytes())!=report['artifact_sha256'][name]:raise ValueError('Persisted capture mismatch')
    (output/'report.json').write_bytes(encode(report))
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(__doc__)
    parser.add_argument('observations');parser.add_argument('output')
    parser.add_argument('--config');parser.add_argument('--queries')
    args=parser.parse_args()
    r=run(args.observations,args.output,load_json(Path(args.config).read_bytes()) if args.config else {},args.queries)
    print({k:v for k,v in r.items() if k in ('execution_mode','observations','tokens','annotation_status')})
    print({k:{f:v[f] for f in ('questions','correct','false_assertions','unavailable')} for k,v in r['variants'].items()})
