"""Tests for cpr.simulation.

The tests use small portfolios (a few hundred obligors) so that the whole
test run takes only seconds. Large runs (LBBW portfolio, N = 10^6) belong
in the notebook.
"""

import numpy as np
import pandas as pand
import pytest

from cpr.portfolio import expected_loss, homogeneous_portfolio
from cpr.simulation import simulate_losses

SEED = 2026


def mixed_portfolio(n: int = 300) -> pand.DataFrame:
    """Heterogeneous test portfolio: different EAD, PD and LGD per obligor."""
    rng = np.random.default_rng(1)
    return pand.DataFrame({"ead": rng.uniform(0.5, 2.0, n),
                           "pd": rng.uniform(0.002, 0.05, n),
                           "lgd": rng.uniform(0.2, 0.6, n)})


# =============================================================================
# Basic properties
# -----------------------------------------------------------------------------
# Shape (n_sims,), losses between 0 and the maximum loss sum(EAD * LGD),
# and the last, shorter batch is handled (n_sims not a multiple of
# batch_size).
# =============================================================================
def test_shape_and_range():
    df = mixed_portfolio()
    losses = simulate_losses(df, rho=0.2, n_sims=2_500, batch_size=1_000, rng=SEED)
    max_loss = (df["ead"] * df["lgd"]).sum()
    assert losses.shape == (2_500,)
    assert losses.min() >= 0
    assert losses.max() <= max_loss + 1e-9


# =============================================================================
# Reproducibility
# -----------------------------------------------------------------------------
# Same seed -> identical losses, different seed -> different losses.
# A number for rho and an array with the same value give identical losses
# (a number is only extended to an array internally).
# =============================================================================
def test_same_seed_same_result():
    df = mixed_portfolio()
    l1 = simulate_losses(df, rho=0.2, n_sims=5_000, rng=SEED)
    l2 = simulate_losses(df, rho=0.2, n_sims=5_000, rng=SEED)
    l3 = simulate_losses(df, rho=0.2, n_sims=5_000, rng=SEED + 1)
    np.testing.assert_array_equal(l1, l2)
    assert not np.array_equal(l1, l3)


def test_rho_number_equals_rho_array():
    df = mixed_portfolio()
    l_number = simulate_losses(df, rho=0.2, n_sims=5_000, rng=SEED)
    l_array = simulate_losses(df, rho=np.full(len(df), 0.2), n_sims=5_000, rng=SEED)
    np.testing.assert_array_equal(l_number, l_array)


# =============================================================================
# Expected loss
# -----------------------------------------------------------------------------
# The mean of the simulated losses must equal EL = sum EAD * LGD * PD up to
# Monte Carlo noise. Tested for one rho for all obligors and for a
# different rho per obligor: the expectation does not depend on rho.
#
# Why the tolerance is 4 standard errors:
# 1. The N simulated losses are independent with mean EL and standard
#    deviation sigma_L. By the central limit theorem their mean is
#    approximately normal:   mean(L) ~ N(EL, SE^2),  SE = sigma_L / sqrt(N).
# 2. Standardised:   T = (mean(L) - EL) / SE  ~  N(0, 1).
#    The test fails if |T| > k.
# 3. Probability that a CORRECT simulation fails (both tails):
#       P(|T| > k) = 2 * (1 - Phi(k))
#       k = 1: 32 %    k = 2: 4.6 %    k = 3: 0.27 %    k = 4: 0.006 %
#    (the 68-95-99.7 rule read the other way round). With k = 4 a correct
#    simulation fails in about 1 of 16,000 runs: the test is not "flaky"
#    (passing or failing by chance), also if the seed or N is changed.
# 4. Errors that change the default probability (wrong threshold sign,
#    weights whose squares do not sum to 1) shift the mean by far more
#    than 4 standard errors. Errors that only change the dependence (e.g.
#    swapped weights) do NOT change the mean; the rho = 0 test finds them.
# With the fixed seed the test is deterministic; the tolerance makes sure
# it stays valid for any other seed.
# =============================================================================
@pytest.mark.parametrize("rho_kind", ["number", "array"])
def test_mean_loss_equals_expected_loss(rho_kind):
    df = mixed_portfolio()
    rho = 0.2 if rho_kind == "number" else np.linspace(0.05, 0.3, len(df))
    n_sims = 50_000
    losses = simulate_losses(df, rho=rho, n_sims=n_sims, rng=SEED)
    standard_error = losses.std() / np.sqrt(n_sims)
    assert abs(losses.mean() - expected_loss(df)) < 4 * standard_error


# =============================================================================
# rho = 0: independent defaults
# -----------------------------------------------------------------------------
# Without the common factor every obligor defaults independently. In a
# homogeneous portfolio (EAD = LGD = 1) the loss equals the number of
# defaults, which is binomial(n, PD):
#   mean = n * PD,  variance = n * PD * (1 - PD).
# The variance check is the interesting one: it fails as soon as any
# dependence is left between the obligors.
# =============================================================================
def test_rho_zero_gives_binomial():
    n, p = 400, 0.02
    df = homogeneous_portfolio(n=n, ead=1.0, pd=p, lgd=1.0)
    defaults = simulate_losses(df, rho=0.0, n_sims=50_000, rng=SEED)
    assert defaults.mean() == pytest.approx(n * p, rel=0.02)
    assert defaults.var() == pytest.approx(n * p * (1 - p), rel=0.05)


# =============================================================================
# rho = 1: complete dependence
# -----------------------------------------------------------------------------
# Then A = Z for every obligor: in a homogeneous portfolio either all
# obligors default (Z < Phi^-1(PD), probability PD) or none.
# =============================================================================
def test_rho_one_all_or_nothing():
    n, p = 200, 0.05
    df = homogeneous_portfolio(n=n, ead=1.0, pd=p, lgd=1.0)
    defaults = simulate_losses(df, rho=1.0, n_sims=50_000, rng=SEED)
    assert set(np.unique(defaults)) <= {0.0, float(n)}
    assert (defaults == n).mean() == pytest.approx(p, abs=0.005)


# =============================================================================
# Invalid input
# -----------------------------------------------------------------------------
# rho outside [0, 1], NaN, or an array with the wrong length; n_sims < 1.
# =============================================================================
@pytest.mark.parametrize("rho, match", [
    (1.5, r"\[0, 1\]"),
    (-0.1, r"\[0, 1\]"),
    (np.nan, "NaN"),
    (np.full(5, 0.2), "length"),
])
def test_invalid_rho_raises(rho, match):
    with pytest.raises(ValueError, match=match):
        simulate_losses(mixed_portfolio(), rho=rho, n_sims=100, rng=SEED)


def test_invalid_n_sims_raises():
    with pytest.raises(ValueError, match="n_sims"):
        simulate_losses(mixed_portfolio(), rho=0.2, n_sims=0, rng=SEED)
