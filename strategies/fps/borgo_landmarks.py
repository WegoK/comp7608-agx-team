"""Public Borgo game landmarks shared by the opening and site-state controllers."""
A_NEAR = (101.25, 94.85, 2.4)
A_CORNER = (123.15, 95.20, 2.4)
B_CORNER = (16.85, 85.20, 0.)
A_FOCUS = (109.9, 95.2, 2.4)  # top of the pump stairs
B_FOCUS = (31., 84.2, 0.)  # public lane behind the repair shed
# Spacing leaves room for the player's collision hull at each turn.
A_PASS = ((107.90, 94.85, 2.05), (108.65, 91.35, 2.4))
A_INSIDE = ((110.55, 89.15, 2.4), (117.30, 88.55, 2.4), (122.95, 91.85, 2.4), A_CORNER)
A_TRANSFER = (*A_PASS, *A_INSIDE)
# The A support cuts across the paint on the courtyard side of the cistern.
A_SUPPORT_TURN = (107.8, 89.0, 2.4)
A_SUPPORT_ROUTE = (A_SUPPORT_TURN, (115.6, 90.8, 2.4), (119.4, 92.4, 2.4), A_CORNER)


def alley_focus(pos):
    """Sweep the pump opening as the support passes the well, then settle at the hold."""
    fraction = min(1., max(0., (pos[0] - 110.5) / 8.4))
    return (108.8 + 3.1 * fraction, 99.2)


B_TRANSFER = ((21.05, 78.80, 0.), (20.65, 84.80, 0.), B_CORNER)


B_STREET = (32., 96., 0.)


def carrier_in_service(bomb):
    pos = bomb.get('position')
    return bool(bomb.get('state') == 'held' and pos is not None
                and 34. <= pos[0] <= 57. and 48. <= pos[1] <= 65. and abs(pos[2]-1.2) < 1.)


def support_steps(plan, via_service):
    if via_service and 'service_looks' in plan:
        return plan['path'], plan['service_looks'], B_TRANSFER
    return (plan.get('support_approach', plan['path']),
            plan.get('support_looks', plan['looks']), plan.get('support_path', ()))


def configure(routes):
    a = routes['attack']['A']
    old_approach = a['path'][:7]
    old_looks = a['looks'][:7]
    a['path'] = old_approach + [(107.5, 78.95, 2.4)]
    a['looks'] = old_looks + [A_FOCUS]
    a.update(support=A_CORNER, look=A_FOCUS, support_focus=alley_focus,
             support_path=A_SUPPORT_ROUTE,
             carrier_path=((102.7, 84.3, 2.4), (100.75, 90.1, 2.4), A_NEAR, *A_PASS))
    b = routes['attack']['B']
    b.update(support=B_CORNER, look=B_FOCUS, support_path=(B_CORNER,),
             support_approach=[*b['path'][:9], (15.1, 76.6, 0.), (17.25, 83.8, 0.)],
             support_looks=[*b['looks'][:7], B_STREET, B_STREET, B_STREET, B_STREET],
             service_looks=[*b['looks'][:7], *([B_STREET] * (len(b['path']) - 7))])


def attack_hold_path(site, position):
    """Map a current local approach to the remaining side of the prop."""
    x, y = position[:2]
    if site == 'B':
        if x < 22 and y > 83.5:
            return [B_CORNER]
        if y > 83.5:
            return [(20.65, 84.80, 0.), B_CORNER]
        if y > 79 and x > 29.5:
            return [(30.5, 84.8, 0.), (20.65, 84.8, 0.), B_CORNER]
        start = 1 if x <= 21.5 else 0
        return list(B_TRANSFER[start:])
    if x > 117 and y > 88:
        return [A_CORNER]
    if x > 114.9 and y < 90.6:
        return list(A_INSIDE[1:])
    if y > 94.35 and x < 107.8:
        return list(A_TRANSFER)
    if x < 101.6 and y > 90.9:
        return [A_NEAR, *A_TRANSFER]
    if y > 90.7 and 101.5 < x < 107.8:
        return [(104.5, 90.6, 2.4), *A_INSIDE]
    return list(A_INSIDE)
