"""Move to a map-specific stopping point when the AGX site objective changes."""
import math
from dust2_b_hold import floor_route
from borgo_landmarks import B_STREET, support_steps
import borgo_routes
from molo_plant_exit import local_exit

from borgo_routes import ROUTES as BORGO_ROUTES
from dust2_attack import after_plant as dust2_after_plant
from objectives import known_position
from nevaio_support import A as NEVAIO_A_FOCUS, HOLD as NEVAIO_A_SUPPORT
from r09_player import Candidate as MapNavigator
from starter_player import angle, clip


# Public graph anchor, local destination, and horizontal camera reference.
# None as destination means the graph anchor itself is the stopping point.
PLANS = {
    "nevaio-r3-v54": {
        "A": ("equipment_n", (119.9, 93.4, 2.4), (112., 90.)),
        "B": ("B", (54.2, 26.8, 0.), (50., 26.)),
    },
    "molo-r3-v54": {
        "A": ("A", (55.4, 94.2, 1.2), (50., 90.)),
        "B": ("B", (112.05, 48.75, 0.), (110., 44.)),
    },
    "borgo-r3-v54": {
        site: (site, route["support"], route["look"][:2])
        for site, route in BORGO_ROUTES["attack"].items()
    },
    "mirage-cs2-v54": {
        "A": ("2078", None, (46.2, 87.9)),
        "B": ("2144", None, (100.26, 48.86)),
    },
    "dust2-cs2-v54": {
        # The existing A post-plant branch keeps its own tested destination.
        "B": ("1491", None, (161.0, 53.6)),
    },
}

CT_MAPS = {"molo-r3-v54", "nevaio-r3-v54"}

# The green-door seam in the Nevaio replay is (66, 42). These two
# intermediate game coordinates pass around the drill prop and its barrels.
NEVAIO_B_POSTPLANT_WAYPOINTS = ((52.4, 39.4, 0.), (61.5, 40.4, 0.))
NEVAIO_B_POSTPLANT = ("drill_entry", (65.25, 41.25, 0.), (52., 18.))


class SiteState:
    def __init__(self):
        self.task = None
        self.path = []
        self.holding = False
        self.stair_hold = None
        self.known_site = None
        self.borgo_leg = None

    def remember_borgo_leg(self, player, obs, scope):
        key = getattr(player, "route_key", None)
        if (scope[0] != "borgo-r3-v54" or not scope[-1] or key is None
                or key[:3] != (scope[1], scope[2], "attack") or obs["phase"] != "live"
                or not obs["me"]["alive"] or obs["me"].get("carrying_bomb") or obs["bomb"]["state"] != "held"):
            self.borgo_leg = None
            return
        site = key[-1]
        plan = BORGO_ROUTES["attack"][site]
        path, looks, extension = support_steps(plan, getattr(player, "borgo_service_support", None))
        index = player.index
        # The authored local leg is already following the slot's stable focus.
        # Carry the exact remaining waypoints through the phase change.
        if index < len(path) - 1 and looks[index] != plan["look"] and not (
                site == "B" and looks[index] == B_STREET):
            self.borgo_leg = None
            return
        joint = (*path, *extension)
        self.borgo_leg = (scope, site, joint[index:])

    def apply(self, player, obs, action, anticipated_site=None):
        me, bomb = obs["me"], obs["bomb"]
        game_map = obs.get("map_id")
        attack = obs["side"] == "attack"
        planted = bomb["state"] == "planted"
        scope = (game_map, obs["round_index"], obs["seat"], attack)
        if not planted:
            self.remember_borgo_leg(player, obs, scope)
            self.known_site = None
            if (attack and obs["phase"] == "live" and me["alive"]
                    and me.get("carrying_bomb") and action.get("use") == "plant"):
                pos = (me["x"], me["y"], me["z"])
                site = min(player.sites, key=lambda s: math.dist(pos, s["center"]), default=None)
                if site is not None and math.dist(pos, site["center"]) <= site["radius"]:
                    self.known_site = (scope, site["id"])
            # A completed local stair route already owns a named A support slot.
            self.stair_hold = ((scope, me["z"]) if game_map == "nevaio-r3-v54" and attack
                               and obs["phase"] == "live" and me["alive"]
                               and bomb["state"] == "held" and not me.get("carrying_bomb")
                               and getattr(player, "yellow_phase", None) == "hold" else None)
        if (obs["phase"] != "live" or not me["alive"] or game_map not in PLANS
                or (attack and not planted and anticipated_site is None)
                or (not attack and (planted or game_map not in CT_MAPS))):
            self.task = None
            self.holding = False
            return action
        if not player.sites:
            return action
        if attack:
            site_id = anticipated_site or bomb.get("site")
            if not site_id:
                position = known_position(bomb)
                if position is None:
                    if self.known_site is None or self.known_site[0] != scope:
                        return action
                    site_id = self.known_site[-1]
                else:
                    site_id = min(player.sites, key=lambda s: math.dist(position, s["center"]))["id"]
            if planted:
                self.known_site = (scope, site_id)
            if site_id == "B" and game_map == "mirage-cs2-v54" and player.mirage_hold.mode in ("transfer", "hold"):
                return action
        else:
            site_id = player.sites[(obs["round_index"] + obs["seat"] % 2) % len(player.sites)]["id"]
        key = (*scope, site_id)
        if self.task is not None and self.task != key:
            self.task, self.path, self.holding = None, [], False
        if (obs.get("visible") or me.get("blind_ticks") or me.get("ladder_id") is not None
                or any(action.get(k) for k in ("fire", "use", "reload", "buy", "throw", "climb"))):
            return action

        if site_id not in PLANS[game_map]:
            if attack and planted and game_map == "dust2-cs2-v54" and site_id == "A" and not bomb.get("site"):
                observed = dict(obs, bomb=dict(bomb, site=site_id))
                result = dust2_after_plant(player, observed, action)
                return result if result is not None else action
            return action

        pos = (me["x"], me["y"], me["z"])
        if self.task != key:
            site = next(s for s in player.sites if s["id"] == site_id)
            anchor_id, final, look = PLANS[game_map][site_id]
            via = ()
            if attack and game_map == "nevaio-r3-v54" and site_id == "B":
                anchor_id, final, look = NEVAIO_B_POSTPLANT
                via = NEVAIO_B_POSTPLANT_WAYPOINTS
            elif planted and site_id == "A" and self.stair_hold and self.stair_hold[0] == scope:
                final, look = (*NEVAIO_A_SUPPORT, self.stair_hold[1]), NEVAIO_A_FOCUS[:2]
            anchor = player.nodes.get(anchor_id)
            if anchor is None:
                return action
            goal = final if final is not None else anchor
            continue_leg = (attack and self.borgo_leg is not None and self.borgo_leg[:2] == (scope, site_id))
            near_slot = attack and math.dist(pos, goal) < 1.0
            observed = known_position(bomb) if attack else None
            at_dust_b = (game_map == "dust2-cs2-v54" and site_id == "B" and attack and planted
                         and 148.5 <= pos[0] <= 171.0 and 54.5 <= pos[1] <= 65.0
                         and 19.65 <= pos[2] <= 20.60)
            if not (near_slot or continue_leg or at_dust_b) and min(math.dist(pos, pt) for pt in (observed or site["center"], site["center"])) > 8.5:
                return action
            self.goal, self.look = goal, look
            if math.dist(pos, self.goal) < 1.0:
                self.path = [self.goal]
            elif continue_leg:
                self.path = list(self.borgo_leg[2]) or [self.goal]
                if self.path[-1] != self.goal:
                    self.path.append(self.goal)
            else:
                # Preserve an existing nearby slot even when it is outside the
                # site's normal approach radius; distant starts keep their navigator.
                borgo_path = getattr(borgo_routes, "attack_hold_path", None)
                if attack and game_map == "borgo-r3-v54" and borgo_path is not None:
                    self.path = list(borgo_path(site_id, pos)) or [self.goal]
                else:
                    local = (local_exit(pos, goal, site, obs.get("teammates", ()), player.molo_boxes)
                             if attack and planted and game_map == "molo-r3-v54" else [])
                    if attack and planted and game_map == "dust2-cs2-v54" and site_id == "B":
                        local = floor_route(player, pos, anchor_id)
                    if local:
                        self.path = local
                    else:
                        route = (MapNavigator.route(player, pos, list(anchor)) if anticipated_site else player.route(pos, list(anchor)))
                        self.path = list(route)
                        self.path.extend(via)
                        if final is not None:
                            self.path.append(final)
            self.task = key
            self.holding = attack and math.dist(pos, self.goal) < .6

        while len(self.path) > 1 and math.dist(pos, self.path[0]) < .8:
            self.path.pop(0)
        target = self.path[0]
        gap = math.dist(pos, target)
        self.holding = len(self.path) == 1 and gap <= (.85 if self.holding else .36)
        if (game_map == "dust2-cs2-v54" and site_id == "B" and attack
                and len(self.path) == 1 and gap <= .78):
            # Widen arrival only after the final approach has remained in contact range.
            near = getattr(self, "wall_arrival", None)
            if near is None or near[0] != key:
                self.wall_arrival = (key, obs["match_tick"])
            elif obs["match_tick"] - near[1] >= 45:
                self.holding = True
        else:
            self.wall_arrival = None
        look = self.look if attack or self.holding else target
        if game_map == "nevaio-r3-v54" and not attack and site_id == "B" and self.holding:
            # From the site side of the B box, alternate between the ice approach and the rear door.
            # A visible opponent takes priority above, including during either turn.
            look = (29.04, 43.14) if (obs["match_tick"] // 3) % 22 >= 10 else (36.57, 2.53)
        if (game_map == "borgo-r3-v54" and site_id == "B" and attack and planted
                and not self.holding and 13.0 <= pos[0] <= 25.0 and 64.0 <= pos[1] <= 83.0):
            look = B_STREET
        if game_map == "dust2-cs2-v54" and site_id == "B" and attack and not self.holding:
            look = (155.0, 65.15)  # Face the playable doorway while crossing the site.
        if (game_map == "borgo-r3-v54" and site_id == "A" and not self.holding
                and self.borgo_leg is not None and self.borgo_leg[:2] == (scope, site_id)):
            look = BORGO_ROUTES["attack"]["A"]["support_focus"](pos)
        heading = math.atan2(pos[1] - target[1], target[0] - pos[0])
        camera = (math.atan2(pos[1] - look[1], look[0] - pos[0])
                  if math.dist(pos[:2], look[:2]) >= .5 else me["yaw"])
        yaw = clip(angle(camera - me["yaw"]) / .15)
        speed = 0. if self.holding else min(1., gap / .85)
        relative = heading - me["yaw"] - .10 * yaw
        return dict(action, move_forward=speed * math.cos(relative), move_right=-speed * math.sin(relative),
                    walk=False, jump=False, crouch=False, yaw_rate=yaw, pitch_rate=clip(-me["pitch"] / .10))
