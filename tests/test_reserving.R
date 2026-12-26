# Rscript tests/test_reserving.R   (run from the project folder)
library(testthat)
source("R/reserving.R")
load_tri <- function(nm) as.matrix(read.csv(sprintf("data/%s.csv", nm), row.names = 1))

test_that("chain ladder matches a hand calculation", {
  tri <- rbind(c(100, 150, 165), c(110, 170, NA), c(120, NA, NA))
  r <- chain_ladder(tri)
  expect_equal(r$factors, c(320 / 210, 1.1))
  expect_equal(unname(r$ultimate), c(165, 187, 120 * 320 / 210 * 1.1))
})
test_that("Mack matches published results", {
  expect_equal(round(mack(load_tri("raa"))$total_reserve), 52135)
  expect_equal(round(mack(load_tri("raa"))$total_se), 26909)
  expect_equal(round(mack(load_tri("genins"))$total_reserve), 18680856)
  expect_equal(round(mack(load_tri("genins"))$total_se), 2447095)
})
test_that("bootstrap centres on the chain ladder", {
  set.seed(1); b <- odp_bootstrap(load_tri("genins"), 20000)$total
  expect_equal(mean(b), 18680856, tolerance = 0.02)
  expect_equal(sd(b) / mean(b), 0.16, tolerance = 0.06)
})
test_that("simulator mean matches theory", {
  p <- scenario_params(load_config(), "stable"); p$inflation <- 0; p$future_inflation <- 0
  set.seed(1); u <- rowMeans(replicate(500, simulate_square(p)[, 10]))
  expect_equal(u, 400 * 1.03^(0:9) * 10000, tolerance = 0.03)
})
cat("R tests passed\n")
