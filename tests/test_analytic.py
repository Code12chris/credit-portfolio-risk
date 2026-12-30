"""Tests for cpr.analytic, and validation of the simulation against it."""

import numpy as np
import pytest
from scipy.integrate import quad
from scipy.stats import norm

from cpr.analytic import conditional_pd, lhp_cdf, lhp_var
from cpr.portfolio import homogeneous_portfolio
from cpr.risk_measures import value_at_risk
from cpr.simulation import simulate_losses

SEED = 2026


# =============================================================================
# Part 1: the formulas agree with each other
# -----------------------------------------------------------------------------
# No simulation is needed here.
# =============================================================================


# =============================================================================
# E[p(Z)] = PD
# -----------------------------------------------------------------------------
# Good and bad economies must average out to the unconditional PD. The mean
# is computed as an integral over the density of Z (numerical integration).
# =============================================================================
@pytest.mark.parametrize("pd, rho", [(0.0003, 0.24), (0.01, 0.2), (0.2, 0.12)])
def test_mean_of_conditional_pd_is_pd(pd, rho):
    mean, _ = quad(lambda z: conditional_pd(pd, rho, z) * norm.pdf(z), -10, 10,
                   epsabs=1e-12)
    assert mean == pytest.approx(pd, rel=1e-6)


# =============================================================================
# Influence of the economy
# -----------------------------------------------------------------------------
# The better the economy, the lower the default probability. Without
# dependence (rho = 0) the economy has no influence.
# =============================================================================
def test_conditional_pd_falls_with_better_economy():
    p = conditional_pd(0.01, 0.2, z=np.array([-3.0, -1.0, 0.0, 1.0, 3.0]))
    assert np.all(np.diff(p) < 0)


def test_rho_zero_has_no_influence_of_economy():
    assert conditional_pd(0.01, 0.0, z=-3.0) == pytest.approx(0.01)


# =============================================================================
# lhp_cdf is the inverse of lhp_var
# -----------------------------------------------------------------------------
# lhp_var gives the rate for a probability, lhp_cdf the probability for a
# rate. One after the other must return the start value. The two functions
# use different formulas, so a sign error in one of them is found.
# =============================================================================
@pytest.mark.parametrize("alpha", [0.05, 0.5, 0.99, 0.999])
def test_cdf_inverts_var(alpha):
    assert lhp_cdf(lhp_var(0.01, 0.2, alpha), 0.01, 0.2) == pytest.approx(alpha)


# =============================================================================
# Value computed by hand (with a table of the normal distribution)
# -----------------------------------------------------------------------------
# PD = 1 %, rho = 0.2, alpha = 99.9 %:
#   Phi^-1(0.01) = -2.3263,  Phi^-1(0.999) = 3.0902
#   (-2.3263 + 0.4472 * 3.0902) / 0.8944 = -1.0559
#   Phi(-1.0559) = 0.1455
# =============================================================================
def test_wcdr_by_hand():
    assert lhp_var(0.01, 0.2, 0.999) == pytest.approx(0.1455, abs=5e-5)


# =============================================================================
# Part 2: the simulation agrees with the formulas
# -----------------------------------------------------------------------------
# Homogeneous portfolio with EAD = 1 / n and LGD = 1: the simulated loss is
# then the default rate itself. PD = 5 %, rho = 0.2.
#
# Two different errors have to be kept apart:
# 1. Finite portfolio: the formula holds for n -> infinity. The gap falls
#    like 1 / n and does NOT get smaller with more scenarios.
# 2. Monte Carlo noise: falls like 1 / sqrt(N) with the number of scenarios.
# With n = 1,000 and N = 20,000 the first error is clearly smaller than the
# tolerance for the second one, so the tolerance only has to cover the noise.
# =============================================================================
PD, RHO, N_SIMS = 0.05, 0.2, 20_000


def simulated_default_rates(n: int) -> np.ndarray:
    df = homogeneous_portfolio(n=n, ead=1.0 / n, pd=PD, lgd=1.0)
    return simulate_losses(df, rho=RHO, n_sims=N_SIMS, rng=SEED)


@pytest.fixture(scope="module")
def large_portfolio_rates():
    return simulated_default_rates(n=1_000)


# =============================================================================
# cdf_difference
# -----------------------------------------------------------------------------
# Simulated minus exact P(default rate <= x) at the thresholds x that belong
# to alpha = 50, 75, 90, 95 and 99 %.
#
# The simulated rate can only be k / n (k defaults), the formula is
# continuous. The thresholds are therefore placed in the middle between two
# possible rates, (k + 0.5) / n (continuity correction). Exactly at k / n the
# result would depend on whether the jump at this point is counted or not.
# =============================================================================
def cdf_difference(rates: np.ndarray, n: int) -> tuple[np.ndarray, np.ndarray]:
    alphas = np.array([0.50, 0.75, 0.90, 0.95, 0.99])
    x = np.array([(np.floor(n * lhp_var(PD, RHO, a)) + 0.5) / n for a in alphas])
    exact = lhp_cdf(x, PD, RHO)
    simulated = np.array([(rates <= x_j).mean() for x_j in x])
    return simulated - exact, exact


# =============================================================================
# Distribution of the default rate
# -----------------------------------------------------------------------------
# The share of scenarios with rate <= x is the mean of N yes/no values with
# probability F(x). Its standard error is sqrt(F * (1 - F) / N). Tolerance:
# 4 standard errors, for the reason see test_simulation.py.
# =============================================================================
def test_simulated_distribution_matches_lhp(large_portfolio_rates):
    difference, f = cdf_difference(large_portfolio_rates, n=1_000)
    standard_error = np.sqrt(f * (1 - f) / N_SIMS)
    assert np.all(np.abs(difference) < 4 * standard_error)


# =============================================================================
# VaR of the default rate
# -----------------------------------------------------------------------------
# Compared at alpha = 99 %: with N = 20,000 there are 200 scenarios above it.
# At 99.9 % only 20 would be left, too few for a stable comparison.
#
# Standard error of a simulated quantile q:  sqrt(alpha * (1 - alpha) / N) / f(q)
# f(q) is the density of the rate, here the slope of lhp_cdf at q. A flat
# distribution function (rare, scattered values) means a large error.
# =============================================================================
def test_simulated_var_matches_lhp(large_portfolio_rates):
    alpha, h = 0.99, 1e-5
    q = lhp_var(PD, RHO, alpha)
    density = (lhp_cdf(q + h, PD, RHO) - lhp_cdf(q - h, PD, RHO)) / (2 * h)
    standard_error = np.sqrt(alpha * (1 - alpha) / N_SIMS) / density
    assert abs(value_at_risk(large_portfolio_rates, alpha) - q) < 4 * standard_error


# =============================================================================
# Convergence
# -----------------------------------------------------------------------------
# With more obligors the simulated distribution comes closer to the formula.
# With 20 obligors the individual risks do not cancel out yet, the largest
# difference is several times as large as with 1,000 obligors.
# =============================================================================
def test_difference_falls_with_portfolio_size(large_portfolio_rates):
    small, _ = cdf_difference(simulated_default_rates(n=20), n=20)
    large, _ = cdf_difference(large_portfolio_rates, n=1_000)
    assert np.abs(small).max() > 2 * np.abs(large).max()


# =============================================================================
# Invalid input
# =============================================================================
@pytest.mark.parametrize("pd, rho, match", [
    (0.0, 0.2, "pd"),
    (1.0, 0.2, "pd"),
    (0.01, 1.0, "rho"),
    (0.01, -0.1, "rho"),
    (0.01, np.nan, "rho"),
])
def test_invalid_pd_or_rho_raises(pd, rho, match):
    with pytest.raises(ValueError, match=match):
        lhp_var(pd, rho)


def test_invalid_alpha_rate_or_rho_zero_raises():
    with pytest.raises(ValueError, match="alpha"):
        lhp_var(0.01, 0.2, alpha=99.9)
    with pytest.raises(ValueError, match="default rate"):
        lhp_cdf(5.0, 0.01, 0.2)
    with pytest.raises(ValueError, match="rho"):
        lhp_cdf(0.02, 0.01, 0.0)
