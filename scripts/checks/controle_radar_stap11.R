# Controle van stap 11 (radar_uurwaarden_boven_dagstations2.R) voor een jaar.
#
# Gebruik (vanuit de hoofdmap van de repo):
#   pixi run Rscript scripts/checks/controle_radar_stap11.R <jaar> <werkmap>
#
# Controles (FOUT = exit 1):
#   1. opbouw: aantal uren = tijdas van het jaar; aantal kolommen = aantal stations in dagstations_met_kolomnrs_hires.csv
#   2. kolomnamen = sprintf("id%03d", id) uit de stationslijst, in dezelfde volgorde
#   3. steekproef van 8 stations: de kolom is gelijk aan kolom 'kolomnummer' van <jaar>_data_01h.dat
# Alleen lezen; schrijft niets.

a <- commandArgs(TRUE)
if (length(a) < 2) stop("gebruik: <jaar> <werkmap>")
jaar <- as.integer(a[1]); map <- a[2]
geslaagd <- TRUE
meld <- function(ok, tekst) {
  cat(if (ok) "  OK   " else "  FOUT ", tekst, "\n", sep = "")
  if (!ok) geslaagd <<- FALSE
}

st <- read.csv(file.path(map, "dagstations_met_kolomnrs_hires.csv"))
uit <- read.csv(file.path(map, sprintf("%d_data_01h_dagstations.dat", jaar)), check.names = FALSE)
uren <- length(readLines(file.path(map, sprintf("%d_datetimes.dat", jaar)))) - 1

meld(nrow(uit) == uren && ncol(uit) == nrow(st),
     sprintf("opbouw: %d uren x %d kolommen (verwacht %d x %d)", nrow(uit), ncol(uit), uren, nrow(st)))
meld(identical(names(uit), sprintf("id%03d", st$id)),
     sprintf("kolomnamen = stationslijst (eerste %s, laatste %s)", names(uit)[1], names(uit)[ncol(uit)]))

set.seed(jaar)
k <- sort(sample(nrow(st), 8))
con <- file(file.path(map, sprintf("%d_data_01h.dat", jaar)), "r")
jaar_m <- NULL
repeat {
  regels <- readLines(con, n = 500)
  if (length(regels) == 0) break
  delen <- strsplit(regels, ",", fixed = TRUE)
  jaar_m <- rbind(jaar_m, do.call(rbind, lapply(delen, function(v) suppressWarnings(as.integer(v[st$kolomnummer[k]])))))
}
close(con)
gelijk <- vapply(seq_along(k), function(i) identical(as.integer(uit[[k[i]]]), jaar_m[, i]), logical(1))
meld(all(gelijk), sprintf("steekproef %d stations: kolom = kolom 'kolomnummer' van het jaarbestand (%d van %d)",
                          length(k), sum(gelijk), length(k)))
cat(sprintf("  info gemiddelde radarsom boven de stations: %.0f mm; NA-waarden: %d\n",
            sum(uit, na.rm = TRUE) / ncol(uit) / 100, sum(is.na(uit))))

cat(if (geslaagd) "\nALLE CONTROLES GESLAAGD\n" else "\nEEN OF MEER CONTROLES MISLUKT\n")
quit(status = if (geslaagd) 0 else 1)
