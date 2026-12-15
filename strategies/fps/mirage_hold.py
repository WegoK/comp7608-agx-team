"""Mirage B combat posture and the planter's post-plant movement."""
import math

from objectives import known_position
from starter_player import angle, clip


HOLD = (108.348, 42.985, 15.829)
HOLD_YAW = math.radians(-144)
EAST_HOLD = (116.159, 49.245, 15.733)
EAST_YAW = math.radians(-160)
B_CENTER = (107.1, 47.87, 15.936)


def at_b(pos):
    # Public Mirage plant zone is a radius-6.3 polygon, with a +/-3 m Z band.
    return (math.dist(pos[:2], B_CENTER[:2]) <= 6.31
            and abs(pos[2] - B_CENTER[2]) <= 3.01)


def clear_start(pos):
    # Level site floor. Nearby direct transfers first hit collision at x=108.40
    # in mesh sweeps; stay inside the tested strip for the entire Y range.
    x, y, z = pos
    return 107.0 <= x <= 108.32 and 47.5 <= y <= 51.0 and 15.90 <= z <= 15.97


def east_start(pos):
    x, y, z = pos
    return 112.15 <= x <= 113.45 and 47.25 <= y <= 51.25 and 15.55 <= z <= 16.0


class MirageBHold:
    def __init__(self):
        self.target = HOLD
        self.yaw = HOLD_YAW
        self.scope = None
        self.last_tick = -1
        self.plant_request = None
        self.checked_plant = False
        self.mode = 'idle'
        self.contact = None
        self.contact_seen = -1

    def first_shot_posture(self, obs, action):
        me = obs['me']
        if (not action.get('crouch') or not obs.get('visible') or me.get('blind_ticks')
                or action.get('use') or action.get('reload')):
            return action
        slot = action.get('weapon_slot')
        guns = me.get('weapons', ())
        if type(slot) is not int or not 0 <= slot < len(guns):
            return action
        gun = guns[slot]
        if not gun or not gun['ammo']:
            return action
        # The existing combat handler selects the nearest visible opponent.
        target = min(obs['visible'], key=lambda e: (e['x']-me['x'])**2 + (e['y']-me['y'])**2)
        tick = obs['match_tick']
        contact = (target['seat'], gun['item_id'])
        if contact != self.contact or tick - self.contact_seen > 30:
            self.contact = contact
            self.contact_start = tick
        self.contact_seen = tick
        # Keep the current eye height through the first confirmed shot. A
        # trigger request alone can be rejected during the weapon cooldown.
        shot = gun.get('last_shot')
        if (not me['crouch'] and target['parts'] == ['head']
                and (shot is None or shot < self.contact_start)):
            return dict(action, crouch=False)
        return action

    def begin_transfer(self, tick, gap):
        self.mode = 'transfer'
        self.deadline = tick + 300
        self.best_gap = gap
        self.last_progress = tick

    def apply(self, obs, action):
        me, bomb, tick = obs['me'], obs['bomb'], obs['match_tick']
        scope = (obs.get('map_id'), obs['round_index'], obs['seat'], obs['side'])
        if (scope != self.scope or tick < self.last_tick or obs['phase'] != 'live'
                or not me['alive']):
            self.mode, self.plant_request, self.checked_plant = 'idle', None, False
            self.contact = None
        self.scope, self.last_tick = scope, tick
        if (scope[0] != 'mirage-cs2-v54' or obs['side'] != 'attack'
                or obs['phase'] != 'live' or not me['alive']):
            return action

        pos = (me['x'], me['y'], me['z'])
        if at_b(pos):
            action = self.first_shot_posture(obs, action)
        if bomb['state'] != 'planted':
            self.mode, self.checked_plant = 'idle', False
            self.plant_request = (tick if me.get('carrying_bomb') and at_b(pos)
                                  and action.get('use') == 'plant' else None)
            return action

        if self.mode == 'idle':
            if self.checked_plant:
                return action
            self.checked_plant = True
            planted_here = known_position(bomb)
            site = bomb.get('site')
            at_b_site = (site == 'B' if site else planted_here is not None and at_b(planted_here))
            own_request = self.plant_request is not None and 0 < tick - self.plant_request <= 3
            # AGX optionally reports positive plant_progress only to the actual planter.
            east = east_start(pos)
            valid_start = east_start if east else clear_start
            if not (at_b_site and (own_request or bomb.get('plant_progress', 0))
                    and valid_start(pos) and (planted_here is None or
                        (valid_start(planted_here) and math.dist(pos, planted_here) <= 1.25))):
                return action
            self.target = EAST_HOLD if east else HOLD
            self.yaw = EAST_YAW if east else HOLD_YAW
            self.begin_transfer(tick, math.dist(pos[:2], self.target[:2]))

        gap = math.dist(pos[:2], self.target[:2])
        if self.mode == 'fallback':
            return action
        if self.mode == 'transfer' and tick >= self.deadline:
            self.mode = 'fallback'
            return action
        if (obs.get('visible') or me.get('blind_ticks')
                or any(action.get(k) for k in ('use', 'fire', 'reload', 'buy', 'throw', 'jump', 'climb'))
                or action.get('ladder', 'none') != 'none'):
            self.last_progress = tick
            return action

        height_gap = abs(pos[2] - self.target[2])
        if self.mode == 'transfer':
            if gap < .22 and height_gap < .5:
                self.mode = 'hold'
            elif gap < self.best_gap - .20:
                self.best_gap, self.last_progress = gap, tick
            elif tick - self.last_progress >= 66:
                self.mode = 'fallback'
                return action
        elif gap > .80 or height_gap >= .65:
            self.begin_transfer(tick, gap)

        yaw_rate = clip(angle(self.yaw - me['yaw']) / .15)
        speed = 0. if self.mode == 'hold' else min(1., gap / .58)
        heading = math.atan2(pos[1] - self.target[1], self.target[0] - pos[0])
        # Three 60 Hz physics steps per action. The engine turns before moving;
        # the mean of their headings is yaw + 0.10 * yaw_rate.
        delta = heading - (me['yaw'] + .10 * yaw_rate)
        return dict(action, move_forward=speed * math.cos(delta), move_right=-speed * math.sin(delta),
                    crouch=self.mode == 'hold', walk=False, yaw_rate=yaw_rate,
                    pitch_rate=clip(-me['pitch'] / .10))
