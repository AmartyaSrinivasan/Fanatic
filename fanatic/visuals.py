"""
Draw the room, shadows, comet tail, air streaks, fan, catch ring, and X-ray overlay in VPython.
The single-fan and volleyball apps supply the simulation state for rendering.
"""

import numpy as np
from vpython import vector, curve, color, cylinder, box, sphere, compound, ellipsoid, arrow, ring
from collections import deque
import random

BACKGROUND = vector(0.06, 0.07, 0.11)
FLOOR      = vector(0.17, 0.19, 0.24)
GRID       = vector(0.18, 0.22, 0.29)
EDGES      = vector(51 / 255, 64 / 255, 90 / 255)
BALL       = vector(1.00, 0.55, 0.15)
TARGET     = vector(0.20, 0.85, 0.75)
FAN        = vector(0.75, 0.78, 0.82)
AIR        = vector(0.40, 0.80, 1.00)
FAN_BODY   = vector(0.20, 0.45, 0.85)
body_colour = FAN_BODY
def to_vec(arr):
    return vector(arr[0], arr[1], arr[2])


def draw_box_wireframe(box_min, box_max, colour=EDGES):
    xs, ys, zs = (box_min[0], box_max[0]), (box_min[1], box_max[1]), (box_min[2], box_max[2])
    corners = [np.array([x, y, z]) for x in xs for y in ys for z in zs]
    for i, a in enumerate(corners):
        for b in corners[i + 1:]:
            if np.count_nonzero(a != b) == 1:
                curve(pos=[to_vec(a), to_vec(b)], radius=0.006, color=colour)


def draw_floor_grid(box_min, box_max, spacing=0.5, colour=GRID):
    y = box_min[1] + 0.001
    for x in np.arange(box_min[0], box_max[0] + 1e-9, spacing):
        curve(pos=[vector(x, y, box_min[2]), vector(x, y, box_max[2])], radius=0.003, color=colour)
    for z in np.arange(box_min[2], box_max[2] + 1e-9, spacing):
        curve(pos=[vector(box_min[0], y, z), vector(box_max[0], y, z)], radius=0.003, color=colour)

def make_shadow(base_radius):
    return cylinder(pos=vector(0, 0, 0), axis=vector(0, 0.001, 0), radius=base_radius,
                    color=color.black, opacity=0.5, pickable=False)


def update_shadow(shadow, position, box_min, box_max, base_radius):
    height = position[1] - box_min[1]
    over_floor = (box_min[0] <= position[0] <= box_max[0]
                  and box_min[2] <= position[2] <= box_max[2] and height >= 0)
    shadow.visible = over_floor
    if not over_floor:
        return
    shadow.pos = vector(position[0], box_min[1] + 0.002, position[2])
    shadow.radius = base_radius * (1 + 0.25 * height)
    shadow.opacity = max(0.08, 0.5 - 0.12 * height)


class FloorTiles:
    def __init__(self, box_min, box_max, tile=0.25, colour=FLOOR,
                 hole_radius=0.45, near_distance=0.4, min_opacity=0.1):
        self.floor_y = box_min[1]
        self.hole_radius = hole_radius
        self.near_distance = near_distance
        self.min_opacity = min_opacity
        self.tiles, centres = [], []
        for x in np.arange(box_min[0] + tile / 2, box_max[0], tile):
            for z in np.arange(box_min[2] + tile / 2, box_max[2], tile):
                self.tiles.append(box(pos=vector(x, self.floor_y - 0.005, z),
                                      size=vector(tile, 0.01, tile),
                                      color=colour, opacity=1.0, pickable=False))
                centres.append((x, z))
        self.centres = np.array(centres)
        self.current = np.ones(len(self.tiles))

    def update(self, fan_pos):
        nearness = np.clip(1 - abs(fan_pos[1] - self.floor_y) / self.near_distance, 0, 1)
        d = np.linalg.norm(self.centres - np.array([fan_pos[0], fan_pos[2]]), axis=1)
        local = nearness * np.clip(1 - d / self.hole_radius, 0, 1)
        target = 1.0 - (1.0 - self.min_opacity) * local
        changed = np.abs(target - self.current) > 0.02
        for i in np.nonzero(changed)[0]:
            self.tiles[i].opacity = float(target[i])
            self.current[i] = target[i]

class CometTail:
    def __init__(self, radius, colour, pieces=18, time_scale=0.1, max_length=1.0,
                 min_speed=0.5, opacity=0.18, taper=0.7):
        self.radius = radius
        self.time_scale = time_scale
        self.max_length = max_length
        self.min_speed = min_speed
        self.opacity = opacity
        self.taper = taper
        self.history = deque(maxlen=60)
        self.pieces = [sphere(radius=radius, color=colour, opacity=0.0,
                              pickable=False, visible=False) for _ in range(pieces)]

    def update(self, position, frame_dt):
        self.history.appendleft(np.array(position, dtype=float))
        if len(self.history) < 2:
            return self._hide()
        speed = np.linalg.norm(self.history[0] - self.history[1]) / frame_dt
        if speed < self.min_speed:
            return self._hide()
        length = min(self.max_length, speed * self.time_scale)
        strength = min(1.0, speed / 3.0)
        points = list(self.history)
        n = len(self.pieces)
        for k, piece in enumerate(self.pieces):
            along = length * (k + 1) / n
            where = self._point_along(points, along)
            if where is None:
                piece.visible = False
                continue
            shrink = (1 - (k + 1) / (n + 1)) ** self.taper
            piece.pos = to_vec(where)
            piece.radius = self.radius * shrink
            piece.opacity = self.opacity * strength
            piece.visible = True

    @staticmethod
    def _point_along(points, distance):
        travelled = 0.0
        for a, b in zip(points, points[1:]):
            step = np.linalg.norm(b - a)
            if travelled + step >= distance and step > 0:
                return a + (b - a) * (distance - travelled) / step
            travelled += step
        return None

    def _hide(self):
        for piece in self.pieces:
            piece.visible = False

    def reset(self, position):
        self.history.clear()
        self._hide()

class AirStreaks:
    def __init__(self, colour, background, nozzle_diameter=0.05, spread=0.1,
                 streaks=8, length=0.6, segment=0.12, points=10, seed=1):
        self.colour, self.background = colour, background
        self.nozzle_radius = nozzle_diameter / 2
        self.spread = spread
        self.length = length
        self.segment = segment
        self.points = points
        self.rng = random.Random(seed)
        self.time = 0.0
        self.streaks = []
        for _ in range(streaks):
            s = {"along": self.rng.uniform(0, length), "curve": curve(radius=0.004)}
            self._respawn(s, keep_along=True)
            self.streaks.append(s)

    def _respawn(self, s, keep_along=False):
        if not keep_along:
            s["along"] = 0.0
        s["angle"] = self.rng.uniform(0, 2 * np.pi)
        s["radial"] = self.rng.uniform(0.0, 0.8)
        s["phase"] = self.rng.uniform(0, 2 * np.pi)

    def update(self, fan_pos, fan_dir, airflow, frame_dt, ball_pos, ball_radius, strength):
        self.time += frame_dt
        if strength <= 0.0:
            for s in self.streaks:
                s["curve"].visible = False
            return
        d = fan_dir / np.linalg.norm(fan_dir)
        helper = np.array([0.0, 1.0, 0.0]) if abs(d[1]) < 0.9 else np.array([1.0, 0.0, 0.0])
        e1 = np.cross(d, helper)
        e1 = e1 / np.linalg.norm(e1)
        e2 = np.cross(d, e1)

        for s in self.streaks:
            s["along"] += 0.08 * airflow * frame_dt
            if s["along"] > self.length:
                self._respawn(s)
            around = np.cos(s["angle"]) * e1 + np.sin(s["angle"]) * e2
            wiggle_dir = -np.sin(s["angle"]) * e1 + np.cos(s["angle"]) * e2
            pts = []
            for j in range(self.points):
                a = s["along"] + self.segment * j / (self.points - 1)
                width = self.nozzle_radius + self.spread * a
                wave = 0.012 * np.sin(60 * a + s["phase"] - 12 * self.time)
                p = fan_pos + a * d + s["radial"] * width * around + wave * wiggle_dir
                if np.linalg.norm(p - ball_pos) < ball_radius:
                    break
                pts.append(to_vec(p))
            if len(pts) < 2:
                self._respawn(s)
                s["curve"].visible = False
                continue
            fade = np.sin(np.pi * min(1.0, s["along"] / self.length)) * strength
            c = s["curve"]
            c.clear()
            c.append(pos=pts)
            c.color = self.background + (self.colour - self.background) * fade
            c.visible = True

class FanModel:
    def __init__(self, colour, blades=3, blade_length=0.13, blade_width=0.07,
                 blade_thickness=0.01, hub_radius=0.022, pitch_deg=25, spin_rate=2.0,
                 body_colour=FAN_BODY):
        self.spin_rate = spin_rate
        self.angle = 0.0

        parts = [sphere(pos=vector(0, 0, 0), radius=hub_radius, color=colour)]
        centre = hub_radius + blade_length / 2 - 0.01
        for k in range(blades):
            a = 2 * np.pi * k / blades
            radial = vector(0, np.cos(a), np.sin(a))
            blade = ellipsoid(pos=centre * radial,
                              axis=vector(blade_thickness, 0, 0),
                              up=radial,
                              size=vector(blade_thickness, blade_length, blade_width),
                              color=colour)
            blade.rotate(angle=np.radians(pitch_deg), axis=radial, origin=blade.pos)
            parts.append(blade)
        self.blades = compound(parts, origin=vector(0, 0, 0), pickable=False)
        self.size_along_axis = self.blades.size.x
        self.body_gap = 0.04
        self.body_length = 0.12
        self.body = cylinder(radius=0.035, color=body_colour, pickable=False)
        self.axle = cylinder(radius=0.006, color=body_colour, pickable=False)

    def update(self, position, direction, airflow, frame_dt):
        d = direction / np.linalg.norm(direction)
        self.axle.pos = to_vec(position)
        self.axle.axis = to_vec(-d * self.body_gap)
        self.body.pos = to_vec(position - d * self.body_gap)
        self.body.axis = to_vec(-d * self.body_length)
        self.angle += self.spin_rate * airflow * frame_dt
        helper = np.array([0.0, 1.0, 0.0]) if abs(d[1]) < 0.9 else np.array([1.0, 0.0, 0.0])
        e1 = np.cross(d, helper)
        e1 = e1 / np.linalg.norm(e1)
        e2 = np.cross(d, e1)
        self.blades.pos = to_vec(position)
        self.blades.axis = to_vec(d * self.size_along_axis)
        self.blades.up = to_vec(np.cos(self.angle) * e1 + np.sin(self.angle) * e2)


class CatchPulse:
    def __init__(self, colour):
        self.duration = 0.55
        self.elapsed = self.duration
        self.start_radius = 0.11
        self.start_opacity = 0.85
        self.ring = ring(radius=self.start_radius, thickness=0.012, color=colour,
                         visible=False, pickable=False)

    def start(self, target):
        self.elapsed = 0.0
        self.ring.pos = to_vec(target)
        self.ring.radius = self.start_radius
        self.ring.opacity = self.start_opacity
        self.ring.visible = True

    def update(self, frame_dt, view_direction):
        if self.elapsed >= self.duration:
            return

        self.elapsed += frame_dt
        if self.elapsed >= self.duration:
            self.ring.visible = False
            return

        progress = self.elapsed / self.duration
        self.ring.axis = view_direction
        self.ring.radius = self.start_radius + 0.29 * progress
        self.ring.opacity = self.start_opacity * (1.0 - progress)


class XRay:
    SAFE = vector(0.4, 1.0, 0.6)
    BREACH = vector(1.0, 0.3, 0.3)

    def __init__(self, dots=12, horizon=0.6):
        self.horizon = horizon
        self.path = [sphere(radius=0.012, color=vector(0.95, 0.9, 0.5), opacity=0.8,
                            pickable=False, visible=False) for _ in range(dots)]
        self.force_arrow = arrow(shaftwidth=0.02, color=vector(1.0, 0.35, 0.35),
                                 pickable=False, visible=False)
        self.bubble = sphere(radius=0.3, color=self.SAFE, opacity=0.07,
                             pickable=False, visible=False)
        self.fan_ghost = sphere(radius=0.03, color=vector(0.6, 0.8, 1.0), opacity=0.5,
                                pickable=False, visible=False)

    def update(self, on, ball_pos, ball_vel, gravity, force, fan_target, fan_pos, clearance):
        for dot in self.path:
            dot.visible = on
        self.bubble.visible = on
        self.force_arrow.visible = on and bool(np.linalg.norm(force) > 1e-6)
        self.fan_ghost.visible = on and fan_target is not None
        if not on:
            return

        for k, dot in enumerate(self.path, start=1):
            t = self.horizon * k / len(self.path)
            dot.pos = to_vec(ball_pos + ball_vel * t + 0.5 * gravity * t ** 2)

        if self.force_arrow.visible:
            self.force_arrow.pos = to_vec(ball_pos)
            self.force_arrow.axis = to_vec(force * 0.5)

        self.bubble.pos = to_vec(ball_pos)
        self.bubble.radius = clearance
        breached = np.linalg.norm(fan_pos - ball_pos) < clearance
        self.bubble.color = self.BREACH if breached else self.SAFE
        self.bubble.opacity = 0.18 if breached else 0.07

        if fan_target is not None:
            self.fan_ghost.pos = to_vec(fan_target)
