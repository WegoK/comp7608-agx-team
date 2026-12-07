"""Local path from a Molo plant to its existing support slot."""
import math

from molo_player import clear_segment


def center_gap(a, b, center):
    dx, dy = b[0] - a[0], b[1] - a[1]
    length_sq = dx * dx + dy * dy
    if length_sq == 0:
        return math.dist(a[:2], center[:2])
    projection = ((center[0] - a[0]) * dx + (center[1] - a[1]) * dy) / length_sq
    t = max(0., min(1., projection))
    return math.hypot(a[0] + dx*t - center[0], a[1] + dy*t - center[1])


def local_exit(start, goal, site, teammates, boxes):
    """Use the current floor. Teammate observations identify zones, not precise positions."""
    if abs(start[2] - goal[2]) > .35:
        return []
    center = site['center']
    occupied = any(ally.get('alive') and ally.get('zone') == site['id'] for ally in teammates)
    z = goal[2]
    x, y = start[:2]
    gx, gy = goal[:2]
    cx, cy = center[:2]
    candidates = [[goal], [(gx, y, z), goal], [(x, gy, z), goal]]
    for dx in (-2., 2.):
        for dy in (-2., 2.):
            candidates.append([(cx + dx, cy + dy, z), goal])
    # Do not demand more clearance than exists at the starting point.
    clearance = min(1.65, math.dist(start[:2], center[:2]))
    best = None
    for path in candidates:
        points = [start, *path]
        legs = list(zip(points, points[1:]))
        if not all(clear_segment((*a[:2], z + .6), (*b[:2], z + .6), boxes, .50)
                   for a, b in legs):
            continue
        gap = min(center_gap(a, b, center) for a, b in legs)
        distance = sum(math.dist(a, b) for a, b in legs)
        score = (max(0., clearance - gap) if occupied else 0., distance)
        if best is None or score < best[0]:
            best = (score, path)
    return best[1] if best else []
