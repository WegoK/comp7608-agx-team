"""Molo game callbacks. Movement, visual contact and objective transitions use this seat's observation."""
import heapq
import math

from contact_view import redirect
from game_lanes import _MAPS, _STEPS, route as lane_route
from starter_player import angle

MAP = 'molo-r3-v54'
LAST_CONTACT_TICKS = 120


def clear_segment(start, end, boxes, radius=0.):
    """Game asset box intersections, in world XYZ. Radius expands horizontal boundaries."""
    for limits in boxes:
        lo, hi = 0., 1.
        for axis, (x, y) in enumerate(zip(start, end)):
            low, high = limits[axis]
            if axis < 2:
                low -= radius
                high += radius
            delta = y-x
            if abs(delta)<1e-8:
                if low <= x <= high:
                    continue
                break
            t0,t1=(low-x)/delta,(high-x)/delta
            lo,hi=max(lo,min(t0,t1)),min(hi,max(t0,t1))
            if hi < lo:
                break
        else:
            return False
    return True


class MoloMixin:
    def __init__(self):
        super().__init__()
        self.molo_scope = None
        self.molo_boxes = []
        self.molo_walk_graph = None
        self.reset_molo()

    def reset_molo(self):
        self.molo_world = False
        self.molo_drop_goal = None
        self.molo_previous_view = None
        self.molo_site = None
        self.molo_contact = None
        self.molo_tally = None
        self.molo_anchor = None
        self.molo_camera = None
        self.molo_last_fire = -1000
        self.molo_exchanged = False
        self.molo_fired_seat = None

    def load_map(self,row):
        super().load_map(row)
        if row.get('id') != MAP:
            return
        self.molo_boxes = [((b['x']-b['w']/2,b['x']+b['w']/2),
                            (b['y']-b['d']/2,b['y']+b['d']/2),(b['z'],b['z']+b['h']))
                           for b in row.get('boxes',[]) if not b['id'].startswith('floor_')]

    def drop_route(self, start, item):
        """Connect two arbitrary points using edges of the baked A/B walking fields."""
        if self.molo_walk_graph is None:
            heights, fields = _MAPS[MAP]
            graph = {}
            for rows in fields.values():
                for y, row in enumerate(rows):
                    for x, step in enumerate(row):
                        if step in '#X':
                            continue
                        dx, dy = _STEPS[int(step)]
                        a = (2*x, 2*y, (ord(heights[y][x])-64)/10)
                        b = (2*(x+dx), 2*(y+dy), (ord(heights[y+dy][x+dx])-64)/10)
                        graph.setdefault(a, set()).add(b)
                        graph.setdefault(b, set()).add(a)
            self.molo_walk_graph = graph
        graph = self.molo_walk_graph

        def attachment(p):
            nearby = sorted((math.dist(p, node), node) for node in graph
                            if abs(node[2]-p[2]) <= .4 and math.dist(p, node) <= 8.)
            return next((node for _, node in nearby if clear_segment(
                (*p[:2], p[2]+.6), (*node[:2], node[2]+.6), self.molo_boxes, .45)), None)

        origin, destination = attachment(start), attachment(item)
        if origin is None or destination is None:
            return []
        best = {origin: 0.}
        previous = {origin: None}
        queue = [(math.dist(origin, destination), 0., origin)]
        while queue:
            _, distance, node = heapq.heappop(queue)
            if distance > best[node]:
                continue
            if node == destination:
                break
            for neighbor in graph[node]:
                candidate = distance + math.dist(node, neighbor)
                if candidate < best.get(neighbor, math.inf):
                    best[neighbor] = candidate
                    previous[neighbor] = node
                    heapq.heappush(queue, (candidate+math.dist(neighbor, destination), candidate, neighbor))
        if destination not in previous:
            return []
        path = []
        node = destination
        while node is not None:
            path.append(node)
            node = previous[node]
        path.reverse()
        result = [list(path[0])]
        last = None
        for a, b in zip(path, path[1:]):
            step = (b[0]-a[0], b[1]-a[1], round(b[2]-a[2], 2))
            if step == last:
                result[-1] = list(b)
            else:
                result.append(list(b))
            last = step
        return result+[list(item)]

    def route(self, start, goal):
        if self.molo_drop_goal is not None and goal == self.molo_drop_goal:
            path = self.drop_route(start, goal)
            if path:
                return path
        return super().route(start, goal)

    def move(self, obs, goal, action):
        # A nearby world item is itself a valid final waypoint. Avoid attaching
        # to a graph node that first sends the player away from a reachable item.
        if (obs.get('map_id')==MAP and obs['side']=='attack' and obs['bomb']['state']=='world'
                and not obs['me']['carrying_bomb'] and obs['bomb'].get('position') is not None):
            pos=tuple(obs['me'][k] for k in 'xyz'); dropped=list(obs['bomb']['position'])
            self.molo_drop_goal = dropped
            if (math.dist(pos,dropped)<=16 and abs(pos[2]-dropped[2])<.4 and clear_segment(
                    (*pos[:2],pos[2]+.6),(*dropped[:2],dropped[2]+.6),self.molo_boxes,.45)):
                self.path=[dropped];self.goal=dropped
        return super().move(obs,goal,action)

    def lane_from(self, start, center):
        route = lane_route(MAP, start, center, [])
        if route:
            return route
        # Near scenery the nearest two-metre cell may lack clearance. Only join
        # a different same-floor cell when the whole connector clears game solids.
        x,y,z=start
        cx,cy=round(x/2),round(y/2)
        candidates=sorted((math.hypot(2*i-x,2*j-y),2*i,2*j) for i in range(cx-6,cx+7) for j in range(cy-6,cy+7))
        for gap,nx,ny in candidates:
            if gap>12.0: break
            path=lane_route(MAP,(nx,ny,z),center,[])
            if path and clear_segment((x,y,z+.6),(nx,ny,path[0][2]+.6),self.molo_boxes,.45):
                return path
        upper = self.nodes['look_ladder_drop_upper']
        if abs(z-upper[2])<=.3 and math.dist(start,upper)<=7:
            lower = self.nodes['look_ladder_drop_lower']
            base = self.nodes['ct']
            tail=lane_route(MAP,base,center,[])
            if tail:
                return [list(upper),list(lower),list(base)]+tail
        # On the thin strip just east of the lookout, join the same-height lane
        # around the top or bottom edge of the stand instead of cutting across it.
        if 134<=x<=136 and 97<=y<=107 and abs(z-2.4)<.3:
            for yy in sorted((97.75,106.25),key=lambda yy:abs(y-yy)):
                joining=[128.,yy,z]
                tail=lane_route(MAP,joining,center,[])
                pivot=[x,yy,z]
                if tail and clear_segment((x,y,z+.6),(x,yy,z+.6),self.molo_boxes,.45) and clear_segment((x,yy,z+.6),(128,yy,z+.6),self.molo_boxes,.45):
                    return [pivot,joining]+tail
        return []

    def recover_site(self,obs):
        me=obs['me'];pos=tuple(me[k] for k in 'xyz')
        choices=[]
        assigned=(obs['round_index']+obs['seat']%2)%len(self.sites)
        for index,site in enumerate(self.sites):
            path=self.lane_from(pos,site['center'])
            if path:
                distance=sum(math.dist(p,q) for p,q in zip([pos]+path,path))
                choices.append((distance, index!=assigned, index, path))
        self.reset_motion();self.reset_navigation();self.stuck=0;self.last_position=None
        self.path=[];self.goal=None;self.molo_anchor=None
        if choices:
            _,_,idx,path=min(choices)
            self.molo_site=self.sites[idx];self.path=path;self.goal=list(self.molo_site['center'])
        else:
            self.molo_site=self.sites[assigned]

    def carrier_focus(self, obs):
        me=obs['me'];x,y,z=(me[k] for k in 'xyz');pos=(x,y,z+1.5)
        if not self.path:return None
        tx,ty=self.path[0][:2];direction=math.atan2(y-ty,tx-x)
        if self.molo_anchor:
            ox,oy,prior,anchor=self.molo_anchor
            if math.hypot(x-ox,y-oy)<2.5 and abs(angle(prior-direction))<.40:
                return anchor
        prev=self.molo_anchor[-1] if self.molo_anchor else None
        best=None
        for node in ('sort_hall','mid','customs','customs_w','customs_n','forklift','forklift_door','warehouse_s','office_door','quay_entry','quay_gate','A','B'):
            tx,ty,tz=self.nodes[node];d=math.hypot(tx-x,ty-y)
            if not 5<d<68: continue
            offset=abs(angle(math.atan2(y-ty,tx-x)-direction))
            if offset>1.4:continue
            score=abs(offset-.55)+abs(d-24)/85-.45*((tx,ty)==prev)
            if best is not None and score>=best[0]:continue
            if clear_segment(pos,(tx,ty,tz+1.3),self.molo_boxes):best=(score,(tx,ty))
        target=best[1] if best else None
        self.molo_anchor=(x,y,direction,target)
        return target

    def act(self,obs):
        scope=(obs.get('map_id'),obs['round_index'],obs['seat'],obs['side'])
        active=scope[0]==MAP and scope[-1]=='attack' and obs['phase']=='live' and obs['me']['alive']
        if self.molo_scope!=scope or not active:
            self.reset_molo();self.molo_scope=scope
        if not active:return super().act(obs)
        me=obs['me'];bomb=obs['bomb'];tick=obs['match_tick'];tally=obs['alive_by_team'][1-obs['team']]
        self.molo_camera=None
        if self.pickup_phase != 'to_site' and self.molo_world and me['carrying_bomb'] and self.sites:self.recover_site(obs)
        acquiring = bomb['state']=='world' and bomb.get('position') is not None
        if acquiring != self.molo_world:
            self.molo_anchor = None
            # The objective changes on the same frame as the opening-camera
            # handler stops. Preserve its reference or the last actual camera
            # heading, even when geometry supplies no named landmark yet.
            self.molo_previous_view = None
            if acquiring:
                heading = me['yaw']
                focus = self.opening_view.target or (me['x']+20*math.cos(heading),me['y']-20*math.sin(heading))
                self.molo_previous_view = (tick, focus)
        self.molo_world=acquiring
        if not acquiring:
            self.molo_drop_goal = None
        if not me['carrying_bomb']:
            self.molo_site=None
            if not acquiring:
                self.molo_anchor=None
        action=super().act(obs)
        if tally!=self.molo_tally or bomb['state']=='planted' or action.get('use')=='plant':
            self.molo_contact=None;self.molo_last_fire=-1000;self.molo_fired_seat=None
        self.molo_tally=tally
        enemies=obs['visible']
        if enemies and not me.get('blind_ticks'):
            enemy=min(enemies,key=lambda p:math.hypot(p['x']-me['x'],p['y']-me['y']))
            if action.get('fire'):
                self.molo_last_fire=tick
                self.molo_exchanged=True
                self.molo_fired_seat=enemy["seat"]
            if self.molo_fired_seat==enemy["seat"] and tick-self.molo_last_fire<=12:
                self.molo_contact=(tick,enemy['x'],enemy['y'])
            return action
        if (me.get('blind_ticks') or me.get('movement_mode','ground')!='ground'
                or bomb['state']=='planted' or any(action.get(k) for k in ('use','buy','throw','climb'))):
            return action
        # Last observed XY remains fixed even when braking, reloading or changing
        # objectives. No fire instruction is added while a target is hidden.
        if self.molo_contact:
            when,tx,ty=self.molo_contact
            if tick-when<=LAST_CONTACT_TICKS:
                self.molo_camera='last_exchange'
                return redirect(obs,action,(tx,ty))
            self.molo_contact=None
        if self.molo_previous_view and acquiring:
            when, target = self.molo_previous_view
            if tick-when <= 60:
                self.molo_camera = 'drop_handoff'
                return redirect(obs, action, target)
            self.molo_previous_view = None
        if (acquiring or self.molo_site or self.pickup_phase == 'to_site' or self.molo_exchanged) and self.ordinary_move and math.hypot(action.get('move_forward',0),action.get('move_right',0))>.3:
            target=self.carrier_focus(obs)
            if target:
                self.molo_camera='drop_landmark' if acquiring else 'carrier_landmark' if self.molo_site or self.pickup_phase == 'to_site' else 'post_exchange_landmark'
                return redirect(obs,action,target)
        return action
