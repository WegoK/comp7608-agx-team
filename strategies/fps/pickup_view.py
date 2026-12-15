"""Use a local Borgo sightline while following a route to a dropped game item."""
import math

from borgo_routes import ROUTES
from borgo_pickup_junctions import JunctionView
from contact_view import redirect
from objectives import known_position
from opening_view import sighting_at, wrap

BORGO = 'borgo-r3-v54'
# The look attached to a waypoint is active on the incoming leg.
MARKED_LEGS = [(a, b, look) for plan in ROUTES['attack'].values()
               for a, b, look in zip(plan['path'], plan['path'][1:], plan['looks'][1:])
               if look is not None]


def leg_sighting(x, y, z, direction):
    best_cost, target = math.inf, None
    for a, b, look in MARKED_LEGS:
        dx, dy = b[0] - a[0], b[1] - a[1]
        length_sq = dx*dx + dy*dy
        if length_sq < 1e-6:
            continue
        error = abs(wrap(direction - math.atan2(-dy, dx)))
        if error > math.pi/6:
            continue
        fraction = max(0., min(1., ((x-a[0])*dx + (y-a[1])*dy)/length_sq))
        level = a[2] + fraction*(b[2]-a[2])
        distance = math.hypot(x-a[0]-fraction*dx, y-a[1]-fraction*dy)
        cost = distance + 3*error
        if (distance <= 4. and abs(z-level) <= 1.5 and cost < best_cost
                and math.hypot(x-look[0], y-look[1]) > 2.):
            best_cost, target = cost, look
    return target


class PickupView:
    def __init__(self):
        self.junctions = JunctionView()
        self.scope = None
        self.previous_state = None
        self.drop_tick = -1
        self.drop_focus = None
        self.applied = None

    def apply(self, player, obs, action):
        self.applied = None
        me, item = obs['me'], obs['bomb']
        scope = (obs['map_id'], obs['round_index'], obs['seat'], obs['side'])
        if self.scope != scope or obs['phase'] != 'live' or not me['alive']:
            self.scope = scope
            self.previous_state = self.drop_focus = None
        if scope[0] != BORGO or scope[3] != 'attack' or obs['phase'] != 'live' or not me['alive']:
            return action

        state, tick = item['state'], obs['match_tick']
        x, y, z, yaw = me['x'], me['y'], me['z'], me['yaw']
        if state == 'world' and self.previous_state == 'held':
            self.drop_focus = (x + 24*math.cos(yaw), y - 24*math.sin(yaw))
            self.drop_tick = tick
        self.previous_state = state
        if state != 'world':
            self.drop_focus = None
            return action
        if obs['visible'] or player.contact_view.mode:
            self.drop_focus = None
            return action
        fwd, right = action.get('move_forward', 0.), action.get('move_right', 0.)
        if (me['carrying_bomb'] or known_position(item) is None or not player.ordinary_move
                or me.get('blind_ticks') or not me.get('grounded')
                or me.get('movement_mode', 'ground') != 'ground' or action.get('ladder', 'none') != 'none'
                or any(action.get(k) for k in ('use','buy','fire','reload','jump','throw','climb','sprint'))
                or math.hypot(fwd, right) < .30):
            return action

        # World direction of the navigator's three physics substeps.
        course = yaw + .10*action.get('yaw_rate', 0.) - math.atan2(right, fwd)
        target = sighting_at(BORGO, x, y, z, course)
        source = 'sighting'
        if target is None:
            target = leg_sighting(x, y, z, course)
            source = 'route_leg'
        if target is None:
            target, source = self.junctions.sighting(player, obs, course)
        if target is None:
            return action
        if self.drop_focus is not None and tick - self.drop_tick <= 72:
            target, source = self.drop_focus, 'handoff'
        result = redirect(obs, action, target)
        if result is not action:
            self.applied = source
        return result
