"""
Estimate the ball's mass from measured acceleration and modelled jet force.
Supply an updated mass to the controllers as new flight samples arrive.
"""

import numpy as np


class MassEstimator:
    """Fit mass online with a least-squares estimate that discounts older samples."""

    def __init__(self, initial_guess=0.05, forgetting=0.99, max_accel=50.0):
        self.initial_guess = initial_guess
        self.forgetting = forgetting
        self.max_accel = max_accel
        self.sxx = 1.0
        self.sxy = initial_guess*1.0
        self.mass = initial_guess

    def update(self, x, force):
        # Reject large acceleration spikes such as those from bounces.
        if np.linalg.norm(x) > self.max_accel:
            return False
        # The least-squares slope uses dot-product sums discounted by `forgetting` (default 0.99).
        sxx = self.forgetting * self.sxx + np.dot(x, x)
        sxy = self.forgetting * self.sxy + np.dot(x, force)
        new_mass = sxy / sxx
        if not np.isfinite(new_mass) or new_mass <= 0:
            return False
        self.sxx, self.sxy, self.mass = sxx, sxy, new_mass
        return True
