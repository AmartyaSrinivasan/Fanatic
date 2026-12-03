"""
Simulate the ball inside the single-fan room.
Advance gravity, jet forces, and wall bounces, and handle grabs and releases from the app.
"""

from dataclasses import dataclass
import numpy as np


@dataclass
class Ball:
    """Store the ball's position, velocity, radius, and mass."""

    position: np.ndarray
    velocity: np.ndarray
    radius: float = 0.1
    mass: float = 0.05


class World:
    """Advance the ball's motion and enforce the room boundaries."""

    def __init__(self, ball, box_min, box_max, gravity, restitution=0.8, fan=None, jet=None, max_release_speed = 10.0):
        self.ball = ball
        self.box_min = box_min
        self.box_max = box_max
        self.gravity = gravity
        self.restitution = restitution
        self.held = False
        self.fan = fan
        self.jet = jet
        self.max_release_speed = max_release_speed

    def step(self, dt):
        if self.held:
            return

        accel = self.gravity.copy()
        if self.fan is not None and self.jet is not None:
            force = self.jet.force_on_ball(
                self.ball.position, self.ball.velocity, self.ball.radius,
                self.fan.position, self.fan.direction(), self.fan.airflow)
            accel += force / self.ball.mass
        # Semi-implicit Euler updates velocity before using it to advance position.
        self.ball.velocity += accel * dt
        self.ball.position += self.ball.velocity * dt

        # Stop tiny wall rebounds so the ball can come to rest.
        for i in range(3):
            if self.ball.velocity[i] < 0:
                if self.ball.position[i] - self.ball.radius < self.box_min[i]:
                    self.ball.position[i] = self.box_min[i] + self.ball.radius
                    self.ball.velocity[i] = -self.restitution * self.ball.velocity[i]
                    if abs(self.ball.velocity[i]) < 0.05:
                        self.ball.velocity[i] = 0.0
            if self.ball.velocity[i] > 0:
                if self.ball.position[i] + self.ball.radius > self.box_max[i]:
                    self.ball.position[i] = self.box_max[i] - self.ball.radius
                    self.ball.velocity[i] = -self.restitution * self.ball.velocity[i]
                    if abs(self.ball.velocity[i]) < 0.05:
                        self.ball.velocity[i] = 0.0

    def grab(self):
        self.held = True
        self.ball.velocity = np.zeros(3)

    def move_held(self, position):
        if not self.held:
            return
        position = np.array(position, dtype=float)
        self.ball.position = np.clip(
            position, self.box_min + self.ball.radius, self.box_max - self.ball.radius
        )

    def release(self, velocity):
        self.held = False
        velocity = np.array(velocity, dtype=float)
        speed = np.linalg.norm(velocity)
        if speed > self.max_release_speed:
            velocity = velocity * (self.max_release_speed / speed)
        self.ball.velocity = velocity

    def in_contact(self, tol=0.001):
        low = self.box_min + self.ball.radius
        high = self.box_max - self.ball.radius
        pos = self.ball.position
        return bool(np.any((pos - low <= tol) | (high - pos <= tol)))
