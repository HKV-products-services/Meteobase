# Controle van stap 15 (kriging_hires.R, of kriging_hires_snel.R) voor een maand of een deel daarvan.
#
# Gebruik (vanuit de hoofdmap van de repo):
#   pixi run Rscript scripts/checks/controle_kriging_stap15.R <jaar> <maand> <werkmap> [<eerste dag> <laatste dag>]
#   Zonder dagen: de hele maand. Tijdens een lopende run alleen afgeronde dagen opgeven: dag d is af als het uur
#   (d+1) 00:00 in het sessielog staat (dat is laag 24 van dag d).
#
# Invoer, alles in <werkmap> (de map waarin de kriging draaide):
#   output/<jaar>/NDB2_<JJJJMMDD>.nc                    uitvoer per dag (netcdf.R: x 282, y 345, time 24; laag h =
#                                                       uur h van de dag, laag 24 = 00:00 van de volgende dag)
#   output/kriging_session_for_year_<jaar>_<maand>.log  statuscode per gekrigd uur
#   newmaskm.dat                                        NL-masker (282 x 345, NA = buiten), zoals kriging_hires.R
#   alleen voor de info-onderdelen (ontbreken ze, dan worden die overgeslagen):
#   cells_hires_RD_all.dat, stations/<jaar>_uurwaarden.db, radar/<jaar>_data_01h_<maand>.dat en _datetimes_
#
# Controles (FOUT = de controle mislukt, exit 1):
#   1. bestanden: per dag NDB2_<JJJJMMDD>.nc aanwezig
#   2. opbouw zoals createEmptyNetCDF (netcdf.R): alleen de variabele Precipitation, dimensies (x, y, time) met
#      282 x 345 x 24, x = 10 725 + 1 000 k, y = 291 793 + 1 000 k, time = datum + 1..24 uur, eenheid
#      "1e-2 kg m-2", missval -999, integer
#   3. lagen gevuld: geen laag die nog helemaal de beginwaarde -999 heeft. Uitzondering: laag 24 van de laatste dag
#      van de maand mag leeg zijn zolang 00:00 van de volgende maand nog niet in het sessielog staat
#   4. NL-masker en randstrook (aangepast 2026-10-22, #138): binnen het NL-masker geen -999 of NA; buiten de landcellen
#      (cells_hires_RD_all.dat, land == 1) alles -999; de randstrook in DE/BE (landcellen buiten het masker) per uur
#      helemaal gevuld (kriging_hires.R zonder masker, vanaf 2026-10-22) of helemaal -999 (oude uitvoer met masker),
#      niet deels. Het masker wordt omgezet zoals writeToNetCDF de kaart omzet (y gespiegeld). Zonder cellenbestand:
#      buiten het masker alles -999 (de oude controle)
#   5. geen negatieve waarden (anders dan de vulwaarde -999)
#   6. sessielog: elk uur van de periode staat er precies één keer in, met een statuscode 0-255 (zelfde
#      uitzondering als bij 3)
# Ter informatie (geen FOUT):
#   7. verdeling van de statuscodes, met de betekenis van de bits (kriging_hires.R r.68-79)
#   8. per dag: landelijk gemiddelde en maximum van de dagsom en het hoogste uur (mm), binnen het masker
#   9. ligging: hoe een cel uit het 804 x 748-raster (cellnr, kolomsgewijs, 804 rijen) op de NetCDF-matrix valt,
#      langs twee wegen (de sp-route van kriging_hires.R + writeToNetCDF, en de RD-coordinaten); daarna per uur de
#      kaartwaarde in de cel van elk uurstation (AWS, id 6000-6999) tegen de stationswaarde uit de uur-db
#      (0,1 mm; -1 = spoor, net als in kriging_hires.R als 0,025 mm), ook voor gespiegelde kaarten. Omdat de
#      celcoordinaten linkeronderhoeken zijn en de kriging die als voorspelpunt gebruikt, ook in het voorspelpunt
#      dat het dichtst bij het station ligt (daar is KED met nugget 0 bijna exact)
#  10. orientatie tegen de radar: voor de natste uren de ruimtelijke correlatie tussen de NetCDF-laag en het
#      (ongecorrigeerde) radarveld van dat uur, voor de juiste en de gespiegelde/gedraaide kaart
#  11. bekend artefact #129 (2014-06-09 06:00, kunstmatige landelijke bui in de radar): kaart, radar en stations in
#      de uren rond dat tijdstip. Alleen noteren, niets corrigeren.
#  12. dagstations (2026-10-16): per dagwaarde de som van de kaart over de 24 uren van het meetvenster in de cel van
#      het station (stations.cellnrs) tegen de dagwaarde uit de dag-db. Venster = de 24 uren t/m de tijdstempel van
#      de dagwaarde (NL: D-1 09:00 t/m D 08:00, label D 08:00; DE: label D+1 06:00), alleen vensters die helemaal in
#      de periode vallen. Handregenmeters NL (id < 6000) en DE-dagstations (id >= 200000). Ter vergelijking ook de som
#      van hun uurwaarden in de uur-db (na het neerschalen): is die 0 bij een dagwaarde > 0, dan is het #130. Geen
#      onafhankelijke toets: deze waarden zitten (als uurwaarden) zelf in de kriging. Dag-db: <werkmap>/stations/
#      *_dagwaarden.db, anders output/stations/*_dagwaarden.db vanaf de map waarin het script draait.
# Alleen lezen; schrijft niets.

suppressPackageStartupMessages({
  library(ncdf4)
  library(RSQLite)
  library(sp)
})

args <- commandArgs(trailingOnly = TRUE)
if (!length(args) %in% c(3, 5)) stop("gebruik: <jaar> <maand> <werkmap> [<eerste dag> <laatste dag>]")
jaar <- as.integer(args[1])
maand <- as.integer(args[2])
map <- args[3]
if (is.na(jaar) || is.na(maand) || maand < 1 || maand > 12) stop("ongeldig jaar of ongeldige maand")
if (!dir.exists(map)) stop("werkmap bestaat niet: ", map)

eerste_maanddag <- as.Date(sprintf("%d-%02d-01", jaar, maand))
volgende_maand <- seq(eerste_maanddag, by = "month", length.out = 2)[2]
n_dagen_maand <- as.integer(volgende_maand - eerste_maanddag)
if (length(args) == 5) {
  dag_van <- as.integer(args[4])
  dag_tot <- as.integer(args[5])
} else {
  dag_van <- 1L
  dag_tot <- n_dagen_maand
}
if (is.na(dag_van) || is.na(dag_tot) || dag_van < 1 || dag_tot > n_dagen_maand || dag_van > dag_tot) {
  stop("ongeldige dagen: ", dag_van, "-", dag_tot)
}
dagen <- eerste_maanddag + (dag_van:dag_tot) - 1L
n_dagen <- length(dagen)

nx <- 282L
ny <- 345L
n_lagen <- 24L
vul <- -999
x_verwacht <- seq(from = 10725, by = 1000, length.out = nx)
y_verwacht <- seq(from = 291793, by = 1000, length.out = ny)

label <- function(t) format(t, "%Y-%m-%d %H:%M", tz = "GMT")
begin <- as.POSIXct(dagen[1], tz = "GMT")
uren <- begin + 3600 * seq_len(n_lagen * n_dagen)    # uur k = dag ceiling(k/24), laag ((k-1) %% 24) + 1
uur_labels <- label(uren)
n_uren <- length(uren)
# laag 24 van de laatste maanddag (00:00 van de volgende maand) mag nog ontbreken:
uitzondering <- if (dag_tot == n_dagen_maand) label(as.POSIXct(volgende_maand, tz = "GMT")) else character(0)

geslaagd <- TRUE
meld <- function(ok, tekst) {
  cat(if (ok) "  OK   " else "  FOUT ", tekst, "\n", sep = "")
  if (!ok) geslaagd <<- FALSE
}
info <- function(tekst) cat("  info ", tekst, "\n", sep = "")
lijst <- function(x, n = 8) {
  if (length(x) == 0) return("-")
  paste0(paste(head(x, n), collapse = ", "), if (length(x) > n) sprintf(" ... (%d in totaal)", length(x)) else "")
}

t0 <- Sys.time()
cat(sprintf("Controle kriging %d-%02d, dagen %d-%d (%d uren, %s t/m %s), werkmap %s\n",
            jaar, maand, dag_van, dag_tot, n_uren, uur_labels[1], uur_labels[n_uren], map))

# ---- sessielog ----
log_pad <- file.path(map, "output", sprintf("kriging_session_for_year_%d_%d.log", jaar, maand))
if (!file.exists(log_pad)) stop("sessielog ontbreekt: ", log_pad)
regels <- readLines(log_pad, warn = FALSE)
regels <- regels[nzchar(regels) & !startsWith(regels, "#") & regels != "timestamp,statuscode"]
delen <- strsplit(regels, ",", fixed = TRUE)
log_tijd <- vapply(delen, function(x) x[1], "")
log_code <- suppressWarnings(vapply(delen, function(x) if (length(x) == 2) as.integer(x[2]) else NA_integer_, 1L))
in_periode <- log_tijd %in% uur_labels
in_log <- uur_labels %in% log_tijd
code_per_uur <- log_code[match(uur_labels, log_tijd)]

# ---- masker, in de orientatie van de NetCDF (writeToNetCDF: out <- data[, dim(data)[2]:1]) ----
masker_pad <- file.path(map, "newmaskm.dat")
if (!file.exists(masker_pad)) stop("masker ontbreekt: ", masker_pad)
masker <- as.matrix(read.table(masker_pad, sep = ",", header = FALSE))
if (!identical(dim(masker), c(nx, ny))) stop("masker heeft ", paste(dim(masker), collapse = " x "), ", verwacht 282 x 345")
binnen <- !is.na(masker)[, ny:1]
n_binnen <- sum(binnen)

# ---- ligging van de landcellen op de NetCDF-matrix (nodig voor 9 en 10) ----
cellen_pad <- file.path(map, "cells_hires_RD_all.dat")
db_pad <- file.path(map, "stations", sprintf("%d_uurwaarden.db", jaar))
radar_pad <- file.path(map, "radar", sprintf("%d_data_01h_%d.dat", jaar, maand))
dt_pad <- file.path(map, "radar", sprintf("%d_datetimes_%d.dat", jaar, maand))
heeft_cellen <- file.exists(cellen_pad)
ligging_vastgesteld <- FALSE
if (heeft_cellen) {
  cellen <- read.table(cellen_pad, header = TRUE)
  cellen <- subset(cellen, land == 1)
  # weg 1: zoals kriging_hires.R r.88-100 (SpatialPixels uit de landcellen) en de matrix die as.matrix() daarvan
  # maakt, omgezet zoals writeToNetCDF; de waarde in de matrix is het volgnummer van de landcel
  pt <- data.frame(x = cellen$rdx / 1e3, y = cellen$rdy / 1e3, volgnr = seq_len(nrow(cellen)))
  sp::coordinates(pt) <- ~x + y
  suppressWarnings(sp::gridded(pt) <- TRUE)
  m <- as.matrix(pt)
  sp_vorm <- dim(m)
  m_nc <- m[, ncol(m):1]
  pos <- which(!is.na(m_nc), arr.ind = TRUE)
  sp_i <- sp_j <- rep(NA_integer_, nrow(cellen))
  sp_i[m_nc[pos]] <- pos[, 1]
  sp_j[m_nc[pos]] <- pos[, 2]
  rm(pt, m, m_nc, pos)
  # weg 2: RD-coordinaat van de cel tegen de x- en y-waarden van de NetCDF
  cel_i <- (cellen$rdx - x_verwacht[1]) / 1000 + 1
  cel_j <- (cellen$rdy - y_verwacht[1]) / 1000 + 1
  ligging_vastgesteld <- identical(sp_vorm, c(nx, ny)) && all(cel_i == round(cel_i)) && all(cel_j == round(cel_j)) &&
    all(cel_i >= 1 & cel_i <= nx & cel_j >= 1 & cel_j <= ny) && identical(as.integer(cel_i), sp_i) &&
    identical(as.integer(cel_j), sp_j)
  cel_i <- as.integer(cel_i)
  cel_j <- as.integer(cel_j)
}

# ---- gebied voor controle 4: landcellen (raster van de kriging) en de randstrook buiten het NL-masker ----
land_m <- NULL
if (heeft_cellen && ligging_vastgesteld) {
  land_m <- matrix(FALSE, nx, ny)
  land_m[cbind(cel_i, cel_j)] <- TRUE
}
buiten_land <- if (is.null(land_m)) !binnen else !land_m
strook <- if (is.null(land_m)) matrix(FALSE, nx, ny) else land_m & !binnen
n_strook <- sum(strook)

# ---- AWS-stations (nodig voor 9 en 11) ----
heeft_stations <- heeft_cellen && ligging_vastgesteld && file.exists(db_pad)
if (heeft_stations) {
  con <- dbConnect(SQLite(), db_pad, flags = SQLITE_RO)
  st <- dbGetQuery(con, "SELECT id, rdx, rdy, cellnrs FROM stations WHERE id BETWEEN 6000 AND 6999 ORDER BY id")
  w <- dbGetQuery(con, sprintf("SELECT station_id, datetime, value FROM neerslag
                                WHERE station_id BETWEEN 6000 AND 6999 AND datetime >= '%s' AND datetime <= '%s'",
                               uur_labels[1], uur_labels[n_uren]))
  dbDisconnect(con)
  k <- match(st$cellnrs, cellen$cellnr)
  st_niet_op_land <- st$id[is.na(k)]
  st <- st[!is.na(k), ]
  k <- k[!is.na(k)]
  st$i <- cel_i[k]
  st$j <- cel_j[k]
  st$dx <- st$rdx - cellen$rdx[k]
  st$dy <- st$rdy - cellen$rdy[k]
  st_waarde <- matrix(NA_real_, nrow(st), n_uren)
  r <- match(w$station_id, st$id)
  kol <- match(w$datetime, uur_labels)
  ok <- !is.na(r) & !is.na(kol) & w$value >= -1
  st_waarde[cbind(r[ok], kol[ok])] <- ifelse(w$value[ok] == -1, 0.025, w$value[ok] / 10)   # mm
  rm(w)
  # De rdx/rdy van de cellen (en de x/y van de NetCDF) zijn linkeronderhoeken; de kriging
  # gebruikt ze ongewijzigd als voorspelpunt (kriging_hires.R r.88). De waarde van cel (i, j) is dus de schatting op
  # zijn linkeronderhoek. Daarom naast de cel uit stations.cellnrs (de cel waarin het station ligt) ook het
  # dichtstbijzijnde voorspelpunt (afronden): daar is KED met nugget 0 (bijna) exact.
  st$i_punt <- as.integer(round((st$rdx - x_verwacht[1]) / 1000) + 1)
  st$j_punt <- as.integer(round((st$rdy - y_verwacht[1]) / 1000) + 1)
  st$i_punt <- pmin(pmax(st$i_punt, 1L), nx)
  st$j_punt <- pmin(pmax(st$j_punt, 1L), ny)
  # kaartwaarde (0,01 mm) in de stationscel, voor de juiste en de gespiegelde/gedraaide kaart, en (5) in het
  # dichtstbijzijnde voorspelpunt
  varianten <- c("juist", "x gespiegeld", "y gespiegeld (= zonder omzetting writeToNetCDF)", "180 graden gedraaid",
                 "dichtstbijzijnde voorspelpunt")
  vi <- list(st$i, nx + 1L - st$i, st$i, nx + 1L - st$i, st$i_punt)
  vj <- list(st$j, st$j, ny + 1L - st$j, ny + 1L - st$j, st$j_punt)
  st_kaart <- array(NA_real_, c(nrow(st), n_uren, length(vi)))
}

# ---- dagstations (nodig voor 12) ----
dagdb_pad <- c(Sys.glob(file.path(map, "stations", "*_dagwaarden.db")), Sys.glob(file.path("output", "stations", "*_dagwaarden.db")))[1]
heeft_dag <- heeft_cellen && ligging_vastgesteld && file.exists(db_pad) && !is.na(dagdb_pad)
if (heeft_dag) {
  con <- dbConnect(SQLite(), db_pad, flags = SQLITE_RO)
  ds <- dbGetQuery(con, "SELECT id, rdx, rdy, cellnrs FROM stations WHERE id < 6000 OR id >= 200000 ORDER BY id")
  dw_uur <- dbGetQuery(con, sprintf("SELECT station_id, datetime, value FROM neerslag
                                     WHERE (station_id < 6000 OR station_id >= 200000) AND datetime >= '%s' AND datetime <= '%s'",
                                    uur_labels[1], uur_labels[n_uren]))
  dbDisconnect(con)
  con <- dbConnect(SQLite(), dagdb_pad, flags = SQLITE_RO)
  dw <- dbGetQuery(con, sprintf("SELECT station_id, datetime, value FROM neerslag WHERE datetime >= '%s' AND datetime <= '%s'",
                                uur_labels[1], uur_labels[n_uren]))
  ds_naam <- dbGetQuery(con, "SELECT id, name FROM stations")
  dbDisconnect(con)
  k <- match(ds$cellnrs, cellen$cellnr)
  ds_niet_op_land <- sum(is.na(k))
  ds <- ds[!is.na(k), ]
  k <- k[!is.na(k)]
  ds$landcel <- k                                          # kolom in het radarbestand
  ds$rij <- cellen$row[k]
  ds$kolom <- cellen$col[k]
  ds$naam <- ds_naam$name[match(ds$id, ds_naam$id)]
  ds$i <- cel_i[k]
  ds$j <- cel_j[k]
  ds_kaart <- matrix(NA_real_, nrow(ds), n_uren)            # 0,01 mm, gevuld bij het lezen van de dagbestanden
  ds_uur <- matrix(NA_real_, nrow(ds), n_uren)              # uur-db na het neerschalen, mm
  r <- match(dw_uur$station_id, ds$id)
  kol <- match(dw_uur$datetime, uur_labels)
  ok <- !is.na(r) & !is.na(kol) & dw_uur$value >= -1
  ds_uur[cbind(r[ok], kol[ok])] <- ifelse(dw_uur$value[ok] == -1, 0.025, dw_uur$value[ok] / 10)
  rm(dw_uur)
  # dagwaarden met een volledig venster (24 uren t/m de tijdstempel) binnen de periode; -999 = ontbrekend (blijft
  # erin: neerschalen.R zet dan de radar als uurwaarde)
  dw <- dw[dw$station_id %in% ds$id & (dw$value >= -1 | dw$value == -999), ]
  dw$eind <- match(dw$datetime, uur_labels)
  dw <- dw[!is.na(dw$eind) & dw$eind >= 24, ]
  dw$mm <- ifelse(dw$value == -999, NA_real_, ifelse(dw$value == -1, 0.025, dw$value / 10))
  # radar (stap 6, ongecorrigeerd, 0,01 mm) in de cel van elk dagstation, per uur van de periode
  ds_radar <- matrix(NA_real_, nrow(ds), n_uren)
  radar_pad_ok <- file.exists(radar_pad) && file.exists(dt_pad)
  if (radar_pad_ok) {
    dt_r <- substr(read.table(dt_pad, header = TRUE, sep = "\t", colClasses = "character")[[1]], 1, 16)
    rij_r <- match(uur_labels, dt_r)
    con <- file(radar_pad, "r")
    for (rr in seq_len(max(rij_r, na.rm = TRUE))) {
      regel <- readLines(con, n = 1)
      if (length(regel) == 0) break
      kk <- which(rij_r == rr)
      if (length(kk) == 1) {
        x <- suppressWarnings(as.numeric(strsplit(regel, ",", fixed = TRUE)[[1]][ds$landcel]))
        x[!is.na(x) & x < 0] <- NA
        ds_radar[, kk] <- x
      }
    }
    close(con)
  }
}

# ---- 1-5: dagbestanden ----
nc_pad <- function(d) file.path(map, "output", format(d, "%Y"), sprintf("NDB2_%s.nc", format(d, "%Y%m%d")))
opbouw_fouten <- function(nc, datum) {
  f <- character(0)
  if (!identical(names(nc$var), "Precipitation")) return(paste("variabelen:", paste(names(nc$var), collapse = ",")))
  v <- nc$var[["Precipitation"]]
  dimnamen <- vapply(v$dim, function(x) x$name, "")
  if (!identical(dimnamen, c("x", "y", "time"))) return(paste("dimensies:", paste(dimnamen, collapse = ",")))
  if (!identical(as.integer(v$size), c(nx, ny, n_lagen))) f <- c(f, paste("grootte", paste(v$size, collapse = "x")))
  if (!isTRUE(all.equal(as.numeric(v$dim[[1]]$vals), x_verwacht))) f <- c(f, "x-waarden")
  if (!isTRUE(all.equal(as.numeric(v$dim[[2]]$vals), y_verwacht))) f <- c(f, "y-waarden")
  tijd <- as.numeric(as.POSIXct(datum, tz = "GMT") + 3600 * seq_len(n_lagen))
  if (!isTRUE(all.equal(as.numeric(v$dim[[3]]$vals), tijd))) f <- c(f, "tijdstippen")
  if (!identical(v$dim[[3]]$units, "seconds since 1970-01-01 0:0:0")) f <- c(f, "tijdeenheid")
  if (!identical(v$units, "1e-2 kg m-2")) f <- c(f, paste("eenheid", v$units))
  if (!isTRUE(v$missval == vul)) f <- c(f, paste("missval", v$missval))
  if (!identical(v$prec, "int")) f <- c(f, paste("type", v$prec))
  f
}

ontbrekend <- character(0)
opbouw <- character(0)
leeg_fout <- character(0)       # laag helemaal -999 terwijl dat niet mag
leeg_toegestaan <- character(0)
gevuld <- rep(FALSE, n_uren)
n_leeg_binnen <- n_niet_leeg_buiten <- n_strook_gevuld <- n_negatief <- n_na <- rep(0, n_uren)
uur_gem <- uur_max <- n_nat1 <- rep(NA_real_, n_uren)
dag_tab <- data.frame(dag = format(dagen), lagen = 0L, gem = NA_real_, max = NA_real_, max_uur = NA_real_,
                      tijd_max = NA_character_)

cat("1-5. Dagbestanden lezen\n")
for (d in seq_len(n_dagen)) {
  pad <- nc_pad(dagen[d])
  if (!file.exists(pad)) {
    ontbrekend <- c(ontbrekend, basename(pad))
    next
  }
  nc <- nc_open(pad)
  f <- opbouw_fouten(nc, dagen[d])
  if (length(f) > 0) {
    opbouw <- c(opbouw, sprintf("%s (%s)", basename(pad), paste(f, collapse = "; ")))
    nc_close(nc)
    next
  }
  a <- ncvar_get(nc, "Precipitation", raw_datavals = TRUE)   # -999 blijft -999
  nc_close(nc)
  for (h in seq_len(n_lagen)) {
    k <- (d - 1L) * n_lagen + h
    laag <- a[, , h]
    if (all(!is.na(laag) & laag == vul)) {
      if (uur_labels[k] %in% uitzondering && !in_log[k]) {
        leeg_toegestaan <- c(leeg_toegestaan, uur_labels[k])
      } else {
        leeg_fout <- c(leeg_fout, sprintf("%s laag %d (%s%s)", basename(pad), h, uur_labels[k],
                                          if (in_log[k]) ", staat wel in het log" else ", niet in het log"))
      }
      next
    }
    gevuld[k] <- TRUE
    v <- laag[binnen]
    n_na[k] <- sum(is.na(laag))
    n_leeg_binnen[k] <- sum(is.na(v) | v == vul)
    n_niet_leeg_buiten[k] <- sum(is.na(laag[buiten_land]) | laag[buiten_land] != vul)
    n_strook_gevuld[k] <- sum(!is.na(laag[strook]) & laag[strook] != vul)
    n_negatief[k] <- sum(laag < 0 & laag != vul, na.rm = TRUE)
    goed <- !is.na(v) & v != vul
    uur_gem[k] <- mean(v[goed]) / 100
    uur_max[k] <- max(v[goed]) / 100
    n_nat1[k] <- sum(v[goed] >= 100)
    if (heeft_stations) {
      for (s in seq_along(vi)) st_kaart[, k, s] <- laag[cbind(vi[[s]], vj[[s]])]
    }
    if (heeft_dag) ds_kaart[, k] <- laag[cbind(ds$i, ds$j)]
  }
  a[a == vul | is.na(a)] <- 0
  som <- rowSums(a, dims = 2)[binnen] / 100
  ku <- (d - 1L) * n_lagen + seq_len(n_lagen)
  dag_tab$lagen[d] <- sum(gevuld[ku])
  dag_tab$gem[d] <- mean(som)
  dag_tab$max[d] <- max(som)
  if (any(gevuld[ku])) {
    hm <- which.max(replace(uur_max[ku], is.na(uur_max[ku]), -Inf))
    dag_tab$max_uur[d] <- uur_max[ku][hm]
    dag_tab$tijd_max[d] <- substr(uur_labels[ku][hm], 12, 16)
  }
  rm(a, som)
}

cat("1. Bestanden\n")
meld(length(ontbrekend) == 0, sprintf("%d van %d dagbestanden aanwezig; ontbreekt: %s",
                                      n_dagen - length(ontbrekend), n_dagen, lijst(ontbrekend)))
cat("2. Opbouw zoals netcdf.R\n")
meld(length(opbouw) == 0, sprintf("dimensies, coordinaten, tijd, eenheid, missval en type (afwijkend: %s)", lijst(opbouw, 4)))
cat("3. Lagen gevuld\n")
meld(length(leeg_fout) == 0, sprintf("geen laag die nog helemaal -999 is (gevonden: %s)", lijst(leeg_fout, 4)))
if (length(leeg_toegestaan) > 0) {
  info(sprintf("laag 24 van de laatste maanddag (%s) is leeg; dat uur staat nog niet in het log (toegestaan)",
               leeg_toegestaan))
}
cat("4. NL-masker en randstrook\n")
meld(sum(n_leeg_binnen) == 0,
     sprintf("binnen het masker (%d cellen) geen -999/NA: %d celuren in %d uren",
             n_binnen, sum(n_leeg_binnen), sum(n_leeg_binnen > 0)))
if (sum(n_leeg_binnen) > 0) info(paste("uren met -999 binnen het masker:", lijst(uur_labels[n_leeg_binnen > 0])))
meld(sum(n_niet_leeg_buiten) == 0,
     sprintf("buiten %s alles -999: afwijkend %d celuren in %d uren",
             if (is.null(land_m)) "het masker (cellenbestand ontbreekt)" else "de landcellen (land == 1)",
             sum(n_niet_leeg_buiten), sum(n_niet_leeg_buiten > 0)))
if (n_strook > 0) {
  strook_vol <- sum(gevuld & n_strook_gevuld == n_strook)
  strook_leeg <- sum(gevuld & n_strook_gevuld == 0)
  strook_deels <- sum(gevuld) - strook_vol - strook_leeg
  info(sprintf("randstrook DE/BE (%d landcellen buiten het masker, #138): helemaal gevuld in %d uren, helemaal -999 in %d uren (uitvoer met NL-masker)",
               n_strook, strook_vol, strook_leeg))
  meld(strook_deels == 0, sprintf("randstrook per uur helemaal gevuld of helemaal -999 (deels gevuld: %d uren%s)", strook_deels,
                                  if (strook_deels > 0) paste0(": ", lijst(uur_labels[gevuld & n_strook_gevuld > 0 & n_strook_gevuld < n_strook])) else ""))
}
cat("5. Negatieve waarden\n")
meld(sum(n_negatief) == 0, sprintf("geen negatieve waarden behalve -999 (gevonden: %d celuren in %d uren%s)",
                                   sum(n_negatief), sum(n_negatief > 0),
                                   if (sum(n_negatief) > 0) paste(":", lijst(uur_labels[n_negatief > 0])) else ""))
if (sum(n_na) > 0) info(sprintf("NA in de ruwe waarden: %d celuren", sum(n_na)))

# ---- 6. sessielog ----
cat("6. Sessielog\n")
tel <- table(factor(log_tijd[in_periode], levels = uur_labels))
ontbreekt_log <- setdiff(names(tel)[tel == 0], uitzondering)
dubbel_log <- names(tel)[tel > 1]
meld(length(ontbreekt_log) == 0 && length(dubbel_log) == 0,
     sprintf("elk uur van de periode precies één keer (ontbreekt: %s; dubbel: %s)", lijst(ontbreekt_log), lijst(dubbel_log)))
codes_periode <- log_code[in_periode]
meld(all(!is.na(codes_periode) & codes_periode >= 0 & codes_periode <= 255),
     sprintf("statuscodes 0-255 (ongeldig: %d)", sum(is.na(codes_periode) | codes_periode < 0 | codes_periode > 255)))
for (u in uitzondering) {
  info(sprintf("%s (laag 24 van de laatste maanddag) %s", u,
               if (u %in% log_tijd) "staat in het log" else "staat nog niet in het log (toegestaan)"))
}
info(sprintf("log: %d regels, waarvan %d in de periode; laatste regel %s", length(log_tijd), sum(in_periode),
             tail(regels, 1)))

# ---- 7. statuscodes ----
cat("7. Statuscodes (ter informatie)\n")
bits <- c("grond ontbreekt, radar regen: radar", "radar droog, grond nat: IDW", "KED geslaagd", "radar en grond > 0",
          "IDW geslaagd", "grond > 0", "radar beschikbaar", "grond beschikbaar")
codes <- sort(table(codes_periode), decreasing = TRUE)
for (cd in names(codes)) {
  b <- bitwAnd(as.integer(cd), 2L^(0:7)) > 0
  info(sprintf("code %3s: %4d uren  (%s)", cd, codes[[cd]], paste(rev(bits[b]), collapse = "; ")))
}
ked_uur <- !is.na(code_per_uur) & bitwAnd(code_per_uur, 4L) > 0

# ---- 8. per dag ----
cat("8. Per dag, binnen het masker (ter informatie)\n")
info(sprintf("cellen binnen het masker: %d (NetCDF-matrix %d x %d)", n_binnen, nx, ny))
if (heeft_cellen && ligging_vastgesteld) {
  land <- matrix(FALSE, nx, ny)
  land[cbind(cel_i, cel_j)] <- TRUE
  info(sprintf("landcellen (cells_hires_RD_all.dat, land==1): %d; binnen het masker en land: %d; masker zonder land: %d; land buiten masker: %d",
               nrow(cellen), sum(binnen & land), sum(binnen & !land), sum(land & !binnen)))
}
info("dag         lagen  gem.dagsom  max.dagsom  max.uur (mm, tijd)")
for (d in seq_len(n_dagen)) {
  info(sprintf("%s  %5d  %7.2f mm  %7.1f mm  %6.1f mm  %s", dag_tab$dag[d], dag_tab$lagen[d], dag_tab$gem[d],
               dag_tab$max[d], dag_tab$max_uur[d], dag_tab$tijd_max[d]))
}
info(sprintf("periode: gemiddelde som %.1f mm over %d gevulde uren", sum(dag_tab$gem, na.rm = TRUE), sum(gevuld)))

# ---- 9. ligging en stations ----
cat("9. Ligging en uurstations (ter informatie)\n")
if (!heeft_cellen) {
  info("overgeslagen: cells_hires_RD_all.dat ontbreekt")
} else {
  info(sprintf("sp-route (kriging_hires.R r.88-100, as.matrix, writeToNetCDF): matrix %s, kolom 1 = noord, na omzetting kolom 1 = zuid",
               paste(sp_vorm, collapse = " x ")))
  info(sprintf("ligging cel -> NetCDF: %s", if (ligging_vastgesteld)
    "vastgesteld: beide routes geven voor alle landcellen dezelfde (i, j); i = (rdx - 10 725)/1 000 + 1, j = (rdy - 291 793)/1 000 + 1"
    else "niet vastgesteld: de twee routes verschillen"))
  if (ligging_vastgesteld) {
    info("cellnr in het 804 x 748-raster: kolomsgewijs, cellnr = (kolom - 1) * 804 + rij (rij 1 = noord); de koppeling loopt via cells_hires_RD_all.dat (cellnr -> rdx, rdy)")
  }
}
if (heeft_cellen && ligging_vastgesteld && !heeft_stations) info("stationsvergelijking overgeslagen: uur-db ontbreekt")
if (heeft_stations) {
  info(sprintf("AWS-stations: %d op een landcel%s; station binnen zijn cel (|dx|, |dy| <= 500 m): %d van %d (max |dx| %.0f m, |dy| %.0f m)",
               nrow(st), if (length(st_niet_op_land) > 0) paste0(" (niet op land: ", lijst(st_niet_op_land), ")") else "",
               sum(abs(st$dx) <= 500 & abs(st$dy) <= 500), nrow(st), max(abs(st$dx)), max(abs(st$dy))))
  binnen_st <- binnen[cbind(st$i, st$j)]
  if (any(!binnen_st)) info(paste("AWS buiten het masker:", lijst(st$id[!binnen_st])))
  vergelijk <- function(s, alleen_ked = FALSE) {
    kaart <- st_kaart[, , s]
    stat <- st_waarde
    ok <- !is.na(kaart) & kaart != vul & !is.na(stat) & matrix(gevuld, nrow(st), n_uren, byrow = TRUE)
    if (alleen_ked) ok <- ok & matrix(ked_uur, nrow(st), n_uren, byrow = TRUE)
    list(ok = ok, kaart = kaart[ok] / 100, stat = stat[ok],
         r = if (sum(ok) > 2) cor(kaart[ok] / 100, stat[ok]) else NA_real_)
  }
  info(sprintf("dichtstbijzijnde voorspelpunt = cel uit stations.cellnrs bij %d van %d AWS; anders een buurcel (oost/noord)",
               sum(st$i_punt == st$i & st$j_punt == st$j), nrow(st)))
  samenvatting <- function(s, n_top) {
    v <- vergelijk(s)
    verschil <- v$kaart - v$stat
    idx <- which(v$ok, arr.ind = TRUE)
    code <- code_per_uur[idx[, 2]]
    groep <- ifelse(bitwAnd(code, 4L) > 0, "KED", ifelse(code == 192L, "192", "overig"))
    info(sprintf("[%s] %d paren station-uur (%d met station >= 0,1 mm); correlatie %.4f", varianten[s],
                 length(v$stat), sum(v$stat >= 0.1), v$r))
    for (gr in c("KED", "192", "overig")) {
      g <- groep == gr
      if (!any(g)) next
      info(sprintf("   uren %-6s: n = %5d, correlatie %s, som kaart %6.1f / som station %6.1f mm, |verschil| <= 0,05 mm: %5.1f %%",
                   switch(gr, KED = "KED", "192" = "192", overig = "overig"), sum(g),
                   if (sum(g) > 2 && sd(v$stat[g]) > 0 && sd(v$kaart[g]) > 0) sprintf("%.4f", cor(v$kaart[g], v$stat[g])) else "  -   ",
                   sum(v$kaart[g]), sum(v$stat[g]), 100 * mean(abs(verschil[g]) <= 0.05)))
    }
    info(sprintf("   verhouding som kaart / som station %.4f; mediaan verhouding bij station >= 1 mm %.3f (n = %d); verschil gem. %+.4f, gem. abs. %.4f mm; |verschil| <= 0,5 mm: %.1f %%",
                 sum(v$kaart) / sum(v$stat), median(v$kaart[v$stat >= 1] / v$stat[v$stat >= 1]), sum(v$stat >= 1),
                 mean(verschil), mean(abs(verschil)), 100 * mean(abs(verschil) <= 0.5)))
    if (n_top > 0) {
      volg <- order(abs(verschil), decreasing = TRUE)[1:min(n_top, length(verschil))]
      info("   grootste afwijkingen (station, uur, statuscode, station mm, kaart mm):")
      for (q in volg) {
        info(sprintf("      %d  %s  %3s  %6.2f  %6.2f", st$id[idx[q, 1]], uur_labels[idx[q, 2]], code[q],
                     v$stat[q], v$kaart[q]))
      }
    }
  }
  samenvatting(1, 10)
  samenvatting(5, 6)
  for (s in 2:4) {
    vs <- vergelijk(s)
    info(sprintf("[%s] correlatie %.4f (n = %d)", varianten[s], vs$r, length(vs$stat)))
  }
}

# ---- 10 en 11: radar ----
artefacten <- c("2014-06-09 06:00" = "#129")
artefacten <- artefacten[names(artefacten) %in% uur_labels]
heeft_radar <- heeft_cellen && ligging_vastgesteld && file.exists(radar_pad) && file.exists(dt_pad)
radar_rij <- integer(0)
if (heeft_radar) {
  dt <- substr(read.table(dt_pad, header = TRUE, sep = "\t", colClasses = "character")[[1]], 1, 16)
  radar_rij <- match(uur_labels, dt)     # rij in het radarbestand (rij u = datetimes[u], zoals kriging_hires.R)
  kandidaat <- which(gevuld & !is.na(radar_rij) & !uur_labels %in% names(artefacten))
  natste <- kandidaat[order(uur_gem[kandidaat], decreasing = TRUE)][1:min(5, length(kandidaat))]
  rond <- integer(0)
  for (a_lab in names(artefacten)) {
    ka <- match(a_lab, uur_labels)
    rond <- c(rond, max(1, ka - 3):min(n_uren, ka + 3))
  }
  nodig <- sort(unique(c(natste, rond)))
  nodig <- nodig[!is.na(radar_rij[nodig])]
  rijen <- radar_rij[nodig]
  radar <- vector("list", length(nodig))
  con <- file(radar_pad, "r")
  for (rr in seq_len(max(rijen))) {
    regel <- readLines(con, n = 1)
    if (length(regel) == 0) break
    if (rr %in% rijen) {
      x <- suppressWarnings(as.numeric(strsplit(regel, ",", fixed = TRUE)[[1]]))
      x[!is.na(x) & x < 0] <- NA
      radar[[match(rr, rijen)]] <- x
    }
  }
  close(con)
  lees_laag <- function(k) {
    d <- (k - 1L) %/% n_lagen + 1L
    h <- (k - 1L) %% n_lagen + 1L
    nc <- nc_open(nc_pad(dagen[d]))
    on.exit(nc_close(nc))
    ncvar_get(nc, "Precipitation", start = c(1, 1, h), count = c(-1, -1, 1), raw_datavals = TRUE)
  }
}

cat("10. Orientatie tegen de radar (ter informatie)\n")
if (!heeft_radar) {
  info("overgeslagen: radarbestand, datetimes of cellenbestand ontbreekt, of ligging niet vastgesteld")
} else {
  info("correlatie (Pearson) NetCDF-laag tegen radarveld (ongecorrigeerd, 0,01 mm) van hetzelfde uur, over cellen waar beide bekend zijn:")
  info(sprintf("uur               code  kaart gem   %s", paste(sprintf("%-12s", c("juist", "x-gesp.", "y-gesp.", "180 gr.")), collapse = "")))
  for (k in natste) {
    x <- radar[[match(k, nodig)]]
    if (is.null(x) || length(x) != nrow(cellen)) {
      info(sprintf("%s: radarregel niet bruikbaar", uur_labels[k]))
      next
    }
    rf <- matrix(NA_real_, nx, ny)
    rf[cbind(cel_i, cel_j)] <- x
    laag <- lees_laag(k)
    laag[laag == vul] <- NA
    vars <- list(laag, laag[nx:1, ], laag[, ny:1], laag[nx:1, ny:1])
    r <- vapply(vars, function(l) {
      ok <- !is.na(l) & !is.na(rf)
      if (sum(ok) > 2 && sd(l[ok]) > 0 && sd(rf[ok]) > 0) cor(l[ok], rf[ok]) else NA_real_
    }, 1)
    info(sprintf("%s  %4s  %6.2f mm   %s", uur_labels[k], code_per_uur[k], uur_gem[k],
                 paste(sprintf("%-12.3f", r), collapse = "")))
  }
  info("y-gespiegeld = de kaart zoals hij zonder de omzetting in writeToNetCDF in het bestand zou staan; 90 graden draaien kan niet (282 x 345)")
}

cat("11. Bekende artefacten (ter informatie; alleen noteren)\n")
if (length(artefacten) == 0) {
  info("geen bekend artefact in de periode")
} else {
  for (a_lab in names(artefacten)) {
    ka <- match(a_lab, uur_labels)
    info(sprintf("%s %s: kunstmatige landelijke bui in de radar (KNMI-correctiefactor)",
                 artefacten[[a_lab]], a_lab))
    info("radar = ongecorrigeerd radarveld (rij van dat uur), kaart en radar binnen het NL-masker; AWS-kaart = kaart in het dichtstbijzijnde voorspelpunt")
    info("uur               code  kaart gem  kaart max  kaart>=1mm   radar gem  radar max  radar>=1mm   AWS gem  AWS max  AWS-kaart")
    for (k in max(1, ka - 3):min(n_uren, ka + 3)) {
      rg <- rm_ <- rn <- NA_real_
      if (heeft_radar && k %in% nodig && !is.null(radar[[match(k, nodig)]])) {
        rf <- matrix(NA_real_, nx, ny)
        rf[cbind(cel_i, cel_j)] <- radar[[match(k, nodig)]]
        x <- rf[binnen]
        rg <- mean(x, na.rm = TRUE) / 100
        rm_ <- max(x, na.rm = TRUE) / 100
        rn <- sum(x >= 100, na.rm = TRUE)
      }
      ag <- am <- kag <- NA_real_
      if (heeft_stations) {
        sw <- st_waarde[, k]
        kw <- st_kaart[, k, 5]
        ok <- !is.na(sw) & !is.na(kw) & kw != vul
        ag <- mean(sw[ok])
        am <- max(sw[ok])
        kag <- mean(kw[ok]) / 100
      }
      info(sprintf("%s  %4s  %6.2f mm  %6.2f mm  %6.0f      %6.2f mm  %6.2f mm  %6.0f      %5.2f mm  %5.2f mm  %5.2f mm%s",
                   uur_labels[k], code_per_uur[k], uur_gem[k], uur_max[k], n_nat1[k], rg, rm_, rn, ag, am, kag,
                   if (k == ka) "   <==" else ""))
    }
  }
}

cat("12. Dagstations: dagsom kaart tegen dagwaarde (ter informatie)\n")
if (!heeft_dag) {
  info("overgeslagen: dag-db, uur-db of cellenbestand ontbreekt, of ligging niet vastgesteld")
} else {
  info(sprintf("dag-db: %s; dagstations op een landcel: %d (niet op land: %d)", dagdb_pad, nrow(ds), ds_niet_op_land))
  if (!radar_pad_ok) info("radarbestand of datetimes ontbreekt: radarsommen en de indeling naar rekenstap zijn niet beschikbaar")
  r <- match(dw$station_id, ds$id)
  dw$kaart <- dw$uurdb <- dw$radar <- dw$aws_mm <- dw$aws_kaart <- NA_real_
  dw$radar_na <- NA_integer_
  dw$aws <- NA_integer_
  dw$aws_km <- NA_real_
  for (q in seq_len(nrow(dw))) {
    venster <- (dw$eind[q] - 23L):dw$eind[q]
    kw <- ds_kaart[r[q], venster]
    if (all(gevuld[venster]) && all(!is.na(kw) & kw != vul)) dw$kaart[q] <- sum(kw) / 100
    uw <- ds_uur[r[q], venster]
    if (any(!is.na(uw))) dw$uurdb[q] <- sum(uw, na.rm = TRUE)     # uren met -999 (radar ontbrak) overgeslagen
    if (radar_pad_ok) {
      rw <- ds_radar[r[q], venster]
      dw$radar_na[q] <- sum(is.na(rw))
      dw$radar[q] <- sum(rw, na.rm = TRUE) / 100
    }
    if (heeft_stations) {                                  # dichtstbijzijnd uurstation (AWS)
      af <- sqrt((st$rdx - ds$rdx[r[q]])^2 + (st$rdy - ds$rdy[r[q]])^2)
      a1 <- which.min(af)
      dw$aws[q] <- st$id[a1]
      dw$aws_km[q] <- af[a1] / 1000
      if (all(!is.na(st_waarde[a1, venster]))) dw$aws_mm[q] <- sum(st_waarde[a1, venster])
      ka <- st_kaart[a1, venster, 1]
      if (all(!is.na(ka) & ka != vul)) dw$aws_kaart[q] <- sum(ka) / 100
    }
  }
  # rekenstap waar de uurwaarden van het dagstation vandaan komen (stap 13, neerschalen.R; aangepast 2026-10-29):
  #   A  dagwaarde ontbreekt (-999)                  -> station alle 24 uren -999, doet niet mee (stap 13 vanaf 2026-10-29;
  #                                                     oudere uitvoer: uurwaarde = radar (0,01 -> 0,1 mm))
  #   B  radar ontbreekt in >= 1 uur van het venster -> 1-3 uren: dagwaarde verdeeld over de uren met radar, die uren -999
  #                                                     (vanaf 2026-10-29); > 3 uren: radar als uurwaarde, die uren -999
  #   C  dagwaarde > 0 en radarsom 0 (#130)          -> alle 24 uurwaarden 0
  #   D  anders                                      -> dagwaarde verdeeld naar het radarpatroon (som = dagwaarde)
  dw$stap <- if (radar_pad_ok) {
    ifelse(dw$value == -999, "A", ifelse(dw$radar_na > 0, "B", ifelse(!is.na(dw$mm) & dw$mm > 0.05 & dw$radar == 0, "C", "D")))
  } else ifelse(dw$value == -999, "A", "?")
  # 2026-10-29: uitleg A en B na het besluit over het neerschalen; geen regelnummers meer (was: r.146-150, r.153-157, r.154)
  uitleg <- c(A = "dagwaarde ontbreekt (-999): station weggelaten (vanaf 2026-10-29; oudere uitvoer: radar als uurwaarde)",
              B = "radar ontbreekt in >= 1 uur: 1-3 uren dagwaarde verdeeld, die uren -999; > 3 uren radar als uurwaarde",
              C = "dagwaarde > 0 bij radarsom 0 (#130): neerschalen.R zet alle uren op 0",
              D = "dagwaarde verdeeld naar het radarpatroon (neerschalen.R)",
              "?" = "niet in te delen (radar ontbreekt)")
  info("indeling van alle dagvensters met een volledig venster in de periode, naar de rekenstap van stap 13 (neerschalen):")
  info("   (sommen alleen over vensters waar de kaart compleet is, dus binnen het NL-masker; uur-db zonder de uren met -999)")
  for (s in names(uitleg)) {
    g <- dw$stap == s & !is.na(dw$kaart)
    if (!any(g)) next
    info(sprintf("   %s  %-108s  %5d vensters, %3d stations, dagwaarde %7.1f mm, radar %7.1f mm, uur-db %7.1f mm, kaart %7.1f mm",
                 s, uitleg[[s]], sum(g), length(unique(dw$station_id[g])), sum(dw$mm[g], na.rm = TRUE), sum(dw$radar[g], na.rm = TRUE),
                 sum(dw$uurdb[g], na.rm = TRUE), sum(dw$kaart[g], na.rm = TRUE)))
  }
  if (any(dw$stap == "B")) {
    info(paste("   B: vensters (label) met een ontbrekend radaruur:", lijst(sort(unique(dw$datetime[dw$stap == "B"])), 12)))
  }
  if (any(dw$stap == "A")) {
    a_st <- sort(unique(dw$station_id[dw$stap == "A"]))
    info(paste("   A: stations zonder dagwaarde (id naam):",
               lijst(paste(a_st, ds$naam[match(a_st, ds$id)]), 20)))
  }

  v <- dw[!is.na(dw$kaart) & !is.na(dw$mm), ]
  info(sprintf("vergelijking kaart tegen dagwaarde: %d vensters met dagwaarde en volledige kaart (%d stations); buiten het masker of onvolledig: %d",
               nrow(v), length(unique(v$station_id)), sum(is.na(dw$kaart))))
  if (nrow(v) > 2) {
    v$groep <- ifelse(v$station_id < 6000, "NL hand", "DE dag")
    for (gr in c("NL hand", "DE dag", "alle")) {
      for (alleen_d in c(FALSE, TRUE)) {
        g <- (if (gr == "alle") rep(TRUE, nrow(v)) else v$groep == gr) & (!alleen_d | v$stap == "D")
        if (sum(g) < 3) next
        vg <- v[g, ]
        info(sprintf("[%s%s] n = %d, correlatie %.4f, som kaart %.1f / som dagwaarde %.1f mm (verhouding %.4f); mediaan verhouding bij dagwaarde >= 1 mm %.3f (n = %d); |verschil| <= 1 mm: %.1f %%",
                     gr, if (alleen_d) ", alleen D" else "", nrow(vg), cor(vg$kaart, vg$mm), sum(vg$kaart), sum(vg$mm),
                     sum(vg$kaart) / sum(vg$mm), median(vg$kaart[vg$mm >= 1] / vg$mm[vg$mm >= 1]), sum(vg$mm >= 1),
                     100 * mean(abs(vg$kaart - vg$mm) <= 1)))
      }
    }
    volg <- order(abs(v$kaart - v$mm), decreasing = TRUE)[1:min(15, nrow(v))]
    info("   grootste afwijkingen kaart - dagwaarde (sommen over het venster van 24 uur, mm; gridcel = rij/kolom in het 804 x 748-raster en i/j in de NetCDF):")
    info("      station naam          venster (t/m label)                gridcel cellnr (rij,kol) [i,j]   stap  dagw.  radar(NA-uren)  uur-db* kaart   dichtstbij AWS (km): AWS  kaart")
    for (q in volg) {
      rq <- match(v$station_id[q], ds$id)
      info(sprintf("      %6d  %-12s  %s t/m %s  %7d (%3d,%3d) [%3d,%3d]   %s  %6.1f  %6.1f (%2s)  %6.1f  %6.1f   %4s (%4.1f): %5.1f  %5.1f",
                   v$station_id[q], substr(ifelse(is.na(ds$naam[rq]), "", ds$naam[rq]), 1, 12),
                   uur_labels[v$eind[q] - 23L], substr(v$datetime[q], 1, 16), ds$cellnrs[rq], ds$rij[rq], ds$kolom[rq],
                   ds$i[rq], ds$j[rq], v$stap[q], v$mm[q], v$radar[q], format(v$radar_na[q]), v$uurdb[q], v$kaart[q],
                   format(v$aws[q]), v$aws_km[q], v$aws_mm[q], v$aws_kaart[q]))
    }
    info("   stap: zie de indeling hierboven (A-D). Rekenstap van de afwijking: bij A doet het station niet mee en bij B (> 3 uren) komt de uurwaarde uit de radar (stap 13; oudere uitvoer: bij A en B uit de radar), de kaart volgt die (stap 15); bij C en D zit het verschil in de kriging zelf (stap 15). * uur-db zonder de uren met -999")
  }
}

g <- gc()
info(sprintf("controle: %.1f min, piekgeheugen R %.0f MB", as.numeric(difftime(Sys.time(), t0, units = "mins")),
             sum(g[, ncol(g)])))
cat(if (geslaagd) "\nALLE CONTROLES GESLAAGD\n" else "\nEEN OF MEER CONTROLES MISLUKT\n")
quit(status = if (geslaagd) 0 else 1)
