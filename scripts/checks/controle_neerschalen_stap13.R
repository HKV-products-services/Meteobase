# Controle van stap 13 (neerschalen.R) na een run in de werkmap.
#
# Gebruik (vanuit de hoofdmap van de repo):
#   pixi run Rscript scripts/checks/controle_neerschalen_stap13.R <werkmap van stap 13> [--jaren=2014,2015]
#   (2026-11-10: met --jaren de jaren waarvoor neerschalen.R draaide; zonder optie 2013-2018)
#   (2026-11-16: of --periode=2014-04,2014-08, dezelfde optie als bij neerschalen.R; gaat voor --jaren)
#
# Let op (2026-10-14): na stap 14 is de werkkopie 2013-2018_uurwaarden.db verwijderd; hij is identiek aan
# 2013-2018_uurwaarden_na_stap13_bewaard.db. Kopieer dat bestand eerst naar 2013-2018_uurwaarden.db, of draai stap 13
# opnieuw (2 minuten), voordat je deze controle draait.
#
# De werkmap bevat na stap 13: 2013-2018_uurwaarden.db (kopie, met de neergeschaalde stations erbij),
# 2013-2018_dagwaarden.db (kopie), data_01h_dagstations_hires.dat (stap 12) en alle_stations_met_kolomnrs_hires.csv.
#
# Controles (FOUT = exit 1):
#   1. elk station uit de dag-db staat in de uur-db met 52 560 uren (2 190 dagen x 24), van 2013-01-01 09:00 (NL) /
#      07:00 (DE) t/m 2018-12-31 08:00 / 06:00
#   2. de tabel stations in de uur-db = alle_stations_met_kolomnrs_hires.csv
#   3. dagsom: waar dagwaarde en radar bekend zijn en de radar neerslag heeft, is de som van de 24 uurwaarden gelijk aan
#      de dagwaarde (op afronding na: |verschil| <= 12 x 0,1 mm)
#   4. tijdverschuiving (#128): per station correlatie tussen dagwaarde en radarsom in hetzelfde venster; die moet
#      hoger zijn dan bij een venster een dag eerder of later (mediaan over alle stations)
#   5. (2026-10-29) dagwaarde -999: alle 24 uurwaarden -999. Dagwaarde bekend en radar ontbreekt in 1-3 uren: precies
#      die uren -999, en de som van de overige uren = de dagwaarde (op afronding na; 0 als de radarsom 0 is)
# Ter informatie: dagen met dagwaarde > 0 maar radarsom 0 (de uurwaarden worden dan 0; methode-eigenschap).
# Alleen lezen; schrijft niets.

suppressPackageStartupMessages(library(RSQLite))
a <- commandArgs(TRUE)
# 2026-11-10: optie --jaren (zie neerschalen.R); venster, aantal uren en begin van het radarbestand volgen daaruit
optie_jaren <- grep("^--jaren=", a, value = TRUE)
optie_periode <- grep("^--periode=", a, value = TRUE)             # 2026-11-16
a <- setdiff(a, c(optie_jaren, optie_periode))
if (length(a) < 1) stop("gebruik: <werkmap stap 13> [--jaren=2014,2015 | --periode=2014-04,2014-08]")
map <- a[1]
jaren <- if (length(optie_jaren) > 0) sort(as.integer(strsplit(sub("^--jaren=", "", optie_jaren[1]), ",", fixed = TRUE)[[1]])) else 2013:2018
stopifnot(!anyNA(jaren), all(jaren %in% 2013:2018), all(diff(jaren) == 1))
eerste <- min(jaren); laatste <- max(jaren)
# 2026-11-16: eerste en laatste dag (van_dag, tot_dag) uit --periode, anders uit de jaren
van_dag <- as.Date(sprintf("%d-01-01", eerste)); tot_dag <- as.Date(sprintf("%d-12-31", laatste))
if (length(optie_periode) > 0) {
  p <- strsplit(sub("^--periode=", "", optie_periode[1]), ",", fixed = TRUE)[[1]]
  stopifnot(length(p) == 2)
  van_dag <- as.Date(paste0(p[1], "-01"))
  tot_dag <- seq(as.Date(paste0(p[2], "-01")), by = "month", length.out = 2)[2] - 1
  stopifnot(!is.na(van_dag), !is.na(tot_dag), van_dag < tot_dag)
}
# n_dagen <- as.integer(difftime(as.Date(sprintf("%d-12-31", laatste)), as.Date(sprintf("%d-01-01", eerste)), units = "days"))
n_dagen <- as.integer(tot_dag - van_dag)                          # 2026-11-16
n_uren <- 24 * n_dagen                                            # 2013-2018: 2 190 dagen = 52 560 uren
geslaagd <- TRUE
meld <- function(ok, tekst) {
  cat(if (ok) "  OK   " else "  FOUT ", tekst, "\n", sep = "")
  if (!ok) geslaagd <<- FALSE
}
info <- function(tekst) cat("  info ", tekst, "\n", sep = "")

uur <- dbConnect(SQLite(), file.path(map, "2013-2018_uurwaarden.db"), flags = SQLITE_RO)
dag <- dbConnect(SQLite(), file.path(map, "2013-2018_dagwaarden.db"), flags = SQLITE_RO)
# venster <- "datetime BETWEEN '2013-01-01 09:00' AND '2018-12-31 08:00'"
# venster <- sprintf("datetime BETWEEN '%d-01-01 09:00' AND '%d-12-31 08:00'", eerste, laatste)   # 2026-11-10
venster <- sprintf("datetime BETWEEN '%s 09:00' AND '%s 08:00'", van_dag, tot_dag)              # 2026-11-16
dagw <- dbGetQuery(dag, paste("SELECT station_id, datetime, value FROM neerslag WHERE", venster,
                              "ORDER BY station_id, datetime"))
ids <- sort(unique(dagw$station_id))

# ---- 1. omvang en tijdvenster ----
cat("1. Neergeschaalde stations in de uur-db\n")
tel <- dbGetQuery(uur, sprintf("SELECT station_id, COUNT(*) n, MIN(datetime) van, MAX(datetime) tot FROM neerslag
                               WHERE station_id IN (%s) GROUP BY station_id", paste(ids, collapse = ",")))
de <- tel$station_id > 2e5
# 2026-11-10: grenzen en aantal uren uit --jaren (zonder optie gelijk aan de oude waarden hieronder)
# van_ok <- ifelse(de, tel$van == "2013-01-01 07:00", tel$van == "2013-01-01 09:00")
# tot_ok <- ifelse(de, tel$tot == "2018-12-31 06:00", tel$tot == "2018-12-31 08:00")
# meld(all(tel$n == 52560), sprintf("alle stations 52 560 uren (afwijkend: %d)", sum(tel$n != 52560)))
# van_ok <- ifelse(de, tel$van == sprintf("%d-01-01 07:00", eerste), tel$van == sprintf("%d-01-01 09:00", eerste))
# tot_ok <- ifelse(de, tel$tot == sprintf("%d-12-31 06:00", laatste), tel$tot == sprintf("%d-12-31 08:00", laatste))
van_ok <- ifelse(de, tel$van == paste(van_dag, "07:00"), tel$van == paste(van_dag, "09:00"))   # 2026-11-16
tot_ok <- ifelse(de, tel$tot == paste(tot_dag, "06:00"), tel$tot == paste(tot_dag, "08:00"))
meld(nrow(tel) == length(ids), sprintf("%d van %d dagstations staan in de uur-db", nrow(tel), length(ids)))
meld(all(tel$n == n_uren), sprintf("alle stations %d uren (afwijkend: %d)", n_uren, sum(tel$n != n_uren)))
meld(all(van_ok & tot_ok), sprintf("tijdvenster NL 09:00-08:00, DE 07:00-06:00 (afwijkend: %d)", sum(!(van_ok & tot_ok))))

# ---- 2. stationstabel ----
cat("2. Tabel stations\n")
alle <- read.csv(file.path(map, "alle_stations_met_kolomnrs_hires.csv"))
st <- dbGetQuery(uur, "SELECT * FROM stations")
meld(nrow(st) == nrow(alle) && setequal(st$id, alle$id),
     sprintf("tabel stations = alle_stations_met_kolomnrs_hires.csv (%d stations)", nrow(st)))

# ---- 3 en 4: dagsom en tijdverschuiving ----
cat("3-4. Dagsom en tijdverschuiving\n")
radar <- read.csv(file.path(map, "data_01h_dagstations_hires.dat"), check.names = FALSE)
# t0 <- as.POSIXct("2013-01-01 00:00", tz = "GMT")                   # rij 1 = uur dat eindigt op 2013-01-01 00:00
# t0 <- as.POSIXct(sprintf("%d-01-01 00:00", eerste), tz = "GMT")      # 2026-11-10: rij 1 = uur dat eindigt op 1 jan 00:00
t0 <- as.POSIXct(paste(van_dag, "00:00"), tz = "GMT")                # 2026-11-16: rij 1 = uur dat eindigt op van_dag 00:00
uurw <- dbGetQuery(uur, sprintf("SELECT station_id, datetime, value FROM neerslag WHERE station_id IN (%s)
                                ORDER BY station_id, datetime", paste(ids, collapse = ",")))
n_dag <- 0; n_ok <- 0; n_verlies <- 0; mm_verlies <- 0
n_a <- n_a_ok <- n_b <- n_b_ok <- 0
cor_lag <- matrix(NA_real_, length(ids), 3, dimnames = list(NULL, c("-1 dag", "0", "+1 dag")))
for (s in seq_along(ids)) {
  id <- ids[s]
  naam <- if (id > 2e5) sprintf("id%06d", id) else sprintf("id%03d", id)
  if (!naam %in% names(radar)) next
  d <- dagw[dagw$station_id == id, ]
  label <- as.POSIXct(d$datetime, tz = "GMT", format = "%Y-%m-%d %H:%M")
  eind <- as.integer(difftime(label, t0, units = "hours")) + 1     # rij van het uur dat eindigt op het label
  r <- radar[[naam]]
  radarsom <- function(verschuiving) vapply(eind + verschuiving, function(e)
    if (e - 23 >= 1 && e <= length(r)) sum(r[(e - 23):e]) else NA_real_, numeric(1))
  rs <- radarsom(0)
  h <- matrix(uurw$value[uurw$station_id == id], nrow = 24)      # 24 uren per dag, in volgorde
  dw <- d$value
  bruikbaar <- dw >= 0 & !is.na(rs) & rs > 0 & colSums(h < 0) == 0
  n_dag <- n_dag + sum(bruikbaar)
  n_ok <- n_ok + sum(abs(colSums(h[, bruikbaar, drop = FALSE]) - dw[bruikbaar]) <= 12)
  # controle 5 (2026-10-29)
  ok_e <- eind - 23 >= 1 & eind <= length(r)
  R <- matrix(NA_real_, 24, length(eind))
  R[, ok_e] <- vapply(eind[ok_e], function(e) r[(e - 23):e], numeric(24))   # radar per venster, uur x dag
  na_r <- ifelse(ok_e, colSums(is.na(R)), NA)
  a <- dw == -999
  n_a <- n_a + sum(a); n_a_ok <- n_a_ok + sum(colSums(h[, a, drop = FALSE] == -999) == 24)
  b <- dw >= 0 & !is.na(na_r) & na_r >= 1 & na_r <= 3
  if (any(b)) {
    hb <- h[, b, drop = FALSE]; Rb <- R[, b, drop = FALSE]
    som <- colSums(hb * !is.na(Rb))
    goed <- colSums((hb == -999) == is.na(Rb)) == 24 &
            (abs(som - dw[b]) <= 12 | (colSums(Rb, na.rm = TRUE) == 0 & som == 0))
    n_b <- n_b + sum(b); n_b_ok <- n_b_ok + sum(goed)
  }
  verlies <- dw > 0 & !is.na(rs) & rs == 0
  n_verlies <- n_verlies + sum(verlies); mm_verlies <- mm_verlies + sum(dw[verlies]) / 10
  for (j in 1:3) {
    x <- radarsom(c(-24, 0, 24)[j]); ok <- dw >= 0 & !is.na(x)
    # if (sum(ok) > 50 && sd(x[ok]) > 0 && sd(dw[ok]) > 0) cor_lag[s, j] <- cor(dw[ok], x[ok])
    # 2026-11-16: bij een korte periode (--periode van 1-2 maanden) minder dagen nodig: > 50 of > de helft van de dagen
    if (sum(ok) > min(50, n_dagen %/% 2) && sd(x[ok]) > 0 && sd(dw[ok]) > 0) cor_lag[s, j] <- cor(dw[ok], x[ok])
  }
}
meld(n_ok == n_dag, sprintf("dagsom = dagwaarde (op afronding na) op %d van %d bruikbare dagen", n_ok, n_dag))
med <- apply(cor_lag, 2, median, na.rm = TRUE)
# 2026-11-16: isTRUE (was: which.max(med) == 2); which.max is leeg als alle correlaties NA zijn
meld(isTRUE(which.max(med) == 2), sprintf("tijdverschuiving: mediaan correlatie dagwaarde-radar  -1 dag %.2f | 0 %.2f | +1 dag %.2f",
                                  med[1], med[2], med[3]))
info(sprintf("dagen met dagwaarde > 0 maar radarsom 0 (uurwaarden worden 0): %d dagen, samen %.0f mm over alle stations",
             n_verlies, mm_verlies))
cat("5. Ontbrekende dagwaarde en 1-3 ontbrekende radaruren (2026-10-29)\n")
meld(n_a_ok == n_a, sprintf("dagwaarde -999: alle 24 uren -999 in %d van %d vensters", n_a_ok, n_a))
meld(n_b_ok == n_b, sprintf("1-3 radaruren ontbreken: die uren -999, som overige = dagwaarde in %d van %d vensters", n_b_ok, n_b))

dbDisconnect(uur); dbDisconnect(dag)
cat(if (geslaagd) "\nALLE CONTROLES GESLAAGD\n" else "\nEEN OF MEER CONTROLES MISLUKT\n")
quit(status = if (geslaagd) 0 else 1)
