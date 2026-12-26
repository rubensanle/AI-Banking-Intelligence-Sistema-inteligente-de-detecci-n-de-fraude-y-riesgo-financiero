"""Stability index of the published scores."""

import numpy as np
import pytest

from bankguard.services.publish import psi


def test_psi_is_zero_for_the_same_distribution_and_grows_with_the_change() -> None:
    generator = np.random.default_rng(0)
    reference = generator.random(5_000)

    assert psi(reference, reference) == 0
    assert psi(reference, generator.random(5_000)) < 0.02
    assert psi(reference, reference * 0.9) < psi(reference, reference * 0.5)


def test_psi_agrees_with_a_calculation_by_hand() -> None:
    reference = np.array([0.1, 0.2, 0.8, 0.9])
    current = np.array([0.1, 0.8, 0.8, 0.9])

    # Two groups: 50 % and 50 % before, 25 % and 75 % after.
    expected = (0.25 - 0.5) * np.log(0.25 / 0.5) + (0.75 - 0.5) * np.log(0.75 / 0.5)
    assert psi(reference, current, groups=2) == pytest.approx(expected)


def test_psi_is_finite_when_a_group_is_empty() -> None:
    assert np.isfinite(psi(np.linspace(0, 1, 100), np.zeros(100)))
