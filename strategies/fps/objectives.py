"""Shared objective decisions based only on the current player's AGX observations."""
import math

from dust2_ct import A_CAR


def known_position(bomb):
    value = bomb.get("position")
    if (isinstance(value, (tuple, list)) and len(value) == 3
            and all(type(x) in (int, float) and math.isfinite(x) for x in value)):
        return list(value)
    return None


class RetakeSearch:
    """Bound the first inspection so an unreachable center cannot use the whole fuse."""

    def __init__(self):
        self.key = None
        self.site_index = None
        self.first_deadline = None
        self.from_a_car = False
        self.scan_start = None
        self.last_scan = None

    def choose(self, obs, sites):
        me, bomb, tick = obs["me"], obs["bomb"], obs["match_tick"]
        pos = (me["x"], me["y"], me["z"])
        key = (obs.get("map_id"), obs["round_index"], obs["seat"], bomb.get("fuse_end_tick"))
        named = next((i for i, site in enumerate(sites) if site["id"] == bomb.get("site")), None)
        if key != self.key:
            self.key = key
            self.from_a_car = obs.get("map_id") == "dust2-cs2-v54" and math.dist(pos, A_CAR) <= 3.0
            self.site_index = min(range(len(sites)), key=lambda i: math.dist(pos, sites[i]["center"]))
            self.scan_start = self.last_scan = None
            self.first_deadline = None
            if len(sites) > 1:
                other = min(math.dist(sites[self.site_index]["center"], site["center"])
                            for i, site in enumerate(sites) if i != self.site_index)
                # Allow for transfer, approach and uninterrupted interaction once the site is found.
                remaining = ((bomb.get("fuse_end_tick") or tick + 2400) - tick) / 60.0
                reserve = other / 2.6 + (5 if me.get("has_kit") else 10) + 5
                scan_allowance = min(2.5, max(0.0, remaining - 10))
                first_budget = max(scan_allowance, min(7.0, remaining - reserve))
                if self.from_a_car and sites[self.site_index]['id'] == 'A':
                    # The car and A site are separated by a raised approach. Stay long
                    # enough for a first look from the platform beyond the obstruction.
                    first_budget = max(first_budget, min(13.0, remaining - 12))
                self.first_deadline = tick + 60 * first_budget
        if named is not None:
            self.site_index = named
            self.first_deadline = None

        center = list(sites[self.site_index]["center"])
        near = math.dist(pos, center) <= 1.0
        scan = near and me.get("grounded") and not me.get("blind_ticks")
        if scan:
            if self.last_scan != tick - 3:
                self.scan_start = tick
            self.last_scan = tick
        else:
            self.scan_start = self.last_scan = None
        finished = scan and tick - self.scan_start >= 150
        expired = self.first_deadline is not None and tick >= self.first_deadline
        if len(sites) > 1 and named is None and (finished or expired):
            self.site_index = (self.site_index + 1) % len(sites)
            self.scan_start = self.last_scan = None
            self.first_deadline = None
            return list(sites[self.site_index]["center"]), False
        return center, near
