"""Dust2 T-side camera and movement on two map-specific tasks."""
import math


DUST2 = "dust2-cs2-v54"
A_CORNER = (163.9032, 128.7782, 22.5019)  # navigable floor node 1849
A_LONG = (140.0, 139.0, 21.6)          # public watchA_CT landmark toward long
B_CENTER = (167.3735, 60.2617, 20.2032)


def angle(value):
    return (value + math.pi) % (2.0 * math.pi) - math.pi


def turn(me, target, limit=1.0):
    return max(-limit, min(limit, angle(target - me["yaw"]) / 0.15))


def after_plant(player, obs, action):
    bomb = obs["bomb"]
    if (obs["map_id"] != DUST2 or obs["side"] != "attack"
            or bomb["state"] != "planted" or bomb.get("site") != "A"):
        return None
    me = obs["me"]
    pos = (me["x"], me["y"], me["z"])
    center = next(site["center"] for site in player.sites if site["id"] == "A")
    # Outside the A site approach, keep the original navigation to the planted bomb.
    if math.dist(pos, center) > 11.0:
        return None
    if math.dist(pos, A_CORNER) > 0.8:
        movement = player.move(obs, list(A_CORNER), action)
        if me.get("blind_ticks") or movement.get("jump") or me.get("movement_mode", "ground") != "ground":
            return movement
        from contact_view import redirect
        return redirect(obs, movement, A_LONG)
    yaw = math.atan2(me["y"] - A_LONG[1], A_LONG[0] - me["x"])
    action.update(move_forward=0.0, move_right=0.0, yaw_rate=turn(me, yaw))
    return action


def entry_camera(player, obs, goal, action):
    """Scan with the view only. Keep movement, combat and recovery from R08."""
    if (obs["map_id"] != DUST2 or obs["side"] != "attack"
            or obs["bomb"]["state"] == "planted" or math.dist(goal, B_CENTER) > 0.5):
        return action
    me = obs["me"]
    x, y = me["x"], me["y"]
    stage = (obs["map_id"], obs["round_index"], obs["seat"])
    if getattr(player, "_camera_stage", None) != stage:
        player._camera_stage = stage
        player._camera_entry_y = None
        player._camera_finished = False
    if player._camera_finished:
        return action
    if player._camera_entry_y is None:
        # Mark only the narrow approach from upper tunnels.
        if not (141.0 <= x <= 145.5 and 48.2 <= y <= 52 and 18.5 < me["z"] < 21.8):
            return action
        player._camera_entry_y = y
    if not 140.0 <= x < 160.0 or abs(y - player._camera_entry_y) > 11.5:
        player._camera_finished = True
        return action

    # Horizontal bearings are measured from +X toward +Y (right on this lane).
    # First see down the exit lane, check the near car, then follow the revealed site.
    checkpoints = ((141.0, 8.0), (143.5, 8.0), (147.0, 75.0),
                   (151.0, 30.0), (160.0, 64.0))
    for (x0, h0), (x1, h1) in zip(checkpoints, checkpoints[1:]):
        if x <= x1:
            fraction = max(0.0, (x - x0) / (x1 - x0))
            heading = -math.radians(h0 + fraction * (h1 - h0))
            action["yaw_rate"] = turn(me, heading, limit=0.65)
            break
    return action
