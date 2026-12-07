"""Dust2 CT opening destinations in the competition map's metre coordinates."""
import math

A_CAR = (151.8827, 145.0278, 20.1524)
B_CAR = (147.1805, 62.5477, 20.1016)  # Ground node 1481, beside the model.
VIEWS = {
    'A': ((140.0, 139.0, 21.6), (153.0, 108.0, 24.0)),
    'B': ((153.0, 58.0, 21.62), (167.3735, 60.2617, 21.62)),
}


def ct_move(player, observation, goal, action, hold_view):
    index = (observation['round_index'] + observation['seat'] % 2) % len(player.sites)
    site = player.sites[index]['id']
    target = list(A_CAR if site == 'A' else B_CAR)
    me = observation['me']
    pos = tuple(me[k] for k in 'xyz')
    task = (observation['round_index'], site)
    tolerance = 1.0 if player.hold_task == task else 0.5
    if math.dist(pos, target) <= tolerance:
        player.hold_task = task
        return hold_view(me, VIEWS[site], site == 'B', action)
    player.hold_task = None
    if site == 'B' and (player.goal != target or not player.path):
        # R08 uses graph hops for the first route. Seed B with the distance-weighted
        # route and a fresh failure history; subsequent detours retain their own history.
        player.reset_navigation()
        path = player._detour(pos, target, None, observation['match_tick'])
        if path:
            player.goal, player.path = target, path
    action = player.navigate(observation, target, action)
    action['walk'] = False
    return action
