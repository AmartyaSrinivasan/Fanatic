import numpy as np
import pytest

from fanatic.controller import Controller
from fanatic.fan import Fan
from fanatic.interfaces import Observation
from fanatic.jet import JetModel
from fanatic.physics import Ball, World


DT = 1 / 240
CONTACT_DISTANCE = 0.25
FAN_MAX_ACCEL = 80.0
SAFETY_MARGIN = 1.15
FIRST_PASS_SECONDS = 0.3
OBSERVATION_SECONDS = 2.0

DIRECTIONS = {
    "sideways": (1.0, 0.0, 0.0),
    "from-behind": (0.0, 0.0, -1.0),
    "diagonal": (0.55, 0.35, -0.25),
    "from-above": (0.0, 1.0, 0.0),
    "from-below": (0.0, -1.0, 0.0),
}
KNOWN_LATE_CONTACTS = {("diagonal", 6.0), ("diagonal", 8.0), ("diagonal", 10.0),
                       ("from-behind", 10.0)}


class RecoveryContact(AssertionError):
    pass


RECOVERY_CONTACT = pytest.mark.xfail(
    strict=True,
    raises=RecoveryContact,
    reason="After the first dodge, the single-waypoint recovery path can cross the ball",
)


def sidestep_start_distance(speed):
    sidestep_time = np.sqrt(2 * CONTACT_DISTANCE / FAN_MAX_ACCEL)
    return CONTACT_DISTANCE + speed * sidestep_time


def closest_approach(release_offset, speed):
    fan_position = np.array([0.0, 0.94, 0.0])
    ball = Ball(position=fan_position + release_offset, velocity=np.zeros(3))
    target = np.array([0.0, 1.5, 0.0])
    floor_lift = max(0.0, ball.radius + 0.01 - ball.position[1])
    fan_position[1] += floor_lift
    ball.position[1] += floor_lift
    target[1] += floor_lift
    fan = Fan(position=fan_position, airflow=7.4, max_speed=40.0,
              max_accel=FAN_MAX_ACCEL, max_ang_speed=12.0, max_ang_accel=60.0)
    view_direction = np.array([-0.66, -0.22, -0.73])
    jet = JetModel()
    world = World(ball, np.array([-2.0, 0.0, -1.5]), np.array([2.0, 3.0, 1.5]),
                  gravity=np.array([0.0, -9.81, 0.0]), fan=fan, jet=jet)
    controller = Controller(jet, ball.radius)

    assert np.all(ball.position >= world.box_min + ball.radius)
    assert np.all(ball.position <= world.box_max - ball.radius)
    relative_position = ball.position - fan.position
    closest = np.linalg.norm(relative_position)
    first_pass_closest = closest
    first_pass_steps = round(FIRST_PASS_SECONDS / DT)
    closest_at = 0.0
    world.grab()
    world.release(-speed * relative_position / closest)

    for step in range(round(OBSERVATION_SECONDS / DT)):
        observation = Observation(
            ball_position=ball.position.copy(), ball_velocity=ball.velocity.copy(), held=world.held,
            gravity=world.gravity.copy(), target=target.copy(), fan_position=fan.position.copy(),
            fan_direction=fan.direction().copy(), fan_airflow=fan.airflow,
            in_contact=world.in_contact(), view_direction=view_direction.copy(),
        )
        fan.apply(controller.update(observation, DT), DT)
        world.step(DT)

        next_relative = ball.position - fan.position
        displacement = next_relative - relative_position
        length_squared = np.dot(displacement, displacement)
        fraction = 0.0
        if length_squared > 0:
            fraction = np.clip(-np.dot(relative_position, displacement) / length_squared, 0.0, 1.0)
        distance = np.linalg.norm(relative_position + fraction * displacement)
        assert np.isfinite(distance), f"Non-finite separation at step {step}"
        if step < first_pass_steps:
            first_pass_closest = min(first_pass_closest, distance)
        if distance < closest:
            closest = distance
            closest_at = (step + fraction) * DT
        relative_position = next_relative

    return first_pass_closest, closest, closest_at


def test_close_fast_throw_leaves_too_little_time_for_full_sidestep():
    speed = 10.0
    start = 0.55
    time_to_boundary = (start - CONTACT_DISTANCE) / speed
    available_sidestep = 0.5 * FAN_MAX_ACCEL * time_to_boundary ** 2

    assert time_to_boundary == pytest.approx(0.03)
    assert available_sidestep == pytest.approx(0.036)
    assert available_sidestep < CONTACT_DISTANCE
    assert sidestep_start_distance(speed) > start


def _cases():
    for direction in DIRECTIONS:
        for speed in (6.0, 8.0, 10.0):
            marks = (RECOVERY_CONTACT,) if (direction, speed) in KNOWN_LATE_CONTACTS else ()
            yield pytest.param(direction, speed, marks=marks, id=f"{direction}-{speed:.0f}")


@pytest.mark.parametrize(("direction", "speed"), list(_cases()))
def test_dodges_throws_from_outside_sidestep_distance(direction, speed):
    unit = np.array(DIRECTIONS[direction])
    unit /= np.linalg.norm(unit)
    start = SAFETY_MARGIN * sidestep_start_distance(speed)
    first_pass, closest, closest_at = closest_approach(unit * start, speed)
    throw = f"Throw {direction} at {speed:.0f} m/s from {start:.2f} m"

    assert first_pass > CONTACT_DISTANCE, f"{throw} came within {first_pass:.3f} m on the first pass"
    if closest <= CONTACT_DISTANCE:
        raise RecoveryContact(f"{throw} came within {closest:.3f} m at {closest_at:.3f} s")
