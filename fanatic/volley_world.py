"""
Simulate the volleyball court under gravity and the force of both fans' jets.
Track rebounds off the net and boundaries, and report where the ball first lands.
"""

import numpy as np


def side_of(x):
    return -1 if x < 0 else 1


class VolleyWorld:
    """Advance the ball and report rebounds and floor contacts to the match."""

    def __init__(self, ball, fans, jet, court_min, court_max, gravity, net_height,
                 restitution=0.8):
        self.ball = ball
        self.fans = fans
        self.jet = jet
        self.court_min = court_min
        self.court_max = court_max
        self.gravity = gravity
        self.net_height = net_height
        self.restitution = restitution
        self.landed_side = None
        self.bounced = False

    def reset_ball(self, position, velocity):
        self.ball.position = np.array(position, dtype=float)
        self.ball.velocity = np.array(velocity, dtype=float)
        self.landed_side = None

    def step(self, dt):
        b = self.ball
        self.bounced = False
        force = np.zeros(3)
        for fan in self.fans:
            force += self.jet.force_on_ball(b.position, b.velocity, b.radius,
                                            fan.position, fan.direction(), fan.airflow)
        prev_x = b.position[0]
        b.velocity += (self.gravity + force / b.mass) * dt
        b.position += b.velocity * dt

        # Send the ball back to its previous side if it reaches the net below the top.
        if abs(b.position[0]) < b.radius and b.position[1] < self.net_height:
            side = side_of(prev_x)
            b.position[0] = side * b.radius
            b.velocity[0] = -self.restitution * b.velocity[0]
            self.bounced = True

        for i in range(3):
            if b.position[i] - b.radius < self.court_min[i] and b.velocity[i] < 0:
                b.position[i] = self.court_min[i] + b.radius
                b.velocity[i] = -self.restitution * b.velocity[i]
                self.bounced = True
                if i == 1 and self.landed_side is None:
                    self.landed_side = side_of(b.position[0])
            if b.position[i] + b.radius > self.court_max[i] and b.velocity[i] > 0:
                b.position[i] = self.court_max[i] - b.radius
                b.velocity[i] = -self.restitution * b.velocity[i]
                self.bounced = True
