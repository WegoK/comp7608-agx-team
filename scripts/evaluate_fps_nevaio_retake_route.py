"""Check the Nevaio site's route choice on public geometry and frozen inputs."""
import argparse
import copy
import json
from pathlib import Path

from evaluate_fps_jump_recovery import load
from evaluate_fps_navigation import check_action
from evaluate_fps_retake import equal, fixture, synthetic_checks

BASE = "e5019af595611dec26ac21a79b7aa871b716df06"


def choose(module, obs):
    player = module.Candidate()
    action = player.act(copy.deepcopy(obs))
    check_action(action)
    return player.retake_site, action


def guards(old, new):
    obs = fixture()
    obs["me"]["x"] = -1
    obs["map"]["nav"]["nodes"] += [
        {"id": 2, "position": [-1, 0, 0]},
        {"id": 3, "position": [20, 40, 0]},
    ]
    obs["map"]["nav"]["edges"] = [
        {"from": a, "to": b, "kind": "walk"} for a, b in [(2, 1), (1, 3), (3, 0)]
    ]
    assert choose(old, obs)[0] == 0 and choose(new, obs)[0] == 1
    obs["map"]["nav"]["edges"].pop()
    assert choose(old, obs)[0] == 0 and choose(new, obs)[0] == 1
    obs["map"]["nav"]["edges"].clear()
    assert choose(old, obs) == choose(new, obs)
    obs["map_id"] = obs["map"]["id"] = "borgo-r3-v54"
    assert choose(old, obs) == choose(new, obs)
    return ["walkable_detour_changes_site", "reachable_site_beats_disconnected_site",
            "all_disconnected_fallback", "other_map_unchanged",
            *synthetic_checks(old, new, combat_hold_ticks=18)]


def probe_map(old, new, row):
    obs = fixture()
    obs["map_id"], obs["map"] = row["id"], row
    changed = []
    for node in row["nav"]["nodes"]:
        pos = node["position"]
        obs["me"].update(zip(("x", "y", "z"), pos))
        a, b = choose(old, obs)[0], choose(new, obs)[0]
        if a != b:
            player = new.Candidate()
            player.load_map(row)
            before, after = player.retake_site_cost(pos, a), player.retake_site_cost(pos, b)
            assert after < before
            changed.append({"node": node["id"], "before_site": row["sites"][a]["id"],
                            "after_site": row["sites"][b]["id"],
                            "before_cost": before[:2], "after_cost": after[:2]})
    return {"nodes": len(row["nav"]["nodes"]), "changed_choices": changed}


def replay(old, new, path):
    a, b = old.Candidate(), new.Candidate()
    rows = changed = 0
    with path.open("rb") as stream:
        head = json.loads(next(stream))
        footer = None
        for line in stream:
            r = json.loads(line)
            if r.get("type") == "export_complete":
                footer = r
            if "observation" not in r:
                continue
            o = r["observation"]
            x, y = a.act(copy.deepcopy(o)), b.act(copy.deepcopy(o))
            check_action(y)
            rows += 1
            if not equal(x, y):
                changed += 1
                assert o["map_id"] == "nevaio-r3-v54" and o["side"] == "defend"
                assert o["phase"] == "live" and o["me"]["alive"]
                assert not o["visible"] and not x.get("use") and not y.get("use")
        assert footer and footer["complete"] and footer["rows"] == rows
    return {"match_id": head["job_id"], "rows": rows, "changed_actions": changed}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--map", type=Path, required=True)
    parser.add_argument("--log", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    before, _ = load("nevaio_route_old", BASE)
    after, _ = load("nevaio_route_new")
    result = {"baseline": BASE, "guards": guards(before, after),
              "map_probe": probe_map(before, after, json.loads(args.map.read_bytes())["map"]),
              "history": replay(before, after, args.log)}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
