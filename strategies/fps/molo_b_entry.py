"""Opening view at the eastbound approach to Molo B, in public map coordinates."""
import math


def office_door_focus(obs, direction):
    """Called only after OpeningView's ordinary movement and recent-contact checks."""
    if obs.get('map_id') != 'molo-r3-v54' or obs['side'] != 'attack':
        return None
    if (obs['round_index'] + obs['seat'] % 2) % 2 != 1:
        return None
    me = obs['me']
    if not (93 <= me['x'] <= 104.5 and 22.5 <= me['y'] <= 27 and abs(me['z']) < .65):
        return None
    # Eastbound leg and its outgoing diagonal. A westbound rotation uses its own view.
    if abs(math.remainder(direction+.25, math.tau)) > .70:
        return None
    return (110., 76.)  # Molo nav node office_door
