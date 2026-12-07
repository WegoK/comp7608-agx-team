"""R11 combines R10 map routes with observed dropped-item and planted-objective tasks."""
import math

from r09_player import Candidate as R09
from starter_player import angle, clip
from borgo_landmarks import carrier_in_service, support_steps
from borgo_routes import ROUTES
from recovered_route import plan_recovery
from objectives import RetakeSearch, known_position
from opening_view import OpeningView
from mirage_hold import MirageBHold
from retake_decision import RetakeMixin, MIRAGE
from mirage_defense import DefenseOpening
from contact_view import ContactView
from pickup_view import PickupView
from game_lanes import route as lane_route
from early_proxy import SiteState

MAP = 'borgo-r3-v54'


def xyz(me):
    return (me['x'], me['y'], me['z'])


def bearing(pos, target):
    return math.atan2(pos[1]-target[1], target[0]-pos[0])


class V8Candidate(R09):
    def __init__(self):
        super().__init__()
        self.route_key = None
        self.terminal_use = False
        self.scope = None
        self.search = RetakeSearch()
        self.exit_scope = None
        self.exit_path = []
        self.passed_b_entrance = False
        self.recovering_drop = False
        self.recovered_carrier = False
        self.recovered_goal = None
        self.previous_ground_item = False

    def act(self, obs):
        scope = (obs.get('map_id'), obs['round_index'], obs['seat'], obs['side'])
        if (scope != self.scope or obs.get('map_id') != MAP or obs['phase'] != 'live'
                or not obs['me']['alive'] or obs['bomb']['state'] == 'planted'):
            self.route_key = None
            self.terminal_use = False
        active = obs['phase'] == 'live' and obs['me']['alive'] and obs['side'] == 'attack'
        if scope != self.scope or not active:
            self.recovering_drop = self.recovered_carrier = False
        elif obs['me'].get('carrying_bomb'):
            self.recovered_carrier = self.recovering_drop or self.previous_ground_item or self.recovered_carrier
            self.recovering_drop = False
        else:
            self.recovered_carrier = False
            if obs['bomb']['state'] != 'world':
                self.recovering_drop = False
        self.previous_ground_item = active and obs.get('map_id') == MAP and obs['bomb']['state'] == 'world'
        if not self.recovered_carrier:
            self.recovered_goal = None
        self.scope = scope
        action = super().act(obs)
        me = obs['me']
        if self.pickup_phase != 'to_site' and self.recovered_carrier and obs.get('map_id') == MAP:
            here = xyz(me)
            if any(math.dist(here, site['center']) < .85 * site['radius'] for site in self.sites):
                return dict(weapon_slot=action.get('weapon_slot', 0), use='plant', crouch=True)
        if (self.pickup_phase != 'to_site' and obs.get('map_id') == MAP and obs['phase'] == 'live' and me['alive']
                and obs['side'] == 'attack' and me.get('carrying_bomb')
                and obs['bomb']['state'] != 'planted'):
            site = self.sites[(obs['round_index'] + obs['seat'] % 2) % len(self.sites)]['id']
            # Match R09's plant-before-combat priority at the tested new legal point.
            gap = math.dist(xyz(me), ROUTES['attack'][site]['plant'])
            if gap < (.9 if self.terminal_use else .7):
                self.terminal_use = True
                return dict(weapon_slot=action.get('weapon_slot', 0), use='plant', crouch=True)
        self.terminal_use = False
        return action

    def retake(self, obs, goal, action):
        bomb = obs['bomb']
        if self.last_plant is None:
            goal, scanning = self.search.choose(obs, self.sites)
            if scanning:
                self.path, self.goal = [], goal
                self.last_position, self.stuck = None, 0
                action.update(move_forward=0., move_right=0., walk=False,
                              yaw_rate=1., pitch_rate=clip((-0.65 - obs['me']['pitch']) / .1))
                return action
        if obs.get('map_id') == MAP:
            # The route to a Borgo hold ends behind scenery, across from its closest
            # navigation node. Retrace the traversed approach before using the graph.
            pos = xyz(obs['me'])
            scope = (obs['round_index'], obs['seat'], bomb.get('fuse_end_tick'))
            if self.exit_scope != scope:
                self.exit_scope, self.exit_path = scope, []
                for route in ROUTES['defend'].values():
                    path = route['path']
                    if math.dist(pos, path[-1]) <= 3.0:
                        self.path = []
                        self.exit_path = list(reversed(path[-3:-1]))
                        break
            while self.exit_path and math.dist(pos, self.exit_path[0]) <= .75:
                self.exit_path.pop(0)
            if self.exit_path:
                target = self.exit_path[0]
                yaw = bearing(pos, target)
                delta = angle(yaw - obs['me']['yaw'])
                self.goal = list(goal)
                action.update(move_forward=math.cos(delta), move_right=-math.sin(delta),
                              yaw_rate=clip(delta/.15), pitch_rate=clip(-obs['me']['pitch']/.10), walk=False)
                return action
        if (self.search.from_a_car and self.last_plant is None
                and self.sites[self.search.site_index]['id'] == 'B'):
            me = xyz(obs['me'])
            if me[1] > 87:
                self.passed_b_entrance = False
            if not self.passed_b_entrance:
                gate = self.nodes.get('1564')  # public walk node at the lower B entrance
                if gate is not None and math.dist(me, gate) > 2.0:
                    goal = gate
                else:
                    self.passed_b_entrance = True
        if self.goal != list(goal) or not self.path:
            self.reset_navigation()
            route = self._detour(xyz(obs['me']), goal, None, obs['match_tick'])
            if route:
                self.path, self.goal = route, list(goal)
        action = super().move(obs, goal, action)
        length = math.hypot(action.get('move_forward', 0), action.get('move_right', 0))
        if abs(length - 0.75) < 1e-6:
            action['move_forward'] /= length
            action['move_right'] /= length
        action['walk'] = False
        return action

    def move(self, obs, goal, action):
        bomb = obs['bomb']
        if obs['side'] == 'defend' and bomb['state'] == 'planted':
            return self.retake(obs, goal, action)
        if obs['side'] == 'attack' and not obs['me'].get('carrying_bomb') and bomb['state'] == 'world':
            dropped = known_position(bomb)
            if dropped is not None:
                self.recovering_drop = True
                return super().move(obs, dropped, action)
        if obs.get('map_id') == MAP and self.recovered_carrier:
            if self.recovered_goal is None:
                self.recovered_goal, self.path = plan_recovery(self, xyz(obs['me']))
                self.goal = self.recovered_goal
            return super().move(obs, self.recovered_goal, action)
        if obs.get('map_id') != MAP or bomb['state'] == 'planted':
            return super().move(obs, goal, action)
        side, me, tick = obs['side'], obs['me'], obs['match_tick']
        site = self.sites[(obs['round_index'] + obs['seat'] % 2) % len(self.sites)]['id']
        plan = ROUTES[side][site]
        key = (obs['round_index'], obs['seat'], side, site)
        pos = xyz(me)
        if self.route_key != key:
            self.route_key = key
            self.borgo_service_support = None
            self.index = 0
            self.anchor = pos
            self.anchor_tick = tick
            self.last_nav_tick = tick
            self.backoff_until = -1
            self.recoveries = 0
            self.terminal_use = False
        if tick-self.last_nav_tick > 3:
            self.anchor, self.anchor_tick = pos, tick
        self.last_nav_tick = tick
        carrying = side=='attack' and me['carrying_bomb']
        path = plan['path']
        looks = plan.get('looks', ())
        extension = plan.get('carrier_path', ())
        if side == 'attack' and not carrying:
            # Select once, at the shared turn. A carrier still in the service
            # corridor can need a recovery back across this same play area.
            if site == 'B' and self.borgo_service_support is None and (
                    self.index > 8 or (self.index == 8 and math.dist(pos[:2], path[8][:2]) <= .75)):
                self.borgo_service_support = carrier_in_service(obs['bomb'])
            path, looks, extension = support_steps(plan, self.borgo_service_support)
        common_steps = len(path)
        if side == 'attack':
            path = [*path, *extension]
            self.index = min(self.index, len(path))
        last = len(path) if side=='attack' else len(path)-1
        # The branch for the carrier is reevaluated on every tick, including a pickup at the site.
        terminal = plan['plant' if carrying else 'support'] if side=='attack' else path[-1]
        while self.index < last and math.dist(pos[:2], path[self.index][:2]) <= .75:
            self.index += 1
            self.anchor, self.anchor_tick = pos, tick
        point = terminal if self.index == last else path[self.index]
        gap = math.dist(pos, point)
        arrived = self.index == last and gap < (.60 if side=='attack' else .16)
        if arrived:
            yaw = bearing(pos,plan['look'])
            action.update(move_forward=0.,move_right=0.,walk=False,yaw_rate=clip(angle(yaw-me['yaw'])/.15),
                          crouch=side=='attack',pitch_rate=clip(-me['pitch']/.10))
            if carrying:
                action['use'] = 'plant'
                self.terminal_use = True
            self.anchor, self.anchor_tick = pos, tick
            return action
        if math.dist(pos,self.anchor) > .65:
            self.anchor, self.anchor_tick = pos, tick
        if tick-self.anchor_tick > 120 and tick >= self.backoff_until:
            self.backoff_until = tick+42
            self.recoveries += 1
            self.anchor, self.anchor_tick = pos, tick
        heading = bearing(pos, point)
        if tick < self.backoff_until:
            elapsed = 42 - (self.backoff_until - tick)
            sign = 1 if (obs['seat']+self.recoveries)%2 else -1
            return self.escape_step(action, me, elapsed, heading, sign)
        # If a physical push takes the avatar far from its current segment, let R09
        # navigate back to this same waypoint; never skip walls by nearest-node distance.
        if self.index:
            start = path[self.index-1]
            dx,dy = point[0]-start[0],point[1]-start[1]
            lam = max(0.,min(1.,((pos[0]-start[0])*dx+(pos[1]-start[1])*dy)/max(dx*dx+dy*dy,1e-8)))
            if math.hypot(pos[0]-start[0]-lam*dx,pos[1]-start[1]-lam*dy)>4:
                return super().navigate(obs,list(point),action)
        if side == 'attack' and self.index >= common_steps:
            look = (plan['support_focus'](pos) if not carrying and 'support_focus' in plan
                    else plan['look'])
        else:
            look = (looks[self.index] if side=='attack' and self.index<last else None) or point
        magnitude = min(1.,gap/1.5) if side=='defend' and self.index==last else 1.
        delta = heading-me['yaw']
        action.update(move_forward=magnitude*math.cos(delta),move_right=-magnitude*math.sin(delta),
                      walk=False,yaw_rate=clip(angle(bearing(pos,look)-me['yaw'])/.15),
                      pitch_rate=clip(-me['pitch']/.1))
        return action


from molo_player import MoloMixin


class BaseCandidate(RetakeMixin, V8Candidate):
    def __init__(self):
        super().__init__()
        self.backoff_until = -1
        self.opening_view = OpeningView()
        self.mirage_hold = MirageBHold()
        self.mirage_defense = DefenseOpening()
        self.contact_view = ContactView()
        self.pickup_view = PickupView()
        self.site_state = SiteState()
        self.lane_map = None
        self.ordinary_move = False

    def act(self, obs):
        self.ordinary_move = False
        self.lane_map = obs.get("map_id") if (obs.get("side") == "attack" and
            obs["bomb"]["state"] in ("held","unknown") and obs["phase"] == "live") else None
        action = super().act(obs)
        action = self.opening_view.apply(obs, action, recovering=not self.ordinary_move)
        action = self.mirage_hold.apply(obs, action)
        action = self.site_state.apply(self, obs, action)
        moving = self.ordinary_move or (self.site_state.task is not None and not self.site_state.holding)
        action = self.contact_view.apply(obs, action, ordinary_move=moving, live_start=self.first_live)
        action = self.pickup_view.apply(self, obs, action)
        if action.get('walk'):
            action['walk'] = False
        return action

    def route(self, start, goal):
        path = super().route(start, goal)
        if self.lane_map is not None:
            return lane_route(self.lane_map, start, goal, path)
        return path

    def move(self, obs, goal, action):
        if (obs.get('map_id') == MIRAGE and obs['side'] == 'defend'
                and obs['bomb']['state'] != 'planted'):
            site = self.sites[(obs['round_index'] + obs['seat'] % 2) % len(self.sites)]['id']
            result = self.mirage_defense.follow(obs, site, action)
            self.ordinary_move = obs["match_tick"] >= self.mirage_defense.recover_until
            return result
        recovering = self.escape is not None or self.stuck > 20 or obs['match_tick'] < self.backoff_until
        result = super().move(obs, goal, action)
        self.ordinary_move = not (recovering or self.escape is not None or self.stuck > 20
                                  or obs['match_tick'] < self.backoff_until)
        return result


from nevaio_support import NevaioSupportMixin


from recovery_control import RecoveryMixin


from molo_reload import MoloReloadMixin


from molo_flank import MoloFlankMixin


from dust2_player import DustOpeningMixin
from dust_b_entry import DustBEntryMixin


class Candidate(DustOpeningMixin, DustBEntryMixin, MoloReloadMixin, MoloFlankMixin, RecoveryMixin, NevaioSupportMixin, MoloMixin, BaseCandidate):
    pass


_player = Candidate()


def init(context):
    global _player
    _player = Candidate()


def act(observation):
    return _player.act(observation)
