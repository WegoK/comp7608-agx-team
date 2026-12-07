"""AGX Nevaio A support route between the observation stairs and the site."""
import math

from starter_player import angle, clip

MAP_ID = 'nevaio-r3-v54'
A = (112., 90., 2.4)
B = (52., 26., 0.)
# Take the public observation ramp and step across its right-hand lip. The
# outpost screen's footprint is [98,105] x [94,96] in this map.
STEPS = ((98.6, 102.2), (99.8, 97.9), (103.4, 97.6), (106.45, 97.6), (106.45, 95.6))
HOLD = STEPS[-1]
WAIT_AT_LANDMARK = True


class NevaioSupportMixin:
    def __init__(self):
        super().__init__()
        self.yellow_scope = None
        self.yellow_phase = None
        self.yellow_step = 0
        self.yellow_carrier = None
        self.yellow_last_known = None
        self.yellow_nearest_a = math.inf
        self.yellow_disabled = False
        self.yellow_goal_b = False
        self.yellow_local = False
        self.yellow_jump = False
        self.carrier_sample = None
        self.carrier_turning_b = False

    def update_carrier_course(self, carrier, point):
        """Use this seat's observed carrier positions; small motion is inconclusive."""
        if point is None:
            return
        if self.carrier_sample is None or self.carrier_sample[0] != carrier:
            self.carrier_sample = (carrier, tuple(point))
            self.carrier_turning_b = False
            return
        previous = self.carrier_sample[1]
        if math.dist(point, previous) >= 2.:
            self.carrier_turning_b = (math.dist(point, B) < math.dist(previous, B) - .75
                                      and math.dist(point, A) > math.dist(previous, A) + .75)
            self.carrier_sample = (carrier, tuple(point))

    def end_yellow(self, follow_b=False):
        self.yellow_phase = None
        self.yellow_disabled = True
        self.yellow_goal_b = follow_b
        self.path, self.goal = [], None
        self.reset_motion()
        self.reset_navigation()

    def act(self, obs):
        scope = (obs['map_id'], obs['round_index'], obs['seat'], obs['side'])
        if self.yellow_scope != scope:
            self.yellow_scope = scope
            self.yellow_phase = self.yellow_carrier = self.yellow_last_known = None
            self.yellow_step = 0
            self.yellow_nearest_a = math.inf
            self.yellow_disabled = self.yellow_goal_b = self.yellow_jump = False
            self.carrier_sample = None
            self.carrier_turning_b = False
        self.yellow_local = False
        if scope[0] != MAP_ID or scope[3] != 'attack' or obs['phase'] != 'live' or not obs['me']['alive']:
            self.yellow_phase = None
            self.yellow_goal_b = False
            return super().act(obs)
        bomb, me = obs['bomb'], obs['me']
        carrier = bomb.get('carrier')
        assigned_a = (scope[1] + scope[2]%2)%2 == 0
        held_by_ally = (bomb['state']=='held' and not me['carrying_bomb']
                        and isinstance(carrier,int) and carrier != scope[2] and carrier//5 == obs['team'])
        if not assigned_a or not held_by_ally:
            self.carrier_sample = None
            self.carrier_turning_b = False
            if self.yellow_phase or self.yellow_goal_b:
                self.end_yellow()
            return super().act(obs)
        point = bomb.get('position')
        tick = obs['match_tick']
        self.update_carrier_course(carrier, point)
        if self.yellow_disabled:
            if self.yellow_goal_b:
                if point is not None:
                    self.yellow_last_known = tick
                expired = tick - self.yellow_last_known >= 480
                heading_back = (point is not None and math.dist(point,B) > 34
                                and math.dist(point,A) < math.dist(point,B))
                if carrier != self.yellow_carrier or expired or heading_back:
                    self.end_yellow()
            return super().act(obs)
        if self.yellow_phase is None:
            # All movement up to this trigger belongs to the existing route.
            # Restrict activation to the lower entrance, on its walkable level.
            at_stairs = (91 <= me['x'] <= 101 and 100 <= me['y'] <= 109.5
                         and 0.8 <= me['z'] <= 1.9)
            carrier_on_a_side = (point is not None and math.dist(point, A) + 4. < math.dist(point, B))
            if not at_stairs or not carrier_on_a_side or self.carrier_turning_b:
                return super().act(obs)
            self.yellow_phase = 'approach'
            self.yellow_carrier = carrier
            self.yellow_last_known = obs['match_tick']
        if carrier != self.yellow_carrier:
            self.end_yellow()
        elif point is not None:
            gap = math.dist(point,A)
            self.yellow_nearest_a = min(self.yellow_nearest_a,gap)
            self.yellow_last_known = obs['match_tick']
            if math.dist(point,B) < 26:
                self.end_yellow(follow_b=True)
            elif self.carrier_turning_b or (self.yellow_phase == 'hold' and gap > 35 and gap > self.yellow_nearest_a + 16):
                self.end_yellow()
        elif obs['match_tick'] - self.yellow_last_known >= 480:
            self.end_yellow()
        action = super().act(obs)
        if self.yellow_local and not self.contact_view.mode:
            self.drive_yellow(obs,action)
        return action

    def drive_yellow(self, obs, action):
        me = obs['me']
        pos = (me['x'],me['y'])
        point = STEPS[self.yellow_step]
        look = A if self.yellow_step >= 2 else point
        heading = math.atan2(pos[1]-point[1], point[0]-pos[0])
        yaw = clip(angle(math.atan2(pos[1]-look[1],look[0]-pos[0])-me['yaw'])/.15)
        relative = heading-me['yaw']-.10*yaw
        speed = 0. if self.yellow_phase=='hold' else min(1.,math.dist(pos,point)/.70)
        action.update(move_forward=speed*math.cos(relative),move_right=-speed*math.sin(relative),
                      walk=False,yaw_rate=yaw,pitch_rate=clip(-me['pitch']/.1))

    def move(self, obs, goal, action):
        if self.yellow_goal_b:
            return super().move(obs,list(B),action)
        if self.yellow_phase is None:
            return super().move(obs,goal,action)
        me = obs['me']
        pos = (me['x'],me['y'])
        self.yellow_local = True
        self.ordinary_move = True
        if self.yellow_phase=='hold' and math.dist(pos,HOLD)>.75:
            self.yellow_phase='approach'
        if self.yellow_phase=='approach' and math.dist(pos,STEPS[self.yellow_step])<.48:
            if self.yellow_step+1 < len(STEPS):
                self.yellow_step += 1
            elif WAIT_AT_LANDMARK:
                self.yellow_phase='hold'
            else:
                self.end_yellow()
                self.yellow_local = False
                return super().move(obs,goal,action)
        self.drive_yellow(obs,action)
        if self.yellow_step==2 and not self.yellow_jump and me.get('grounded'):
            action['jump'] = True
            self.yellow_jump = True
        return action
