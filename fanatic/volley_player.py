"""
Control one volleyball fan as it reads the ball, gets into position, and hits.
Use predicted trajectories and personality stats to decide how each fan plays.
"""

from dataclasses import dataclass, replace

import numpy as np
from fanatic.interfaces import FanCommand
from fanatic.volley_world import side_of

STANDOFF = 0.45
NET_MARGIN = 0.35
NET_HEIGHT = 1.2
READY_X = 1.6
READY_HEIGHT = 0.4
HIT_HEIGHT = 1.0
CONTACT_HEIGHT = 1.3
FAN_LAG = 0.25
HIT_GAIN = 12.0
HIT_ACCEL = 80.0
HIT_TOLERANCE = 0.5
HIT_MAX_TIME = 0.4
AFTER_HIT_REST = 0.5
RELAUNCH_EVERY = 0.05
MISREAD_MIN = 0.15
MISREAD_MAX = 0.6


@dataclass(frozen=True)
class PointContext:
    won_last_point: bool | None
    loss_streak: int
    score: int
    opponent_score: int
    points_to_win: int
    last_rally: int


def _aim(direction):
    tilt = np.arccos(np.clip(direction[1], -1.0, 1.0))
    turn = np.arctan2(direction[2], direction[0])
    return float(tilt), float(turn)


class VolleyPlayer:
    """Decide where a single fan should wait, intercept the ball, and aim its hits."""

    def __init__(self, side, fan, jet, court_min, court_max, rng=None, estimator=None):
        self.side = side
        self.fan = fan
        self.jet = jet
        self.court_min = court_min
        self.court_max = court_max
        self.rng = rng
        self.estimator = estimator
        self.name = ""
        self.state = "WAIT"
        self.catch_point = None
        self.read_timer = 0.0
        self.read_offset = None
        self.cooldown = 0.0
        self.locked = False
        self.hitting = False
        self.launch = None
        self.aim = None
        self.hit_time = 0.0
        self.relaunch_timer = 0.0
        self.read_error = 0.0
        self.error_rate = 0.0
        self.personality = None
        self.effective_stats = None
        self.base_limits = {}
        self.apex_above_net = 0.6
        self.aim_spread_x = 0.5
        self.aim_spread_z = 0.6
        self.misread_scale = 1.0

    def _clamp(self, point):
        p = np.array(point, dtype=float)
        p[0] = self.side * max(self.side * p[0], NET_MARGIN)
        p[0] = np.clip(p[0], self.court_min[0] + 0.2, self.court_max[0] - 0.2)
        p[2] = np.clip(p[2], self.court_min[2] + 0.2, self.court_max[2] - 0.2)
        return p

    def home(self, height):
        return np.array([self.side * READY_X, height, 0.0])

    def mass_guess(self, ball):
        if self.estimator is not None:
            return self.estimator.mass
        return ball.mass

    def _drag_k(self, ball):
        return (0.5 * self.jet.air_density * self.jet.drag_coeff
                * np.pi * ball.radius ** 2 / self.mass_guess(ball))

    def _fly(self, ball, start, velocity, gravity, height):
        # Simulate flight with drag until the ball descends to height, tracking net clearance.
        k = self._drag_k(ball)
        p = np.array(start, dtype=float)
        v = np.array(velocity, dtype=float)
        step = 0.01
        net_clearance = np.inf
        for _ in range(400):
            prev_x = p[0]
            if v[1] < 0 and p[1] <= height:
                return p, net_clearance
            v = v + (gravity - k * np.linalg.norm(v) * v) * step
            p = p + v * step
            if prev_x * p[0] <= 0:
                net_clearance = min(net_clearance, p[1] - NET_HEIGHT)
        return None, net_clearance

    def _predict_contact(self, ball, gravity):
        point, _ = self._fly(ball, ball.position, ball.velocity, gravity, CONTACT_HEIGHT)
        if point is None:
            return None
        return np.array([point[0], CONTACT_HEIGHT, point[2]])

    def _launch_velocity(self, ball, gravity, aim_point):
        # Shooting method: raise the launch to clear the net and adjust its range to the aim point.
        g = -gravity[1]
        start = ball.position
        apex = max(NET_HEIGHT + self.apex_above_net, start[1] + 0.3)
        vy = np.sqrt(2 * g * (apex - start[1])) * 1.15
        flat = aim_point - start
        flat[1] = 0.0
        distance = max(np.linalg.norm(flat), 0.05)
        heading = flat / distance
        horizontal = distance / (2 * vy / g)
        for _ in range(10):
            v = heading * horizontal + np.array([0.0, vy, 0.0])
            land, clearance = self._fly(ball, start, v, gravity, aim_point[1])
            if clearance < 0.2:
                vy *= 1.08
                continue
            if land is None:
                break
            travelled = np.dot(land - start, heading)
            if travelled <= 0:
                break
            horizontal *= np.clip(distance / travelled, 0.5, 2.0)
        return heading * horizontal + np.array([0.0, vy, 0.0])

    def _airflow_for(self, force_mag, ball_radius, speed_along_jet, distance):
        area = np.pi * ball_radius ** 2
        u_rel = np.sqrt(2 * force_mag / (self.jet.air_density * self.jet.drag_coeff * area))
        u = max(0.0, u_rel + speed_along_jet)
        attenuation = min(1.0, self.jet.k_decay * self.jet.nozzle_diameter / distance) \
            if distance > 1e-6 else 1.0
        return u / max(attenuation, 1e-6)

    def apply_personality(self, personality, base_limits):
        self.name = personality.name
        self.personality = personality
        self.base_limits = base_limits
        self._apply_stats(personality)

    def prepare_point(self, context):
        stats = self.personality
        speed_scale = 1.0
        mistake_scale = 1.0
        leader_score = max(context.score, context.opponent_score)

        if stats.trait == "Chaos" and self.rng is not None:
            stats = replace(stats, **{
                name: max(0, min(100, getattr(stats, name) + self.rng.randint(-20, 20)))
                for name in ("spd", "read", "calm", "pow", "aim")
            })
        elif stats.trait == "Tilt":
            stats = replace(stats, calm=max(0, stats.calm - 10 * context.loss_streak))
        elif stats.trait == "Slow starter":
            points_played = context.score + context.opponent_score
            speed_scale = 0.6 + 0.4 * min(1.0, points_played / 5)
        elif stats.trait == "Clutch" and leader_score == context.points_to_win - 1:
            mistake_scale = 0.5
        elif stats.trait == "Nerves" and (leader_score >= max(1, context.points_to_win - 3)
                                          and abs(context.score - context.opponent_score) <= 1):
            mistake_scale = 2.0
        elif stats.trait == "Crowd pleaser" and context.score > context.opponent_score:
            mistake_scale = 1.5

        self._apply_stats(stats, speed_scale, mistake_scale)

    def _apply_stats(self, stats, speed_scale=1.0, mistake_scale=1.0):
        agility = (0.5 + 0.5 * (stats.spd / 100)) * speed_scale
        for key, value in self.base_limits.items():
            setattr(self.fan, key, value * agility)

        self.read_error = 0.14 - 0.12 * (stats.read / 100)
        max_error_rate = 0.32
        error_rate_range = 0.28
        self.error_rate = (max_error_rate - error_rate_range * (stats.calm / 100)) * mistake_scale
        effective_calm = round(100 * (max_error_rate - self.error_rate) / error_rate_range)
        self.effective_stats = replace(stats, spd=round(stats.spd * speed_scale),
                                       calm=max(0, min(100, effective_calm)))
        self.apex_above_net = self._apex_for(stats.pow)
        self.aim_spread_x = 0.2 + 0.6 * (stats.aim / 100)
        self.aim_spread_z = 0.3 + 0.6 * (stats.aim / 100)
        self.misread_scale = 0.5 if stats.trait == "Steady" else 1.0

    @staticmethod
    def _apex_for(power):
        return 0.9 - 0.5 * (power / 100)

    def stand_down(self, seconds):
        self.cooldown = seconds
        self.hitting = False
        self.launch = None
        self.read_offset = None

    def reset(self):
        self.stand_down(0.0)
        self.locked = False
        self.state = "WAIT"
        self.catch_point = None
        self.read_timer = 0.0

    def _wait(self, dt):
        self.state = "WAIT"
        self.fan.apply(FanCommand(self._clamp(self.home(READY_HEIGHT)), 0.0, 0.0, 0.0), dt)

    def update(self, ball, gravity, dt, *, opponent_position=None, rally=0):
        """Choose and apply a FanCommand for one physics step."""
        if self.cooldown > 0:
            self.cooldown -= dt
            return self._wait(dt)
        on_my_side = side_of(ball.position[0]) == self.side
        coming_to_me = ball.velocity[0] * self.side > 0.1
        if not on_my_side:
            self.locked = False
        if self.locked:
            return self._wait(dt)

        if self.hitting:
            command = self._hit(ball, gravity, dt)
        elif on_my_side and ball.velocity[1] <= 0.5 and ball.position[1] <= CONTACT_HEIGHT:
            self._start_hit(ball, gravity, opponent_position, rally)
            command = self._hit(ball, gravity, dt)
        elif (on_my_side or coming_to_me) and self._landing_is_mine(ball, gravity, dt):
            self.state = "READ"
            if self.read_offset is None:
                self.read_offset = self._misjudge()
            spot = self.catch_point + self.read_offset - np.array([0.0, STANDOFF, 0.0])
            command = FanCommand(self._clamp(spot), 0.0, 0.0, 0.0)
        else:
            self.read_offset = None
            return self._wait(dt)
        self.fan.apply(command, dt)

    def _landing_is_mine(self, ball, gravity, dt):
        self.read_timer -= dt
        if self.read_timer <= 0 or self.catch_point is None:
            self.catch_point = self._predict_contact(ball, gravity)
            self.read_timer = 0.05
        return self.catch_point is not None and side_of(self.catch_point[0]) == self.side

    def _misjudge(self):
        # Represent a misread as a horizontal offset from the predicted contact point.
        if self.rng is None:
            return np.zeros(3)
        angle = self.rng.uniform(0, 2 * np.pi)
        size = abs(self.rng.gauss(0.0, self.read_error))
        if self.rng.random() < self.error_rate:
            size = self.rng.uniform(MISREAD_MIN, MISREAD_MAX) * self.misread_scale
        return size * np.array([np.cos(angle), 0.0, np.sin(angle)])

    def _choose_aim(self, opponent_position=None):
        centre = np.array([-self.side * READY_X, CONTACT_HEIGHT, 0.0])
        if self.rng is None:
            return centre

        pinpoint = (self.effective_stats is not None and self.effective_stats.trait == "Pinpoint"
                    and opponent_position is not None)
        if pinpoint:
            candidates = [self._sample_aim(centre) for _ in range(5)]
            return max(candidates, key=lambda spot: np.linalg.norm(spot - opponent_position))
        return self._sample_aim(centre)

    def _sample_aim(self, centre):
        return centre + np.array([self.rng.uniform(-self.aim_spread_x, self.aim_spread_x), 0.0,
                                  self.rng.uniform(-self.aim_spread_z, self.aim_spread_z)])

    def _start_hit(self, ball, gravity, opponent_position=None, rally=0):
        if self.read_offset is None:
            self.read_offset = self._misjudge()
        stats = self.effective_stats
        if stats is not None and stats.trait == "Crowd pleaser":
            power = min(100, stats.pow + 2 * max(0, rally - 5))
            self.apex_above_net = self._apex_for(power)
        self.aim = self._choose_aim(opponent_position)
        self.hitting = True
        self.hit_time = 0.0
        self.launch = self._launch_velocity(ball, gravity, self.aim)
        self.relaunch_timer = RELAUNCH_EVERY

    def _hit(self, ball, gravity, dt):
        self.state = "HIT"
        self.hit_time += dt
        self.relaunch_timer -= dt
        # Recalculate the launch about every 0.05 s as the ball moves during the hit.
        if self.relaunch_timer <= 0:
            self.launch = self._launch_velocity(ball, gravity, self.aim)
            self.relaunch_timer = RELAUNCH_EVERY
        error = self.launch - ball.velocity
        launch_speed = np.linalg.norm(self.launch)
        along = np.dot(ball.velocity, self.launch) / launch_speed
        crossed = side_of(ball.position[0]) != self.side
        done = np.linalg.norm(error) < HIT_TOLERANCE or along >= 0.95 * launch_speed
        # Stop near the planned launch, on crossing, or at the time limit.
        # Lock out another hit until the ball leaves this side.
        if done or crossed or self.hit_time > HIT_MAX_TIME:
            self.stand_down(AFTER_HIT_REST)
            self.locked = True
            return FanCommand(self._clamp(self.home(READY_HEIGHT)), 0.0, 0.0, 0.0)
        accel = np.clip(HIT_GAIN * error, -HIT_ACCEL, HIT_ACCEL)
        force = self.mass_guess(ball) * (accel - gravity)
        force_mag = np.linalg.norm(force)
        direction = force / force_mag
        tilt, turn = _aim(direction)
        offset = self.read_offset if self.read_offset is not None else np.zeros(3)
        fan_target = self._clamp(ball.position + offset + ball.velocity * FAN_LAG
                                 - STANDOFF * direction)
        z = np.linalg.norm(ball.position - self.fan.position)
        airflow = self._airflow_for(force_mag, ball.radius, np.dot(ball.velocity, direction), z)
        return FanCommand(fan_target, tilt, turn, float(airflow))
