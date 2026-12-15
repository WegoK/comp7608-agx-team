"""Walk to the door-side B wall on the lower Dust2 site floor after the plant."""
from heapq import heappop, heappush
import math


def floor_route(player, start, goal_id):
    # Dust2's public nav graph also contains the tops of B's crates and car.
    # SiteState traverses its post-plant legs without jumping.
    nodes = {k: p for k, p in player.nodes.items()
             if 144.0 <= p[0] <= 176.0 and 48.0 <= p[1] <= 68.0 and 19.65 <= p[2] <= 20.60}
    if goal_id not in nodes or not nodes:
        return []
    first = min(nodes, key=lambda k: math.dist(start, nodes[k]))
    cost, previous = {first: 0.0}, {first: None}
    queue = [(0.0, first)]
    while queue:
        distance, node = heappop(queue)
        if distance != cost[node]:
            continue
        if node == goal_id:
            path = []
            while node is not None:
                path.append(nodes[node])
                node = previous[node]
            return path[::-1]
        for other in player.edges.get(node, ()):
            if other not in nodes:
                continue
            delta = distance + math.dist(nodes[node], nodes[other])
            if delta < cost.get(other, math.inf):
                previous[other], cost[other] = node, delta
                heappush(queue, (delta, other))
    return []
