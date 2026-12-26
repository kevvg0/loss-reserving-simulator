"""Reserving methods. Every function takes cumulative triangles shaped (..., n, n):
rows are accident years, columns are development years, and cells below the diagonal are ignored.
Leading dimensions let one call handle thousands of simulated triangles.
"""
from __future__ import annotations

import numpy as np


def _upper(n: int) -> np.ndarray:
    """True for cells already observed (accident year + development year <= n - 1, from 0)."""
    i, j = np.indices((n, n))
    return i + j <= n - 1


def latest(c):
    n = c.shape[-1]
    return c[..., np.arange(n), n - 1 - np.arange(n)]


def dev_factors(c):
    """Volume-weighted development factors f_0 ... f_{n-2}, and the denominators S_k."""
    n = c.shape[-1]
    f, s = np.empty(c.shape[:-2] + (n - 1,)), np.empty(c.shape[:-2] + (n - 1,))
    for k in range(n - 1):
        s[..., k] = c[..., : n - 1 - k, k].sum(-1)
        f[..., k] = c[..., : n - 1 - k, k + 1].sum(-1) / s[..., k]
    return f, s


def complete(c, f):
    """Fill the triangle below the diagonal by rolling the latest value forward."""
    n = c.shape[-1]
    full = np.where(_upper(n), c, 0.0)
    for k in range(n - 1):
        full[..., n - 1 - k:, k + 1] = full[..., n - 1 - k:, k] * f[..., k, None]
    return full


def chain_ladder(c) -> dict:
    f, _ = dev_factors(c)
    full = complete(c, f)
    ult = full[..., -1]
    return {"factors": f, "full": full, "ultimate": ult, "reserve": ult - latest(c)}


def mack(c) -> dict:
    """Mack (1993) standard errors by accident year and in total, without assuming a distribution."""
    n = c.shape[-1]
    f, s = dev_factors(c)
    full = complete(c, f)
    sig2 = np.zeros_like(f)
    for k in range(n - 2):
        ck = c[..., : n - 1 - k, k]
        sig2[..., k] = (ck * (c[..., : n - 1 - k, k + 1] / ck - f[..., k, None]) ** 2).sum(-1) / (n - k - 2)
    a, b = sig2[..., n - 3], sig2[..., n - 4]
    ratio = np.divide(a ** 2, b, out=np.zeros_like(a), where=b > 0)
    sig2[..., n - 2] = np.minimum(ratio, np.minimum(a, b))  # Mack's rule for the last factor
    r = sig2 / f ** 2
    ult = full[..., -1]
    mse = np.zeros_like(ult)
    total = np.zeros(c.shape[:-2])
    for i in range(1, n):
        ks = np.arange(n - 1 - i, n - 1)
        mse[..., i] = ult[..., i] ** 2 * (r[..., ks] * (1 / full[..., i, ks] + 1 / s[..., ks])).sum(-1)
        later = ult[..., i + 1:].sum(-1)
        total += mse[..., i] + ult[..., i] * later * (2 * r[..., ks] / s[..., ks]).sum(-1)
    res = ult - latest(c)
    return {"factors": f, "sigma2": sig2, "ultimate": ult, "reserve": res, "se": np.sqrt(mse),
            "total_reserve": res.sum(-1), "total_se": np.sqrt(total)}


def lognormal_quantile(mean, se, z):
    """Quantile of a lognormal with this mean and standard error; z is the normal quantile."""
    s2 = np.log1p((se / mean) ** 2)
    return np.exp(np.log(mean) - s2 / 2 + z * np.sqrt(s2))


def bornhuetter_ferguson(c, premium, loss_ratio=None) -> dict:
    """BF reserve = premium x expected loss ratio x share still undeveloped.
    With no loss ratio given, use the Cape Cod estimate from the triangle itself."""
    n = c.shape[-1]
    f, _ = dev_factors(c)
    cdf = np.cumprod(f[..., ::-1], axis=-1)[..., ::-1]
    pct = np.concatenate([1 / cdf, np.ones(f.shape[:-1] + (1,))], -1)[..., ::-1]  # by accident year
    if loss_ratio is None:
        loss_ratio = latest(c).sum(-1) / (premium * pct).sum(-1)
    lr = np.asarray(loss_ratio)[..., None]
    res = premium * lr * (1 - pct)
    return {"loss_ratio": lr[..., 0], "reserve": res, "ultimate": latest(c) + res}


def odp_bootstrap(c, n_sims=1000, rng=None) -> dict:
    """England and Verrall over-dispersed Poisson bootstrap for ONE triangle.
    Returns simulated total and accident-year reserves, including process variance."""
    rng = np.random.default_rng(rng)
    n = c.shape[-1]
    up = _upper(n)
    f, _ = dev_factors(c)
    fit = np.zeros((n, n))                       # fitted history, working back from the diagonal
    fit[np.arange(n), n - 1 - np.arange(n)] = latest(c)
    for k in range(n - 2, -1, -1):
        fit[: n - 1 - k, k] = fit[: n - 1 - k, k + 1] / f[k]
    m = np.diff(fit, axis=1, prepend=0.0)
    x = np.diff(np.where(up, c, 0.0), axis=1, prepend=0.0)
    ok = up & (np.abs(m) > 1e-9)
    root = np.sqrt(np.abs(m))
    res = (x[ok] - m[ok]) / root[ok]
    n_obs, n_par = up.sum(), 2 * n - 1
    phi = (res ** 2).sum() / (n_obs - n_par)
    pool = res * np.sqrt(n_obs / (n_obs - n_par))
    # the two corner cells are fitted exactly, so their zero residuals are left out of the pool
    pool = pool[np.abs(pool) > 1e-8] if (np.abs(pool) > 1e-8).any() else pool
    draw = rng.choice(pool, size=(n_sims, n, n))
    fake = np.cumsum(np.where(up, m + draw * root, 0.0), axis=-1)
    ff, s = dev_factors(fake)
    good = (s > 0).all(-1) & (ff > 0).all(-1)    # drop the rare fake triangle that cannot be developed
    fake, ff = fake[good], ff[good]
    inc = np.diff(complete(fake, ff), axis=-1)   # future increments, columns 1 ... n-1
    future = ~up[:, 1:]
    mean = np.where(future, inc, 0.0)
    noisy = np.zeros_like(mean)
    pos = np.abs(mean) > 1e-9
    noisy[pos] = np.sign(mean[pos]) * rng.gamma(np.abs(mean[pos]) / phi, phi) if phi > 0 else mean[pos]
    by_year = noisy.sum(-1)
    return {"phi": phi, "by_year": by_year, "total": by_year.sum(-1), "dropped": int((~good).sum())}
