"""Use a recently walked, screened position during a Molo magazine change."""
from collections import deque
import math

from contact_view import redirect
from molo_player import MAP, clear_segment


def screened(position, contacts, boxes):
    x, y, z = position
    for ex, ey, eye_z in contacts:
        distance = max(1., math.hypot(ex - x, ey - y))
        side_x = .30 * (ey - y) / distance
        side_y = -.30 * (ex - x) / distance
        for side in (-1, 1):
            for height in (.85, 1.65):
                sample = (x + side * side_x, y + side * side_y, z + height)
                if clear_segment((ex, ey, eye_z), sample, boxes):
                    return False
    return True


class MoloReloadMixin:
    def __init__(self):
        super().__init__()
        self.reload_scope = None
        self.reload_trail = deque(maxlen=32)
        self.reload_contacts = ()
        self.reload_seen = -1000
        self.reload_goal = None
        self.reload_event = None

    def act(self, obs):
        action = super().act(obs)
        me = obs['me']
        scope = (obs['map_id'], obs['round_index'], obs['seat'])
        if self.reload_scope != scope or not me['alive'] or obs['phase'] != 'live':
            self.reload_scope = scope
            self.reload_trail.clear()
            self.reload_contacts = ()
            self.reload_goal = self.reload_event = None
            self.reload_seen = -1000
        if obs['map_id'] != MAP or obs['phase'] != 'live' or not me['alive']:
            return action
        pos = tuple(me[k] for k in 'xyz')
        tick = obs['match_tick']
        if me['grounded'] and me.get('movement_mode', 'ground') == 'ground':
            if not self.reload_trail or math.dist(pos, self.reload_trail[-1]) >= .40:
                self.reload_trail.append(pos)
        else:
            return action
        if obs['visible'] and not me.get('blind_ticks'):
            self.reload_contacts = tuple((p['x'], p['y'], p['z'] + (.95 if p['crouch'] else 1.62))
                                         for p in obs['visible'])
            self.reload_seen = tick
        slot = me['active_slot']
        gun = me['weapons'][slot] if slot in (0, 1) else None
        until = (gun or {}).get('reload_until') or 0
        if (until <= tick or action.get('use') or me.get('blind_ticks')
                or action.get('weapon_slot', slot) != slot or not self.reload_contacts
                or tick - self.reload_seen > 180):
            self.reload_goal = self.reload_event = None
            return action
        if self.reload_event != until:
            self.reload_event = until
            self.reload_goal = None
            # Each candidate was previously reached by this seat. The chord must
            # also be clear, so this shortcut cannot cut across an intervening wall.
            for target in reversed(self.reload_trail):
                if (math.dist(pos, target) <= 7.5 and abs(target[2] - pos[2]) <= .55
                        and clear_segment((*pos[:2], pos[2] + .65),
                                          (*target[:2], target[2] + .65), self.molo_boxes, .34)
                        and screened(target, self.reload_contacts, self.molo_boxes)):
                    self.reload_goal = target
                    break
        if self.reload_goal is None:
            return action
        if not obs['visible']:
            focus = min(self.reload_contacts, key=lambda p: math.dist(p[:2], pos[:2]))
            action = redirect(obs, action, focus)
        dx, dy = self.reload_goal[0] - pos[0], self.reload_goal[1] - pos[1]
        distance = math.hypot(dx, dy)
        heading = math.atan2(-dy, dx) - (me['yaw'] + .10 * action.get('yaw_rate', 0.))
        speed = min(1., distance / .45) if distance > .08 else 0.
        return dict(action, move_forward=speed * math.cos(heading), move_right=-speed * math.sin(heading),
                    crouch=distance < .4, walk=False, sprint=False, jump=False)
