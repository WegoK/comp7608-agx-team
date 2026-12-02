"""Highland wet hairpin steering checks on prescribed observations only."""
import argparse,copy,hashlib,json,ast
from collections import Counter
from pathlib import Path
from evaluate_racing_recovery import ROOT,Policy,blob,equal,lateral,module
from evaluate_crossover_wet_opening import check_guards as opening_guards
BASE='80fe521dcf84817eca6adcb4af036175737aef8b'
ACTUAL='da1bb61e97f1e979f933c6bada217942c3d2cdf4'
BUNDLE='d7e3067a1e7b25781010afbe233ee33b493df7f4ba067cbed28ede05ae31c3f4'

def guards(new):
    old=module('hairpin_base',blob(BASE,'preview_driver.py'))
    # Drive identical prescribed station sequences on lap zero and a wet later lap.
    def run(mod,lap,wet=.9,track='highland',phase='race'):
        p=mod.Driver();out=[]
        for i,s in enumerate(range(150,311)):
            o=lateral.observation(track=track,phase=phase,time=i*.05,station=float(s))
            o['self'].update(lap=lap,speed_mps=18.,vx=18.);o['weather']['track_wetness']=wet
            for row in o['preview']['rows']:row[1]=.04 if 205<=s+row[0]<=260 else 0.
            out.append(p.act(o));lateral.legal(out[-1])
        return out
    a,b=run(old,1),run(new,1)
    assert any(not equal(x,y) for x,y in zip(a,b))
    assert all(all(equal(x[k],y[k]) for k in x if k!='steer') for x,y in zip(a,b))
    assert all(equal(x,y) for x,y in zip(run(new,0),b))
    labels=['wet_later_lap_uses_existing_first_lap_steering','only_steer_changed_on_prescribed_inputs']
    for name,kw in [('dry',dict(wet=.499)),('qualifying',dict(phase='qualifying')),('parkland',dict(track='parkland')),('crossover',dict(track='crossover'))]:
        assert all(equal(x,y) for x,y in zip(run(old,1,**kw),run(new,1,**kw))),name
        labels.append(name+'_unchanged')
    assert all(equal(x,y) for x,y in zip(run(old,0),run(new,0)))
    labels.append('original_first_lap_unchanged')
    # Older v8 to current comparison must retain all v9 wet-opening guard cases.
    v8=module('hairpin_v8',blob(ACTUAL,'preview_driver.py'))
    return dict(hairpin_cases=labels,crossover_v9_guards=opening_guards(v8,new))

def replay(path):
    actual=Policy('hairpin_actual',ACTUAL);old=Policy('hairpin_old',BASE);new=Policy('hairpin_new')
    rows=raw=agree=faults=changed=0;dg=hashlib.sha256();footer=None;perlap={};examples=[]
    with path.open('rb') as f:
        h=json.loads(next(f));own=h['participants'][0]
        assert h['game_id']=='racing' and own['source_hash']==BUNDLE and len(h['participants'])==1
        assert h['decision_encoding']=='original-jsonl-bytes' and h['observation_semantics']=='recorded_policy_input'
        for line in f:
            r=json.loads(line)
            if 'observation' not in r:
                if r.get('type')=='export_complete':footer=r
                continue
            rows+=1;raw+=len(line);dg.update(line);o=r['observation'];c=o['self']
            assert r['seat']==o['seat']==own['seat']
            a=actual.act(o);b=old.act(o);d=new.act(o);lateral.legal(d)
            agree+=equal(a,r['action']);faults+=bool(r['fault']);assert equal(a,b),'v9 Highland should equal frozen v8'
            delta=not equal(b,d);changed+=delta
            if delta:
                assert o['phase']=='race' and c['lap']>=1 and o['weather']['track_wetness']>=.5
                assert abs(o['track_length_m']-6999.367)<.5
                # The existing rate limiter can carry the steering change beyond 275m.
                assert 170<=c['s']<=310
                assert all(equal(b[k],d[k]) for k in b if k!='steer')
                perlap[c['lap']]=perlap.get(c['lap'],0)+1
                if len(examples)<8:examples.append(dict(lap=c['lap'],s=c['s'],old_steer=b['steer'],new_steer=d['steer']))
    assert footer and footer['complete'] and (rows,raw,dg.hexdigest())==(footer['rows'],footer['raw_bytes'],footer['sha256'])
    assert footer['seat_calls']=={str(own['seat']):rows} and agree==rows
    return dict(rows=rows,raw_bytes=raw,sha256=dg.hexdigest(),frozen_action_agreement=agree,faults=faults,changed_actions=changed,changed_laps=perlap,examples=examples)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--log',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    for name in ('agent.py','design.json','weights/plan.npz','weights/mechanics.npz'):
        current=(ROOT/'strategies/racing'/name).read_bytes()
        if name.endswith(('.py','.json')):current=current.replace(b'\r\n',b'\n')
        assert current==blob(BASE,name)
    new=module('hairpin_candidate_preview',(ROOT/'strategies/racing/preview_driver.py').read_bytes())
    out=dict(base_commit=BASE,guards=guards(new),replay=replay(a.log),preview_lf_sha256=hashlib.sha256((ROOT/'strategies/racing/preview_driver.py').read_bytes().replace(b'\r\n',b'\n')).hexdigest(),platform_validation='not_run',activation='not_run',candidate_matches=0,limitation='Prescribed inputs only; no tyre, visibility, collision, trajectory or lap gain simulated.')
    a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out,indent=2))
