"""Change site once on a public plant announcement; scan using the seat's own view."""
import math

from objectives import RetakeSearch, known_position
from starter_player import angle, clip

# Walked positions from our own Mirage CT openings. The link through CT spawn
# avoids the common A-to-B and B-to-A dead end in the centre of the nav graph.
MIRAGE = 'mirage-cs2-v54'
A_TO_B = (
    (44.7,88.2), (44.9,86.7), (41.4,81.6), (40.0,75.9),
    (40.7,72.5), (39.5,71.4), (38.8,69.6), (39.1,67.2),
    (39.1,65.3), (39.3,64.5), (42.7,62.7), (47.6,61.2),
    (51.2,58.6), (56.8,57.8), (65.0,57.6), (68.2,60.2),
    (73.8,60.4), (77.3,58.4), (81.3,58.9), (83.0,57.9),
    (83.4,55.9), (84.2,54.2), (89.6,51.1), (92.6,51.2),
    (94.0,51.5), (96.1,51.6), (98.1,51.1), (99.7,49.9),
    (100.3,47.9), (104.0,46.1), (107.1,47.9))
B_TO_A = A_TO_B[::-1]


def near_beep(obs):
    return any(s.get('type') in ('bomb_beep', 'bomb_beep_fast', 'bomb_planted')
               and s.get('distance_band') == 'near' for s in obs.get('sounds', ()))


class CrossSiteSearch(RetakeSearch):
    def __init__(self):
        super().__init__()
        self.target = None
        self.sweep_end = -1
        self.scan_tick = None
        self.switched_back = False
        self.near_confirmed = False
        self.cue_site = None
        self.entry_xy = None
        self.inspection_used = False
        self.inspection_point = None
        self.inspection_end = 0
        self.nav_nodes = self.nav_edges = None

    def inspection(self, obs, sites, pos, tick):
        if self.target != self.cue_site or self.cue_site is None or known_position(obs['bomb']) is not None:
            return None
        if self.inspection_point is not None:
            if tick >= self.inspection_end:
                self.inspection_point = None
            else:
                return list(self.inspection_point), math.dist(pos, self.inspection_point) <= 1.35
        if self.inspection_used or self.scan_tick is None or tick - self.scan_tick < 144:
            return None
        self.inspection_used = True
        if not self.nav_nodes:
            return None
        site = sites[self.target]
        center = site['center']
        origin = min(self.nav_nodes, key=lambda node: math.dist(center, self.nav_nodes[node]))
        # Use one existing neighboring graph point, inside the legal disk and close to
        # the center's floor. Prefer the side furthest from where we received the cue.
        options = [self.nav_nodes[node] for node in self.nav_edges[origin]
                   if 1.35 < math.dist(center, self.nav_nodes[node]) <= site['radius']
                   and abs(center[2] - self.nav_nodes[node][2]) <= 1.25]
        if not options:
            return None
        self.inspection_point = max(options, key=lambda pt: math.dist(self.entry_xy, pt[:2]))
        # The same 2.4 s inspection budget bounds the entire additional visit.
        self.inspection_end = tick + 144
        return list(self.inspection_point), False

    def choose(self, obs, sites):
        bomb, me, tick = obs['bomb'], obs['me'], obs['match_tick']
        key = (obs['map_id'], obs['round_index'], obs['seat'], bomb.get('fuse_end_tick'))
        pos = (me['x'], me['y'], me['z'])
        nearest = min(range(len(sites)), key=lambda i: math.dist(pos, sites[i]['center']))
        gap = math.dist(pos, sites[nearest]['center'])
        if key != self.key:
            self.target = None
            self.scan_tick = None
            self.switched_back = self.near_confirmed = False
            self.sweep_end = -1
            self.cue_site = self.entry_xy = self.inspection_point = None
            self.inspection_used = False
            self.inspection_end = 0
            # Infer a vacated site only when we were actually standing at one.
            if len(sites) == 2 and gap <= sites[nearest]['radius'] + 2:
                self.target = 1-nearest
                self.key = key
                self.from_a_car = False
                self.sweep_end = tick+114
        # The first legal observation may contain the only cue. Initialize the
        # ordinary search once so this observation has a candidate site and deadline.
        first_choice = None
        if obs['map_id'] == MIRAGE and self.target is None and self.key != key:
            first_choice = super().choose(obs, sites)
        if (self.target is None and obs['map_id'] == MIRAGE and self.key == key
                and self.first_deadline is not None and bomb.get('site') is None
                and known_position(bomb) is None
                and any(s.get('type') in ('bomb_beep', 'bomb_beep_fast')
                        and s.get('distance_band') in ('near', 'mid') for s in obs.get('sounds', ()))):
            # The public distance band bounds the possible site, not the item position.
            # Extend the band by each legal site radius when testing possible centers.
            possible = [i for i, site in enumerate(sites)
                        if math.dist(pos[:2], site['center'][:2]) <= 20.0 + site['radius']]
            if len(possible) == 1 and possible[0] == self.site_index:
                self.target = self.cue_site = self.site_index
                self.entry_xy = pos[:2]
                self.near_confirmed = True
                self.first_deadline = None
        if self.target is None:
            if first_choice is not None:
                return first_choice
            return super().choose(obs, sites)
        named = next((i for i,s in enumerate(sites) if s['id']==bomb.get('site')), None)
        if named is not None:
            self.target, self.near_confirmed = named, True
        elif near_beep(obs) and gap <= sites[nearest]['radius']+9:
            self.target, self.near_confirmed = nearest, True
        self.site_index = self.target
        center = list(sites[self.target]['center'])
        arrived = math.dist(pos, center) <= 1.35
        if not arrived:
            self.scan_tick = None
        elif self.scan_tick is None:
            self.scan_tick = tick
        elif (not self.near_confirmed and not self.switched_back and tick-self.scan_tick >= 144):
            seconds_left = ((bomb.get('fuse_end_tick') or tick)-tick)/60.
            other = sites[1-self.target]['center']
            # Recheck a wrong guess only after physically checking the target and
            # only with enough fuse for a transfer plus an uninterrupted use.
            if seconds_left > math.dist(pos,other)/5.1 + (5 if me.get('has_kit') else 10) + 1:
                self.target = self.site_index = 1-self.target
                self.switched_back, self.scan_tick = True, None
                return list(other), False
        probe = self.inspection(obs, sites, pos, tick)
        return probe if probe is not None else (center, arrived)


class RetakeMixin:
    def __init__(self):
        super().__init__()
        self.search = CrossSiteSearch()
        self.transfer_key = None
        self.transfer_path = ()
        self.transfer_index = 0
        self.waypoint_best = math.inf
        self.progress_tick = 0
        self.use_key = self.use_start = None
        self.reposition_until = 0

    def act(self, obs):
        action = super().act(obs)
        if (obs.get('map_id') != MIRAGE or obs['phase'] != 'live' or obs['side'] != 'defend'
                or not obs['me']['alive'] or obs['bomb']['state'] != 'planted'):
            self.use_key = None
            return action
        bomb, me, tick = obs['bomb'], obs['me'], obs['match_tick']
        key = (obs['round_index'], obs['seat'], bomb.get('fuse_end_tick'))
        if self.use_key != key:
            self.use_key, self.use_start, self.reposition_until = key, None, 0
        if bomb.get('defuse_progress') or bomb.get('defuser') == obs['seat']:
            self.use_start = None
            return action
        if self.last_plant is None:
            return action
        if action.get('use') != 'defuse' and tick >= self.reposition_until:
            self.use_start = None
            return action
        if self.use_start is None:
            self.use_start = tick
        # If progress is absent, still allow the entire interaction plus braking.
        # An uninterrupted valid request should already have ended the round.
        if tick-self.use_start > (300 if me.get('has_kit') else 600)+45:
            self.reposition_until = tick+24
            self.use_start = tick+24
        if tick < self.reposition_until:
            goal = self.last_plant[1]
            delta = angle(math.atan2(me['y']-goal[1],goal[0]-me['x'])-me['yaw'])
            if math.hypot(me['x']-goal[0], me['y']-goal[1]) < .4:
                self.reposition_until = 0
                return action
            return dict(weapon_slot=action.get('weapon_slot',0),move_forward=math.cos(delta),
                        move_right=-math.sin(delta),walk=False,yaw_rate=clip(delta/.15))
        return action

    @staticmethod
    def check_departure(action, me):
        # Check the nearby site on departure without delaying the transfer.
        action.update(yaw_rate=1., pitch_rate=clip((-.48-me['pitch'])/.1))

    def retake(self, obs, goal, action):
        if obs['map_id'] != MIRAGE:
            result = super().retake(obs,goal,action)
            if self.search.target is not None and self.last_plant is None and obs['match_tick'] < self.search.sweep_end:
                self.check_departure(result, obs['me'])
            return result
        me, tick = obs['me'], obs['match_tick']
        pos = (me['x'], me['y'], me['z'])
        # Obtain the site choice even if the very first view gives exact coordinates.
        self.search.nav_nodes, self.search.nav_edges = self.nodes, self.edges
        target, scanning = self.search.choose(obs,self.sites)
        coords = known_position(obs['bomb'])
        if self.last_plant is not None:
            coords = list(self.last_plant[1])
        if coords is not None:
            site = min(self.sites,key=lambda s:math.dist(coords,s['center']))
            target, scanning = coords, False
        else:
            site = self.sites[self.search.site_index]
        dest = site['id']
        key = (obs['round_index'],obs['seat'],obs['bomb'].get('fuse_end_tick'),dest)
        if self.transfer_key != key:
            self.transfer_key = key
            path = A_TO_B if dest=='B' else B_TO_A
            closest = min(range(len(path)), key=lambda i:math.dist(pos[:2],path[i]))
            # Otherwise allow the existing navigator to approach from its current zone.
            self.transfer_path = path if math.dist(pos[:2],path[closest])<7.0 else ()
            self.transfer_index = closest
            self.waypoint_best, self.progress_tick = math.inf, tick
        path = self.transfer_path
        if not path:
            return super().retake(obs,target,action)
        while self.transfer_index < len(path) and math.dist(pos[:2],path[self.transfer_index]) < .60:
            self.transfer_index += 1
            self.waypoint_best, self.progress_tick = math.inf,tick
        self.goal = list(target)
        if coords is not None and math.dist(pos,coords) < 6.5:
            point = coords[:2]
        elif self.transfer_index < len(path):
            point = path[self.transfer_index]
        else:
            point = target[:2]
        dx,dy = point[0]-pos[0], point[1]-pos[1]
        gap = math.hypot(dx,dy)
        if scanning and self.transfer_index >= len(path):
            action.update(move_forward=0.,move_right=0.,walk=False,yaw_rate=1.,
                          pitch_rate=clip((-.50-me['pitch'])/.1))
            return action
        if gap < self.waypoint_best-.16:
            self.waypoint_best,self.progress_tick=gap,tick
        delta = angle(math.atan2(-dy,dx)-me['yaw'])
        action.update(move_forward=math.cos(delta),move_right=-math.sin(delta),walk=False,
                      yaw_rate=clip(delta/.15),pitch_rate=clip(-me['pitch']/.1))
        if tick-self.progress_tick>=18 and me.get('grounded'):
            action['jump'] = True
        if coords is None:
            if self.search.target is not None and tick < self.search.sweep_end:
                self.check_departure(action, me)
            elif math.dist(pos,site['center']) < 9:
                face = math.atan2(pos[1]-target[1],target[0]-pos[0])
                action.update(yaw_rate=clip(angle(face-me['yaw'])/.15),
                              pitch_rate=clip((-.30-me['pitch'])/.1))
        return action
