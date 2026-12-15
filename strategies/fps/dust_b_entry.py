"""Dust2 B openings from the foot of the T ramp. All points are map coordinates."""
import math

from starter_player import angle, clip

CAR = (146.55, 61.9)
DOOR = (156.8, 71.5)
WINDOW = (167.6, 68.25)
SITE = (167.37, 60.26)
SMOKE = (153.5, 91.8)
TUNNEL = (
    (108., 55.), (113., 57.6), (124., 57.65), (128., 57.5),
    (129.3, 54.), (129.3, 50.2), (134.5, 49.9), (141., 49.9),
    (144., 49.9), (146., 50.), (148.5, 51.5), (151., 56.),
    (155.5, 60.6), (162., 61.), SITE,
)
MID = (
    (108., 55.), (113., 57.6), (124.4, 57.7), (127.5, 60.1), (128., 66.6),
    (129.45, 69.8), (130.5, 70.55), (131.5, 72.25), (134., 72.4),
    (134.3, 75.2), (136.4, 77.2), (137., 81.), (137.2, 85.),
    (136.35, 87.5), (139., 88.2), (139.6, 90.2), (141.8, 88.9),
    (143., 87.6), (144.35, 86.6), (147.3, 87.8), (153.5, 86.7),
    (153.8, 81.), (154.4, 77.35), (156., 74.4), (160., 73.3),
    (163.7, 72.35), (166.6, 69.75), WINDOW, (167.4, 65.35), (167.5, 61.35), SITE,
)


def bearing(me, point):
    return math.atan2(me['y'] - point[1], point[0] - me['x'])


def drive(obs, action, point, look):
    me = obs['me']
    rate = clip(angle(bearing(me, look) - me['yaw']) / .15)
    relative = bearing(me, point) - me['yaw'] - .10 * rate
    return dict(action, move_forward=math.cos(relative), move_right=-math.sin(relative),
                yaw_rate=rate, pitch_rate=clip(-me['pitch'] / .10),
                jump=False, crouch=False, walk=False)


def focus(split, index, pos, target):
    if split:
        if 10 <= index <= 13:
            return (129., 90.)  # left of the lower exit, where mid meets the ramp
        if 14 <= index <= 18:
            return (146., 88.)
        if index >= 25:
            return CAR
    elif index >= 7:
        if pos[0] < 141.:
            return WINDOW
        if pos[0] < 143.5:
            return DOOR
        if pos[0] <= 150.5:
            return CAR
        return SITE
    return target


class DustBEntryMixin:
    def use_dust_split(self, obs):
        me = obs['me']
        return (me['weapons'][0] is not None and 'smokegrenade' in me['throwable_kinds']
                and obs['phase_remaining_ticks'] >= 35 * 60)

    def act(self, obs):
        result = super().act(obs)
        if (obs.get('map_id') != 'dust2-cs2-v54' or obs['side'] != 'attack'
                or not self.sites):
            return result
        scope = (obs['round_index'], obs['seat'])
        if self.sites[(scope[0] + scope[1] % 2) % len(self.sites)]['id'] != 'B':
            return result
        me = obs['me']
        if obs['phase'] == 'buy':
            if (not result.get('buy') and me['weapons'][0] and me['cash'] >= 300
                    and 'smokegrenade' not in me['throwable_kinds']):
                return {'buy': 'smokegrenade'}
            return result
        if obs['phase'] != 'live':
            return result
        if getattr(self, 'be_scope', None) != scope:
            self.be_scope = scope
            self.be_idx = self.be_progress = self.be_prime = None
            self.be_done = self.be_thrown = False
            self.be_cover_tick = 0
            self.be_lip_jumped = False
            self.be_split = False
        if (not me['alive'] or self.pickup_phase or obs['bomb']['state'] not in ('held', 'unknown')):
            self.be_done = True
        if self.be_done:
            return result
        pos = (me['x'], me['y'])
        if self.be_idx is None:
            if not (103. <= pos[0] < 108. and 49. < pos[1] < 58. and 18. < me['z'] < 21.8):
                return result
            self.be_idx = 0
            self.be_split = self.use_dust_split(obs)
        if obs['visible'] or me.get('blind_ticks') or result.get('use') or result.get('reload'):
            self.be_progress = self.be_prime = None
            return result

        route = MID if self.be_split else TUNNEL
        radius = .60 if self.be_split else .70
        while self.be_idx < len(route) and math.dist(pos, route[self.be_idx]) < radius:
            self.be_idx += 1
            self.be_progress = None
        if self.be_idx == len(route):
            self.be_done = True
            return result
        point = route[self.be_idx]
        gap = math.dist(pos, point)
        tick = obs['match_tick']
        if self.be_thrown and tick < self.be_cover_tick:
            # At this authored throw the fuse and bloom need time while the wall
            # still blocks the CT-spawn sightline.
            self.be_progress = None
            return dict(weapon_slot=0, yaw_rate=clip(angle(bearing(me, SMOKE) - me['yaw']) / .15),
                        pitch_rate=clip(-me['pitch'] / .10))
        if self.be_progress is None or gap < self.be_progress[1] - .45:
            self.be_progress = (tick, gap)
        elif tick - self.be_progress[0] > 105:
            self.be_done = True
            return result
        if self.be_split and self.be_idx == 20 and not self.be_thrown:
            # The release follows a valid prime, at a stop just past mid doors.
            if 'smokegrenade' not in me['throwable_kinds']:
                self.be_done = True
                return result
            offset = angle(bearing(me, SMOKE) - me['yaw'])
            action = dict(yaw_rate=clip(offset / .15), pitch_rate=clip((-.25 - me['pitch']) / .10),
                          weapon_slot=0)
            if abs(offset) < .06:
                if self.be_prime is None:
                    self.be_prime = tick
                self.be_thrown = tick - self.be_prime >= 18
                if self.be_thrown:
                    self.be_cover_tick = tick + 180
                action.update(throw='smokegrenade', throw_mode='lob',
                              throw_state='release' if self.be_thrown else 'prime')
            return action
        action = drive(obs, result, point, focus(self.be_split, self.be_idx, pos, point))
        # A stop for combat changes lateral momentum at the inner window lip.
        # Cross that lip once if the avatar has stopped making progress there.
        if (self.be_split and self.be_idx == 28 and pos[1] < 67.9 and me['grounded']
                and tick - self.be_progress[0] >= 18 and not self.be_lip_jumped):
            action['jump'] = True
            self.be_lip_jumped = True
        if self.be_split and self.be_idx == 27 and me['grounded']:
            action['jump'] = True
        return action
