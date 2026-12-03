"""
Run the volleyball match in a VPython window.
Draw the court and fans, show the score and player cards, and handle panel controls.
"""

from html import escape
import os

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
if os.path.exists(EDGE):
    os.environ["BROWSER"] = f'"{EDGE}" --app=%s'

import random
import numpy as np
from vpython import scene, rate, vector, color, sphere, box, button, wtext, slider, canvas, curve
from fanatic.volley_game import COURT_MIN, COURT_MAX, NET_HEIGHT, GRAVITY, DT, VOLLEY_JET, create_match
from fanatic.visuals import (to_vec, draw_box_wireframe, draw_floor_grid, FanModel, AirStreaks,
                             AIR, CometTail, BACKGROUND, BALL, FAN, GRID, EDGES)
from fanatic.app import BUTTON_SLATE, BUTTON_TEXT, PAGE_CSS

FPS = 60
STEPS = 4

MATCH_POINTS = 11
SCENE_WIDTH = 820
SCENE_HEIGHT = 700
PANEL_WIDTH = 420

VOLLEY_PANEL_CSS = """<style>
.volley-scoreboard {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 8px;
    width: 396px;
    box-sizing: border-box;
    margin: 0 0 8px;
    white-space: normal;
}
.volley-team-score {
    padding: 7px 10px;
    border-radius: 6px;
    background: #161a24;
    color: var(--team-colour);
    font-weight: 600;
}
.volley-team-score strong { display: block; font-size: 28px; line-height: 1.12; }
.volley-team-score small { display: block; color: #a7b0c0; font-weight: normal; }
.volley-player-card {
    display: flow-root;
    box-sizing: border-box;
    width: 396px;
    margin: 8px 0;
    padding: 10px 12px;
    border: 1px solid #2a3040;
    border-left: 3px solid var(--team-colour);
    border-radius: 8px;
    background: #161a24;
    font-size: 13px;
    line-height: 1.35;
    white-space: normal;
}
.volley-ability-description { color: #a7b0c0; font-size: 12px; }
.volley-player-card table { border-collapse: collapse; margin-top: 5px; }
.volley-player-card th { color: #a7b0c0; text-align: right; width: 48px; }
.volley-player-card td { padding: 1px 0 1px 10px; }
.volley-stat-value { width: 32px; text-align: right; font-variant-numeric: tabular-nums; }
.volley-stat-track { width: 200px; height: 10px; border-radius: 5px; background: #262c3a; }
.volley-stat-fill { height: 100%; border-radius: inherit; }
.volley-stat-total th { color: inherit; }
</style>"""


def hex_colour(rgb):
    return "#{:02x}{:02x}{:02x}".format(*(int(c * 255) for c in rgb))


def draw_court_markings():
    x_min, floor_y, z_min = COURT_MIN
    x_max, _, z_max = COURT_MAX
    y = floor_y + 0.012
    near_left = vector(x_min, y, z_min)
    line_colour = vector(0.48, 0.56, 0.69)
    curve(pos=[near_left, vector(x_max, y, z_min), vector(x_max, y, z_max),
               vector(x_min, y, z_max), near_left], radius=0.009,
          color=line_colour, pickable=False)
    curve(pos=[vector(0, y, z_min), vector(0, y, z_max)], radius=0.009,
          color=line_colour, pickable=False)


def stat_row(label, value):
    if value < 30:
        colour = "#f06c72"
    elif value < 60:
        colour = "#f5ae5d"
    elif value < 90:
        colour = "#b4d667"
    else:
        colour = "#4dd4bd"

    return (
        f"<tr><th scope='row'>{label}</th><td class='volley-stat-value'>{value}</td>"
        f"<td><div class='volley-stat-track'><div class='volley-stat-fill' "
        f"style='width:{value}%;background:{colour}'></div></div></td></tr>"
    )


def player_card(player):
    stats = player.effective_stats
    colour = hex_colour(stats.colour)
    rows = (("SPD", stats.spd), ("READ", stats.read), ("CALM", stats.calm),
            ("POW", stats.pow), ("AIM", stats.aim))
    stat_rows = "".join(stat_row(label, value) for label, value in rows)
    total = sum(value for _, value in rows)
    return (
        f"<div class='volley-player-card' style='--team-colour:{colour}'>"
        f"<b style='color:{colour};font-size:19px'>{escape(stats.name)}</b><br>"
        f"<b style='color:{colour}'>{escape(stats.trait)}</b><br>"
        f"<span class='volley-ability-description'>{escape(stats.description)}</span>"
        f"<table>{stat_rows}"
        "<tr class='volley-stat-total'><th scope='row'>Total</th>"
        f"<td class='volley-stat-value'><b>{total}</b></td><td></td></tr></table></div>"
    )


def run():
    scene.append_to_title(PAGE_CSS + VOLLEY_PANEL_CSS)
    scene.width = SCENE_WIDTH
    scene.height = SCENE_HEIGHT
    scene.align = "left"
    scene.background = BACKGROUND
    scene.ambient = color.gray(0.35)
    scene.center = to_vec((COURT_MIN + COURT_MAX) / 2)
    scene.forward = vector(-0.3, -0.35, -0.9)
    scene.range = 3.6

    panel = canvas(width=PANEL_WIDTH, height=1, align="right", background=BACKGROUND)
    scene.select()

    draw_box_wireframe(COURT_MIN, COURT_MAX, colour=EDGES)
    draw_floor_grid(COURT_MIN, COURT_MAX, spacing=0.5, colour=GRID)
    draw_court_markings()
    depth = COURT_MAX[2] - COURT_MIN[2]
    box(pos=vector(0, NET_HEIGHT / 2, 0), size=vector(0.02, NET_HEIGHT, depth),
        color=color.white, opacity=0.25, pickable=False)
    box(pos=vector(0, NET_HEIGHT, 0), size=vector(0.04, 0.04, depth),
        color=color.white, pickable=False)

    match = create_match(random.Random(), points_to_win=MATCH_POINTS)
    world = match.world
    ball = world.ball
    fans = world.fans
    players = match.players
    estimator = match.estimator
    last_phase = match.phase

    ball_visual = sphere(pos=to_vec(ball.position), radius=ball.radius, color=BALL)
    tail = CometTail(ball.radius, BALL)
    fan_models = [FanModel(FAN), FanModel(FAN)]
    air_streaks = [AirStreaks(AIR, BACKGROUND, seed=1, **VOLLEY_JET),
                   AirStreaks(AIR, BACKGROUND, seed=2, **VOLLEY_JET)]

    def paint_fans():
        for player, model in zip(players, fan_models):
            shade = vector(*match.personalities[player.side].colour)
            model.body.color = shade
            model.axle.color = shade

    def refresh_cards():
        left_card.text = player_card(players[0])
        right_card.text = player_card(players[1])

    def refresh_status():
        teams = []
        for player in players:
            personality = match.personalities[player.side]
            colour = hex_colour(personality.colour)
            state = f"<small>{escape(player.state)}</small>" if match.phase == "PLAY" else ""
            teams.append(
                f"<div class='volley-team-score' style='--team-colour:{colour}'>"
                f"{escape(personality.name)}<strong>{match.score[player.side]}</strong>{state}</div>"
            )
        scoreboard = "".join(teams)
        status.text = (
            f"<div class='volley-scoreboard'>{scoreboard}</div>"
            f"First to {match.points_to_win}<br>{escape(match.message)}"
            f"<br>Rally {match.rally} · Best rally {match.best_rally}"
            f"<br>Estimated mass {estimator.mass:.3f} kg"
        )

    def new_match(b=None):
        nonlocal last_phase
        match.new_match()
        paint_fans()
        tail.reset(world.ball.position)
        refresh_status()
        refresh_cards()
        last_phase = match.phase

    def set_mass(s):
        world.ball.mass = s.value
        mass_text.text = f" {s.value:.3f} kg"

    panel.append_to_caption("<h2 style='margin:4px 0'>Fanatic volleyball</h2>")
    panel.append_to_caption("Ball mass  ")
    slider(pos=panel.caption_anchor, bind=set_mass, min=0.02, max=0.15, value=0.05, length=220)
    mass_text = wtext(pos=panel.caption_anchor, text=" 0.050 kg")
    panel.append_to_caption("\n\n")
    button(pos=panel.caption_anchor, text="New match", bind=new_match,
           background=BUTTON_SLATE, color=BUTTON_TEXT)
    panel.append_to_caption("\n\n")
    status = wtext(pos=panel.caption_anchor, text="")
    left_card = wtext(pos=panel.caption_anchor, text="")
    right_card = wtext(pos=panel.caption_anchor, text="")

    new_match()
    frame_count = 0

    while True:
        rate(FPS)
        for _ in range(STEPS):
            match.step(GRAVITY, DT)
        if last_phase != "PLAY" and match.phase == "PLAY":
            tail.reset(world.ball.position)
            refresh_cards()
        last_phase = match.phase

        frame_count += 1
        if frame_count % 6 == 0:
            refresh_status()

        ball_visual.pos = to_vec(world.ball.position)
        tail.update(world.ball.position, 1 / FPS)
        for fan, model, streaks in zip(fans, fan_models, air_streaks):
            model.update(fan.position, fan.direction(), fan.airflow, 1 / FPS)
            strength = float(np.clip((fan.airflow - 2.0) / 20.0, 0.0, 1.0))
            streaks.update(fan.position, fan.direction(), fan.airflow, 1 / FPS,
                           world.ball.position, world.ball.radius, strength)


if __name__ == "__main__":
    run()
