"""Borgo item-return legs adjoining B in the published navigation graph."""
import math

from borgo_landmarks import B_TRANSFER
from opening_view import wrap


def near_leg(me, course, start, end):
    dx, dy = end[0]-start[0], end[1]-start[1]
    length_sq = dx*dx + dy*dy
    if length_sq < 1e-6 or abs(wrap(course - math.atan2(-dy, dx))) > math.pi/6:
        return False
    along = ((me['x']-start[0])*dx + (me['y']-start[1])*dy)/length_sq
    along = max(0., min(1., along))
    height = start[2] + along*(end[2]-start[2])
    return (abs(me['z']-height) <= 1.5 and
            math.hypot(me['x']-start[0]-along*dx, me['y']-start[1]-along*dy) <= 4.)


def heard_side_target(obs, junctions):
    # A game sound has a stereo label and a range band, without team or location.
    # Select among mapped junctions only when the sound indicates one side.
    sides = {s['direction'] for s in obs.get('sounds', ()) if s.get('type') == 'gunshot'
             and s.get('direction') in ('left','right') and s.get('distance_band') in ('near','mid','far')}
    if len(sides) != 1:
        return None
    side = next(iter(sides))
    me = obs['me']
    options = []
    for point in junctions:
        dx, dy = point[0]-me['x'], me['y']-point[1]
        if math.hypot(dx,dy) < 2:
            continue
        relative = wrap(math.atan2(dy,dx) - me['yaw'])
        stereo = math.sin(relative)
        if (side == 'left' and stereo > .2) or (side == 'right' and stereo < -.2):
            options.append((abs(relative), point))
    return min(options, key=lambda p:p[0])[1] if options else None


class JunctionView:
    def __init__(self):
        self.hint = None

    def sighting(self, player, obs, course):
        me, nodes = obs['me'], player.nodes
        ids = ('mill_yard', 'B', 'service_yard', 'logistics_w', 'mill_reform', 'service')
        if any(node not in nodes for node in ids):
            return None, None
        mill, site, service, rear, mill_turn, service_turn = (nodes[node] for node in ids)
        # Both directions of the yard crossing plus the existing sheltered
        # transition into B. Each leg shares the mapped rear entrance at B.
        legs = ((mill,site),(site,mill),(site,service),(B_TRANSFER[0],site))
        if not any(near_leg(me,course,a,b) for a,b in legs):
            self.hint = None
            return None, None
        scope = (obs['round_index'], obs['seat'], obs['bomb'].get('id'))
        tick = obs['match_tick']
        point = heard_side_target(obs, (rear,mill_turn,service_turn))
        if point is not None:
            self.hint = (scope,tick,point)
        if self.hint and self.hint[0] == scope and 0 <= tick-self.hint[1] <= 36:
            return self.hint[2], 'sound_junction'
        return rear, 'public_junction'
