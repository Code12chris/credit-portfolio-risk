"""Tests for cpr.risk_measures."""

import numpy as np
import pytest
from scipy.stats import norm

from cpr.risk_measures import (block_estimates, expected_shortfall,
                               risk_summary, value_at_risk)

SEED = 2026


# =============================================================================
# Example computed by hand
# -----------------------------------------------------------------------------
# Losses 1, 2, ..., 1000 (shuffled, the order must not matter), alpha = 99 %:
#   VaR = loss at position 0.99 * 1000 = 990
#   ES  = mean of 990, 991, ..., 1000 = 995
#   EL  = 500.5,  UL = 990 - 500.5 = 489.5
# =============================================================================
def test_example_by_hand():
    losses = np.random.default_rng(SEED).permutation(np.arange(1, 1001))
    assert value_at_risk(losses, 0.99) == 990
    assert expected_shortfall(losses, 0.99) == pytest.approx(995)
    summary = risk_summary(losses, 0.99)
    assert summary["EL"] == pytest.approx(500.5)
    assert summary["UL"] == pytest.approx(489.5)


# =============================================================================
# VaR is a loss from a real scenario
# -----------------------------------------------------------------------------
# Losses 0 and 100, alpha = 50 %: the VaR is 0. Interpolation (numpy default)
# would return 50, a loss that never occurs.
# =============================================================================
def test_var_does_not_interpolate():
    assert value_at_risk([0.0, 100.0], 0.5) == 0.0


# =============================================================================
# Comparison with a known distribution
# -----------------------------------------------------------------------------
# For normally distributed losses N(mu, sigma^2) with q = Phi^-1(alpha):
#   VaR = mu + sigma * q
#   ES  = mu + sigma * phi(q) / (1 - alpha)
# =============================================================================
def test_normal_distribution():
    mu, sigma, alpha = 100.0, 10.0, 0.99
    losses = np.random.default_rng(SEED).normal(mu, sigma, 1_000_000)
    q = norm.ppf(alpha)
    assert value_at_risk(losses, alpha) == pytest.approx(mu + sigma * q, abs=0.2)
    assert expected_shortfall(losses, alpha) == pytest.approx(
        mu + sigma * norm.pdf(q) / (1 - alpha), abs=0.2)


# =============================================================================
# Known limitation of the standard ES formula
# -----------------------------------------------------------------------------
# 995 losses of 0 and 5 losses of 1, alpha = 99 %: the VaR is 0, so
# "L >= VaR" selects ALL scenarios and the ES is 5 / 1000 = 0.005. The mean of
# the worst 1 % (10 scenarios) would be 5 / 10 = 0.5. The test documents this
# behaviour, see the comment in risk_measures.py.
# =============================================================================
def test_es_with_many_equal_losses():
    losses = np.array([0.0] * 995 + [1.0] * 5)
    assert value_at_risk(losses, 0.99) == 0.0
    assert expected_shortfall(losses, 0.99) == pytest.approx(0.005)


# =============================================================================
# Blocks
# -----------------------------------------------------------------------------
# 1. The blocks are taken in order: [1, 2 | 3, 4 | 5, 6].
# 2. Error ~ 1 / sqrt(N): blocks with 100 times more scenarios must have a
#    standard error about 10 times smaller. Tested with the mean and 100
#    blocks each; the spread itself is only an estimate (about 7 %), hence the
#    wide tolerance.
# =============================================================================
def test_blocks_are_split_in_order():
    values = block_estimates([1, 2, 3, 4, 5, 6], np.mean, n_blocks=3)
    np.testing.assert_allclose(values, [1.5, 3.5, 5.5])


def test_block_error_falls_with_sqrt_n():
    x = np.random.default_rng(SEED).normal(size=1_010_000)
    se_small = block_estimates(x[:10_000], np.mean, 100).std(ddof=1)      # size 100
    se_large = block_estimates(x[10_000:], np.mean, 100).std(ddof=1)      # size 10,000
    assert se_small / se_large == pytest.approx(10, rel=0.4)


# =============================================================================
# Invalid input
# =============================================================================
@pytest.mark.parametrize("losses, alpha, match", [
    ([1.0, 2.0], 99.9, "alpha"),          # percent instead of decimal
    ([1.0, 2.0], 1.0, "alpha"),
    ([], 0.99, "non-empty"),
    ([1.0, np.nan], 0.99, "NaN"),
])
def test_invalid_input_raises(losses, alpha, match):
    with pytest.raises(ValueError, match=match):
        value_at_risk(losses, alpha)


def test_blocks_must_divide_number_of_losses():
    with pytest.raises(ValueError, match="n_blocks"):
        block_estimates([1.0, 2.0, 3.0], np.mean, n_blocks=2)
