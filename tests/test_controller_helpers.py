import numpy as np

from fanatic.controller import CLEARANCE, DODGE_DISTANCE, _dodge_incoming, _safe_target


def test_safe_target_keeps_clear_path():
    fan = np.array([-1.0, 1.0, 0.0])
    target = np.array([1.0, 1.0, 0.0])
    ball = np.zeros(3)

    np.testing.assert_array_equal(_safe_target(fan, target, ball), target)


def test_safe_target_detours_around_ball():
    fan = np.array([-1.0, 0.0, 0.0])
    target = np.array([1.0, 0.0, 0.0])
    ball = np.zeros(3)

    waypoint = _safe_target(fan, target, ball)
    path = waypoint - fan
    length_squared = np.dot(path, path)
    assert length_squared > 0.0
    fraction = np.clip(np.dot(ball - fan, path) / length_squared, 0.0, 1.0)
    closest = fan + fraction * path

    assert np.linalg.norm(closest - ball) >= CLEARANCE


def test_safe_target_moves_outward_from_inside_clearance():
    ball = np.zeros(3)
    fan = np.array([-CLEARANCE / 2, 0.0, 0.0])
    target = np.array([1.0, 0.0, 0.0])

    waypoint = _safe_target(fan, target, ball)
    offset = waypoint - ball

    assert np.linalg.norm(offset) > CLEARANCE
    np.testing.assert_allclose(offset / np.linalg.norm(offset), [-1.0, 0.0, 0.0])


def test_dodge_incoming_moves_perpendicular_to_aimed_throw():
    fan = np.zeros(3)
    ball = np.array([-1.0, 0.0, 0.0])
    velocity = np.array([5.0, 0.981, 0.0])
    gravity = np.array([0.0, -9.81, 0.0])

    waypoint = _dodge_incoming(fan, ball, velocity, gravity)

    assert waypoint is not None
    offset = waypoint - fan
    np.testing.assert_allclose(np.linalg.norm(offset), DODGE_DISTANCE)
    np.testing.assert_allclose(np.dot(offset, velocity), 0.0, atol=1e-12)


def test_dodge_incoming_ignores_throw_that_misses_fan():
    fan = np.zeros(3)
    ball = np.array([-1.0, 0.0, 1.0])
    velocity = np.array([5.0, 0.981, 0.0])
    gravity = np.array([0.0, -9.81, 0.0])

    assert _dodge_incoming(fan, ball, velocity, gravity) is None
