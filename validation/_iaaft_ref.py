"""Independent IAAFT reference, transcribed from the published description.

Source: T. Schreiber & A. Schmitz, "Improved surrogate data for
nonlinearity tests", Phys. Rev. Lett. 77 (1996) 635; preprint
arXiv:chao-dyn/9909041. Implemented from the algorithm description (the
alternating spectrum / distribution steps); written to be structurally
independent of ``mfdfa_engine``'s IAAFT code on purpose. Named structural
differences from the engine's ``_iaaft_generate``:

- the iteration works on the **full complex transform** (``np.fft.fft`` /
  ``np.fft.ifft``) instead of the engine's ``rfft``/``irfft`` pair;
- target amplitudes are imposed via the **polar form**
  (``target * exp(1j * angle(...))``) instead of a masked elementwise
  division — zero-magnitude bins keep phase 0 and receive the target
  amplitude either way;
- the distribution step assigns the sorted values by **scattering through
  a single ``argsort``** of the spectrum-step output (the k-th smallest
  intermediate value receives the k-th smallest data value), instead of
  gathering through a double-``argsort`` rank array;
- the fixed-point test compares the ``argsort`` position vectors, which
  fire exactly when the engine's double-rank comparison fires (both detect
  an unchanged ordering of the intermediate values, including stable
  tie handling).

Shared vocabulary on purpose (it is the object of the comparison): the
stop-reason labels and their precedence (rank fixed point checked before
the tolerance rule, then the iteration cap), and the relative-error
definition — the error is computed on the one-sided (``rfft``) amplitude
bins exactly like the engine's ``mean((A - A_s)^2) / mean(A^2)``, so the
two implementations' numbers are comparable. The surrogate *generation*
itself uses the full complex transform, as described above.

This module must not import or call any engine IAAFT function. It
imports numpy only.
"""
import numpy as np

__all__ = ["iaaft_ref_generate", "iaaft_ref"]


def iaaft_ref_generate(signal, rng, max_iter=500, tol=1e-6):
    """One IAAFT surrogate drawn from ``rng``.

    Returns ``(surrogate, iterations, rel_spectral_error, stop_reason)``
    with ``stop_reason`` in ``{"rank_fixed_point", "tolerance", "cap"}``.
    The result always ends on the distribution step, so the value
    multiset is exact and the power spectrum is only approximate.
    """
    signal = np.asarray(signal, dtype=float)
    if signal.ndim != 1 or not np.isfinite(signal).all():
        raise ValueError("iaaft_ref requires a 1-D finite signal")

    n = signal.shape[0]
    order_stats = np.sort(signal)                      # the exact multiset
    target = np.abs(np.fft.fft(signal))                # full complex FFT
    target_r = np.abs(np.fft.rfft(signal))              # engine's error metric

    # Start from a random permutation, as in the published description.
    current = rng.permutation(signal)

    positions_prev = None
    err_prev = np.inf
    err = np.inf
    stop_reason = "cap"
    iterations = 0

    for iterations in range(1, max_iter + 1):
        # --- spectrum step: keep the phases of `current`, impose the
        # target amplitudes (polar form; angle(0) = 0, so zero-magnitude
        # bins get the target amplitude with phase 0).
        spectrum = target * np.exp(1j * np.angle(np.fft.fft(current)))
        z = np.fft.ifft(spectrum).real

        # --- distribution step: k-th smallest z -> k-th smallest data
        # value, assigned by scattering through a single argsort.
        positions = np.argsort(z)
        candidate = np.empty(n)
        candidate[positions] = order_stats

        # Error on the one-sided bins (the engine's definition, so the
        # two implementations' relative errors are comparable).
        err = float(np.mean((target_r - np.abs(np.fft.rfft(candidate))) ** 2))

        if positions_prev is not None:
            if np.array_equal(positions, positions_prev):
                stop_reason = "rank_fixed_point"
                current = candidate
                break
            if abs(err_prev - err) <= tol * abs(err_prev):
                stop_reason = "tolerance"
                current = candidate
                break

        positions_prev = positions
        err_prev = err
        current = candidate

    power = float(np.mean(target_r ** 2))
    rel_spectral_error = err / power if power > 0 else 0.0
    return current, iterations, rel_spectral_error, stop_reason


def iaaft_ref(signal, seed=None, max_iter=500, tol=1e-6):
    """Seeded convenience wrapper: one IAAFT reference surrogate.

    Returns ``(surrogate, iterations, rel_spectral_error, stop_reason)``.
    """
    return iaaft_ref_generate(signal, np.random.default_rng(seed), max_iter, tol)
