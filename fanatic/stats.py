"""
Track the ball's return to its target after a fling.
The main simulation uses these measurements to display recovery times and best results.
"""

import numpy as np


class RecoveryTimer:
    """Measure how long the ball takes to settle after a throw."""

    def __init__(self, pos_tol=0.05, speed_tol=0.2, hold_time=0.5, timeout=10.0):
        self.pos_tol = pos_tol
        self.speed_tol = speed_tol
        self.hold_time = hold_time
        self.timeout = timeout
        self.active = False
        self.start_time = 0.0
        self.calm_since = None
        self.throw_speed = 0.0
        self.closest = np.inf
        self.result = None
        self.last_time = None
        self.new_best = False
        self.settings = None
        self.best = {}

    def is_calm(self, ball_pos, ball_vel, target):
        return (np.linalg.norm(ball_pos - target) < self.pos_tol
                and np.linalg.norm(ball_vel) < self.speed_tol)

    def start(self, now, throw_speed, settings):
        self.active = True
        self.start_time = now
        self.calm_since = None
        self.throw_speed = throw_speed
        self.closest = np.inf
        self.result = None
        self.last_time = None
        self.new_best = False
        self.settings = settings

    def cancel(self):
        self.active = False

    def update(self, now, ball_pos, ball_vel, target, fan_pos):
        if not self.active:
            return

        self.closest = min(self.closest, np.linalg.norm(fan_pos - ball_pos))
        if self.is_calm(ball_pos, ball_vel, target):
            if self.calm_since is None:
                self.calm_since = now
            elif now - self.calm_since >= self.hold_time:
                self.active = False
                self.result = "recovered"
                self.last_time = self.calm_since - self.start_time
                previous_best = self.best.get(self.settings)
                self.new_best = previous_best is None or bool(self.last_time < previous_best)
                if self.new_best:
                    self.best[self.settings] = self.last_time
        else:
            self.calm_since = None

        if self.active and now - self.start_time > self.timeout:
            self.active = False
            self.result = "failed"
