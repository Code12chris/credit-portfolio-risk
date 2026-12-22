"""Risk measures of a simulated loss distribution: EL, VaR, ES and UL.

Input is always the array of simulated losses L_1, ..., L_N from
simulation.py. The functions only read this array; they know nothing about
the portfolio or the model behind it.

    EL   expected loss       average loss, covered by the credit margin
    VaR  value at risk       loss that is exceeded only with prob. 1 - alpha
    ES   expected shortfall  average loss in the scenarios from the VaR upwards
    UL   unexpected loss     VaR - EL, to be covered by capital

The default level alpha = 99.9 % is the level of the regulatory IRB formula
("a loss that is exceeded in one of 1,000 years"). With the same level the
simulated VaR can later be compared with the IRB capital.
"""

import numpy as np
import pandas as pand

ALPHA_IRB = 0.999


# =============================================================================
# value_at_risk
# -----------------------------------------------------------------------------
# VaR_alpha = smallest loss x with P(L <= x) >= alpha  (the alpha-quantile).
# In the simulation: sort the N losses, take the one at position
# ceil(alpha * N). For N = 1,000,000 and alpha = 99.9 % this is number
# 999,000, so 1,000 scenarios lie above it (if there are no equal losses).
#
# method="inverted_cdf" is exactly this definition. The numpy default
# ("linear") would interpolate between two neighbouring losses and could
# return a loss that does not occur in any scenario.
# =============================================================================
def value_at_risk(losses: np.ndarray, alpha: float = ALPHA_IRB) -> float:
    losses = _check_input(losses, alpha)
    return float(np.quantile(losses, alpha, method="inverted_cdf"))


# =============================================================================
# expected_shortfall
# -----------------------------------------------------------------------------
# ES_alpha = E[L | L >= VaR_alpha]
# In the simulation: the mean of all losses that are at least as large as the
# VaR. The VaR says where the worst scenarios begin, the ES says how bad they
# are on average. Therefore ES >= VaR always holds.
#
# Known limitation: the formula is exact for continuous distributions.
# Simulated losses are discrete. If many scenarios have exactly the same loss
# as the VaR, all of them are included, which is more than the worst
# (1 - alpha) of the scenarios, and the ES becomes too small.
# Possible extension: the definition of Acerbi and Tasche (2002) counts the
# losses at the VaR only with the weight that is missing to reach exactly
# (1 - alpha). It is also coherent for discrete distributions.
# =============================================================================
def expected_shortfall(losses: np.ndarray, alpha: float = ALPHA_IRB) -> float:
    losses = _check_input(losses, alpha)
    var = value_at_risk(losses, alpha)
    return float(losses[losses >= var].mean())


# =============================================================================
# risk_summary
# -----------------------------------------------------------------------------
# All four measures in one pandas Series, e.g. for a table in the notebook.
# EL is the mean of the simulated losses here. The exact value is
# portfolio.expected_loss(df); the difference is Monte Carlo noise.
# =============================================================================
def risk_summary(losses: np.ndarray, alpha: float = ALPHA_IRB) -> pand.Series:
    losses = _check_input(losses, alpha)
    el = float(losses.mean())
    var = value_at_risk(losses, alpha)
    es = expected_shortfall(losses, alpha)
    return pand.Series({"EL": el, "VaR": var, "ES": es, "UL": var - el})


# =============================================================================
# block_estimates
# -----------------------------------------------------------------------------
# How accurate is a VaR from N scenarios? One long run answers this without
# extra simulations: split it into blocks and compute the measure in each
# block. The scenarios are independent, so the blocks are independent
# simulations. The spread of the block values estimates the standard error of
# ONE estimate with the block size:
#
#     values = block_estimates(losses, value_at_risk, n_blocks=100)
#     standard_error = values.std(ddof=1)
#
# With N = 1,000,000:  100 blocks of 10,000  and  10 blocks of 100,000.
# Theory: the error falls like 1 / sqrt(N), i.e. by about 3.16 per factor 10.
# Small blocks are unreliable for alpha = 99.9 %: with 10,000 scenarios only
# about 10 lie above the VaR.
#
# measure is a function that takes the losses and returns a number
# (value_at_risk, expected_shortfall, np.mean, ...).
# =============================================================================
def block_estimates(losses: np.ndarray, measure, n_blocks: int) -> np.ndarray:
    losses = np.asarray(losses, dtype=float)
    if n_blocks < 1 or losses.size % n_blocks != 0:
        raise ValueError(f"n_blocks must divide the number of losses ({losses.size}), got {n_blocks}")
    blocks = losses.reshape(n_blocks, -1)              # one row per block
    return np.array([measure(block) for block in blocks])


# =============================================================================
# _check_input
# -----------------------------------------------------------------------------
# losses must be a non-empty 1-D array without NaN or inf, alpha strictly
# between 0 and 1. A typical mistake is alpha = 99.9 instead of 0.999.
# =============================================================================
def _check_input(losses, alpha: float) -> np.ndarray:
    losses = np.asarray(losses, dtype=float)
    if losses.ndim != 1 or losses.size == 0:
        raise ValueError("losses must be a non-empty 1-D array")
    if not np.all(np.isfinite(losses)):
        raise ValueError("losses contain NaN or inf")
    if not 0 < alpha < 1:
        raise ValueError(f"alpha must be in (0, 1), got {alpha}")
    return losses
