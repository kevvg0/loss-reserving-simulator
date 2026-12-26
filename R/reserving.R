# Loss reserving methods and a claims simulator in base R (jsonlite only to read the settings).
# Written separately from the Python version: same methods, no shared code.
# A triangle is an n x n matrix of cumulative losses: rows = accident years, columns = development years.

upper_cells <- function(n) outer(seq_len(n), seq_len(n), "+") <= n + 1

latest_diagonal <- function(tri) { n <- nrow(tri); tri[cbind(seq_len(n), n:1)] }

dev_factors <- function(tri) {
  n <- nrow(tri)
  sapply(seq_len(n - 1), function(k) { r <- seq_len(n - k); sum(tri[r, k + 1]) / sum(tri[r, k]) })
}

complete_triangle <- function(tri, f = dev_factors(tri)) {
  n <- nrow(tri)
  for (k in seq_len(n - 1)) { r <- (n - k + 1):n; tri[r, k + 1] <- tri[r, k] * f[k] }
  tri
}

chain_ladder <- function(tri) {
  f <- dev_factors(tri)
  full <- complete_triangle(tri, f)
  ult <- full[, ncol(full)]
  list(factors = f, full = full, ultimate = ult, reserve = ult - latest_diagonal(tri))
}

# Mack (1993) standard errors
mack <- function(tri) {
  n <- nrow(tri)
  cl <- chain_ladder(tri); f <- cl$factors; full <- cl$full; ult <- cl$ultimate
  s <- sapply(seq_len(n - 1), function(k) sum(tri[seq_len(n - k), k]))
  sig2 <- numeric(n - 1)
  for (k in seq_len(n - 2)) {
    r <- seq_len(n - k)
    sig2[k] <- sum(tri[r, k] * (tri[r, k + 1] / tri[r, k] - f[k])^2) / (n - k - 1)
  }
  a <- sig2[n - 2]; b <- sig2[n - 3]
  sig2[n - 1] <- if (b > 0) min(a^2 / b, a, b) else 0
  ratio <- sig2 / f^2
  mse <- numeric(n); total <- 0
  for (i in 2:n) {
    k <- (n + 1 - i):(n - 1)
    mse[i] <- ult[i]^2 * sum(ratio[k] * (1 / full[i, k] + 1 / s[k]))
    later <- if (i < n) sum(ult[(i + 1):n]) else 0
    total <- total + mse[i] + ult[i] * later * sum(2 * ratio[k] / s[k])
  }
  c(cl, list(sigma2 = sig2, se = sqrt(mse), total_reserve = sum(cl$reserve), total_se = unname(sqrt(total))))
}

lognormal_quantile <- function(mean, se, p) {
  s2 <- log1p((se / mean)^2)
  qlnorm(p, log(mean) - s2 / 2, sqrt(s2))
}

# Bornhuetter-Ferguson; with no loss ratio given, the Cape Cod estimate is used
bornhuetter_ferguson <- function(tri, premium, loss_ratio = NULL) {
  pct <- rev(c(1 / rev(cumprod(rev(dev_factors(tri)))), 1))
  if (is.null(loss_ratio)) loss_ratio <- sum(latest_diagonal(tri)) / sum(premium * pct)
  res <- premium * loss_ratio * (1 - pct)
  list(loss_ratio = loss_ratio, reserve = res, ultimate = latest_diagonal(tri) + res)
}

# England and Verrall over-dispersed Poisson bootstrap, with process variance
odp_bootstrap <- function(tri, n_sims = 1000) {
  n <- nrow(tri); up <- upper_cells(n); f <- dev_factors(tri)
  fit <- matrix(0, n, n)
  fit[cbind(seq_len(n), n:1)] <- latest_diagonal(tri)
  for (k in (n - 1):1) { r <- seq_len(n - k); fit[r, k] <- fit[r, k + 1] / f[k] }
  to_inc <- function(x) x - cbind(0, x[, -n])
  m <- to_inc(fit); m[!up] <- 0
  obs <- tri; obs[!up] <- 0
  x <- to_inc(obs)
  ok <- up & abs(m) > 1e-9
  res <- (x[ok] - m[ok]) / sqrt(abs(m[ok]))
  n_obs <- sum(up); df <- n_obs - (2 * n - 1)
  phi <- sum(res^2) / df
  pool <- res * sqrt(n_obs / df)
  if (any(abs(pool) > 1e-8)) pool <- pool[abs(pool) > 1e-8]  # drop the two exactly fitted corners
  # one slice of cells per simulation: dim = (simulation, accident year, development year)
  draw <- array(pool[sample.int(length(pool), n_sims * n * n, TRUE)], c(n_sims, n, n))
  fake <- sweep(sweep(draw, 2:3, sqrt(abs(m)), "*"), 2:3, m, "+")
  for (k in 2:n) fake[, , k] <- fake[, , k] + fake[, , k - 1]
  total <- numeric(n_sims); good <- rep(TRUE, n_sims)
  cur <- matrix(0, n_sims, n)
  for (k in seq_len(n - 1)) {
    r <- seq_len(n - k)
    s <- rowSums(fake[, r, k, drop = FALSE]); fk <- rowSums(fake[, r, k + 1, drop = FALSE]) / s
    good <- good & s > 0 & is.finite(fk) & fk > 0
    cur[, n - k + 1] <- fake[, n - k + 1, k]
    rows <- (n - k + 1):n
    nxt <- cur[, rows, drop = FALSE] * fk
    inc <- nxt - cur[, rows, drop = FALSE]
    cur[, rows] <- nxt
    keep <- which(is.finite(inc) & abs(inc) > 1e-9)
    noisy <- inc
    if (phi > 0) noisy[keep] <- sign(inc[keep]) * rgamma(length(keep), shape = abs(inc[keep]) / phi, scale = phi)
    total <- total + rowSums(noisy)
  }
  list(phi = phi, total = total[good], dropped = sum(!good))
}

load_config <- function(path = "config/simulator.json") jsonlite::fromJSON(path)

scenario_params <- function(cfg, name) {
  p <- modifyList(cfg[names(cfg) != "scenarios"],
                  list(settle_factor = 1, settle_from = 1, future_inflation = cfg$inflation))
  modifyList(p, cfg$scenarios[[name]])
}

# One full square of cumulative payments: what the actuary sees plus what happens later
simulate_square <- function(p) {
  n <- p$n_years
  s2 <- log1p(p$severity_cv^2); mu <- log(p$mean_severity) - s2 / 2
  left <- rpois(n, p$claims_per_year * (1 + p$growth)^(seq_len(n) - 1))
  paid <- matrix(0, n, n)
  for (j in seq_len(n)) {
    cal <- seq_len(n) + j - 1                     # calendar year; the reserve date is year n
    rate <- ifelse(cal >= p$settle_from, pmin(p$settlement_rate[j] * p$settle_factor, 1), p$settlement_rate[j])
    if (j == n) rate <- rep(1, n)
    count <- rbinom(n, left, rate); left <- left - count
    index <- (1 + p$inflation)^pmin(cal - 1, n - 1) * (1 + p$future_inflation)^pmax(cal - n, 0)
    paid[, j] <- index * vapply(count, function(m) sum(rlnorm(m, mu, sqrt(s2))), 0)
  }
  t(apply(paid, 1, cumsum))
}

true_reserve <- function(full) sum(full[, ncol(full)] - latest_diagonal(full))
