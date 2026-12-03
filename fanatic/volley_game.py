"""
Build volleyball matches and manage serving, scoring, and the win target.
Step the players and court together while sharing one ball mass estimate.
"""

import numpy as np
from fanatic.estimator import MassEstimator
from fanatic.fan import Fan
from fanatic.interfaces import FanCommand
from fanatic.jet import JetModel
from fanatic.personalities import PERSONALITIES
from fanatic.physics import Ball
from fanatic.volley_player import (NET_HEIGHT, READY_X, READY_HEIGHT, HIT_HEIGHT, STANDOFF,
                                    PointContext, VolleyPlayer)
from fanatic.volley_world import VolleyWorld, side_of

POINT_PAUSE = 1.5
POINTS_TO_WIN = 11
COURT_MIN = np.array([-3.0, 0.0, -1.5])
COURT_MAX = np.array([3.0, 3.5, 1.5])
GRAVITY = np.array([0.0, -9.81, 0.0])
DT = 1 / 240
FAN_LIMITS = dict(max_speed=40.0, max_accel=80.0, max_ang_speed=12.0, max_ang_accel=60.0)
VOLLEY_AIRFLOW_MAX = 80.0
VOLLEY_JET = dict(nozzle_diameter=0.3, spread=0.25)


def create_match(rng, points_to_win=POINTS_TO_WIN):
    sides = (-1, 1)
    ball = Ball(position=np.array([-READY_X, HIT_HEIGHT, 0.0]), velocity=np.zeros(3))
    fans = [Fan(position=[side * READY_X, READY_HEIGHT, 0.0], airflow=0.0,
                airflow_max=VOLLEY_AIRFLOW_MAX, **FAN_LIMITS) for side in sides]
    world = VolleyWorld(ball, fans, JetModel(**VOLLEY_JET), COURT_MIN, COURT_MAX, GRAVITY, NET_HEIGHT)
    estimator = MassEstimator()
    players = [VolleyPlayer(side, fan, world.jet, COURT_MIN, COURT_MAX, rng, estimator)
               for side, fan in zip(sides, fans)]
    return VolleyMatch(world, players, estimator, rng, FAN_LIMITS, points_to_win=points_to_win)


class VolleyMatch:
    """Run rallies, award points, and reset the court for each serve."""

    def __init__(self, world, players, estimator, rng, base_limits, points_to_win=POINTS_TO_WIN):
        self.world = world
        self.players = players
        self.estimator = estimator
        self.rng = rng
        self.base_limits = base_limits
        self.points_to_win = points_to_win
        self.score = {-1: 0, 1: 0}
        self.rally = 0
        self.best_rally = 0
        self.server = -1
        self.phase = "PLAY"
        self.pause = 0.0
        self.winner = None
        self.message = ""
        self.last_side = -1
        self.personalities = {}
        self.loss_streak = {-1: 0, 1: 0}
        self.last_point_winner = None
        self.last_rally = 0

    def new_match(self, personalities=None):
        chosen = self.rng.sample(PERSONALITIES, 2) if personalities is None else personalities
        for player, personality in zip(self.players, chosen, strict=True):
            player.apply_personality(personality, self.base_limits)
            self.personalities[player.side] = personality
        self.score = {-1: 0, 1: 0}
        self.loss_streak = {-1: 0, 1: 0}
        self.last_point_winner = None
        self.last_rally = 0
        self.best_rally = 0
        self.winner = None
        self.server = self.rng.choice([-1, 1])
        self.serve(self.server)

    def serve(self, side):
        self.world.reset_ball([side * READY_X, HIT_HEIGHT, 0.0], np.zeros(3))
        for player in self.players:
            player.reset()
            player.prepare_point(PointContext(
                won_last_point=None if self.last_point_winner is None else player.side == self.last_point_winner,
                loss_streak=self.loss_streak[player.side],
                score=self.score[player.side],
                opponent_score=self.score[-player.side],
                points_to_win=self.points_to_win,
                last_rally=self.last_rally,
            ))
            if player.side == side:
                player.fan.position = player.home(HIT_HEIGHT - STANDOFF)
                player.fan.velocity = np.zeros(3)
                player.fan.dir = np.array([0.0, 1.0, 0.0])
                player.read_offset = np.zeros(3)
        self.rally = 0
        self.last_side = side
        self.phase = "PLAY"
        self.message = f"{self.personalities[side].name} serves"

    def step(self, gravity, dt):
        if self.phase == "OVER":
            return
        if self.phase == "POINT":
            self.pause -= dt
            for player in self.players:
                home = FanCommand(player.home(READY_HEIGHT), 0.0, 0.0, 0.0)
                player.fan.apply(home, dt)
            self.world.step(dt)
            if self.pause <= 0:
                self.serve(self.server)
            return

        ball = self.world.ball
        before_velocity = ball.velocity.copy()
        before_position = ball.position.copy()
        opponent_positions = [player.fan.position.copy() for player in reversed(self.players)]
        for player, opponent_position in zip(self.players, opponent_positions):
            player.update(ball, gravity, dt, opponent_position=opponent_position, rally=self.rally)
        force = np.zeros(3)
        for fan in self.world.fans:
            force += self.world.jet.force_on_ball(before_position, before_velocity, ball.radius,
                                                  fan.position, fan.direction(), fan.airflow)
        self.world.step(dt)
        if self.estimator is not None and not self.world.bounced:
            accel = (ball.velocity - before_velocity) / dt
            self.estimator.update(accel - gravity, force)

        side = side_of(ball.position[0])
        if side != self.last_side:
            self.rally += 1
            self.best_rally = max(self.best_rally, self.rally)
            self.last_side = side

        if self.world.landed_side is not None:
            winner = -self.world.landed_side
            self.score[winner] += 1
            self.loss_streak[winner] = 0
            self.loss_streak[-winner] += 1
            self.last_point_winner = winner
            self.last_rally = self.rally
            self.server = winner
            name = self.personalities[winner].name
            if self.score[winner] >= self.points_to_win:
                self.phase = "OVER"
                self.winner = winner
                self.message = f"{name} wins {self.score[winner]}-{self.score[-winner]}!"
            else:
                self.phase = "POINT"
                self.pause = POINT_PAUSE
                self.message = f"Point to {name} after a {self.rally}-hit rally"
