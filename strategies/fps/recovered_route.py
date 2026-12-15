"""Select a Borgo game objective at the location where this player recovered the item."""
import math


def plan_recovery(player, pos):
    choices = []
    for site in player.sites:
        center = list(site['center'])
        route = list(player.route(pos, center))
        if len(route) < 2 or center not in route[:-1]:
            continue  # Starter returns just the raw goal for a disconnected graph.
        if math.dist(pos, center) < 2 * site['radius']:
            return center, route
        # A pickup can already be partway along the first public graph edge.
        # Skip its start only when on that same segment, including elevation.
        a, b = route[:2]
        delta = [y - x for x, y in zip(a, b)]
        length_sq = sum(v * v for v in delta)
        if length_sq:
            t = sum((x - y) * v for x, y, v in zip(pos, a, delta)) / length_sq
            if 0 < t < 1 and math.dist(pos, [y + t * v for y, v in zip(a, delta)]) < .75:
                route = route[1:]
        distance = sum(math.dist(x, y) for x, y in zip([pos, *route], route))
        choices.append((distance, site['id'], center, route))
    if choices:
        _, _, center, route = min(choices)
        return center, route
    # On a disconnected graph keep the existing navigation and escape procedures.
    center = list(min(player.sites, key=lambda s: math.dist(pos, s['center']))['center'])
    return center, player.route(pos, center)
