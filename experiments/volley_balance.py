from argparse import ArgumentParser
from collections import Counter
from dataclasses import replace
from itertools import combinations
from math import ceil, isfinite
from random import Random

import numpy as np

from fanatic.personalities import PERSONALITIES
from fanatic.volley_game import DT, GRAVITY, create_match
from fanatic.volley_player import CONTACT_HEIGHT, READY_X


def play_match(left, right, seed, points_to_win, max_steps):
    match = create_match(Random(seed), points_to_win=points_to_win)
    match.new_match(personalities=(left, right))
    rallies = []
    for _ in range(max_steps):
        match.step(GRAVITY, DT)
        if sum(match.score.values()) > len(rallies):
            rallies.append(match.last_rally)
        if match.phase == "OVER":
            return match.personalities[match.winner].name, rallies
    return None, rallies


def round_robin(rng, rounds, points_to_win, max_steps):
    wins = Counter()
    finished = Counter()
    print(f"{'Matchup (first vs second)':<25} {'Wins':>5} {'Limit':>5} {'Mean rally':>10}")
    for first, second in combinations(PERSONALITIES, 2):
        pair_wins = Counter()
        crossing_total = 0
        points_played = 0
        for _ in range(rounds):
            seed = rng.getrandbits(64)
            for left, right in ((first, second), (second, first)):
                winner, rallies = play_match(left, right, seed, points_to_win, max_steps)
                pair_wins[winner] += 1
                crossing_total += sum(rallies)
                points_played += len(rallies)
                if winner is not None:
                    wins[winner] += 1
                    finished[left.name] += 1
                    finished[right.name] += 1
        pairing = f"{first.name} vs {second.name}"
        record = f"{pair_wins[first.name]}-{pair_wins[second.name]}"
        mean = f"{crossing_total / points_played:.1f}" if points_played else "n/a"
        print(f"{pairing:<25} {record:>5} {pair_wins[None]:>5} {mean:>10}", flush=True)

    print("\nOverall win rates among completed matches")
    for personality in PERSONALITIES:
        name = personality.name
        if finished[name]:
            rate = wins[name] / finished[name]
            flag = "  above 80%" if rate > 0.8 else ""
            print(f"{name:<10} {wins[name]:>3}/{finished[name]:<3} {rate:>6.1%}{flag}")
        else:
            print(f"{name:<10}  no completed matches")


def preview_clearances(match):
    clearances = []
    for player in match.players:
        for x, lateral in ((0.75, -0.9), (READY_X, 0.0), (2.5, 0.9)):
            start = np.array([player.side * x, CONTACT_HEIGHT, lateral])
            aim = np.array([-player.side * READY_X, CONTACT_HEIGHT, -lateral])
            match.world.reset_ball(start, np.zeros(3))
            launch = player._launch_velocity(match.world.ball, GRAVITY, aim)
            _, clearance = player._fly(match.world.ball, start, launch, GRAVITY, aim[1])
            clearances.append(clearance)
    return clearances


def rally_clearances(match, max_steps):
    clearances = []
    for _ in range(max_steps):
        x, height, _ = match.world.ball.position
        crossings = match.rally
        match.step(GRAVITY, DT)
        if match.rally > crossings:
            next_x, next_height, _ = match.world.ball.position
            crossing_height = height + (next_height - height) * (-x / (next_x - x))
            clearances.append(crossing_height - match.world.net_height)
        if match.rally >= 2 or match.phase != "PLAY":
            break
    return clearances


def check_power(rng, trials, max_steps):
    power_pair = tuple(replace(personality, pow=100) for personality in PERSONALITIES
                       if personality.name in {"The Wall", "Sniper"})
    match = create_match(Random(rng.getrandbits(64)), points_to_win=1)
    match.new_match(personalities=power_pair)
    clearances = preview_clearances(match)
    safe_previews = sum(isfinite(clearance) and clearance >= 0.2 for clearance in clearances)

    crossed = returned = 0
    actual_clearances = []
    for _ in range(trials):
        seed = rng.getrandbits(64)
        for side in (-1, 1):
            match = create_match(Random(seed), points_to_win=1)
            match.new_match(personalities=power_pair)
            match.server = side
            match.serve(side)
            shot_clearances = rally_clearances(match, max_steps)
            crossed += bool(shot_clearances)
            returned += len(shot_clearances) >= 2
            actual_clearances.extend(shot_clearances)

    print("\nPOW 100")
    print(f"Predicted shots with at least 0.20 m of net clearance: {safe_previews}/{len(clearances)}")
    print(f"Serves that crossed: {crossed}/{2 * trials} · Returns that crossed: {returned}/{crossed}")
    if actual_clearances:
        print(f"Lowest measured crossing above the net: {min(actual_clearances):.3f} m")


def main():
    parser = ArgumentParser(description="Run headless Fanatic volleyball balance checks.")
    parser.add_argument("--rounds", type=int, default=1, help="matches in each orientation per pair")
    parser.add_argument("--points", type=int, default=3, help="points required to win each match")
    parser.add_argument("--max-seconds", type=float, default=90, help="simulated time limit per match")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--power-trials", type=int, default=4, help="POW 100 probes per serving side")
    args = parser.parse_args()
    if min(args.rounds, args.points, args.power_trials) < 1:
        parser.error("--rounds, --points, and --power-trials must be at least 1")
    if not isfinite(args.max_seconds) or args.max_seconds <= 0:
        parser.error("--max-seconds must be finite and positive")

    max_steps = ceil(args.max_seconds / DT)
    check_power(Random(args.seed), args.power_trials, min(max_steps, ceil(20 / DT)))
    print()
    round_robin(Random(args.seed), args.rounds, args.points, max_steps)


if __name__ == "__main__":
    main()
