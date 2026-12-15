"""Dust2 T-side opening dispatch, after the shared combat and objective policies."""
from dust2_ct import check_b_doors
from dust2_ramp import DustRamp, MAP
from dust2_short import ShortRoute


class DustOpeningMixin:
    def __init__(self):
        super().__init__()
        self.dust_retake_key = None
        self.dust_ramp = DustRamp()
        self.dust_short = ShortRoute()

    def retake(self, obs, goal, action):
        if obs.get('map_id') == MAP and obs['side'] == 'defend' and obs['bomb']['state'] == 'planted':
            result = check_b_doors(self, obs, action)
            if result is not None:
                return result
        return super().retake(obs, goal, action)

    def act(self, obs):
        action = super().act(obs)
        if obs.get('map_id') != MAP or obs['side'] != 'attack' or not self.sites:
            return action
        site = self.sites[(obs['round_index'] + obs['seat'] % 2) % len(self.sites)]['id']
        recovering = self.pickup_phase is not None
        ramp = self.dust_ramp.apply(obs, action, site, recovering)
        if ramp is not None:
            return ramp
        return self.dust_short.apply(obs, action, site, recovering)
