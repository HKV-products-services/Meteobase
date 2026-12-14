# Controle van stap 1 (read_project_radardata_hires.R / _snel.R) voor een jaar.
#
# Gebruik (vanuit de hoofdmap van de repo):
#   pixi run Rscript scripts/checks/controle_radar_stap1.R <jaar> <map met uitvoer> [<map met tweede uitvoer>] [--maanden=1,2,3]
#   (2013-2018: maand 1-12; 2019: alleen januari; met --maanden alleen die maanden)
#   De radar wordt gelezen via de koppeling <map>/radar (zoals het inleesscript); bestaat die niet: D:/KNMI/radar.
#
# Controles:
#   1. (optioneel) twee uitvoermappen zijn byte voor byte gelijk (bijv. origineel tegen snelle variant)
#   2. opbouw: uren per maand, 50 752 kolommen, doorlopende tijdas, volledig lege regels (-999) precies
#      op de uren zonder radarbestand
#   3. juistheid: onafhankelijke herberekening (sf + eigen bilineaire interpolatie, zonder raster) op een
#      steekproef van uren; vergelijking na afkappen tot geheel getal, zoals het script (as.integer)
#   4. aannemelijkheid: radarcel van De Bilt tegen AWS 6260 (3-uurssommen) uit de nieuwe uur-db
#
# Alleen lezen; schrijft niets.

suppressPackageStartupMessages({
  library(hdf5r)
  library(sf)
  library(RSQLite)
})

args <- commandArgs(trailingOnly = TRUE)
# 2026-11-09: optie --maanden=..., zodat ook één of enkele maanden te controleren zijn (notebook per maand)
optie_maanden <- grep("^--maanden=", args, value = TRUE)
args <- setdiff(args, optie_maanden)
if (length(args) < 2) stop("gebruik: <jaar> <map> [<map2>] [--maanden=1,2,3]")
jaar <- as.integer(args[1])
map <- args[2]
map2 <- if (length(args) >= 3) args[3] else NA
# maanden <- if (jaar == 2019) 1 else 1:12   # 2019: alleen januari (jaargrens 2018), zoals stap 1 en 2
maanden <- if (length(optie_maanden) > 0) {
  sort(as.integer(strsplit(sub("^--maanden=", "", optie_maanden[1]), ",", fixed = TRUE)[[1]]))
} else if (jaar == 2019) 1 else 1:12   # 2019: alleen januari (jaargrens 2018), zoals stap 1 en 2
stopifnot(!anyNA(maanden), all(maanden %in% 1:12))

zoek_repo <- function(pad = getwd()) {
  repeat {
    if (file.exists(file.path(pad, "pixi.toml")) && dir.exists(file.path(pad, "scripts"))) return(pad)
    ouder <- dirname(pad)
    if (ouder == pad) stop("hoofdmap van de repo niet gevonden")
    pad <- ouder
  }
}
REPO <- zoek_repo()
# 2026-11-09: de radar via de koppeling in de werkmap (dezelfde bron als het inleesscript), niet een vaste map
# RADAR <- "D:/KNMI/radar"
RADAR <- if (dir.exists(file.path(map, "radar"))) file.path(map, "radar") else "D:/KNMI/radar"
geslaagd <- TRUE
meld <- function(ok, tekst) {
  cat(if (ok) "  OK   " else "  FOUT ", tekst, "\n", sep = "")
  if (!ok) geslaagd <<- FALSE
}

data_bestand <- function(m, pad = map) file.path(pad, sprintf("%d_data_03h_%d.dat", jaar, m))
tijd_bestand <- function(m, pad = map) file.path(pad, sprintf("%d_datetimes_%d.dat", jaar, m))
uren_in_maand <- function(m) {
  begin <- as.POSIXct(sprintf("%d-%02d-01", jaar, m), tz = "GMT")
  eind <- seq(begin, by = "month", length.out = 2)[2]
  as.integer(difftime(eind, begin, units = "hours"))
}

# ---- 1. twee uitvoermappen gelijk ----
if (!is.na(map2)) {
  cat("1. Vergelijking", map, "<->", map2, "\n")
  for (m in maanden) {
    for (f in c(data_bestand, tijd_bestand)) {
      a <- f(m); b <- f(m, map2)
      gelijk <- file.exists(a) && file.exists(b) && file.size(a) == file.size(b) &&
        identical(unname(tools::md5sum(a)), unname(tools::md5sum(b)))
      meld(gelijk, sprintf("%s identiek", basename(a)))
    }
  }
}

# ---- 2. opbouw ----
cat("2. Opbouw\n")
cells_tabel <- read.table(file.path(REPO, "locaties", "cells_hires_RD_all.dat"), header = TRUE)
land <- cells_tabel[cells_tabel$land == 1, ]
alle_tijden <- character(0)
leeg_uren <- character(0)
for (m in maanden) {
  tijden <- read.table(tijd_bestand(m), sep = ",", header = TRUE)$datetimes
  regels <- readLines(data_bestand(m))
  kolommen <- unique(lengths(strsplit(regels, ",", fixed = TRUE)))
  volledig_leeg <- regels == paste(rep("-999", nrow(land)), collapse = ",")
  # 2026-11-09: bij een beschadigd bestand (bijv. twee runs tegelijk) zijn er honderden verschillende kolomaantallen;
  # die niet allemaal tonen
  meld(length(regels) == uren_in_maand(m) && length(tijden) == length(regels) &&
         identical(kolommen, nrow(land)),
       sprintf("maand %2d: %d regels, %d tijden, kolommen %s", m, length(regels), length(tijden),
               if (length(kolommen) <= 3) paste(kolommen, collapse = "/")
               else sprintf("%s/... (%d verschillende aantallen: bestand beschadigd)", paste(kolommen[1:3], collapse = "/"),
                            length(kolommen))))
  alle_tijden <- c(alle_tijden, tijden)
  leeg_uren <- c(leeg_uren, tijden[volledig_leeg])
}
t <- as.POSIXct(alle_tijden, tz = "GMT")
# 2026-11-09: tijdas per maand toetsen (met --maanden hoeven de maanden niet aaneen te sluiten)
# eerste <- as.POSIXct(sprintf("%d-%02d-01", jaar, min(maanden)), tz = "GMT")
# laatste <- seq(as.POSIXct(sprintf("%d-%02d-01", jaar, max(maanden)), tz = "GMT"), by = "month", length.out = 2)[2] - 3600
# meld(all(diff(as.numeric(t)) == 3600) && t[1] == eerste && t[length(t)] == laatste,
#      sprintf("tijdas doorlopend per uur, %s t/m %s", format(t[1]), format(t[length(t)])))
verwacht <- do.call(c, lapply(maanden, function(m) {
  begin <- as.POSIXct(sprintf("%d-%02d-01", jaar, m), tz = "GMT")
  seq(begin, by = "hour", length.out = uren_in_maand(m))
}))
meld(length(t) == length(verwacht) && all(t == verwacht),
     sprintf("tijdas doorlopend per uur binnen elke maand (%s), %s t/m %s", paste(maanden, collapse = ","),
             format(t[1]), format(t[length(t)])))
bestaat <- file.exists(file.path(RADAR, format(t, "%Y"), format(t, "%m"),
                                 sprintf("RAD_NL25_RAC_03H_%s.h5", format(t, "%Y%m%d%H%M"))))
ontbrekend <- format(t[!bestaat], "%Y-%m-%d %H:%M:%S")
meld(setequal(ontbrekend, leeg_uren),
     sprintf("volledig lege regels (%d) = uren zonder radarbestand (%d)", length(leeg_uren), length(ontbrekend)))
if (length(ontbrekend) > 0) cat("       dagen zonder radar:", paste(unique(substr(ontbrekend, 1, 10)), collapse = ", "), "\n")

# ---- 3. onafhankelijke herberekening ----
cat("3. Onafhankelijke herberekening (sf + eigen bilineaire interpolatie)\n")
proj4_rd <- "+proj=sterea +lat_0=52.15616055555555 +lon_0=5.38763888888889 +k=0.9999079 +x_0=155000 +y_0=463000 +ellps=bessel +units=m +no_defs"
proj4_rad_m <- "+proj=stere +x_0=0 +y_0=0 +lat_0=90 +lon_0=0 +lat_ts=60 +a=6378137 +b=6356752 +units=m"
# Middens van de RD-cellen: het rooster zelf is gedefinieerd door raster::projectRaster (zelfde instellingen als het
# script). De afgeronde hoeken in cells_hires_RD_all.dat (rdx/rdy, op 1 m) wijken tot 0,4 m af; bij steile gradienten
# (clutter, buien) geeft dat tot 0,2 mm verschil en is dan geen goede toets. Onafhankelijk blijven: de omrekening
# (sf in plaats van rgdal) en de bilineaire interpolatie (eigen code in plaats van raster).
suppressPackageStartupMessages(library(raster))
xs <- 0 + seq(700) - 1; ys <- -3650 - seq(765) + 1
leeg <- raster(matrix(0L, 765, 700)); extent(leeg) <- c(min(xs), max(xs) + 1, min(ys) - 1, max(ys))
crs(leeg) <- "+proj=stere +x_0=0 +y_0=0 +lat_0=90 +lon_0=0 +lat_ts=60 +a=6378137 +b=6356752 +units=km"
rooster <- suppressWarnings(projectRaster(leeg, res = 1000, crs = paste(proj4_rd, "+<>")))
midden <- xyFromCell(rooster, cellFromRowCol(rooster, (land$cellnr - 1) %% nrow(rooster) + 1, (land$cellnr - 1) %/% nrow(rooster) + 1))
meld(max(abs(midden - cbind(land$rdx + 500, land$rdy + 500))) < 1, "rooster past op het celbestand (< 1 m)")
xy <- sf::sf_project(proj4_rd, proj4_rad_m, midden) / 1000       # radarcoordinaten in km
fc <- xy[, 1] + 0.5                                              # kolom (1-gebaseerd, pixelmidden op c - 0.5)
fr <- (-3650 - xy[, 2]) + 0.5                                    # rij
c0 <- floor(fc); r0 <- floor(fr); dc <- fc - c0; dr <- fr - r0
binnen <- c0 >= 1 & c0 < 700 & r0 >= 1 & r0 < 765

set.seed(2014)
steekproef <- sort(sample(which(bestaat), min(36, sum(bestaat))))
n_vergeleken <- 0; n_gelijk <- 0; max_verschil <- 0
for (i in steekproef) {
  f <- H5File$new(file.path(RADAR, format(t[i], "%Y"), format(t[i], "%m"),
                            sprintf("RAD_NL25_RAC_03H_%s.h5", format(t[i], "%Y%m%d%H%M"))), mode = "r")
  beeld <- t(f[["image1/image_data"]][, ])                       # 765 rijen x 700 kolommen
  f$close_all()
  beeld[beeld == 65535] <- NA
  v00 <- beeld[cbind(r0, c0)]; v01 <- beeld[cbind(r0, c0 + 1)]
  v10 <- beeld[cbind(r0 + 1, c0)]; v11 <- beeld[cbind(r0 + 1, c0 + 1)]
  ok <- binnen & !is.na(v00) & !is.na(v01) & !is.na(v10) & !is.na(v11)
  waarde <- (1 - dr) * ((1 - dc) * v00 + dc * v01) + dr * ((1 - dc) * v10 + dc * v11)
  m <- as.integer(format(t[i], "%m"))
  regel <- i - sum(t < as.POSIXct(sprintf("%d-%02d-01", jaar, m), tz = "GMT"))
  uitvoer <- as.integer(strsplit(readLines(data_bestand(m), n = regel)[regel], ",", fixed = TRUE)[[1]])
  verschil <- abs(as.integer(waarde[ok]) - uitvoer[ok])
  n_vergeleken <- n_vergeleken + sum(ok)
  n_gelijk <- n_gelijk + sum(verschil == 0)
  max_verschil <- max(max_verschil, verschil)
}
# 2026-11-09: isTRUE, zodat een beschadigd bestand (NA's) een FOUT geeft in plaats van een R-fout
# meld(n_gelijk / n_vergeleken > 0.999 && max_verschil <= 1,  # 1 = afkappen van bijna-gehele getallen
meld(isTRUE(n_vergeleken > 0 && n_gelijk / n_vergeleken > 0.999 && max_verschil <= 1),  # 1 = afkappen van bijna-gehele getallen
     sprintf("%d uren, %d cellen: %.4f%% gelijk na afkappen, max verschil %d (0,01 mm)",
             length(steekproef), n_vergeleken, 100 * n_gelijk / n_vergeleken, max_verschil))

# ---- 4. aannemelijkheid: De Bilt ----
cat("4. Radar De Bilt tegen AWS 6260 (3-uurssommen)\n")
kolom_bilt <- which(land$cellnr == 307578)                       # cel van De Bilt (stations-tabel)
radar_bilt <- unlist(lapply(maanden, function(m) {
  v <- sapply(strsplit(readLines(data_bestand(m)), ",", fixed = TRUE), `[`, kolom_bilt)
  as.integer(v)
}))
radar_bilt[radar_bilt == -999] <- NA
con <- dbConnect(SQLite(), file.path(REPO, "output", "stations", "2013-2018_uurwaarden.db"), flags = SQLITE_RO)
aws <- dbGetQuery(con, sprintf("SELECT datetime, value FROM neerslag WHERE station_id = 6260 AND datetime BETWEEN '%d-01-01' AND '%d-01-01 00:00'", jaar - 1, jaar + 1))
dbDisconnect(con)
aws$value[aws$value == -999] <- NA
aws$value[aws$value == -1] <- 0.25   # spoor = 0,025 mm (0,1 mm-eenheden), zoals kriging_hires.R r.243
uur <- setNames(aws$value, aws$datetime)
sleutel <- function(dt) format(dt, "%Y-%m-%d %H:%M")
aws3 <- uur[sleutel(t)] + uur[sleutel(t - 3600)] + uur[sleutel(t - 7200)]   # 0,1 mm
ok <- !is.na(aws3) & !is.na(radar_bilt) & (aws3 > 0 | radar_bilt > 0)
r <- cor(aws3[ok] / 10, radar_bilt[ok] / 100)
cat(sprintf("       %d uren; correlatie %.3f; som AWS %.0f mm, som radar %.0f mm (alleen 3-uurssommen, overlappend)\n",
            sum(ok), r, sum(aws3[ok]) / 10, sum(radar_bilt[ok]) / 100))
# Te weinig natte uren (bv. 2019: alleen 1 januari heeft radar) geeft geen zinvolle correlatie: dan overslaan.
if (sum(ok) < 100) {
  cat("  --   overgeslagen: minder dan 100 natte 3-uurssommen, correlatie niet zinvol\n")
} else {
  # 2026-11-09: isTRUE (zie hierboven)
  # meld(r > 0.7, "correlatie radar-AWS De Bilt > 0,7")
  meld(isTRUE(r > 0.7), "correlatie radar-AWS De Bilt > 0,7")
}

cat(if (geslaagd) "\nALLE CONTROLES GESLAAGD\n" else "\nEEN OF MEER CONTROLES MISLUKT\n")
quit(status = if (geslaagd) 0 else 1)
