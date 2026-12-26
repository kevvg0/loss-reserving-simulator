# Repeat the analysis in R:  Rscript R/run_analysis.R   (run from the project folder)
source("R/reserving.R")
RNGkind("L'Ecuyer-CMRG"); set.seed(2027)
dir.create("results", showWarnings = FALSE)
cores <- max(1, min(4, parallel::detectCores()))

# 1. Textbook triangles
examples <- do.call(rbind, lapply(c("raa", "genins"), function(nm) {
  tri <- as.matrix(read.csv(sprintf("data/%s.csv", nm), row.names = 1))
  m <- mack(tri); b <- odp_bootstrap(tri, 20000)
  data.frame(triangle = nm, reserve = m$total_reserve, mack_se = m$total_se, boot_mean = mean(b$total), boot_sd = sd(b$total))
}))
write.csv(examples, "results/r_examples.csv", row.names = FALSE)
print(examples)

# 2. Real insurers: one row per company and line, exact methods only
d <- read.csv("data/schedule_p_1998_2007.csv")
d <- d[order(d$lob, d$company, d$accident_year, d$lag), ]
back <- do.call(rbind, lapply(split(d, list(d$lob, d$company), drop = TRUE), function(g) {
  sq <- matrix(g$paid, 10, 10, byrow = TRUE); prem <- g$premium[g$lag == 1]
  m <- mack(sq)
  data.frame(lob = g$lob[1], company = g$company[1], cl = m$total_reserve, mack_se = m$total_se,
             bf = sum(bornhuetter_ferguson(sq, prem)$reserve), actual = true_reserve(sq))
}))
write.csv(back[order(back$lob, back$company), ], "results/r_schedule_p.csv", row.names = FALSE)

# 3. Simulator: does the 90% range hold the truth 90% of the time?
cfg <- load_config(); n_sims <- 1000
sim <- do.call(rbind, lapply(names(cfg$scenarios), function(sc) {
  p <- scenario_params(cfg, sc)
  one <- parallel::mclapply(seq_len(n_sims), function(i) {
    full <- simulate_square(p); m <- mack(full); b <- odp_bootstrap(full, 500)
    r <- true_reserve(full)
    c(r, m$total_reserve, r >= lognormal_quantile(m$total_reserve, m$total_se, .05) & r <= lognormal_quantile(m$total_reserve, m$total_se, .95),
      r >= quantile(b$total, .05) & r <= quantile(b$total, .95))
  }, mc.cores = cores)
  x <- do.call(rbind, one)
  data.frame(scenario = sc, sims = n_sims, bias = mean(x[, 2]) / mean(x[, 1]) - 1, mack_coverage = mean(x[, 3]), bootstrap_coverage = mean(x[, 4]))
}))
write.csv(sim, "results/r_simulation.csv", row.names = FALSE)
print(sim)

# 4. Chart: bootstrap distribution for one textbook triangle
library(ggplot2)
tri <- as.matrix(read.csv("data/genins.csv", row.names = 1))
b <- odp_bootstrap(tri, 20000)$total / 1e6
q <- quantile(b, c(.05, .5, .95))
g <- ggplot(data.frame(b), aes(b)) + geom_histogram(bins = 60, fill = "#257de0", colour = "white", linewidth = .2) +
  geom_vline(xintercept = q[c(1, 3)], colour = "#f47230", linewidth = .8) +
  annotate("text", x = q[c(1, 3)], y = Inf, label = sprintf(c("5%%: $%.1fm ", " 95%%: $%.1fm"), q[c(1, 3)]), hjust = c(1, 0), vjust = 1.5, colour = "#f47230", size = 3.6) +
  labs(title = "A reserve is a range, not a number", subtitle = "20,000 bootstrap reserves for the GenIns textbook triangle (R)",
       x = "Total reserve, $ millions", y = NULL) +
  theme_minimal(base_size = 11) +
  theme(panel.grid.minor = element_blank(), panel.grid.major = element_blank(), axis.text.y = element_blank(),
        plot.title = element_text(face = "bold"), plot.subtitle = element_text(colour = "#666666"))
ggsave("figures/r_bootstrap_genins.png", g, width = 7, height = 3.6, dpi = 200, bg = "white")
