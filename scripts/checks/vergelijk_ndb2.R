# Validatie H1 (2026-10-16): nieuwe kriging-uitvoer tegen de productie NDB2 voor één maand.
#
# Gebruik (vanuit de hoofdmap van de repo):
#   pixi run Rscript scripts/checks/vergelijk_ndb2.R <jaar> <maand> <werkmap kriging> <map NDB2> <uitmap>
#   <werkmap kriging>/output/<jaar>/NDB2_<JJJJMMDD>.nc   nieuw (stap 15)
#   <map NDB2>/NDB2_<JJJJMMDD>.nc                        productie (bijv. uitgepakt uit PR5635_10_Meteobase\<jaar>.zip)
#   <werkmap kriging>/newmaskm.dat, cells_hires_RD_all.dat, stations/<jaar>_uurwaarden.db   masker, ligging, AWS
#
# Uitvoer in <uitmap> (alleen lezen van de invoer):
#   per_uur.csv     uur, statuscode (nieuw), landelijk gemiddelde nieuw/oud (mm), verhouding, ruimtelijke correlatie
#   per_dag.csv     dag, gemiddelde dagsom nieuw/oud, verhouding, correlatie van de dagsomkaarten, max nieuw/oud
#   aws.csv         per AWS: maandsom station, nieuw en oud in de stationscel
#   maandsom.png    maandsom nieuw, oud, verschil (nieuw - oud) en verhouding
#   en een samenvatting op het scherm.
# Verwachte oorzaken van verschil: nieuwe radardownload, gecorrigeerde
# stationsdata (handregenmeters 2012-2017, AWS), geen cluttercorrectie, nieuwe neerschaling (#128: vaste starturen in
# productie), #131-#137. Een verschil is dus geen fout; de vergelijking laat zien waar en hoeveel.

suppressPackageStartupMessages({
  library(ncdf4)
  library(RSQLite)
  library(fields)
})

args <- commandArgs(trailingOnly = TRUE)
if (length(args) != 5) stop("gebruik: <jaar> <maand> <werkmap kriging> <map NDB2> <uitmap>")
jaar <- as.integer(args[1]); maand <- as.integer(args[2])
nieuw_map <- args[3]; oud_map <- args[4]; uit <- args[5]
dir.create(uit, recursive = TRUE, showWarnings = FALSE)

nx <- 282L; ny <- 345L; vul <- -999
eerste <- as.Date(sprintf("%d-%02d-01", jaar, maand))
dagen <- seq(eerste, seq(eerste, by = "month", length.out = 2)[2] - 1, by = "day")
masker <- as.matrix(read.table(file.path(nieuw_map, "newmaskm.dat"), sep = ",", header = FALSE))
binnen <- !is.na(masker)[, ny:1]                    # zoals writeToNetCDF (y gespiegeld)
n_binnen <- sum(binnen)

lees <- function(pad) {
  nc <- nc_open(pad); on.exit(nc_close(nc))
  list(a = ncvar_get(nc, "Precipitation", raw_datavals = TRUE),
       x = as.numeric(nc$dim$x$vals), y = as.numeric(nc$dim$y$vals), t = as.numeric(nc$dim$time$vals),
       eenheid = nc$var$Precipitation$units)
}

log_pad <- file.path(nieuw_map, "output", sprintf("kriging_session_for_year_%d_%d.log", jaar, maand))
lg <- read.csv(log_pad, comment.char = "#", colClasses = "character")

per_uur <- list(); per_dag <- list()
som_n <- som_o <- matrix(0, nx, ny)
afwijkend_vul <- 0; opbouw <- character(0)
for (d in seq_along(dagen)) {
  dd <- format(dagen[d], "%Y%m%d")
  n <- lees(file.path(nieuw_map, "output", jaar, sprintf("NDB2_%s.nc", dd)))
  o <- lees(file.path(oud_map, sprintf("NDB2_%s.nc", dd)))
  if (!identical(dim(n$a), dim(o$a)) || !isTRUE(all.equal(n$x, o$x)) || !isTRUE(all.equal(n$y, o$y)) ||
      !isTRUE(all.equal(n$t, o$t)) || !identical(n$eenheid, o$eenheid)) opbouw <- c(opbouw, dd)
  for (h in 1:24) {
    ln <- n$a[, , h]; lo <- o$a[, , h]
    afwijkend_vul <- afwijkend_vul + sum((ln == vul) != (lo == vul))
    ok <- binnen & ln != vul & lo != vul
    vn <- ln[ok] / 100; vo <- lo[ok] / 100
    t <- as.POSIXct(dagen[d], tz = "GMT") + 3600 * h
    lab <- format(t, "%Y-%m-%d %H:%M", tz = "GMT")
    per_uur[[length(per_uur) + 1]] <- data.frame(
      uur = lab, code = lg$statuscode[match(lab, lg$timestamp)], gem_nieuw = mean(vn), gem_oud = mean(vo),
      max_nieuw = max(vn), max_oud = max(vo),
      r = if (sd(vn) > 0 && sd(vo) > 0) cor(vn, vo) else NA_real_)
  }
  an <- n$a; an[an == vul] <- NA; ao <- o$a; ao[ao == vul] <- NA
  dn <- rowSums(an, dims = 2) / 100; do <- rowSums(ao, dims = 2) / 100
  som_n <- som_n + ifelse(is.na(dn), 0, dn); som_o <- som_o + ifelse(is.na(do), 0, do)
  ok <- binnen & !is.na(dn) & !is.na(do)
  per_dag[[d]] <- data.frame(dag = format(dagen[d]), gem_nieuw = mean(dn[ok]), gem_oud = mean(do[ok]),
                             max_nieuw = max(dn[ok]), max_oud = max(do[ok]),
                             r = if (sd(dn[ok]) > 0 && sd(do[ok]) > 0) cor(dn[ok], do[ok]) else NA_real_)
}
pu <- do.call(rbind, per_uur); pdg <- do.call(rbind, per_dag)
pu$verhouding <- pu$gem_nieuw / pu$gem_oud
pdg$verhouding <- pdg$gem_nieuw / pdg$gem_oud
write.csv(pu, file.path(uit, "per_uur.csv"), row.names = FALSE)
write.csv(pdg, file.path(uit, "per_dag.csv"), row.names = FALSE)

cat(sprintf("H1 %d-%02d: nieuw %s tegen NDB2 %s\n", jaar, maand, nieuw_map, oud_map))
cat(sprintf("opbouw (dimensies, x, y, tijd, eenheid) gelijk: %s; cellen waar alleen een van beide -999 is: %d celuren\n",
            if (length(opbouw) == 0) "ja" else paste("nee:", paste(opbouw, collapse = ",")), afwijkend_vul))
ms_n <- som_n[binnen]; ms_o <- som_o[binnen]
cat(sprintf("maandsom binnen het masker (%d cellen): nieuw %.1f mm, oud %.1f mm, verhouding %.3f, ruimtelijke correlatie %.3f\n",
            n_binnen, mean(ms_n), mean(ms_o), mean(ms_n) / mean(ms_o), cor(ms_n, ms_o)))
q <- quantile(ms_n - ms_o, c(0.01, 0.05, 0.25, 0.5, 0.75, 0.95, 0.99))
cat("verschil maandsom per cel (nieuw - oud, mm), percentielen 1/5/25/50/75/95/99:", paste(sprintf("%.1f", q), collapse = " / "), "\n")
nat <- pu$gem_oud >= 0.05 | pu$gem_nieuw >= 0.05
cat(sprintf("uren: %d; natte uren (gem. nieuw of oud >= 0,05 mm): %d; correlatie per nat uur: mediaan %.3f, p10 %.3f; verhouding per nat uur: mediaan %.3f, p10 %.3f, p90 %.3f\n",
            nrow(pu), sum(nat), median(pu$r[nat], na.rm = TRUE), quantile(pu$r[nat], 0.1, na.rm = TRUE),
            median(pu$verhouding[nat], na.rm = TRUE), quantile(pu$verhouding[nat], 0.1, na.rm = TRUE),
            quantile(pu$verhouding[nat], 0.9, na.rm = TRUE)))
cat("per statuscode (nieuw): uren, som gem. nieuw / oud (mm), mediaan correlatie\n")
for (cd in sort(unique(pu$code))) {
  g <- pu$code == cd
  cat(sprintf("  code %s: %4d uren, %6.2f / %6.2f mm, r %.3f\n", cd, sum(g), sum(pu$gem_nieuw[g]), sum(pu$gem_oud[g]),
              median(pu$r[g], na.rm = TRUE)))
}
cat("per dag (gem. dagsom nieuw / oud mm, verhouding, correlatie dagsomkaart, max nieuw / oud):\n")
for (i in seq_len(nrow(pdg))) {
  cat(sprintf("  %s  %6.2f / %6.2f  %5.2f  r %5.3f  max %6.1f / %6.1f\n", pdg$dag[i], pdg$gem_nieuw[i], pdg$gem_oud[i],
              pdg$verhouding[i], pdg$r[i], pdg$max_nieuw[i], pdg$max_oud[i]))
}
pu$verschil <- pu$gem_nieuw - pu$gem_oud
top <- pu[order(abs(pu$verschil), decreasing = TRUE)[1:10], ]
cat("grootste verschillen in het landelijk uurgemiddelde (uur, code, nieuw, oud mm, r, max nieuw / oud):\n")
for (i in seq_len(nrow(top))) {
  cat(sprintf("  %s  %s  %6.3f  %6.3f  r %6.3f  max %6.1f / %6.1f\n", top$uur[i], top$code[i], top$gem_nieuw[i],
              top$gem_oud[i], top$r[i], top$max_nieuw[i], top$max_oud[i]))
}
# cellen met het grootste verschil in de maandsom
cellen_rd <- function(idx) cbind(i = idx[, 1], j = idx[, 2], rdx = 10725 + 1000 * (idx[, 1] - 1), rdy = 291793 + 1000 * (idx[, 2] - 1))
vm <- som_n - som_o; vm[!binnen] <- NA
o10 <- order(abs(vm), decreasing = TRUE, na.last = NA)[1:10]
idx <- arrayInd(o10, dim(vm))
cat("cellen met het grootste verschil in de maandsom (i, j, RD x, RD y linkeronderhoek, nieuw, oud mm):\n")
rd <- cellen_rd(idx)
for (k in seq_along(o10)) cat(sprintf("  [%3d,%3d]  %6d %6d  %6.1f  %6.1f\n", rd[k, 1], rd[k, 2], rd[k, 3], rd[k, 4], som_n[o10[k]], som_o[o10[k]]))

# AWS in hun cel
cel <- read.table(file.path(nieuw_map, "cells_hires_RD_all.dat"), header = TRUE)
con <- dbConnect(SQLite(), file.path(nieuw_map, "stations", sprintf("%d_uurwaarden.db", jaar)), flags = SQLITE_RO)
st <- dbGetQuery(con, "SELECT id, cellnrs FROM stations WHERE id BETWEEN 6000 AND 6999")
w <- dbGetQuery(con, sprintf("SELECT station_id, SUM(CASE WHEN value = -1 THEN 0.25 ELSE value END) / 10.0 AS mm, COUNT(*) AS n
                              FROM neerslag WHERE station_id BETWEEN 6000 AND 6999 AND value >= -1
                              AND datetime > '%s 00:00' AND datetime <= '%s 00:00' GROUP BY station_id",
                             format(dagen[1]), format(max(dagen) + 1)))
dbDisconnect(con)
k <- match(st$cellnrs, cel$cellnr)
st$i <- (cel$rdx[k] - 10725) / 1000 + 1; st$j <- (cel$rdy[k] - 291793) / 1000 + 1
st <- st[!is.na(k), ]
st$station <- w$mm[match(st$id, w$station_id)]; st$uren <- w$n[match(st$id, w$station_id)]
st$nieuw <- som_n[cbind(st$i, st$j)]; st$oud <- som_o[cbind(st$i, st$j)]
write.csv(st, file.path(uit, "aws.csv"), row.names = FALSE)
v <- st[!is.na(st$station) & st$uren >= 700, ]
cat(sprintf("AWS (%d met >= 700 uren): maandsom station %.1f, nieuw %.1f, oud %.1f mm (gemiddeld per station); |nieuw - station| gem. %.1f mm, |oud - station| gem. %.1f mm\n",
            nrow(v), mean(v$station), mean(v$nieuw), mean(v$oud), mean(abs(v$nieuw - v$station)), mean(abs(v$oud - v$station))))
v$dn <- v$nieuw - v$station; v$do <- v$oud - v$station
for (r in order(abs(v$do), decreasing = TRUE)[1:min(8, nrow(v))]) {
  cat(sprintf("  AWS %d: station %6.1f  nieuw %6.1f  oud %6.1f mm\n", v$id[r], v$station[r], v$nieuw[r], v$oud[r]))
}

# figuur
png(file.path(uit, "maandsom.png"), width = 2000, height = 1400, res = 150)
par(mfrow = c(1, 4), mar = c(2, 2, 3, 5))
toon <- function(m, titel, zlim, kleuren) {
  m[!binnen] <- NA
  image.plot(m, zlim = zlim, col = kleuren, main = titel, axes = FALSE, asp = ny / nx)
}
zm <- c(0, quantile(c(ms_n, ms_o), 0.995))
toon(pmin(som_n, zm[2]), sprintf("nieuw %d-%02d (mm)", jaar, maand), zm, tim.colors(64))
toon(pmin(som_o, zm[2]), sprintf("NDB2 %d-%02d (mm)", jaar, maand), zm, tim.colors(64))
gr <- max(abs(quantile(ms_n - ms_o, c(0.01, 0.99))))
toon(pmax(pmin(som_n - som_o, gr), -gr), "nieuw - NDB2 (mm)", c(-gr, gr), colorRampPalette(c("darkred", "white", "darkblue"))(64))
vh <- log2(som_n / pmax(som_o, 1)); vh[som_o < 5] <- NA                 # log2: 0 = gelijk, -1 = half, +1 = dubbel
toon(pmax(pmin(vh, 1), -1), "log2(nieuw / NDB2), cellen met NDB2 >= 5 mm", c(-1, 1), colorRampPalette(c("darkred", "white", "darkblue"))(64))
invisible(dev.off())
cat("figuur:", file.path(uit, "maandsom.png"), "\n")
