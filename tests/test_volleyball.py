import numpy as np
from fanatic.fan import Fan
from fanatic.jet import JetModel
from fanatic.physics import Ball
from fanatic.volley_player import HIT_HEIGHT, NET_MARGIN, READY_X, STANDOFF, VolleyPlayer
from fanatic.volley_world import VolleyWorld, side_of


DT = 1 / 240
COURT_MIN = np.array([-3.0, 0.0, -1.5])
COURT_MAX = np.array([3.0, 3.5, 1.5])
NET_HEIGHT = 1.2
GRAVITY = np.array([0.0, -9.81, 0.0])
LIMITS = dict(max_speed=40.0, max_accel=80.0, max_ang_speed=12.0, max_ang_accel=60.0)


def _world(ball_position, ball_velocity, airflow=0.0):
    ball = Ball(position=np.array(ball_position, dtype=float),
                velocity=np.array(ball_velocity, dtype=float))
    fans = [Fan(position=[-READY_X, 0.4, 0.0], airflow=airflow, airflow_max=80.0, **LIMITS),
            Fan(position=[READY_X, 0.4, 0.0], airflow=airflow, airflow_max=80.0, **LIMITS)]
    jet = JetModel(nozzle_diameter=0.3, spread=0.25)
    return VolleyWorld(ball, fans, jet, COURT_MIN, COURT_MAX, GRAVITY, NET_HEIGHT)


def _rally(seconds):
    world = _world([-READY_X, HIT_HEIGHT, 0.0], [0.0, 0.0, 0.0])
    world.fans[0].position = np.array([-READY_X, HIT_HEIGHT - STANDOFF, 0.0])
    players = [VolleyPlayer(-1, world.fans[0], world.jet, COURT_MIN, COURT_MAX),
               VolleyPlayer(1, world.fans[1], world.jet, COURT_MIN, COURT_MAX)]
    crossings = 0
    last_side = -1
    for _ in range(int(seconds / DT)):
        for player in players:
            player.update(world.ball, GRAVITY, DT)
        world.step(DT)
        for player in players:
            assert player.side * player.fan.position[0] >= NET_MARGIN - 0.01
        assert np.all(world.ball.position >= COURT_MIN + world.ball.radius - 1e-9)
        assert np.all(world.ball.position <= COURT_MAX - world.ball.radius + 1e-9)
        side = side_of(world.ball.position[0])
        if side != last_side:
            crossings += 1
            last_side = side
        if world.landed_side is not None:
            break
    return world, crossings


def test_ball_landing_records_the_side():
    world = _world([1.0, 0.5, 0.0], [0.0, -2.0, 0.0])
    for _ in range(240):
        world.step(DT)
    assert world.landed_side == 1


def test_net_blocks_a_low_ball():
    world = _world([-0.8, 0.6, 0.0], [4.0, 0.0, 0.0])
    blocked = False
    for _ in range(120):
        world.step(DT)
        blocked = blocked or world.bounced
        assert world.ball.position[0] < 0.0
    assert blocked


def test_high_ball_passes_over_the_net():
    world = _world([-0.8, 1.8, 0.0], [4.0, 0.0, 0.0])
    for _ in range(120):
        world.step(DT)
        if world.ball.position[0] > 0.0:
            break
    assert world.ball.position[0] > 0.0


def test_error_free_players_keep_a_long_rally():
    world, crossings = _rally(30.0)
    assert world.landed_side is None
    assert crossings >= 20