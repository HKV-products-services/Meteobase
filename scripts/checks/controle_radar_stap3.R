# Controle van stap 3 (convert3to1_2_hires.R, 3h -> 1h) voor een jaar.
#
# Gebruik (vanuit de hoofdmap van de repo):
#   pixi run Rscript scripts/checks/controle_radar_stap3.R <jaar> <map met uitvoer> [--maanden=1,2,3]
#   (2013-2018: hele jaar; 2019: alleen januari; met --maanden die aaneensluitende maanden, zoals stap 2 ze samenvoegde)
#
# Invoer: <map>/<jaar>_data_03h.dat (stap 2: een regel per uur, 50 752 cellen, ontbrekend -999)
#         <map>/tempres_<jaar>.asc  (stap 3: een regel per cel, een kolom per uur, ontbrekend NA)
# Beide bestanden worden in blokken gelezen, zodat de controle weinig geheugen gebruikt.
#
# Controles (FOUT = de controle mislukt, exit 1):
#   1. opbouw: 50 752 regels (een per cel, niet meer: het script schrijft met append) en per regel het
#      aantal uren van het jaar
#   2. ontbrekend: per cel evenveel lege uren (NA) als de invoer -999 heeft; in een steekproef van cellen
#      op precies dezelfde uren
#   3. geen negatieve uurwaarden
# Ter informatie (geen FOUT):
#   4. massabalans: som van de uurwaarden tegen de som van de 3-uurssommen / 3 (verwacht ~ +3 %, #43/#44)
#   5. terugrekenen in de steekproef: som van 3 uurwaarden tegen de 3-uurssom
#
# Alleen lezen; schrijft niets.

args <- commandArgs(trailingOnly = TRUE)
# 2026-11-09: optie --maanden=..., voor een jaarbestand met alleen die maanden (notebook per maand)
optie_maanden <- grep("^--maanden=", args, value = TRUE)
args <- setdiff(args, optie_maanden)
if (length(args) < 2) stop("gebruik: <jaar> <map> [--maanden=1,2,3]")
jaar <- as.integer(args[1])
map <- args[2]
# maanden <- if (jaar == 2019) 1 else 1:12   # 2019: alleen januari (jaargrens 2018), zoals stap 1 en 2
maanden <- if (length(optie_maanden) > 0) {
  sort(as.integer(strsplit(sub("^--maanden=", "", optie_maanden[1]), ",", fixed = TRUE)[[1]]))
} else if (jaar == 2019) 1 else 1:12   # 2019: alleen januari (jaargrens 2018), zoals stap 1 en 2
stopifnot(!anyNA(maanden), all(maanden %in% 1:12), all(diff(maanden) == 1))   # aaneensluitend

n_cellen <- 50752
begin <- as.POSIXct(sprintf("%d-%02d-01", jaar, min(maanden)), tz = "GMT")
eind <- seq(as.POSIXct(sprintf("%d-%02d-01", jaar, max(maanden)), tz = "GMT"), by = "month", length.out = 2)[2]
n_uren <- as.integer(difftime(eind, begin, units = "hours"))

invoer_pad <- file.path(map, sprintf("%d_data_03h.dat", jaar))
uitvoer_pad <- file.path(map, sprintf("tempres_%d.asc", jaar))
for (pad in c(invoer_pad, uitvoer_pad)) if (!file.exists(pad)) stop("bestand ontbreekt: ", pad)

geslaagd <- TRUE
meld <- function(ok, tekst) {
  cat(if (ok) "  OK   " else "  FOUT ", tekst, "\n", sep = "")
  if (!ok) geslaagd <<- FALSE
}
info <- function(tekst) cat("  info ", tekst, "\n", sep = "")

set.seed(jaar)
steekproef <- sort(sample(n_cellen, 500))
t0 <- Sys.time()

# ---- invoer: per cel aantal -999 en som; volledige reeks voor de steekproef ----
cat("Invoer lezen:", basename(invoer_pad), "\n")
in_leeg <- numeric(n_cellen)
in_som <- numeric(n_cellen)
in_steek <- matrix(NA_real_, nrow = length(steekproef), ncol = n_uren)
con <- file(invoer_pad, "r")
uur <- 0
repeat {
  regels <- readLines(con, n = 100)
  if (length(regels) == 0) break
  delen <- strsplit(regels, ",", fixed = TRUE)
  if (any(lengths(delen) != n_cellen)) { close(con); stop("invoer: regel zonder ", n_cellen, " kolommen") }
  m <- matrix(as.numeric(unlist(delen)), nrow = n_cellen)   # cellen x uren in dit blok
  leeg <- m == -999
  in_leeg <- in_leeg + rowSums(leeg)
  m[leeg] <- NA
  in_som <- in_som + rowSums(m, na.rm = TRUE)
  kolommen <- uur + seq_len(ncol(m))
  if (max(kolommen) <= n_uren) in_steek[, kolommen] <- m[steekproef, ]
  uur <- uur + ncol(m)
}
close(con)
if (uur != n_uren) stop("invoer heeft ", uur, " uren, verwacht ", n_uren, " (eerst stap 2 en de regelcontrole)")

# ---- uitvoer: per cel aantal NA, negatief en som; volledige reeks voor de steekproef ----
cat("Uitvoer lezen:", basename(uitvoer_pad), "\n")
uit_leeg <- rep(NA_real_, n_cellen)
uit_neg <- rep(NA_real_, n_cellen)
uit_som <- rep(NA_real_, n_cellen)
uit_steek <- matrix(NA_real_, nrow = length(steekproef), ncol = n_uren)
fout_lengte <- 0
con <- file(uitvoer_pad, "r")
cel <- 0
repeat {
  regels <- readLines(con, n = 500)
  if (length(regels) == 0) break
  delen <- strsplit(regels, ",", fixed = TRUE)
  nummers <- cel + seq_along(regels)
  cel <- cel + length(regels)
  goed <- lengths(delen) == n_uren
  fout_lengte <- fout_lengte + sum(!goed)
  nummers <- nummers[goed]; delen <- delen[goed]
  binnen <- nummers <= n_cellen
  nummers <- nummers[binnen]; delen <- delen[binnen]
  if (length(nummers) == 0) next
  m <- matrix(suppressWarnings(as.numeric(unlist(delen))), nrow = n_uren)   # uren x cellen in dit blok
  uit_leeg[nummers] <- colSums(is.na(m))
  uit_neg[nummers] <- colSums(m < 0, na.rm = TRUE)
  uit_som[nummers] <- colSums(m, na.rm = TRUE)
  in_blok <- match(steekproef, nummers)
  uit_steek[!is.na(in_blok), ] <- t(m[, in_blok[!is.na(in_blok)], drop = FALSE])
}
close(con)

# ---- 1. opbouw ----
cat("1. Opbouw\n")
meld(cel == n_cellen, sprintf("%d regels (cellen), verwacht %d", cel, n_cellen))
meld(fout_lengte == 0, sprintf("alle regels %d uren (afwijkend: %d)", n_uren, fout_lengte))

# ---- 2. ontbrekende uren ----
cat("2. Ontbrekende uren\n")
verschil_leeg <- sum(uit_leeg != in_leeg, na.rm = TRUE)
meld(verschil_leeg == 0 && !anyNA(uit_leeg),
     sprintf("per cel evenveel lege uren als -999 in de invoer (afwijkend: %d cellen); totaal %.0f lege celuren",
             verschil_leeg, sum(in_leeg)))
zelfde_plek <- identical(is.na(uit_steek), is.na(in_steek))
meld(zelfde_plek, sprintf("steekproef %d cellen: lege uren op precies dezelfde uren", length(steekproef)))

# ---- 3. negatief ----
cat("3. Negatieve uurwaarden\n")
meld(sum(uit_neg, na.rm = TRUE) == 0, sprintf("geen negatieve uurwaarden (gevonden: %.0f)", sum(uit_neg, na.rm = TRUE)))

# ---- 4. massabalans (info) ----
cat("4. Massabalans (ter informatie)\n")
som_uur <- sum(uit_som, na.rm = TRUE)
som_3h <- sum(in_som)
info(sprintf("som uurwaarden / (som 3-uurssommen / 3) = %.4f  (%+.1f %%; verwacht ~ +3 %%, #43/#44)",
             som_uur / (som_3h / 3), 100 * (som_uur / (som_3h / 3) - 1)))
info(sprintf("gemiddelde som over alle cellen: %.1f mm uit de uurwaarden, %.1f mm uit de 3-uurssommen / 3",
             som_uur / n_cellen / 100, som_3h / 3 / n_cellen / 100))

# ---- 5. terugrekenen in de steekproef (info) ----
cat("5. Terugrekenen steekproef (ter informatie)\n")
x <- uit_steek
terug <- x[, 3:n_uren] + x[, 2:(n_uren - 1)] + x[, 1:(n_uren - 2)]   # som van uur t, t-1, t-2
echt <- in_steek[, 3:n_uren]
ok <- !is.na(terug) & !is.na(echt)
afwijking <- abs(terug[ok] - echt[ok])
info(sprintf("%d 3-uurssommen: gemiddeld %.3f mm verschil; %.1f %% binnen 0,02 mm; max %.2f mm",
             sum(ok), mean(afwijking) / 100, 100 * mean(afwijking <= 2), max(afwijking) / 100))

g <- gc()
info(sprintf("controle: %.1f min, piekgeheugen R %.0f MB",
             as.numeric(difftime(Sys.time(), t0, units = "mins")), sum(g[, ncol(g)])))
cat(if (geslaagd) "\nALLE CONTROLES GESLAAGD\n" else "\nEEN OF MEER CONTROLES MISLUKT\n")
quit(status = if (geslaagd) 0 else 1)
