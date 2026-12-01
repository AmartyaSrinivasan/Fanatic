from fanatic.fan import Fan
from fanatic.interfaces import FanCommand
import numpy as np


def test_straight_up():
    fan = Fan(tilt=0.0)
    expected = np.array([0, 1, 0])
    assert np.allclose(fan.direction(), expected)


def test_sideways():
    fan = Fan(tilt=np.pi / 2, turn=0.0)
    expected = np.array([1, 0, 0])
    assert np.allclose(fan.direction(), expected)


def test_airflow_clamp():
    fan = Fan(airflow_max=20.0)
    command = FanCommand(target_position=np.zeros(3), tilt=0.0, turn=0.0, airflow=999.0)
    fan.apply(command, dt=0.1)
    assert fan.airflow == fan.airflow_max


DT = 1 / 240
LIMITS = dict(max_speed=5.0, max_accel=10.0, max_ang_speed=3.0, max_ang_accel=15.0)


def _angle_between(a, b):
    return np.arccos(np.clip(np.dot(a, b), -1.0, 1.0))


def test_speed_never_exceeds_limit():
    fan = Fan(position=[0.0, 0.0, 0.0], **LIMITS)
    command = FanCommand(np.array([20.0, 0.0, 0.0]), 0.0, 0.0, 0.0)
    for _ in range(3 * 240):
        fan.apply(command, DT)
        assert np.linalg.norm(fan.velocity) <= fan.max_speed + 1e-9


def test_acceleration_never_exceeds_limit():
    fan = Fan(position=[0.0, 0.0, 0.0], **LIMITS)
    command = FanCommand(np.array([20.0, 5.0, -3.0]), 0.0, 0.0, 0.0)
    for _ in range(3 * 240):
        before = fan.velocity.copy()
        fan.apply(command, DT)
        change = np.linalg.norm(fan.velocity - before)
        assert change <= fan.max_accel * DT + 1e-9


def test_arrives_and_stops_at_target():
    fan = Fan(position=[0.0, 0.0, 0.0], **LIMITS)
    target = np.array([1.0, 0.5, -0.5])
    command = FanCommand(target, 0.0, 0.0, 0.0)
    for _ in range(5 * 240):
        fan.apply(command, DT)
    assert np.linalg.norm(fan.position - target) < 1e-3
    assert np.linalg.norm(fan.velocity) < 1e-2


def test_does_not_overshoot_target():
    fan = Fan(position=[0.0, 0.0, 0.0], **LIMITS)
    target = np.array([2.0, 0.0, 0.0])
    command = FanCommand(target, 0.0, 0.0, 0.0)
    for _ in range(5 * 240):
        fan.apply(command, DT)
        assert fan.position[0] <= target[0] + 1e-3


def test_turn_rate_never_exceeds_limit():
    fan = Fan(tilt=0.0, **LIMITS)
    command = FanCommand(np.zeros(3), np.pi / 2, 0.0, 0.0)
    for _ in range(3 * 240):
        before = fan.direction().copy()
        fan.apply(command, DT)
        assert _angle_between(before, fan.direction()) <= fan.max_ang_speed * DT + 1e-9


def test_turns_to_commanded_direction():
    fan = Fan(tilt=0.0, **LIMITS)
    command = FanCommand(np.zeros(3), np.pi / 2, np.pi / 4, 0.0)
    for _ in range(3 * 240):
        fan.apply(command, DT)
    expected = np.array([np.cos(np.pi / 4), 0.0, np.sin(np.pi / 4)])
    assert _angle_between(fan.direction(), expected) < 1e-3


def test_turning_never_overshoots():
    fan = Fan(tilt=0.0, **LIMITS)
    command = FanCommand(np.zeros(3), np.pi / 2, 0.0, 0.0)
    target = np.array([1.0, 0.0, 0.0])
    remaining = _angle_between(fan.direction(), target)
    for _ in range(3 * 240):
        fan.apply(command, DT)
        now = _angle_between(fan.direction(), target)
        assert now <= remaining + 1e-9
        remaining = now


def test_direction_stays_unit_length():
    fan = Fan(tilt=0.3, turn=1.0, **LIMITS)
    command = FanCommand(np.array([1.0, 1.0, 1.0]), 2.5, -2.0, 5.0)
    for _ in range(3 * 240):
        fan.apply(command, DT)
        assert abs(np.linalg.norm(fan.direction()) - 1.0) < 1e-9