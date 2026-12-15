"""Route an observed ground item and the new carrier's trip in the AGX arena."""
import math

from objectives import known_position
from pickup_lanes import PickupLanes
from pickup_lane_data import BLOCKED_LINKS
from recovery_camera import RecoveryCamera
from starter_player import Player


class RecoveryMixin:
    def __init__(self):
        super().__init__()
        self.pickup_lanes = PickupLanes()
        self.pickup_edges = None
        self.recovery_camera = RecoveryCamera()
        self.pickup_scope = None
        self.pickup_phase = None
        self.pickup_site = None
        self.pickup_point = None
        self.saw_ground = False
        self.ally_held = False
        self.pickup_handoff = None
        self.pickup_anchor = None
        self.pickup_anchor_tick = self.pickup_move_tick = -1
        self.pickup_fallback = False

    def load_map(self, row):
        super().load_map(row)
        self.pickup_lanes.load(row)
        blocked = BLOCKED_LINKS.get(row['id'], ())
        self.pickup_edges = self.edges.copy() if blocked else None
        for start, end in blocked:
            self.pickup_edges[start] = [n for n in self.pickup_edges[start] if n != end]

    def reset_pickup_path(self):
        self.pickup_fallback = False
        self.pickup_anchor = None
        self.path, self.goal = [], None
        self.last_position, self.stuck = None, 0
        self.reset_motion()
        self.reset_navigation()

    def choose_site(self, pos):
        routes = []
        for site in self.sites:
            center = site['center']
            path = self.pickup_lanes.bounded_plan(pos, center, self.public_path)
            if not path and self.map_id == 'molo-r3-v54':
                path = self.lane_from(pos, center)
            if not path:
                path = self.on_pickup_graph(super().route, pos, list(center))
                if len(path) < 2:
                    continue
            distance = sum(math.dist(a,b) for a,b in zip([pos,*path],path))
            routes.append((distance,site['id'],site,path))
        if routes:
            _, _, site, path = min(routes)
            self.path, self.goal = path, list(site['center'])
        else:
            site = min(self.sites, key=lambda s: math.dist(s['center'],pos))
        self.pickup_site = site

    def observe_pickup(self, obs):
        me, bomb = obs['me'], obs['bomb']
        scope = (obs['map_id'], obs['round_index'], obs['seat'], obs['side'])
        if scope != self.pickup_scope or obs['phase'] != 'live' or not me['alive'] or obs['side'] != 'attack':
            self.saw_ground = self.ally_held = False
            self.pickup_phase = self.pickup_point = self.pickup_site = None
            self.pickup_handoff = None
            self.pickup_scope = scope
        if obs['phase'] != 'live' or not me['alive'] or obs['side'] != 'attack':
            return
        previous = self.pickup_phase
        state = bomb['state']
        if state == 'world' and not me['carrying_bomb']:
            if self.ally_held:
                look = (me['x']+24*math.cos(me['yaw']), me['y']-24*math.sin(me['yaw']))
                self.pickup_handoff = (obs['match_tick']+72, look)
            self.saw_ground = True
            seen = known_position(bomb)
            if seen is not None:
                if self.pickup_point is None or math.dist(self.pickup_point, seen) > .30:
                    self.pickup_point = seen
            self.pickup_phase = 'to_item' if self.pickup_point is not None else None
        elif me['carrying_bomb'] and (self.saw_ground or self.ally_held or previous == 'to_site'):
            self.pickup_phase = 'to_site'
            self.saw_ground = False
        else:
            self.pickup_phase = self.pickup_point = None
            self.saw_ground = False
        if self.pickup_phase != 'to_item' or (obs['visible'] and not me.get('blind_ticks')):
            self.pickup_handoff = None
        carrier = bomb.get('carrier')
        self.ally_held = (state == 'held' and not me['carrying_bomb'] and isinstance(carrier,int)
                          and carrier != obs['seat'] and carrier//5 == obs['team'])
        if previous != self.pickup_phase:
            self.reset_pickup_path()
            self.pickup_site = None
        if self.pickup_phase == 'to_site' and self.pickup_site is None and self.sites and self.map_id == scope[0]:
            self.choose_site(tuple(me[k] for k in 'xyz'))

    def act(self, obs):
        # The local SDK can supply numeric scalars from its geometry backend.
        # Normalize only the ground item's public coordinates for this task.
        bomb = obs['bomb']
        if (obs['side'] == 'attack' and bomb['state'] == 'world'
                and known_position(bomb) is None):
            raw = bomb.get('position')
            if isinstance(raw, (tuple,list)) and len(raw) == 3:
                try:
                    if all(not isinstance(v,bool) and math.isfinite(v) for v in raw):
                        obs = dict(obs, bomb=dict(bomb, position=[float(v) for v in raw]))
                except (TypeError, ValueError, OverflowError):
                    pass
        self.observe_pickup(obs)
        action = super().act(obs)
        return self.recovery_camera.apply(self, obs, action, self.pickup_phase)

    def public_path(self, start, goal):
        return self.on_pickup_graph(Player.route, self, start, list(goal))

    def on_pickup_graph(self, callback, *args):
        if self.pickup_edges is None:
            return callback(*args)
        # Only the pickup trip uses the physically validated directed links.
        original = self.edges
        self.edges = self.pickup_edges
        try:
            return callback(*args)
        finally:
            self.edges = original

    def route(self, start, goal):
        if self.pickup_phase in ('to_item', 'to_site') and self.pickup_fallback:
            return self.public_path(start, goal)
        if self.pickup_phase in ('to_item', 'to_site'):
            path = self.pickup_lanes.bounded_plan(start, goal, self.public_path)
            if path:
                return path
        return super().route(start, goal)

    def move(self, obs, goal, action):
        if self.pickup_phase is None:
            return super().move(obs, goal, action)
        if self.pickup_phase == 'to_site' and self.pickup_site is None:
            self.choose_site(tuple(obs['me'][k] for k in 'xyz'))
        target = self.pickup_point if self.pickup_phase == 'to_item' else list(self.pickup_site['center'])
        me, tick = obs['me'], obs['match_tick']
        pos = tuple(me[k] for k in 'xyz')
        if (self.pickup_anchor is None or tick-self.pickup_move_tick > 6
                or math.dist(pos,self.pickup_anchor) > 3.0):
            self.pickup_anchor, self.pickup_anchor_tick = pos, tick
        elif (not self.pickup_fallback and tick-self.pickup_anchor_tick >= 300
                and math.dist(pos,target) > 1.5):
            # Repeated escape/rejoin actions can cycle at a blocked portal.
            # Switch planners only once in this phase, from the actual avatar.
            blocked = self.path[0] if self.path else None
            self.pickup_fallback = True
            self.path = self.on_pickup_graph(self._detour,pos,target,blocked,tick) or self.public_path(pos,target)
            self.goal = list(target)
            self.reset_motion()
        self.pickup_move_tick = tick
        escape = self.escape is not None
        action = self.on_pickup_graph(self.navigate, obs, target, action)
        self.ordinary_move = not (escape or self.escape is not None or action.get('jump') or self.stuck > 20)
        return action
