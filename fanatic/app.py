"""
Run the interactive single-fan simulation in VPython.
Handle mouse and panel input, step the controller and world, and draw the results.
"""

from pathlib import Path
import subprocess
import sys
import time

import numpy as np
from vpython import (box, sphere, vector, rate, color, scene, mag,
                     slider, wtext, label, compound, graph, gcurve, canvas, button)
from fanatic.physics import Ball, World
from fanatic.jet import JetModel
from fanatic.fan import Fan
from fanatic.interfaces import Observation
from fanatic.controller import Controller, CLEARANCE
from fanatic.stats import RecoveryTimer
from fanatic.visuals import (CatchPulse, CometTail, FloorTiles, to_vec, draw_box_wireframe,
                             draw_floor_grid, make_shadow, update_shadow, AirStreaks, FanModel, XRay)
from fanatic.visuals import BACKGROUND, FLOOR, GRID, EDGES, BALL, TARGET, FAN, AIR

TRUE_RED   = vector(0.95, 0.35, 0.35)
EST_BLUE   = vector(0.35, 0.60, 1.00)
TARGET_AMBER = vector(0.95, 0.75, 0.25)
PANEL_BACKGROUND = vector(22 / 255, 26 / 255, 36 / 255)
BUTTON_SLATE = vector(0.16, 0.19, 0.25)
BUTTON_TEXT = vector(0.89, 0.92, 0.96)
BUTTON_TEAL = vector(0.27, 0.81, 0.73)
BUTTON_AMBER = vector(0.99, 0.72, 0.32)
BUTTON_INK = vector(0.07, 0.10, 0.14)

PAGE_CSS = """<style>
body { background: #0f1119 !important; color: #c8cfdc;
       font: 14px/1.4 'Segoe UI', sans-serif; font-variant-numeric: tabular-nums; }
.ui-slider { background: #2a3040 !important; border: 1px solid #3d4558 !important; }
.ui-slider-handle { background: #4a8ef0 !important; border: none !important; }
button { border: 1px solid #465169; border-radius: 6px; padding: 5px 9px;
         margin: 0 4px 5px 0; cursor: pointer; font: 600 13px 'Segoe UI', sans-serif; }
button:hover { filter: brightness(1.12); }
button:focus-visible { outline: 2px solid #8fded5; outline-offset: 2px; }
div:has(> .fanatic-panel-title) { box-sizing: border-box; max-width: 420px;
    padding: 8px 12px 10px; background: #161a24; }
.fanatic-panel-title { margin: 0; color: #f1f4fa; font-size: 30px; line-height: 1.1; }
.panel-tagline { color: #a7b0c0; margin-top: 4px; }
.panel-section { margin: 10px 0 6px; padding-top: 6px; border-top: 1px solid #30394d;
    color: #aeb9cc; font: 700 11px 'Segoe UI', sans-serif; letter-spacing: .12em; }
.panel-label { display: inline-block; width: 95px; padding-bottom: 7px; }
.xray-legend { color: #b6c0d2; font-size: 11px; white-space: nowrap; }
.xray-legend span { margin-right: 8px; }
.live-tiles { display: inline-grid; grid-template-columns: repeat(3, 1fr); gap: 6px;
              width: 350px; box-sizing: border-box; vertical-align: top; }
.live-tile { background: #1e2533; border: 1px solid #313b50; border-radius: 6px;
    padding: 6px 8px; white-space: normal; min-width: 0; }
.live-tile small { display: block; color: #afbbcf; font-size: 10px; letter-spacing: .08em; }
.live-tile strong { display: block; color: #f1f4fa; font-size: 22px; line-height: 1.15; }
.live-tile .new-best { color: #57dfca; }
.live-note { min-height: 19px; margin-top: 4px; color: #b6c0d2; font-size: 12px; }
.mass-readout { display: flex; gap: 18px; font-size: 13px; }
.mass-true { color: #f25959; }
.mass-estimate { color: #5999ff; }
::-webkit-scrollbar { width: 10px; background: #0f1119; }
::-webkit-scrollbar-thumb { background: #2a3040; border-radius: 5px; }
.js-plotly-plot, .plot-container { background: #161a24 !important; }
.main-svg { background: transparent !important; }
.bglayer rect, .legend .bg { fill: #161a24 !important; }
.gridlayer path, .zerolinelayer path { stroke: #262c3a !important; }
.main-svg text { fill: #c8cfdc !important; }
.modebar { display: none !important; }
</style>"""

SCENE_WIDTH = 820
SCENE_HEIGHT = 700
PANEL_WIDTH = 420
FLING_VELOCITY = np.array([3.0, 2.0, 0.0])

fps = 60
dt = 1 / 240
steps = 4


def toggle_style(control, name, enabled):
    control.text = f"{name}: {'on' if enabled else 'off'}"
    control.background = BUTTON_TEAL if enabled else BUTTON_SLATE
    control.color = BUTTON_INK if enabled else BUTTON_TEXT


def stat_tile(title, value, new_best=False):
    label = "<small class='new-best'>NEW BEST</small>" if new_best else f"<small>{title}</small>"
    return f"<div class='live-tile'>{label}<strong>{value}</strong></div>"


def run():
    scene.append_to_title(PAGE_CSS)
    scene.width = SCENE_WIDTH
    scene.height = SCENE_HEIGHT
    scene.align = "left"
    scene.background = BACKGROUND
    scene.ambient = color.gray(0.35)

    panel = canvas(width=PANEL_WIDTH, height=1, align="right", background=PANEL_BACKGROUND)
    scene.select()

    box_min = np.array([-2.0, 0.0, -1.5])
    box_max = np.array([2.0, 3.0, 1.5])
    gravity = np.array([0.0, -9.81, 0.0])

    fan = Fan(position=[0.0, 0.3, 0.0], airflow=7.4, max_speed=40.0, max_accel=80.0,
              max_ang_speed=12.0, max_ang_accel=60.0)
    ball = Ball(position=np.array([0.0, 0.7, 0.0]), velocity=np.zeros(3))
    world = World(ball, box_min, box_max, gravity, fan=fan, jet=JetModel())
    controller = Controller(world.jet, ball.radius)
    timer = RecoveryTimer()
    sim_time = 0.0

    scene.center = vector(0.0, 1.25, 0.0)
    scene.forward = vector(-0.66, -0.22, -0.73)
    scene.range = 3.0
    floor = FloorTiles(box_min, box_max, colour=FLOOR)
    draw_floor_grid(box_min, box_max, spacing=0.25, colour=GRID)
    draw_box_wireframe(box_min, box_max, colour=EDGES)

    tail = CometTail(ball.radius, BALL)
    fan_model = FanModel(FAN)
    air = AirStreaks(AIR, BACKGROUND)
    xray = XRay()
    catch_pulse = CatchPulse(TARGET)
    xray_on = [False]
    ball_visual = sphere(pos=to_vec(ball.position), radius=ball.radius, color=BALL)
    ball_shadow = make_shadow(ball.radius)
    fan_shadow = make_shadow(0.15)

    inner_min = box_min + np.array([0.4, 0.5, 0.4])
    inner_max = box_max - np.array([0.4, 0.4, 0.4])

    target = np.array([0.0, 1.5, 0.0])
    target_visual = sphere(pos=to_vec(target), radius=0.04, color=TARGET_AMBER, pickable=False)
    dragging_target = [False]
    move_target_mode = [False]

    nag = label(text="Put the ball down.", height=24, color=color.red,
                box=False, visible=False, pos=to_vec(ball.position))
    skin = vector(0.95, 0.76, 0.6)
    parts = [
        box(pos=vector(0, 0, 0), size=vector(0.12, 0.08, 0.06), color=skin),
        box(pos=vector(0, 0.09, 0.005), size=vector(0.026, 0.11, 0.026), color=skin),
        box(pos=vector(-0.045, 0.045, 0.02), size=vector(0.024, 0.024, 0.03), color=skin),
        box(pos=vector(-0.02, 0.045, 0.02), size=vector(0.024, 0.024, 0.03), color=skin),
        box(pos=vector(0.03, 0.045, 0.02), size=vector(0.024, 0.024, 0.03), color=skin),
        box(pos=vector(0.0, -0.01, 0.04), size=vector(0.08, 0.022, 0.022), color=skin),
    ]
    hand = compound(parts, visible=False, pickable=False)
    hand_yaw = 0.0

    def set_mass(s):
        world.ball.mass = s.value

    def set_gravity(s):
        world.gravity = np.array([0.0, -s.value, 0.0])

    def toggle_estimator(b):
        controller.estimation_enabled = not controller.estimation_enabled
        toggle_style(b, "Estimator", controller.estimation_enabled)

    def toggle_xray(b):
        xray_on[0] = not xray_on[0]
        toggle_style(b, "X-ray", xray_on[0])

    def toggle_move_target(b):
        move_target_mode[0] = not move_target_mode[0]
        toggle_style(b, "Move target", move_target_mode[0])

    def launch_volleyball(b):
        subprocess.Popen(
            [sys.executable, "-m", "fanatic.volleyball"],
            cwd=Path(__file__).resolve().parents[1],
        )

    def recovery_settings():
        return (round(world.ball.mass, 3), round(-world.gravity[1], 2),
                controller.estimation_enabled)

    def start_timer():
        if timer.is_calm(world.ball.position, world.ball.velocity, target):
            return
        timer.start(sim_time, float(np.linalg.norm(world.ball.velocity)), recovery_settings())
        timer.update(sim_time, world.ball.position, world.ball.velocity, target, world.fan.position)

    def refresh_readouts():
        label_text = "Estimated" if controller.estimation_enabled else "Assumed"
        readout.text = ("<div class='mass-readout'>"
                        f"<span class='mass-true'>True <b>{world.ball.mass:.3f} kg</b></span>"
                        f"<span class='mass-estimate'>{label_text} <b>{controller.mass_in_use:.3f} kg</b></span></div>")

        settings = recovery_settings()
        recovery = f"{timer.last_time:.2f} s" if timer.result == "recovered" else "—"
        has_approach = (timer.active or timer.result is not None) and np.isfinite(timer.closest)
        closest = f"{timer.closest:.2f} m" if has_approach else "—"
        best_time = timer.best.get(settings)
        best = f"{best_time:.2f} s" if best_time is not None else "—"
        new_best = timer.new_best and timer.result == "recovered" and timer.settings == settings
        note = "Throw the ball or use Fling test."
        if timer.active:
            note = f"Recovering… {sim_time - timer.start_time:.2f} s · Throw {timer.throw_speed:.1f} m/s"
        elif timer.result == "recovered":
            note = f"Throw {timer.throw_speed:.1f} m/s"
        elif timer.result == "failed":
            note = f"{timer.timeout:.0f} s limit reached · Throw {timer.throw_speed:.1f} m/s"
        stats_text.text = ("<div class='live-tiles'>"
                           + stat_tile("RECOVERY", recovery)
                           + stat_tile("CLOSEST", closest)
                           + stat_tile("BEST", best, new_best)
                           + f"</div><div class='live-note'>{note}</div>")

    def fling_test(b):
        if world.held:
            return
        world.ball.position = target.copy()
        controller.reset()
        tail.reset(world.ball.position)
        world.release(FLING_VELOCITY)
        start_timer()

    panel.append_to_caption("<h2 class='fanatic-panel-title'>Fanatic</h2>"
                            "<div class='panel-tagline'>A fan that refuses to drop the ball.</div>"
                            "<div class='panel-section'>CONTROLS</div>"
                            "<span class='panel-label'>Ball mass (kg)</span>")
    slider(pos=panel.caption_anchor, bind=set_mass, min=0.02, max=0.15, value=0.05, length=245)
    panel.append_to_caption("<br><span class='panel-label'>Gravity (m/s²)</span>")
    slider(pos=panel.caption_anchor, bind=set_gravity, min=2.0, max=15.0, value=9.81, length=245)
    panel.append_to_caption("<br>")
    button(pos=panel.caption_anchor, text="Fling test", bind=fling_test,
           background=BUTTON_AMBER, color=BUTTON_INK)
    button(pos=panel.caption_anchor, text="Volleyball", bind=launch_volleyball,
           background=BUTTON_SLATE, color=BUTTON_TEXT)
    panel.append_to_caption("<div class='panel-section'>MODES</div>")
    button(pos=panel.caption_anchor, text="Estimator: on", bind=toggle_estimator,
           background=BUTTON_TEAL, color=BUTTON_INK)
    button(pos=panel.caption_anchor, text="X-ray: off", bind=toggle_xray,
           background=BUTTON_SLATE, color=BUTTON_TEXT)
    button(pos=panel.caption_anchor, text="Move target: off", bind=toggle_move_target,
           background=BUTTON_SLATE, color=BUTTON_TEXT)
    panel.append_to_caption(
        "<div class='xray-legend'>"
        "<span><b style='color:#f2e680'>■</b> Path</span>"
        "<span><b style='color:#ff5959'>■</b> Force</span>"
        "<span><b style='color:#99ccff'>■</b> Fan target</span>"
        "<span><b style='color:#66ff99'>■</b> Clearance</span>"
        "<span><b style='color:#ff4d4d'>■</b> Breach</span></div>"
        "<div class='panel-section'>LIVE</div>")
    stats_text = wtext(pos=panel.caption_anchor, text="")
    panel.append_to_caption("<div class='panel-section'>MASS ESTIMATE</div>")
    readout = wtext(pos=panel.caption_anchor, text="")
    refresh_readouts()

    mass_graph = graph(width=PANEL_WIDTH, height=310, align="right", ymin=0.0, ymax=0.16,
                       xtitle="Simulation time (s)", ytitle="Mass (kg)",
                       scroll=True, xmin=0, xmax=20, fast=False,
                       background=PANEL_BACKGROUND, foreground=color.white)
    true_curve = gcurve(graph=mass_graph, color=TRUE_RED, width=3)
    est_curve = gcurve(graph=mass_graph, color=EST_BLUE, width=3)
    frame_count = 0

    history = []

    def record():
        history.append((time.perf_counter(), world.ball.position.copy()))

    def on_down(evt):
        if not move_target_mode[0]:
            p = scene.mouse.project(normal=scene.forward, point=ball_visual.pos)
            if p is not None and mag(p - ball_visual.pos) < 4 * ball_visual.radius:
                world.grab()
                timer.cancel()
                tail.reset(world.ball.position)
                scene.userzoom = False
                scene.userspin = False
                scene.userpan = False
                history.clear()
                record()
                return

        q = scene.mouse.project(normal=scene.forward, point=target_visual.pos)
        if q is not None and mag(q - target_visual.pos) < 0.15:
            dragging_target[0] = True
            scene.userzoom = False
            scene.userspin = False
            scene.userpan = False

    def on_move(evt):
        if dragging_target[0]:
            q = scene.mouse.project(normal=scene.forward, point=target_visual.pos)
            if q is not None:
                target[:] = np.clip([q.x, q.y, q.z], inner_min, inner_max)
                target_visual.pos = to_vec(target)
            return
        if not world.held:
            return
        p = scene.mouse.project(normal=scene.forward, point=ball_visual.pos)
        if p is None:
            return
        world.move_held([p.x, p.y, p.z])
        record()
        now = time.perf_counter()
        while history and now - history[0][0] > 0.1:
            history.pop(0)

    def on_up(evt):
        scene.userzoom = True
        scene.userspin = True
        scene.userpan = True
        if dragging_target[0]:
            dragging_target[0] = False
            return
        now = time.perf_counter()
        while history and now - history[0][0] > 0.1:
            history.pop(0)
        if not world.held:
            return
        if len(history) < 2 or (history[-1][0] - history[0][0]) == 0:
            world.release(np.zeros(3))
        else:
            world.release(
                (history[-1][1] - history[0][1]) / (history[-1][0] - history[0][0])
            )
        start_timer()

    scene.bind("mousedown", on_down)
    scene.bind("mousemove", on_move)
    scene.bind("mouseup", on_up)

    while True:
        rate(fps)
        for _ in range(steps):
            obs = Observation(
                ball_position=world.ball.position.copy(),
                ball_velocity=world.ball.velocity.copy(),
                held=world.held,
                gravity=world.gravity.copy(),
                target=target.copy(),
                fan_position=world.fan.position.copy(),
                fan_direction=world.fan.direction().copy(),
                fan_airflow=world.fan.airflow,
                in_contact=world.in_contact(),
                view_direction=np.array([scene.forward.x, scene.forward.y, scene.forward.z]),
            )
            command = controller.update(obs, dt)
            world.fan.apply(command, dt)
            world.step(dt)

        sim_time += steps * dt
        was_recovering = timer.active
        timer.update(sim_time, world.ball.position, world.ball.velocity, target, world.fan.position)
        if was_recovering and timer.result == "recovered":
            catch_pulse.start(target)
            refresh_readouts()
        catch_pulse.update(1 / fps, scene.forward)
        frame_count += 1
        if frame_count % 6 == 0:
            true_curve.plot(sim_time, world.ball.mass)
            est_curve.plot(sim_time, controller.mass_in_use)
            refresh_readouts()

        ball_visual.pos = to_vec(world.ball.position)
        settled = timer.is_calm(world.ball.position, world.ball.velocity, target)
        target_visual.color = TARGET if settled else TARGET_AMBER
        if move_target_mode[0]:
            target_visual.radius = 0.08
        else:
            target_visual.radius = 0.06 if settled else 0.04
        fan_direction = world.fan.direction()
        fan_model.update(world.fan.position, fan_direction, world.fan.airflow, 1 / fps)
        air_at_ball = np.linalg.norm(world.jet.air_velocity(
            world.ball.position, world.fan.position, fan_direction, world.fan.airflow))
        strength = float(np.clip((air_at_ball - 1.0) / 9.0, 0.0, 1.0))
        air.update(world.fan.position, fan_direction, world.fan.airflow, 1 / fps,
                   world.ball.position, ball.radius, strength)
        update_shadow(ball_shadow, world.ball.position, box_min, box_max, ball.radius)
        update_shadow(fan_shadow, world.fan.position, box_min, box_max, 0.15)
        floor.update(world.fan.position)
        tail.update(world.ball.position, 1 / fps)
        xray.update(xray_on[0], world.ball.position, world.ball.velocity, world.gravity,
                    controller.last_force, controller.last_fan_target,
                    world.fan.position, CLEARANCE)

        nag.visible = controller.is_grumpy
        nag.pos = to_vec(world.fan.position + np.array([0.0, -0.3, 0.0]))
        hand.visible = controller.is_grumpy
        if hand.visible:
            hand.pos = to_vec(world.fan.position + np.array([0.2, 0.0, 0.0]))
            toward_user = -np.array([scene.forward.x, 0.0, scene.forward.z])
            target_yaw = np.arctan2(toward_user[0], toward_user[2])
            hand.rotate(angle=target_yaw - hand_yaw, axis=vector(0, 1, 0), origin=hand.pos)
            hand_yaw = target_yaw
