"""One decision rule for the offline tester, the benchmark and control signals."""
import numpy as np


def supported(hybrid, neural, check):
    """Return a boolean or mask, invariant under reversing a pair."""
    change = .5 * (hybrid + neural)
    finite = np.isfinite(change) & np.isfinite(check)
    return finite & (hybrid * neural > 0) & (abs(change) >= .20) & (np.sign(change)*check >= .10)
