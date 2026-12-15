"""Dust2 CT opening destinations in the competition map's metre coordinates."""
import math

A_CAR = (151.8827, 145.0278, 20.1524)
B_HOLD = (160.65, 75.15, 19.04)  # CT-side slope looking through the B doors.
B_TUNNEL = (147.82, 50.93, 21.42)
VIEWS = {
    'A': ((140.0, 139.0, 21.6), (153.0, 108.0, 24.0)),
    'B': ((147.82, 50.93, 21.42), (167.945, 65.7862, 24.3)),
}


def ct_move(player, observation, goal, action, hold_view):
    index = (observation['round_index'] + observation['seat'] % 2) % len(player.sites)
    site = player.sites[index]['id']
    target = list(A_CAR if site == 'A' else B_HOLD)
    me = observation['me']
    pos = tuple(me[k] for k in 'xyz')
    task = (observation['round_index'], site)
    if site == 'B' and math.dist(pos, target) < 1.6:
        # The door leaves form a narrow sightline. Brake on the last metre
        # so spawn-dependent approach speed does not carry us behind a leaf.
        gap = math.dist(pos[:2], target[:2])
        # The door and tunnel share the primary lane on this slope. Give
        # the raised window a brief separate look while the lane stays in view.
        window_check = (observation['match_tick'] // 3) % 12 < 3
        views = VIEWS['B'] if window_check else (B_TUNNEL,)
        result = hold_view(me, views, True, action)
        if gap <= (.28 if player.hold_task == task else .13):
            player.hold_task = task
        else:
            player.hold_task = None
            travel = math.atan2(me['y'] - target[1], target[0] - me['x']) - me['yaw']
            speed = min(1., gap)
            result.update(move_forward=speed * math.cos(travel),
                          move_right=-speed * math.sin(travel))
        return result
    if site == 'A' and math.dist(pos, target) <= (1.0 if player.hold_task == task else .5):
        player.hold_task = task
        return hold_view(me, VIEWS['A'], False, action)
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


# Ground route through the doors. The ordinary shortest path from the slope to
# B goes up the window boxes, which can consume the initial site-search budget.
B_DOORS = ((160.2, 73.3), (157.2, 67.45), (154.85, 65.0), (155.4, 62.8))
B_SITE = (167.3735, 60.2617)


def check_b_doors(player, obs, action):
    """Use the door lane only after a nearby plant or beep identifies B."""
    bomb, me, tick = obs['bomb'], obs['me'], obs['match_tick']
    key = (obs['round_index'], bomb.get('fuse_end_tick'))
    pos = (me['x'], me['y'])
    if key != player.dust_retake_key:
        player.dust_retake_key = key
        player.dust_guard_check = math.dist(pos, B_HOLD[:2]) < 2.0
        player.dust_door_index = None
    if not player.dust_guard_check or bomb.get('site') == 'A':
        return None
    if player.dust_door_index is None:
        nearby_beep = any(s.get('type') in ('bomb_beep', 'bomb_beep_fast', 'bomb_planted')
                          and s.get('distance_band') in ('near', 'mid')
                          for s in obs.get('sounds', ()))
        if not (bomb.get('site') == 'B' or nearby_beep and math.dist(pos, B_HOLD[:2]) < 9.0):
            return None
        player.dust_door_index = 0
        player.dust_door_deadline = tick + 360
    if tick > player.dust_door_deadline:
        return None
    while player.dust_door_index < len(B_DOORS) and math.dist(pos, B_DOORS[player.dust_door_index]) < .6:
        player.dust_door_index += 1
    if player.dust_door_index == len(B_DOORS):
        return None
    target = B_DOORS[player.dust_door_index]
    movement = math.atan2(pos[1] - target[1], target[0] - pos[0]) - me['yaw']
    look = target if player.dust_door_index < 2 else B_SITE
    heading = math.atan2(pos[1] - look[1], look[0] - pos[0]) - me['yaw']
    action.update(move_forward=math.cos(movement), move_right=-math.sin(movement), walk=False,
                  yaw_rate=max(-1., min(1., math.remainder(heading, math.tau) / .15)),
                  pitch_rate=max(-1., min(1., (-.11 - me['pitch']) / .1)))
    return action
