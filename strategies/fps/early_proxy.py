"""Predict a teammate's Nevaio B plant from public carrier positions."""
import math

from site_state import SiteState as BaseSiteState


class SiteState(BaseSiteState):
    def __init__(self):
        super().__init__()
        self.proxy_scope = None
        self.proxy_tick = -1
        self.proxy_action = None
        self.clear_prediction()

    def clear_prediction(self):
        self.proxy_carrier = self.proxy_anchor = self.proxy_since = None
        self.proxy_active = False

    def apply(self, player, obs, action):
        self.proxy_tick, self.proxy_action = obs["match_tick"], None
        me, bomb = obs["me"], obs["bomb"]
        scope = (obs.get("map_id"), obs["round_index"], obs["seat"], obs["side"])
        if scope != self.proxy_scope:
            self.clear_prediction()
            self.proxy_scope = scope
        appropriate = (scope[0] == "nevaio-r3-v54" and scope[-1] == "attack"
                       and obs["phase"] == "live" and me["alive"])
        if not appropriate or bomb["state"] != "held":
            if self.proxy_active:
                self.proxy_action = ("confirmed" if appropriate and bomb["state"] == "planted"
                                     and bomb.get("site") == "B" else "cancel")
            self.clear_prediction()
            return super().apply(player, obs, action)

        carrier, pos = bomb.get("carrier"), bomb.get("position")
        actual = (isinstance(carrier, int) and carrier != obs["seat"] and carrier // 5 == obs["team"]
                  and pos is not None and math.dist(pos, (52., 26., 0.)) <= 4.)
        same = (actual and carrier == self.proxy_carrier and self.proxy_anchor is not None
                and math.dist(pos[:2], self.proxy_anchor) <= .20)
        if self.proxy_active and not same:
            self.proxy_action = "cancel"
            self.clear_prediction()
        if not self.proxy_active:
            close = math.dist((me["x"], me["y"], me["z"]), (52., 26., 0.)) <= 8.5
            if not (actual and close and not obs["visible"]):
                self.clear_prediction()
                return super().apply(player, obs, action)
            if not same:
                self.proxy_carrier, self.proxy_anchor, self.proxy_since = carrier, tuple(pos[:2]), self.proxy_tick
            if self.proxy_tick - self.proxy_since < 45:
                return super().apply(player, obs, action)
            self.proxy_active = True
        # The underlying observation always remains "held". This optional input
        # changes only when the existing corner-navigation routine can start.
        result = super().apply(player, obs, action, anticipated_site="B")
        self.proxy_action = "advance" if result is not action else "combat_yield" if obs["visible"] else "yield"
        return result
