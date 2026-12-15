"""AGX recovery camera. The item navigator retains the feet in both phases."""
import math

from borgo_landmarks import B_STREET
from borgo_pickup_junctions import JunctionView, near_leg
from contact_view import redirect
from objectives import known_position
from starter_player import Player
from lane_view import lane_target
from opening_view import sighting_at, wrap
from recovery_sightlines import CELL, LEVELS


def nearby_reference(map_id, me, course, previous):
    """Select among references with clear sight at the nearby sampled game cell."""
    points, cells = LEVELS[map_id]
    u, v, h = round(me['x']/CELL), round(me['y']/CELL), round(me['z'])
    mask = cells.get((u,v,h), 0)
    if not mask:
        return None
    best = None
    best_cost = math.inf
    while mask:
        bit = mask & -mask
        mask ^= bit
        target = points[bit.bit_length()-1]
        dx, dy = target[0]-me['x'], me['y']-target[1]
        gap = math.hypot(dx,dy)
        offset = abs(wrap(math.atan2(dy,dx)-course))
        # Prefer staying on an established entrance during the sideways portion.
        # Keep the path visible when only new references are available.
        keep = target == previous
        if gap < 4 or offset > (1.57 if keep else 1.20):
            continue
        cost = offset + .019*gap - (.67 if keep else 0.)
        if cost < best_cost:
            best, best_cost = target, cost
    return best


class RecoveryCamera:
    def __init__(self):
        self.scope = None
        self.cancelled_handoff = None
        self.borgo_view = JunctionView()
        self.borgo_path_key = None
        self.borgo_direction = None
        self.focus = None
        self.applied = self.target = self.stage = None

    def borgo_objective_sighting(self, player, obs):
        """Use the original B-yard entrance if the known item is along its public route."""
        me = obs['me']
        goal = known_position(obs['bomb'])
        if goal is None or not player.nodes:
            return None, None
        mill, site, service = (player.nodes[k] for k in ('mill_yard','B','service_yard'))
        # The authored B crossings share this same-level strip of the virtual yard.
        # Test the actual leg below, including its altitude and projection.
        if (not min(mill[0],service[0])-4 <= me['x'] <= max(mill[0],service[0])+4
                or abs(me['y']-site[1]) > 4 or abs(me['z']-site[2]) > 1.5):
            self.borgo_view.hint = None
            return None, None
        legs = ((mill,site),(site,mill),(site,service))
        direct = math.atan2(me['y']-goal[1],goal[0]-me['x'])
        # The old graph's first public leg tells which way this item trip goes
        # when the item itself is visible across a bend. Never change the feet.
        pos = (me['x'],me['y'],me['z'])
        first = min(player.nodes,key=lambda k: math.dist(pos,player.nodes[k]))
        key = (first,tuple(goal))
        if key != self.borgo_path_key:
            self.borgo_path_key = key
            path = Player.route(player, pos, list(goal))
            self.borgo_direction = None
            if len(path)>=3:
                a,b=path[:2]
                self.borgo_direction=math.atan2(a[1]-b[1],b[0]-a[0])
        for direction in (direct,self.borgo_direction):
            if direction is not None and any(near_leg(me,direction,a,b) for a,b in legs):
                return self.borgo_view.sighting(player,obs,direction)
        self.borgo_view.hint = None
        return None,None

    def apply(self, player, obs, action, phase):
        me = obs['me']
        scope = (obs['map_id'],obs['round_index'],obs['seat'],obs['side'])
        self.applied = self.target = self.stage = None
        if scope != self.scope:
            self.cancelled_handoff = None
            self.focus = None
            self.scope = scope
        if (phase not in ('to_item','to_site') or scope[0] not in LEVELS
                or scope[3] != 'attack' or obs['phase'] != 'live' or not me['alive']):
            self.focus = None
            return action
        world = obs['bomb']['state']
        if not ((phase == 'to_item' and world == 'world' and not me['carrying_bomb'])
                or (phase == 'to_site' and world == 'held' and me['carrying_bomb'])):
            self.focus = None
            return action
        self.stage = phase
        handoff = getattr(player,'pickup_handoff',None) if phase == 'to_item' else None
        if handoff and obs['visible']:
            # A newly seen avatar supersedes the pre-drop view for this whole handoff.
            self.cancelled_handoff = handoff
        fwd, right = action.get('move_forward',0.), action.get('move_right',0.)
        if (obs['visible'] or not player.ordinary_move or me.get('blind_ticks') or not me.get('grounded')
                or me.get('movement_mode','ground') != 'ground' or action.get('ladder','none') != 'none'
                or any(action.get(k) for k in ('use','buy','fire','reload','jump','throw','climb','sprint'))
                or math.hypot(fwd,right)<.30):
            self.focus = None
            return action
        # MoloMixin.act executes after the general camera. Keep its legally
        # observed exchange, the pickup transition, or an established local sightline.
        molo_source = getattr(player,'molo_camera',None) if scope[0] == 'molo-r3-v54' else None
        # The feet are already recovering the known item in the service corridor.
        # Keep the open street in view while crossing the B yard.
        if (scope[0] == 'borgo-r3-v54' and phase == 'to_item' and not player.contact_view.mode
                and 13.0 <= me['x'] <= 33.0 and 69.0 <= me['y'] <= 79.0 and abs(me['z']) < 1.0):
            item = known_position(obs['bomb'])
            if item and 36.0 <= item[0] <= 49.0 and 49.0 <= item[1] <= 64.0:
                self.focus = self.target = B_STREET
                self.applied = 'borgo_b_street'
                return redirect(obs, action, B_STREET)
        if (handoff and handoff != self.cancelled_handoff and obs['match_tick'] <= handoff[0]
                and not player.contact_view.mode and molo_source != 'last_exchange'):
            # The eye direction was observed before the teammate's drop. Its
            # validity is independent of the new route issued to the feet.
            self.focus = self.target = handoff[1]
            self.applied = 'pickup_handoff'
            return redirect(obs,action,self.target)
        if molo_source:
            if molo_source == 'last_exchange':
                self.target = player.molo_contact[1:]
            elif molo_source == 'drop_handoff':
                self.target = player.molo_previous_view[1]
            elif player.molo_anchor is not None:
                self.target = player.molo_anchor[-1]
            self.applied = 'r28_' + molo_source
            self.focus = self.target
            return action
        if player.contact_view.mode:
            self.applied = player.contact_view.mode
            self.focus = self.target = player.contact_view.target
            return action
        # R28's authored Borgo drop handoff and direction-matched references
        # already ran on this action. Retain the original action unchanged.
        legacy = player.pickup_view.applied if phase == 'to_item' else None
        alternate = alternate_source = None
        if (phase == 'to_item' and scope[0] == 'borgo-r3-v54'
                and legacy in (None,'public_junction','sound_junction')):
            # Observe local game sounds across both sets of footsteps. Losing
            # the former movement heading does not erase a recent audible cue.
            alternate, alternate_source = self.borgo_objective_sighting(player,obs)
        if legacy and not (legacy=='public_junction' and alternate_source=='sound_junction'):
            self.applied = 'r28_' + legacy
            self.focus = None
            return action
        if phase == 'to_site' and player.opening_view.applied:
            self.applied = 'r28_' + player.opening_view.applied
            self.focus = self.target = player.opening_view.target
            return action
        x,y,z = me['x'],me['y'],me['z']
        course = me['yaw']+.10*action.get('yaw_rate',0.)-math.atan2(right,fwd)
        target,source = alternate,alternate_source
        if target is None:
            target = sighting_at(scope[0],x,y,z,course)
            source = 'sighting'
        if target is None:
            target, _ = lane_target(scope[0],x,y,z,course,self.focus)
            source = 'lane_landmark'
        if target is None:
            target = nearby_reference(scope[0],me,course,self.focus)
            source = 'clear_junction'
        if target is None:
            self.focus = None
            return action
        result = redirect(obs,action,target)
        if result is not action:
            self.focus = self.target = target
            self.applied = source
        return result
