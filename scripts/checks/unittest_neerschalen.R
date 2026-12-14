# Unittest van de verdeling per dagvenster in neerschalen.R (stap 13), 2026-10-29 (15_plan_neerschalen.md).
#
# Gebruik (vanuit de hoofdmap van de repo):
#   pixi run Rscript scripts/checks/unittest_neerschalen.R
#
# Test het blok uit neerschalen.R zelf (van 'n_mis <- sum(is.na(x))' t/m de regel vóór 'uw.station[seq'), geen kopie.
# Invoer per geval: dagwaarde (0,1 mm; -999 = ontbreekt) en 24 radaruurwaarden (0,01 mm; NA = ontbreekt).
# Verwacht (besluit 2026-10-29): dagwaarde -999 -> 24 x -999; 1-3 radaruren NA -> die uren -999, de rest telt op tot
# de dagwaarde; > 3 uren NA -> radarwaarden (0,01 -> 0,1 mm), NA -> -999; radarsom 0 -> 0 (#130).
# Exit 1 als een geval mislukt.

regels <- readLines("scripts/preprocessing_stations/neerschalen.R", encoding = "UTF-8")
van <- grep("n_mis <- sum(is.na(x))", regels, fixed = TRUE); tot <- grep("uw.station[seq", regels, fixed = TRUE) - 1
if (length(van) != 1 || length(tot) != 1 || tot <= van) stop("blok in neerschalen.R niet (eenduidig) gevonden")
cat(sprintf("getest blok: neerschalen.R r.%d-%d\n", van, tot))
f <- eval(parse(text = c("function(dagwaarde, x) {", regels[van:tot], "y }")))
x0 <- c(rep(0, 8), 120, 300, 80, rep(0, 13))            # radar in 0,01 mm, som 500
zet_na <- function(x, i) { x[i] <- NA; x }
gevallen <- list(
  list("1 geen NA, dag 100",              100,  x0,                       function(y) sum(y) == 100 && all(y >= 0)),
  list("2 geen NA, radar 0, dag 50 (#130)", 50, rep(0, 24),               function(y) all(y == 0)),
  list("3 1 NA (droog uur), dag 100",     100,  zet_na(x0, 1),            function(y) y[1] == -999 && sum(y[-1]) == 100),
  list("4 1 NA (nat uur), dag 100",       100,  zet_na(x0, 10),           function(y) y[10] == -999 && sum(y[-10]) == 100),
  list("5 3 NA, dag 100",                 100,  zet_na(x0, c(1, 9, 24)),  function(y) all(y[c(1, 9, 24)] == -999) && sum(y[-c(1, 9, 24)]) == 100),
  list("6 4 NA, dag 100 (radar, ongewijzigd)", 100, zet_na(x0, 1:4),      function(y) all(y[1:4] == -999) && all(y[-(1:4)] == round(x0[-(1:4)] / 10))),
  list("7 2 NA, rest radar 0, dag 50",     50,  zet_na(rep(0, 24), 5:6),  function(y) all(y[5:6] == -999) && all(y[-(5:6)] == 0)),
  list("8 1 NA, dag 0",                     0,  zet_na(x0, 3),            function(y) y[3] == -999 && all(y[-3] == 0)),
  list("9 dag -999, geen NA (nieuw)",    -999,  x0,                       function(y) all(y == -999)),
  list("10 dag -999, 2 NA (nieuw)",      -999,  zet_na(x0, 9:10),         function(y) all(y == -999)),
  list("11 dag -999, 24 NA (nieuw)",     -999,  rep(NA_real_, 24),        function(y) all(y == -999)),
  list("12 24 NA, dag 100 (radar, ongewijzigd)", 100, rep(NA_real_, 24),  function(y) all(y == -999))
)
fout <- 0
for (g in gevallen) {
  y <- f(g[[2]], g[[3]]); ok <- length(y) == 24 && !anyNA(y) && g[[4]](y)
  if (!ok) fout <- fout + 1
  cat(sprintf("  %-4s %-42s y = %s\n", if (ok) "OK" else "FOUT", g[[1]], paste(y, collapse = " ")))
}
cat(if (fout == 0) "ALLE GEVALLEN GESLAAGD\n" else sprintf("%d GEVALLEN MISLUKT\n", fout))
quit(status = if (fout == 0) 0 else 1)
