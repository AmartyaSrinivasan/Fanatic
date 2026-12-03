"""
Define the data exchanged between the simulation and its controller.
Observation carries the current state and FanCommand carries the requested fan action.
"""

from dataclasses import dataclass
import numpy as np


@dataclass
class FanCommand:
    target_position: np.ndarray
    tilt: float
    turn: float
    airflow: float

@dataclass
class Observation:
    ball_position: np.ndarray
    ball_velocity: np.ndarray
    held: bool
    gravity: np.ndarray
    target: np.ndarray
    fan_position: np.ndarray
    fan_direction: np.ndarray
    fan_airflow: float
    in_contact: bool
    view_direction: np.ndarray
