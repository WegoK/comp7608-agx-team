"""Walk the two Dust2 spawn ramps to the A-short or upper-tunnel junction."""
import math

MAP = 'dust2-cs2-v54'
# XY on the native walk surface. The A-side turn wraps around the building.
RAMPS = {
    'A': ((77, 88), (76, 99.7), (83, 101.9), (87.3, 105.6),
          (94, 106.7), (105, 106.2), (109.5, 103), (110, 94.4),
          (111, 91.9), (114.5, 92.3), (118.1, 95.3)),
    'B': ((77.4, 77), (77.5, 64), (79, 52), (80.5, 47.7),
          (85.6, 47.7), (97.4, 49), (105, 49.3), (106.2, 54.4)),
}
MID_DOORS = (138.2, 89.3, 17.)
MID_SLOPE = (130, 89.3, 17.7)


class DustRamp:
    def __init__(self):
        self.scope = None
        self.active = False
        self.finished = False

    def apply(self, obs, action, site, recovering):
        if obs.get('map_id') != MAP or obs['side'] != 'attack':
            return None
        key = (obs['round_index'], obs['seat'])
        me = obs['me']
        xy = (me['x'], me['y'])
        tick = obs['match_tick']
        if key != self.scope or obs['phase'] == 'buy':
            self.scope, self.active, self.finished = key, False, False
        if obs['phase'] != 'live' or not me['alive']:
            return None
        if recovering or obs['bomb']['state'] not in ('held', 'unknown'):
            self.active, self.finished = False, True
            return None
        if self.finished or site not in RAMPS:
            return None
        path = RAMPS[site]
        if not self.active:
            if not (72 <= xy[0] <= 84 and 78 <= xy[1] <= 87):
                self.finished = True
                return None
            self.active, self.index = True, 0
            self.anchor, self.since = xy, tick
        if obs['visible'] or me.get('blind_ticks') or any(action.get(k) for k in ('fire', 'use', 'throw', 'reload', 'buy')):
            self.anchor, self.since = xy, tick
            return None
        while self.index < len(path) and math.dist(xy, path[self.index]) < .72:
            self.index += 1
            self.anchor, self.since = xy, tick
        if self.index == len(path):
            self.active, self.finished = False, True
            return None
        if math.dist(xy, self.anchor) > .75:
            self.anchor, self.since = xy, tick
        # Yield the actual location to the normal navigator if the lane is occupied.
        if tick - self.since > 105:
            self.active, self.finished = False, True
            return None
        target = path[self.index]
        heading = math.atan2(xy[1]-target[1], target[0]-xy[0])
        look = heading
        pitch = 0.
        if site == 'A' and self.index >= 8:
            watch = MID_SLOPE if self.index == 8 else MID_DOORS
            look = math.atan2(xy[1]-watch[1], watch[0]-xy[0])
            pitch = math.atan2(watch[2]-me['z'], math.dist(xy,watch[:2]))
        delta = heading - me['yaw']
        clip = lambda n: max(-1., min(1., n))
        return dict(action, move_forward=math.cos(delta), move_right=-math.sin(delta),
                    yaw_rate=clip(math.remainder(look-me['yaw'],math.tau)/.15),
                    pitch_rate=clip((pitch-me['pitch'])/.1), jump=False, walk=False)
