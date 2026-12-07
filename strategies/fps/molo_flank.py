"""Off-objective A support route on Molo, using the player's own game observations."""
import math

from starter_player import angle, clip

B_SITE = (110., 44.)
STAIR_EXIT = (100.6, 92.)
CROSSING = (87.5, 91.6)
HOLD = (88.15, 67.)
APPROACH = (
    ((63.9, 39.3), B_SITE), ((63.2, 49.2), B_SITE), ((63.7, 52.2), B_SITE),
    ((65., 55.6), B_SITE), ((68.1, 58.6), B_SITE), ((72., 59.3), B_SITE),
    ((75.2, 59.5), B_SITE), ((77.3, 59.9), STAIR_EXIT), ((81.2, 62.6), STAIR_EXIT),
    ((85.1, 65.6), STAIR_EXIT), (HOLD, STAIR_EXIT),
)
ADVANCE = (
    ((88.1, 81.8), CROSSING), ((94., 84.), STAIR_EXIT), ((94., 91.), STAIR_EXIT),
    ((94., 98.8), (120., 102.)), ((103., 102.), (120., 102.)), ((121., 102.), (124., 102.)),
)


class MoloFlankMixin:
    def __init__(self):
        super().__init__()
        self.flank_round = None
        self.flank_phase = None

    def act(self, obs):
        action = super().act(obs)
        if obs['map_id'] != 'molo-r3-v54' or obs['side'] != 'attack' or obs['phase'] != 'live':
            self.flank_round = None
            self.flank_phase = None
            return action

        me = obs['me']
        tick = obs['match_tick']
        pos = (me['x'], me['y'])
        scope = (obs['round_index'], obs['seat'])
        if self.flank_round != scope:
            self.flank_round = scope
            self.flank_phase = None
            if not self.sites:
                return action
            assigned = self.sites[(obs['round_index'] + obs['seat'] % 2) % len(self.sites)]
            if assigned['id'] != 'A' or not me['weapons'][0] or math.dist(pos, (18., 18.)) > 8.:
                return action
            self.flank_phase = 'approach'
            self.flank_step = 0
            self.flank_last_seen = None
            self.flank_hold_contact = False
            self.flank_hold_tick = None
            self.flank_progress = None

        if self.flank_phase is None:
            return action
        if (not me['alive'] or me['carrying_bomb'] or not self.ally_held or self.pickup_phase
                or obs['bomb']['state'] != 'held' or obs['phase_remaining_ticks'] < 1200):
            self.flank_phase = None
            return action

        if self.flank_phase == 'approach' and self.flank_step == len(APPROACH):
            self.flank_phase = 'hold'
            self.flank_hold_tick = tick
        visible = obs['visible']
        if visible and not me.get('blind_ticks'):
            enemy = min(visible, key=lambda e: math.hypot(e['x']-me['x'], e['y']-me['y']))
            self.flank_last_seen = (tick, (enemy['x'], enemy['y']))
            if self.flank_phase == 'hold':
                self.flank_hold_contact = True
            self.flank_progress = None
            return action
        if (me.get('blind_ticks') or action.get('reload') or action.get('use')
                or me.get('movement_mode', 'ground') != 'ground'):
            self.flank_progress = None
            return action

        if self.flank_phase == 'hold' and not self.flank_hold_contact and tick-self.flank_hold_tick >= 420:
            self.flank_phase = 'advance'
            self.flank_step = 0
            self.flank_progress = None
        if self.flank_phase == 'advance' and self.flank_step == len(ADVANCE):
            self.flank_phase = 'end'

        moving = self.flank_phase in ('approach', 'advance')
        if moving:
            route = APPROACH if self.flank_phase == 'approach' else ADVANCE
            point, focus = route[self.flank_step]
            gap = math.dist(pos, point)
            if gap < .75:
                self.flank_step += 1
                self.flank_progress = None
            elif self.flank_progress is None or gap < self.flank_progress[1] - .4:
                self.flank_progress = (tick, gap)
            elif tick - self.flank_progress[0] >= 150:
                # A blocked authored segment hands navigation back to the normal map route.
                self.flank_phase = None
                return action
        else:
            point = pos
            focus = CROSSING if self.flank_phase == 'hold' else ADVANCE[-1][1]

        if self.flank_last_seen and tick-self.flank_last_seen[0] <= 120:
            focus = self.flank_last_seen[1]
        yaw = math.atan2(me['y']-focus[1], focus[0]-me['x'])
        rate = clip(angle(yaw - me['yaw']) / .15)
        direction = math.atan2(me['y']-point[1], point[0]-me['x'])
        relative = direction - me['yaw'] - .10 * rate
        return dict(move_forward=math.cos(relative) if moving else 0.,
                    move_right=-math.sin(relative) if moving else 0.,
                    yaw_rate=rate, pitch_rate=clip(-me['pitch']/.10), weapon_slot=0)
