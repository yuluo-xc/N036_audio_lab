"""Seeded Gaussian projections and explicit approximate reconstruction solvers."""
from __future__ import annotations
from functools import lru_cache
import numpy as np


@lru_cache(maxsize=8)
def _measurement_matrix(k, dim, seed, orthonormal):
    if k <= 0 or dim <= 0 or k*dim > 4_000_000:
        raise ValueError("invalid or oversized measurement matrix")
    a = np.random.default_rng((seed, 404)).standard_normal((k, dim))
    a /= np.linalg.norm(a, axis=1, keepdims=True)
    if orthonormal and k <= dim:
        q, _ = np.linalg.qr(a.T, mode="reduced")
        a = q.T
    a.setflags(write=False)
    return a


def measurement_matrix(k: int, dim: int, seed: int, orthonormal: bool = False):
    return _measurement_matrix(int(k), int(dim), int(seed), bool(orthonormal))


def omp(a, y, sparsity=None, tol=1e-8):
    """Column-normalized OMP; returns coefficients in the original column scale."""
    a = np.asarray(a, float)
    y = np.asarray(y, float).ravel()
    if a.ndim != 2 or len(y) != a.shape[0] or not np.isfinite(a).all() or not np.isfinite(y).all():
        raise ValueError("invalid OMP input")
    rows, cols = a.shape
    x = np.zeros(cols)
    if not rows or not cols or np.linalg.norm(y) == 0:
        return x
    norms = np.linalg.norm(a, axis=0)
    safe = np.where(norms > 1e-12, norms, 1.)
    normed = a / safe
    s = min(rows, cols, sparsity if sparsity is not None else max(1, int(round(rows * 0.4))))
    residual = y.copy()
    support = []
    weights = np.zeros(0)
    for _ in range(s):
        corr = np.abs(normed.T @ residual)
        corr[norms <= 1e-12] = -1
        corr[support] = -1
        j = int(np.argmax(corr))
        if corr[j] <= 1e-12:
            break
        support.append(j)
        sub = normed[:, support]
        weights = np.linalg.lstsq(sub, y, rcond=None)[0]
        residual = y - sub @ weights
        if np.linalg.norm(residual) <= tol*np.linalg.norm(y):
            break
    if support:
        x[support] = weights / safe[support]
    return x


def fista_l1(a, y, lam_rel=0.01, max_iter=250, tol=1e-5, noise_floor=0.0):
    """FISTA L1 solver with adaptive restart (optional research variant).

    Imported as an ablation candidate for the unspecified Eq.(13) solver.
    ``noise_floor`` should be the quantizer standard deviation so the
    regularization matches the reference-value precision.
    """
    a = np.asarray(a, float)
    y = np.asarray(y, float).ravel()
    if a.ndim != 2 or len(y) != a.shape[0] or not np.isfinite(a).all() or not np.isfinite(y).all():
        raise ValueError("invalid FISTA input")
    rows, cols = a.shape
    if not rows or not cols or np.linalg.norm(y) == 0:
        return np.zeros(cols, dtype=float)
    at_y = a.T @ y
    lam_max = float(np.max(np.abs(at_y)))
    if lam_max <= 1e-12:
        return np.zeros(cols, dtype=float)
    lam = float(lam_rel) * lam_max
    if noise_floor > 0.0:
        col_max = float(np.max(np.linalg.norm(a, axis=0)))
        lam = max(lam, 1.5 * float(noise_floor) * col_max)
        if lam >= lam_max:
            return np.zeros(cols, dtype=float)
    if rows <= cols:
        lip = float(np.linalg.eigvalsh(a @ a.T)[-1])
    else:
        lip = float(np.linalg.eigvalsh(a.T @ a)[-1])
    if lip <= 1e-12:
        return np.zeros(cols, dtype=float)
    inv_lip = 1.0 / lip
    thresh = lam * inv_lip
    x = np.zeros(cols, dtype=float)
    z = np.zeros(cols, dtype=float)
    t = 1.0
    for _ in range(max_iter):
        grad = a.T @ (a @ z - y)
        u = z - inv_lip * grad
        x_next = np.sign(u) * np.maximum(np.abs(u) - thresh, 0.0)
        diff = x_next - x
        if float((z - x_next) @ diff) > 0.0:
            t_next = 1.0
            z = x_next.copy()
        else:
            t_next = 0.5 * (1.0 + np.sqrt(1.0 + 4.0 * t * t))
            z = x_next + ((t - 1.0) / t_next) * diff
        if np.linalg.norm(diff) <= tol * max(1.0, float(np.linalg.norm(x_next))):
            x = x_next
            break
        x = x_next
        t = t_next
    return x


def irl1(a, y, lam_rel=0.01, noise_floor=0.0, iterations=3, eps=1e-3):
    """Iteratively reweighted L1; reduces L1 amplitude shrinkage."""
    a = np.asarray(a, float)
    x = fista_l1(a, y, lam_rel=lam_rel, noise_floor=noise_floor)
    for _ in range(iterations):
        w = 1.0 / (np.abs(x) + eps)
        scaled = a * w[None, :]
        z = fista_l1(scaled, y, lam_rel=lam_rel, noise_floor=noise_floor)
        x = w * z
    return x


def solve_unknowns(a, rhs, solver="lstsq", sparsity=None, ridge_lambda=0.01, noise_floor=0.0):
    a, rhs = np.asarray(a, float), np.asarray(rhs, float)
    if not np.isfinite(a).all() or not np.isfinite(rhs).all():
        raise ValueError("non-finite recovery system")
    if solver == "lstsq":
        return np.linalg.lstsq(a, rhs, rcond=1e-8)[0]
    if solver == "omp":
        return omp(a, rhs, sparsity)
    if solver == "lasso":
        return fista_l1(a, rhs, lam_rel=ridge_lambda, noise_floor=noise_floor)
    if solver == "irl1":
        return irl1(a, rhs, lam_rel=ridge_lambda, noise_floor=noise_floor)
    if solver == "ridge":
        # Solve in the smaller space; no explicit inverse.
        if a.shape[0] <= a.shape[1]:
            return a.T @ np.linalg.solve(a @ a.T + ridge_lambda*np.eye(a.shape[0]), rhs)
        return np.linalg.solve(a.T @ a + ridge_lambda*np.eye(a.shape[1]), a.T @ rhs)
    raise ValueError(f"unknown solver: {solver}")
