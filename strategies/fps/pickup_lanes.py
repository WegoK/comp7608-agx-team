"""Local objective routes on the five public AGX game maps."""
import heapq
import math

from molo_player import clear_segment
from pickup_lane_data import BLOCKED_LINKS, DATA


DIRECTIONS = ((1,0),(1,1),(0,1),(-1,1),(-1,0),(-1,-1),(0,-1),(1,-1))
MAX_EXTRA = .28


class PickupLanes:
    def __init__(self):
        self.map_id = None
        self.points = {}
        self.edges = {}
        self.bins = {}
        self.gaps = {}
        self.boxes = []
        self.floors = []
        self.ramps = []
        self.grid = False
        self.source_links = {}

    def load(self, row):
        map_id = row.get('id')
        if self.map_id == map_id:
            return
        self.__init__()
        self.map_id = map_id
        data = DATA.get(map_id)
        if data is None:
            return
        source_points = {n['id']:tuple(n['position']) for n in row['nav']['nodes']}
        self.source_links = {p:set() for p in source_points.values()}
        blocked = BLOCKED_LINKS.get(map_id, ())
        for e in row['nav']['edges']:
            if e['kind'] == 'ladder':
                continue
            a,b=source_points[e['from']],source_points[e['to']]
            if (e['from'], e['to']) not in blocked:
                self.source_links[a].add(b)
            if e['kind']=='walk' and (e['to'], e['from']) not in blocked:
                self.source_links[b].add(a)
        self.grid = bool(row.get('boxes'))
        if self.grid:
            width, heights, masks, gaps = data
            for i, height in enumerate(heights):
                if not height or not masks[i]:
                    continue
                self.points[i] = (2*(i % width), 2*(i//width), (height-1)/10)
                self.gaps[i] = gaps[i]/4
                self.edges[i] = [i+dx+width*dy for bit,(dx,dy) in enumerate(DIRECTIONS)
                                 if masks[i] & (1 << bit)]
            for b in row['boxes']:
                bounds = ((b['x']-b['w']/2,b['x']+b['w']/2),
                          (b['y']-b['d']/2,b['y']+b['d']/2), (b['z'],b['z']+b['h']))
                if b['id'].startswith('floor_'):
                    self.floors.append(bounds)
                else:
                    self.boxes.append(bounds)
            self.ramps = row.get('ramps', [])
        else:
            nodes = row['nav']['nodes']
            nav_edges = row['nav']['edges']
            gaps, mask = data
            if len(gaps) != len(nodes) or len(mask) != (len(nav_edges)+7)//8:
                return
            self.points = {n['id']:tuple(n['position']) for n in nodes}
            self.edges = {n:[] for n in self.points}
            self.gaps = {n['id']:g/4 for n,g in zip(nodes,gaps)}
            for i,e in enumerate(nav_edges):
                if mask[i//8] & (1 << (i%8)):
                    self.edges[e['from']].append(e['to'])
        for n,(x,y,_) in self.points.items():
            if self.edges[n]:
                self.bins.setdefault((math.floor(x/4),math.floor(y/4)),[]).append(n)

    def _floor_height(self, x, y):
        z = 0.
        for (lx,hx),(ly,hy),(_,top) in self.floors:
            if lx<=x<=hx and ly<=y<=hy:
                z = max(z,top)
        for b in self.ramps:
            dx,dy=x-b['x'],y-b['y']
            if abs(dx)<=b['w']/2 and abs(dy)<=b['d']/2:
                u = dx/b['w'] if b['axis']=='x' else dy/b['d']
                z = b['z0']+(u+.5)*(b['z1']-b['z0'])
        return z

    def _grid_connector(self, a, b):
        if not clear_segment((a[0],a[1],a[2]+.55),(b[0],b[1],b[2]+.55),self.boxes,.52):
            return False
        steps = max(1,math.ceil(math.dist(a,b)/.33))
        prev = a[2]
        for i in range(1,steps+1):
            t=i/steps
            z=self._floor_height(a[0]+t*(b[0]-a[0]),a[1]+t*(b[1]-a[1]))
            if abs(z-prev)>.35:
                return False
            prev=z
        return abs(prev-b[2])<=.38

    def _anchor(self, p):
        # Keep floor identity when two rooms occupy the same XY at different Z.
        limit = 5.5 if self.grid else 3.6
        bx,by = math.floor(p[0]/4),math.floor(p[1]/4)
        choices = []
        for x in range(bx-2,bx+3):
            for y in range(by-2,by+3):
                for n in self.bins.get((x,y),()):
                    q = self.points[n]
                    horizontal = math.dist(p[:2],q[:2])
                    altitude = abs(q[2]-p[2])
                    if horizontal<=limit and altitude<=min(1.,.35+.5*horizontal):
                        choices.append((math.dist(p,q)+altitude, n))
        for _,n in sorted(choices):
            if not self.grid or self._grid_connector(p,self.points[n]):
                return n
        return None

    def _search(self, first, last, prefer_walls):
        end = self.points[last]
        pending=[(math.dist(self.points[first],end),0.,first)]
        best={first:0.}
        previous={first:None}
        while pending:
            _, cost, n = heapq.heappop(pending)
            if cost != best[n]:
                continue
            if n == last:
                path=[]
                while n is not None:
                    path.append(n)
                    n=previous[n]
                return path[::-1]
            for v in self.edges[n]:
                length = math.dist(self.points[n],self.points[v])
                # Penalty saturates in large squares, keeping a crossing viable.
                gap = (self.gaps[n]+self.gaps[v])*.5
                factor = 1.+.16*min(6.,max(0.,gap-2.))
                extra = length*(factor if prefer_walls else 1.)
                total = cost+extra
                if total < best.get(v,math.inf):
                    best[v]=total
                    previous[v]=n
                    heapq.heappush(pending,(total+math.dist(self.points[v],end),total,v))
        return []

    def plan(self, start, goal):
        first,last = self._anchor(start),self._anchor(goal)
        if first is None or last is None:
            return []
        # At the last few metres preserve exact item and interaction coordinates.
        if math.dist(start,goal)<3. and self.grid and self._grid_connector(start,goal):
            return [list(goal)]
        direct = self._search(first,last,False)
        if not direct:
            return []
        lane = self._search(first,last,True)
        def length(nodes):
            return sum(math.dist(self.points[a],self.points[b]) for a,b in zip(nodes,nodes[1:]))
        if length(lane) > length(direct)*(1.+MAX_EXTRA)+1e-7:
            lane = direct
        points=[self.points[n] for n in lane]
        # An actor or dropped item can be partway along the first or last edge.
        # Skip a backwards attachment only when it lies on that exact 3D segment.
        if len(points)>=2 and self._lies_on(start,points[0],points[1]):
            points=points[1:]
        if len(points)>=2 and self._lies_on(goal,points[-2],points[-1]):
            points=points[:-1]
        if self.grid and len(points)>2:
            compressed=[points[0]]
            for i in range(1,len(points)-1):
                a,b,c=points[i-1:i+2]
                if any(abs(a[j]+c[j]-2*b[j])>.02 for j in range(3)):
                    compressed.append(b)
            points=[*compressed,points[-1]]
        if points and math.dist(points[-1],goal)<.05:
            points.pop()
        return [list(p) for p in points]+[list(goal)]

    def bounded_plan(self, start, goal, original_route):
        """Keep a verified native shortcut if filtering the graph caused a long detour."""
        lane = self.plan(start, goal)
        if not lane:
            return []
        def distance(path):
            return sum(math.dist(a,b) for a,b in zip([start,*path],path))
        lane_length = distance(lane)
        # Even the ideal direct route could not breach this bound.
        if lane_length <= (1.+MAX_EXTRA)*math.dist(start,goal):
            return lane
        raw = original_route(start,goal) if callable(original_route) else original_route
        if not raw or len(raw)<3 or tuple(raw[-1])!=tuple(goal):
            return lane
        if lane_length <= (1.+MAX_EXTRA)*distance(raw):
            return lane
        nodes = [tuple(p) for p in raw[:-1]]
        if not any(p in self.source_links and math.dist(start,p)>.5 and math.dist(goal,p)>.5 for p in nodes):
            return lane
        if self.grid:
            # Authored maps can have sparse links crossing scenery or platforms.
            if not all(self._grid_connector(a,b) for a,b in zip([start,*raw],raw)):
                return lane
        else:
            # Use only genuine directed nav edges. In particular, an adjacent
            # room on a different floor is not an attachment to the original route.
            if any(b not in self.source_links.get(a,()) for a,b in zip(nodes,nodes[1:]) if a!=b):
                return lane
            for a,b in ((start,nodes[0]),(goal,nodes[-1])):
                if abs(a[2]-b[2])>1.0 or math.dist(a,b)>4.0:
                    return lane
        return [list(p) for p in raw]

    @staticmethod
    def _lies_on(p,a,b):
        step=[t-s for s,t in zip(a,b)]
        length_sq=sum(d*d for d in step)
        if length_sq<.01:
            return False
        f=sum((v-s)*d for v,s,d in zip(p,a,step))/length_sq
        return (0<=f<=1 and math.dist(p,[s+f*d for s,d in zip(a,step)])<=.55)
