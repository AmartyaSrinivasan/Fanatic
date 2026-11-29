import numpy as np
from fanatic.stats import RecoveryTimer

TARGET = np.array([0.0, 1.5, 0.0])
FAN = np.array([0.0, 1.0, 0.0])


def test_recovery_time_measured_from_release_to_first_calm():
    timer = RecoveryTimer()
    timer.start(0.0, 5.0, "s")
    timer.update(0.5, np.array([1.0, 1.5, 0.0]), np.array([2.0, 0.0, 0.0]), TARGET, FAN)
    for t in np.arange(1.0, 1.6, 0.05):
        timer.update(t, TARGET, np.zeros(3), TARGET, FAN)
    assert timer.result == "recovered"
    assert abs(timer.last_time - 1.0) < 1e-9


def test_times_out_if_never_calm():
    timer = RecoveryTimer(timeout=2.0)
    timer.start(0.0, 5.0, "s")
    for t in np.arange(0.0, 2.5, 0.1):
        timer.update(t, np.array([1.0, 1.5, 0.0]), np.zeros(3), TARGET, FAN)
    assert timer.result == "failed"
