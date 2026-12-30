"""Exact formulas for a very large portfolio in the Vasicek one-factor model.

Purpose
-------
simulation.py produces random numbers. How do we know that they are right?
For a large homogeneous portfolio (LHP: very many obligors with the same PD
and rho) the distribution of the default rate is known exactly. If the
simulation of such a portfolio agrees with the formula, this is strong
evidence that the code is correct (tests/test_analytic.py).

The idea
--------
    1. Fix the economy Z = z. Then every obligor defaults independently
       with the same probability p(z)                    -> conditional_pd
    2. Law of large numbers: with very many obligors the individual risks
       cancel out, the default rate becomes p(z).
    3. Z is random again: the default rate is the random variable p(Z).
       Only the economy is left as a source of risk.
    4. p(z) is decreasing in z (bad economy, many defaults). Therefore the
       distribution and the quantiles of p(Z) follow directly from those
       of Z                                              -> lhp_cdf, lhp_var

All results are default RATES between 0 and 1. If all obligors have the same
EAD and LGD, the portfolio loss is  rate * (sum of EAD) * LGD.

The formulas hold in the limit of infinitely many equal obligors. A real
portfolio has finitely many, different obligors, that is why the simulation
is still needed.

pd, rho, z and x can be numbers or numpy arrays.
"""

import numpy as np
from scipy.stats import norm

from cpr.risk_measures import ALPHA_IRB


# =============================================================================
# conditional_pd
# -----------------------------------------------------------------------------
# Default probability of one obligor if the economy Z = z is known.
#
# Derivation: default means  sqrt(rho) * z + sqrt(1 - rho) * eps < Phi^-1(PD).
# With z fixed only eps is random. Solved for eps:
#
#     eps < (Phi^-1(PD) - sqrt(rho) * z) / sqrt(1 - rho)
#
# eps is standard normal, so the probability of this event is
#
#     p(z) = Phi( (Phi^-1(PD) - sqrt(rho) * z) / sqrt(1 - rho) )
#
# Example PD = 1 %, rho = 0.2:  p(1) = 0.10 %,  p(0) = 0.46 %,  p(-2) = 5.5 %.
# Averaged over all economies the result is the PD again: E[p(Z)] = PD.
#
# rho = 0 is allowed (the economy has no influence, p(z) = PD), rho = 1 is
# not: then there is no eps left and the formula divides by zero.
# =============================================================================
def conditional_pd(pd, rho, z):
    pd, rho = _check_pd_rho(pd, rho)
    return norm.cdf((norm.ppf(pd) - np.sqrt(rho) * z) / np.sqrt(1.0 - rho))


# =============================================================================
# lhp_cdf
# -----------------------------------------------------------------------------
# F(x) = P(default rate <= x) in the LHP (Vasicek distribution).
#
# Derivation: p(z) is decreasing in z, so  p(Z) <= x  holds exactly if the
# economy is at least as good as the value z_x with p(z_x) = x:
#
#     P(p(Z) <= x) = P(Z >= z_x) = Phi(-z_x)
#
# Solving p(z_x) = x for z_x gives
#
#     F(x) = Phi( (sqrt(1 - rho) * Phi^-1(x) - Phi^-1(PD)) / sqrt(rho) )
#
# rho = 0 is not allowed here: the default rate would always be exactly PD,
# there is no distribution (and the formula divides by zero).
# =============================================================================
def lhp_cdf(x, pd, rho):
    pd, rho = _check_pd_rho(pd, rho)
    if not np.all(rho > 0):
        raise ValueError("rho must be > 0 for the LHP distribution")
    x = np.asarray(x, dtype=float)
    if not np.all((x >= 0) & (x <= 1)):
        raise ValueError("x is a default rate and must be in [0, 1]")
    return norm.cdf((np.sqrt(1.0 - rho) * norm.ppf(x) - norm.ppf(pd)) / np.sqrt(rho))


# =============================================================================
# lhp_var
# -----------------------------------------------------------------------------
# Default rate that is not exceeded with probability alpha. In the IRB
# context it is called worst case default rate (WCDR).
#
# A high default rate belongs to a bad economy. The rate that is exceeded
# only with probability 1 - alpha therefore belongs to the economy that is
# undercut only with probability 1 - alpha:  z = -Phi^-1(alpha).
# For alpha = 99.9 % this is z = -3.09. Inserted into p(z):
#
#     WCDR = Phi( (Phi^-1(PD) + sqrt(rho) * Phi^-1(alpha)) / sqrt(1 - rho) )
#
# Example PD = 1 %, rho = 0.2, alpha = 99.9 %:  WCDR = 14.55 %.
# =============================================================================
def lhp_var(pd, rho, alpha: float = ALPHA_IRB):
    if not 0 < alpha < 1:
        raise ValueError(f"alpha must be in (0, 1), got {alpha}")
    return conditional_pd(pd, rho, z=-norm.ppf(alpha))


# =============================================================================
# _check_pd_rho
# -----------------------------------------------------------------------------
# PD strictly between 0 and 1 (as in portfolio.py), rho in [0, 1).
# The conditions are written positively, so NaN is rejected as well.
# =============================================================================
def _check_pd_rho(pd, rho) -> tuple[np.ndarray, np.ndarray]:
    pd = np.asarray(pd, dtype=float)
    rho = np.asarray(rho, dtype=float)
    if not np.all((pd > 0) & (pd < 1)):
        raise ValueError("pd must be in (0, 1)")
    if not np.all((rho >= 0) & (rho < 1)):
        raise ValueError("rho must be in [0, 1)")
    return pd, rho
