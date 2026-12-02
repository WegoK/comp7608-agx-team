"""Nevaio defence recovery checks; frozen inputs are not a physics simulation."""
import argparse, ast, copy, hashlib, json
from collections import Counter
from pathlib import Path
from evaluate_fps_jump_recovery import load, fixture
from evaluate_fps_navigation import ROOT, reference_file, check_action
from evaluate_fps_retake import equal
from evaluate_fps_aim_hold import guards as aim_guards
from evaluate_fps_protection_buy import guards as buy_guards

BASE='596c5387f21d8fbb6ee42a34b36a318652db9f40'
BUNDLE='e839b6f6efc8615bbd9a10ad5b71e6bd82e3621ef32b0432825a8d9d1394217e'
MAP='nevaio-r3-v54'

def checks(old,new):
    # Only the map activation set changes; all methods and support files match.
    before=ast.parse(reference_file(BASE,'strategies/fps/agent.py'))
    after=ast.parse((ROOT/'strategies/fps/agent.py').read_text())
    for tree in (before,after):
        tree.body=[n for n in tree.body if not (isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='NAVIGATION_MAPS' for t in n.targets))]
    assert ast.dump(before)==ast.dump(after)
    for name in ('starter_player.py','waypoint_nav.py'):
        assert (ROOT/'strategies/fps'/name).read_bytes().replace(b'\r\n',b'\n')==reference_file(BASE,'strategies/fps/'+name)
    labels=['only_navigation_map_activation_changed']
    for side in ('attack','defend'):
        for mapid in ('dust2-cs2-v54','mirage-cs2-v54','borgo-r3-v54','molo-r3-v54',MAP):
            if side=='defend' and mapid==MAP:continue
            p,q=old.Candidate(),new.Candidate()
            for tick in range(0,600,3):
                o=fixture(tick);o['map_id']=o['map']['id']=mapid;o['side']=side
                assert equal(p.act(copy.deepcopy(o)),q.act(copy.deepcopy(o)))
            labels.append(side+'_'+mapid+'_preserved')
    p=new.Candidate();detours=[];original=p._detour
    def detour(*args):
        detours.append(args[-1]);return original(*args)
    p._detour=detour
    for tick in range(0,600,3):
        o=fixture(tick);o['map_id']=o['map']['id']=MAP
        check_action(p.act(o))
    assert p.escape_count>0 and detours
    labels.append('nevaio_blocked_prescribed_positions_trigger_recovery')
    p=new.Candidate()
    for tick in range(0,120,3):
        o=fixture(tick);o['map_id']=o['map']['id']=MAP
        o['me']['x']=tick/15;o['me']['z']=min(1.1,tick/60*1.1)
        check_action(p.act(o));assert p.escape_count==0
    labels.append('nevaio_prescribed_progress_no_escape')
    for use in ('plant','defuse'):
        o=fixture();o['map_id']=o['map']['id']=MAP
        o['map']['sites'][0]['center']=[0,0,0]
        if use=='plant':o['side']='attack';o['me']['carrying_bomb']=True
        else:o['bomb']=dict(state='planted',position=[0,0,0],fuse_end_tick=2400)
        assert new.Candidate().act(o)['use']==use
        labels.append(use+'_preempts_navigation')
    o=fixture();o['map_id']=o['map']['id']=MAP;o['me']['alive']=False
    assert new.Candidate().act(o)=={}
    labels.append('dead_no_action')
    aim_old,_=load('nevaio_aim_baseline','e27acc998e08d5dc3f59bac6e0fa5e4a99329058')
    return dict(navigation=labels,aim=aim_guards(aim_old,new),buy=buy_guards(old,new))

def replay(path,old,new):
    p,q=old.Candidate(),new.Candidate();digest=hashlib.sha256();rows=raw=agree=changes=faults=0;footer=None;rounds={}
    with path.open('rb') as f:
        h=json.loads(next(f));assert h['game_id']=='fps' and h['observation_semantics']=='recorded_policy_input'
        assert h['decision_encoding']=='original-jsonl-bytes'
        own=h['participants'][0];assert own['source_hash']==BUNDLE and len(h['participants'])==1
        for line in f:
            r=json.loads(line)
            if 'observation' not in r:
                if r.get('type')=='export_complete':footer=r
                continue
            rows+=1;raw+=len(line);digest.update(line);o=r['observation']
            assert r['seat']==o['seat']==own['seat']
            a=p.act(copy.deepcopy(o));b=q.act(copy.deepcopy(o));check_action(b)
            agree+=equal(a,r['action']);faults+=bool(r['fault']);different=not equal(a,b);changes+=different
            protected=o['phase']!='live' or not o['me']['alive'] or o['side']!='defend' or o['map_id']!=MAP or o['visible'] or a.get('use') or 'fire' in a
            if protected:assert not different,(o['match_tick'],a,b)
            z=rounds.setdefault(o['round_index'],Counter());z['changed_actions']+=different
            z['candidate_escape_calls']+=q.escape is not None and q.last_move_tick==o['match_tick']
            if o['phase']=='live' and o['me']['alive']:
                z['alive_live_calls']+=1
                z['reference_move_requests']+=bool(a.get('move_forward') or a.get('move_right'))
                z['candidate_move_requests']+=bool(b.get('move_forward') or b.get('move_right'))
    assert footer and footer['complete'] and (rows,raw,digest.hexdigest())==(footer['rows'],footer['raw_bytes'],footer['sha256'])
    assert footer['seat_calls']=={str(own['seat']):rows} and agree==rows
    return dict(match=h['job_id'],source_bundle=BUNDLE,integrity=dict(rows=rows,raw_bytes=raw,sha256=digest.hexdigest(),faults=faults,reproduced_actions=agree),candidate_changed_actions=changes,rounds=rounds)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--log',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    old,_=load('nevaio_control',BASE);new,_=load('nevaio_candidate')
    result=dict(guard_cases=checks(old,new),replay=replay(a.log,old,new),candidate_agent_lf_sha256=hashlib.sha256((ROOT/'strategies/fps/agent.py').read_bytes().replace(b'\r\n',b'\n')).hexdigest(),platform_validation='not_run',activation='not_run',new_real_matches=0,limitation='Frozen legal inputs only. Escape/detour requests do not prove collision-free travel or improved match outcome.')
    a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(result,indent=2)+'\n')
    print('guard_groups', {k: len(v['cases']) if isinstance(v,dict) else len(v) for k,v in result['guard_cases'].items()});print(json.dumps(result['replay'],indent=2))
