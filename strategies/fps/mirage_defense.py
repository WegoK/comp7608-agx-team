"""Pre-plant CT movement on the AGX Mirage map."""
import math

import mirage_a_route
import mirage_b_route
from starter_player import angle, clip

ROUTES = {'A': mirage_a_route, 'B': mirage_b_route}


class DefenseOpening:
    def __init__(self):
        self.task = None

    def follow(self, obs, site, action):
        me = obs['me']
        pos = (me['x'], me['y'], me['z'])
        tick = obs['match_tick']
        task = (obs['round_index'], obs['seat'], site)
        route = ROUTES[site]
        if self.task != task:
            self.task = task
            self.index = 0
            self.at_hold = False
            self.retries = 0
            self.recover_until = -1
            self.last_tick = -1
            self.last_jump = -1000
        path = route.PATH
        last = len(path) - 1
        previous = self.index
        while self.index < last:
            point = path[self.index]
            if math.dist(pos[:2], point[:2]) > .65 or abs(pos[2] - point[2]) > 1.15:
                break
            self.index += 1
        point = path[self.index]
        distance = math.dist(pos[:2], point[:2])
        at_end = self.index == last and abs(pos[2]-point[2]) < .7
        self.at_hold = at_end and distance <= (.65 if self.at_hold else .40)
        if self.last_tick != tick-3 or self.index != previous or self.at_hold:
            self.best = distance
            self.progress_tick = tick
            self.recover_until = -1
        self.last_tick = tick
        if self.at_hold:
            look = route.LOOK
            bearing = math.atan2(pos[1]-look[1], look[0]-pos[0])
            pitch = math.atan2(look[2] - pos[2] - 1.62, math.dist(pos[:2], look[:2]))
            action.update(move_forward=0., move_right=0., walk=False,
                          yaw_rate=clip(angle(bearing-me['yaw'])/.15),
                          pitch_rate=clip((pitch-me['pitch'])/.10))
            return action
        if distance < self.best-.25:
            self.best, self.progress_tick = distance, tick
        if tick >= self.recover_until and tick-self.progress_tick >= 87:
            self.retries += 1
            self.recover_until = tick+36
            self.progress_tick, self.best = tick, distance
        bearing = math.atan2(pos[1]-point[1], point[0]-pos[0])
        heading = bearing
        if tick < self.recover_until:
            if tick < self.recover_until-24:
                heading += math.pi
            else:
                sign = 1 if (obs['seat']+self.retries) % 2 else -1
                heading += sign*math.pi/2
        speed = min(1.,distance/1.3) if self.index==last else 1.
        yaw_rate = clip(angle(bearing-me['yaw'])/.15)
        # The three physics ticks turn the body before applying its local movement.
        relative = heading - me['yaw'] - .10*yaw_rate
        action.update(move_forward=speed*math.cos(relative), move_right=-speed*math.sin(relative),
                      yaw_rate=yaw_rate, pitch_rate=clip(-me['pitch']/.10), walk=False)
        zone = getattr(route, 'JUMP_ZONE', None)
        if (zone and self.index in route.JUMP_TARGETS and me['grounded']
                and tick >= self.recover_until and tick-self.last_jump >= 33
                and zone[0] <= pos[0] <= zone[1] and zone[2] <= pos[1] <= zone[3]):
            action['jump'] = True
            self.last_jump = tick
        return action
