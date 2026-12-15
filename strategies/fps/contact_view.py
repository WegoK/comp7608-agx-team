"""Short-lived camera state for the AGX 20 Hz observation callback."""
import math

from starter_player import angle, clip


def redirect(obs, action, target, speed_factor=1.0):
    me = obs["me"]
    dx, dy = target[0] - me["x"], me["y"] - target[1]
    if math.hypot(dx, dy) < 0.5:
        return action
    rate = clip(angle(math.atan2(dy, dx) - me["yaw"]) / .15)
    # Each action spans three physics steps. Their average yaw is 0.10 * rate
    # past the current yaw. Preserve the navigator's original world direction.
    change = .10 * (rate - action.get("yaw_rate", 0.0))
    c, s = math.cos(change), math.sin(change)
    f, r = action.get("move_forward", 0.0), action.get("move_right", 0.0)
    return dict(action, yaw_rate=rate, move_forward=speed_factor*(c*f-s*r),
                move_right=speed_factor*(s*f+c*r))


class ContactView:
    def __init__(self):
        self.scope = None
        self.samples = []
        self.target = None
        self.first_seen = False
        self.last_tick = -1
        self.previous_count = None
        self.mode = None

    def apply(self, obs, action, *, ordinary_move, live_start):
        self.mode = None
        me, tick = obs["me"], obs["match_tick"]
        scope = (obs["map_id"], obs["seat"], obs["side"], obs["round_index"])
        if scope != self.scope or obs["phase"] != "live" or not me["alive"]:
            if self.scope is not None and (scope[:2] != self.scope[:2] or scope[-1] < self.scope[-1]):
                self.samples.clear()
            self.scope, self.target, self.first_seen = scope, None, False
            self.previous_count = None
        if obs["phase"] != "live" or not me["alive"]:
            return action
        count = obs["alive_by_team"][1-obs["team"]]
        # The ordinary observation gives team totals but no per-opponent death
        # roster. An opponent elimination invalidates an ambiguous old target.
        if self.previous_count != count or action.get("use"):
            self.target = None
        self.previous_count = count
        elapsed = tick-live_start if live_start is not None else -1
        if not me.get("blind_ticks") and obs["visible"] and not action.get("use"):
            enemy = min(obs["visible"], key=lambda e: (e["x"]-me["x"])**2 + (e["y"]-me["y"])**2)
            self.target, self.last_tick = (enemy["x"], enemy["y"]), tick
            if not self.first_seen and obs["side"] == "attack" and 0 <= elapsed <= 2100:
                self.samples.append((elapsed, (me["x"],me["y"],me["z"]), self.target))
                self.samples = self.samples[-12:]
            self.first_seen = True
            return action
        if (not ordinary_move or me.get("blind_ticks") or not me.get("grounded")
                or me.get("movement_mode", "ground") != "ground" or obs["visible"]
                or any(action.get(k) for k in ("use","buy","fire","reload","jump","throw","climb"))
                or action.get("ladder","none") != "none"
                or math.hypot(action.get("move_forward",0), action.get("move_right",0)) < .30):
            return action
        if self.target is not None and tick-self.last_tick <= 120:
            self.mode = "last_visible"
            return redirect(obs, action, self.target)
        self.target = None
        if (self.first_seen or obs["side"] != "attack" or obs["bomb"]["state"] not in ("held","unknown")
                or elapsed < 0 or elapsed > 2100):
            return action
        # Repeated openings only. Require two different earlier rounds with
        # similar time, height, location and last visible landmark.
        nearby = []
        for when, origin, target in reversed(self.samples):
            if not (-15 <= when-elapsed <= 60 and abs(origin[2]-me["z"]) <= 1.25
                    and math.hypot(origin[0]-me["x"],origin[1]-me["y"]) <= 6):
                continue
            if any(math.dist(target, other) <= 5 for other in nearby):
                self.mode = "repeat_opening"
                return redirect(obs, action, target, .60)
            nearby.append(target)
        return action
