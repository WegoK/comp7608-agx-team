"""Horizontal view on ordinary movement in the AGX game. The navigator owns the feet."""
import math

from contact_view import redirect
from molo_b_entry import office_door_focus
from opening_sightings import ROWS
from lane_view import lane_target


NEVAIO = 'nevaio-r3-v54'
DUST2 = 'dust2-cs2-v54'
CELL = 5.0
INDEX = {}
for map_id, rows in ROWS.items():
    for row in rows:
        cell = (map_id, math.floor(row[0] / CELL), math.floor(row[1] / CELL))
        INDEX.setdefault(cell, []).append(row)


def wrap(a):
    return math.atan2(math.sin(a), math.cos(a))


def sighting_at(map_id, x, y, z, direction):
    gx, gy = math.floor(x / CELL), math.floor(y / CELL)
    best_cost = math.inf
    target = None
    for i in range(gx-1, gx+2):
        for j in range(gy-1, gy+2):
            for qx,qy,qz,heading,tx,ty,_ in INDEX.get((map_id,i,j), ()):
                if abs(z-qz)>1.5:
                    continue
                d = math.hypot(x-qx, y-qy)
                error = abs(wrap(direction-heading))
                cost = d + 3*error
                if d<=4 and error<=math.pi/6 and cost<best_cost and math.hypot(tx-x,ty-y)>2:
                    best_cost, target = cost, (tx,ty)
    return target


class OpeningView:
    def __init__(self):
        self.scope = None
        self.target = None
        self.applied = None
        self.start = None
        self.contact_tick = None

    def apply(self, obs, action, recovering=False):
        self.applied = None
        scope = (obs.get('map_id'), obs['round_index'], obs['seat'], obs['side'])
        if scope != self.scope or obs['phase'] != 'live':
            self.scope = scope
            self.target = self.start = self.contact_tick = None
        if obs['phase'] != 'live':
            return action
        tick = obs['match_tick']
        if self.start is None:
            self.start = tick
        if obs.get('visible'):
            self.contact_tick = tick
        me = obs['me']
        # Reuse matching public landmarks after a temporary loss has expired.
        fwd, right = action.get('move_forward', 0.), action.get('move_right', 0.)
        if ((self.contact_tick is not None and tick-self.contact_tick <= 120) or tick-self.start<75 or not me['alive']
                or obs['bomb']['state'] not in ('held','unknown') or recovering
                or me.get('blind_ticks') or not me.get('grounded') or me.get('movement_mode','ground')!='ground'
                or any(action.get(k) for k in ('use','fire','reload','jump','climb','sprint','buy','throw'))
                or action.get('ladder','none')!='none' or math.hypot(fwd,right)<.30):
            self.target = None
            return action
        x, y, z, yaw = me['x'], me['y'], me['z'], me['yaw']
        direction = yaw-math.atan2(right, fwd)
        map_id = scope[0]
        if obs['side']=='defend':
            # Virtual Nevaio's equipment-to-equipment_n edge. The recorded
            # repeat contact came from the clean_s -> clean_e horizontal span.
            if not (map_id==NEVAIO and 115.5<=x<=120.5 and 72<=y<=85
                    and abs(wrap(direction+math.pi/2))<math.pi/5):
                self.target = None
                return action
            target = (93., 65.)
            reason = 'nevaio_corridor'
        else:
            # Keep the existing specific B-entry routine when the avatar uses
            # its validated Dust2 corridor. Bomb interaction owns planted phases.
            if map_id==DUST2 and 140<=x<=160 and 39<=y<=63 and 18.5<z<21.8:
                self.target = None
                return action
            # Only while moving into B from the drill entrance on Nevaio's floor.
            if (map_id == NEVAIO and obs['bomb']['state'] == 'held'
                    and 46.0 <= x <= 53.5 and 27.0 <= y <= 36.5 and abs(z) < .6
                    and abs(wrap(direction - math.atan2(y - 26.0, 52.0 - x))) <= .75):
                self.target, self.applied = (86.0, 18.0), 'nevaio_warm_hall'
                return redirect(obs, action, self.target)
            entry_focus = office_door_focus(obs, direction)
            if entry_focus is not None:
                self.target, self.applied = entry_focus, 'molo_b_office_door'
                return redirect(obs, action, entry_focus)
            target = sighting_at(map_id,x,y,z,direction)
            reason = 'attack_landmark'
            assigned = (obs['round_index'] + obs['seat'] % 2) % 2
            if target is None and (map_id, assigned) in (('molo-r3-v54',1), ('nevaio-r3-v54',0)):
                target, limit = lane_target(map_id, x, y, z, direction, self.target)
                reason = 'lane_landmark'
        if target is None:
            self.target = None
            return action
        self.target = target
        want = math.atan2(y-target[1],target[0]-x)
        if reason == 'lane_landmark':
            # Limit the excursion from this route leg; forward remains inside
            # the camera even when the selected side landmark lies far away.
            offset = max(-limit, min(limit, wrap(want - direction)))
            # Smoothly regain forward coverage twice per four seconds.
            offset *= .5 - .5 * math.cos((tick-self.start)*math.pi/60.)
            want = direction + offset
        rate = max(-1.,min(1.,wrap(want-yaw)/.15))
        # The three physics substeps apply yaw before translation. Rotate the
        # body-frame controls at their mean yaw to preserve the requested XY
        # direction while turning. The input vector's norm remains unchanged.
        turn = .10*(rate-action.get("yaw_rate",0.)) if reason=="lane_landmark" else .10*rate
        c,s = math.cos(turn),math.sin(turn)
        self.applied = reason
        return dict(action, yaw_rate=rate, move_forward=c*fwd-s*right,
                    move_right=s*fwd+c*right)
