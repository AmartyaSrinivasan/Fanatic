import numpy as np
from fanatic.physics import Ball, World
import random
from fanatic.fan import Fan
from fanatic.interfaces import FanCommand
from fanatic.jet import JetModel

BOX_MIN = np.array([-10.0, 0.0, -10.0])
BOX_MAX = np.array([10.0, 100.0, 10.0])


def c(velocity=None):
    if velocity is None:
        velocity = np.zeros(3)
    ball = Ball(position=np.array([0.0, 50.0, 0.0]), velocity=velocity)
    world = World(
        ball, BOX_MIN.copy(), BOX_MAX.copy(), gravity=np.array([0.0, -9.81, 0.0])
    )
    return world, ball


def test_free_fall_matches_formula():
    world, ball = c()
    for _ in range(240):
        world.step(1 / 240)
    assert abs((50.0 - ball.position[1]) - 0.5 * 9.81 * 1.0**2) < 0.05


def test_bounces_lose_energy():
    world, ball = c()
    dt = 1 / 240
    speed1 = None
    speed2 = None

    for _ in range(1000):
        vbefore = ball.velocity[1]
        world.step(dt)
        vafter = ball.velocity[1]
        if vbefore < 0 and vafter > 0:
            speed1 = abs(vbefore)
            speed2 = abs(vafter)
            break

    assert speed1 is not None, "Ball didnt bounce"
    assert speed2 < speed1


def test_ball_never_escape():
    random.seed(42)
    velocity = np.array([random.uniform(-20.0, 20.0) for _ in range(3)])
    world, ball = c(velocity)
    dt = 1 / 240

    for _ in range(5000):
        world.step(dt)
        assert np.all(ball.position >= BOX_MIN + ball.radius)
        assert np.all(ball.position <= BOX_MAX - ball.radius)


def test_ball_hold_and_release():
    world, ball = c()
    world.grab()
    pos1 = ball.position.copy()

    for _ in range(4):
        world.step(1 / 240)
    assert np.array_equal(pos1, ball.position)

    vel = np.array([3.0, 2.0, -1.0])
    world.release(vel)
    world.step(1 / 240)
    expected = vel + world.gravity * (1 / 240)
    assert np.allclose(ball.velocity, expected)


def test_move_held_clamps_inside_box():
    world, ball = c()
    world.grab()
    world.move_held([1000.0, 1000.0, 1000.0])
    assert np.array_equal(world.ball.position, BOX_MAX - world.ball.radius)

def test_hover():
    airflow = 9.0
    fan = Fan(position=[0.0, 0.5, 0.0], airflow=airflow)
    jet = JetModel()
    ball = Ball(position=np.array([0.0, 0.7, 0.0]), velocity=np.zeros(3))
    gravity = np.array([0.0, -9.81, 0.0])
    world = World(ball, BOX_MIN.copy(), BOX_MAX.copy(), gravity, fan=fan, jet=jet)
    command = FanCommand(fan.position.copy(), tilt=0.0, turn=0.0, airflow=airflow)

    area = np.pi * ball.radius ** 2
    hover_air_speed = np.sqrt(2 * ball.mass * -gravity[1] / (jet.air_density * jet.drag_coeff * area))
    hover_distance = jet.k_decay * jet.nozzle_diameter * airflow / hover_air_speed
    hover_position = fan.position + np.array([0.0, hover_distance, 0.0])

    steps_per_second = 240
    dt = 1 / steps_per_second
    for step in range(10 * steps_per_second):
        fan.apply(command, dt)
        world.step(dt)
        if step >= 9 * steps_per_second:
            assert np.linalg.norm(ball.position - hover_position) < 0.01
            assert np.linalg.norm(ball.velocity) < 0.02

def test_hard_throw_is_capped():
    world, ball = c()
    world.grab()
    world.release([20.0, 0.0, 0.0])
    assert np.isclose(np.linalg.norm(ball.velocity), world.max_release_speed)
    assert ball.velocity[0] > 0 and abs(ball.velocity[1]) < 1e-12


def test_gentle_throw_unchanged():
    world, ball = c()
    world.grab()
    world.release([1.0, 2.0, 0.0])
    assert np.allclose(ball.velocity, [1.0, 2.0, 0.0])
