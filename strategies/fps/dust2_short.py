"""Dust2 upper-mid catwalk. View checkpoints are independent from the walk path."""
import math

MID = (148., 89., 17.9)
MID_RAMP = (153.5, 87.5, 18.6)
A_LONG = (158., 139., 21.9)
A_PLATFORM = (165., 130., 23.8)
UPPER_STEP = (172., 129.2, 24.55)
CORNER = (177.45, 126.45, 23.32)
CORNER_EYE = (CORNER[0], CORNER[1], 24.70)
# First remain on upper mid (roughly z=20). The lower doors are one floor down.
# Each row pairs the walking destination with the angle to watch on the way there.
COURSE = (
    ((118.1,95.3), MID), ((128.,95.5), MID), ((134.8,96.1), MID_RAMP),
    ((136.6,99.2), MID_RAMP), ((136.2,104.3), MID_RAMP),
    ((137.9,107.8), (149.,108.,24.0)), ((146.,107.9), (152.,109.,23.8)),
    ((153.4,111.3), A_PLATFORM), ((160.5,110.3), A_LONG),
    ((165.6,111.7), A_PLATFORM), ((167.1,114.), UPPER_STEP),
    ((167.1,119.3), (164.,133.,23.7)), ((167.1,123.4), CORNER_EYE),
    ((168.7,125.7), CORNER_EYE), ((170.4,128.1), CORNER_EYE),
)
# Use the same entry to the red-circled position after a credited elimination.
OCCUPY = ((172.5,128.4),(174.9,127.9),CORNER[:2])

def _dist(me, target):
    return math.hypot(me['x']-target[0], me['y']-target[1])

def _steer(me, point, look, base, stop=False):
    yaw=math.atan2(me['y']-look[1], look[0]-me['x'])
    rate=max(-1.,min(1., math.remainder(yaw-me['yaw'],math.tau)/.15))
    pitch=math.atan2(look[2]-me['z']-1.62, max(.1,_dist(me,look)))
    move=math.atan2(me['y']-point[1], point[0]-me['x'])-me['yaw']-.10*rate
    return dict(weapon_slot=base.get('weapon_slot',0),
                yaw_rate=rate, pitch_rate=max(-1.,min(1.,(pitch-me['pitch'])/.1)),
                move_forward=0. if stop else math.cos(move),
                move_right=0. if stop else -math.sin(move),walk=False)

class ShortRoute:
    def __init__(self):
        self.key=None

    def _reset(self, key):
        self.key=key
        self.stage=None
        self.approach=()
        self.complete=False
        self.fired=None
        self.confirmed=False
        self.occupy_step=0
        self.hold_since=None
        self.plant_tick=None
        self.last_progress=None

    def apply(self, obs, action, assigned_site, recovering=False):
        key=(obs.get('map_id'),obs['round_index'],obs['seat'],obs['side'])
        if self.key!=key:
            self._reset(key)
        if key[0]!='dust2-cs2-v54' or key[-1]!='attack' or obs['phase']!='live':
            return action
        me,bomb,tick=obs['me'],obs['bomb'],obs['match_tick']
        # A teammate planting B immediately owns locomotion. On the exposed upper
        # stair, keep the corner in view during the first steps of that return.
        if (not self.complete and self.stage is not None and self.stage>=12
                and me['alive'] and bomb['state']=='planted' and bomb.get('site')=='B'):
            if self.plant_tick is None:
                self.plant_tick=tick
            if (tick-self.plant_tick<90 and not self.confirmed and not obs.get('visible')
                    and not action.get('use') and not action.get('jump') and not me.get('blind_ticks')):
                from contact_view import redirect
                return redirect(obs, action, CORNER)
            if obs.get('visible') and tick-self.plant_tick<90:
                return action
        if (not me['alive'] or recovering or assigned_site!='A' or
                bomb['state'] not in ('held','unknown') or action.get('use') or
                obs.get('phase_remaining_ticks',6900)<900):
            self.complete=True
            return action
        if self.complete:
            return action
        if self.stage is None:
            x,y,z=me['x'],me['y'],me['z']
            if not (109.<=x<=120. and 89.<=y<=99. and 19.4<=z<=21.3):
                return action
            self.stage=0
            if x<115. and y<96.:
                # On the west side of the raised mid box, back off around its
                # lower end before rejoining the upper lane. No vertical step.
                self.approach=((113.3,92.15),(115.35,92.65))
        visible=obs.get('visible',())
        if self.fired is not None:
            shot,cash,alive,target=self.fired
            few=obs['alive_by_team'][1-obs['team']]
            if tick-shot<=12 and me['cash']>cash and few==alive-1 and all(e['seat']!=target for e in visible):
                self.confirmed=True
            if tick-shot>12 or self.confirmed:
                self.fired=None
        if visible:
            if self.stage>=10 and action.get('fire') and len(visible)==1:
                e=visible[0]
                if _dist(e,CORNER)<=3.0:
                    self.fired=(tick,me['cash'],obs['alive_by_team'][1-obs['team']],e['seat'])
            self.last_progress=None
            return action
        if action.get('reload') or me.get('blind_ticks'):
            self.last_progress=None
            return action
        while self.approach and _dist(me,self.approach[0])<.65:
            self.approach=self.approach[1:]
        if self.approach:
            return _steer(me,self.approach[0],MID,action)
        while self.stage<len(COURSE) and _dist(me,COURSE[self.stage][0])<.63:
            self.stage+=1
            self.last_progress=None
        if self.stage<len(COURSE):
            point,look=COURSE[self.stage]
        elif not me.get('carrying_bomb') and self.confirmed:
            while self.occupy_step<len(OCCUPY) and _dist(me,OCCUPY[self.occupy_step])<.66:
                self.occupy_step+=1
                self.last_progress=None
            if self.occupy_step==len(OCCUPY):
                return _steer(me,CORNER,A_PLATFORM,action,stop=True)
            point,look=OCCUPY[self.occupy_step],CORNER_EYE
        elif me.get('carrying_bomb') and _dist(me,(166.694,130.074))>2.75:
            # Finish on the walkable platform, inside the normal plant range.
            point,look=(168.5,129.35),CORNER_EYE
        else:
            if self.hold_since is None:
                self.hold_since=tick
            if not me.get('carrying_bomb') and tick-self.hold_since<90:
                return _steer(me,CORNER,CORNER_EYE,action,stop=True)
            self.complete=True
            return action
        gap=_dist(me,point)
        if self.last_progress is None or gap<self.last_progress[1]-.25:
            self.last_progress=(tick,gap)
        if tick-self.last_progress[0]>150:
            # If bodies physically block the short approach, retreat to its previous
            # checkpoint and retry it. The short objective persists through a jam.
            if self.stage<len(COURSE) and self.stage>0:
                prior=COURSE[self.stage-1][0]
                if tick-self.last_progress[0]<=186:
                    return _steer(me,prior,look,action)
            self.last_progress=(tick,gap)
        return _steer(me,point,look,action)
