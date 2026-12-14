# Validatie H1 op jaarniveau (2026-10-16): nieuwe kriging-uitvoer van een heel jaar tegen de productie-NDB2, met de
# toetsen op de oorzaken van verschil en de validatie-events. Per maand: zie vergelijk_ndb2.R.
#
# Gebruik (vanuit de hoofdmap van de repo):
#   pixi run Rscript scripts/checks/vergelijk_ndb2_jaar.R <jaar> <werkmap kriging> <map NDB2> <oude uur-db> <uitmap>
#   <werkmap kriging>/output/<jaar>/NDB2_<JJJJMMDD>.nc      nieuw (stap 15)
#   <map NDB2>/NDB2_<JJJJMMDD>.nc                           productie (uit PR5635_10_Meteobase\<jaar>.zip)
#   <oude uur-db>                                           productie-invoer stations (PR5635_10_Meteobase\stations\<jaar>_uurwaarden.db)
#   <werkmap kriging>: newmaskm.dat, cells_hires_RD_all.dat, stations/<jaar>_uurwaarden.db, radar/<jaar>_data_01h_<m>.dat,
#                      cluttermap_hires_v3.dat, clutterstats_<jaar>_hires_v5.dat, spokestats_<jaar>_hires_v5.dat
#
# Onderdelen (alleen lezen; uitvoer in <uitmap>):
#   A. jaar en maanden: landelijke som nieuw / NDB2, verhouding, ruimtelijke correlatie; per uur correlatie en
#      verhouding (natte uren); figuur jaarsom (nieuw, NDB2, verschil, log2-verhouding)
#   B. AWS: jaarsom station, nieuw en NDB2 in de stationscel
#   C. oorzaak stations: oude productie-db tegen de nieuwe uur-db (jaarsom per station en groep; kaartverschil in de
#      stationscel tegen het stationsverschil; timing van de neergeschaalde uurwaarden)
#   D. oorzaak radar: uren waarin de radar ontbrak (alle handregenmeters -999) in productie en nieuw
#   E. oorzaak clutter: aandeel van het verschil in zones rond de gecorrigeerde cluttercellen
#   F. spaken (#139): spaaktekort (omgeving / spaak) in radar, nieuw en NDB2 op de jaarsom, per factorklasse, voor de
#      oriëntatie van de code, zonder spiegeling en getransponeerd
#   G. validatie-events: per uur landelijk gemiddelde nieuw / NDB2 / radar en Cabauw (AWS 6348) station / nieuw / NDB2
suppressPackageStartupMessages({ library(ncdf4); library(RSQLite); library(fields) })

args <- commandArgs(trailingOnly = TRUE)
if (length(args) != 5) stop("gebruik: <jaar> <werkmap kriging> <map NDB2> <oude uur-db> <uitmap>")
jaar <- as.integer(args[1]); W <- args[2]; O <- args[3]; OUD_DB <- args[4]; uit <- args[5]
dir.create(uit, recursive = TRUE, showWarnings = FALSE)
nx <- 282L; ny <- 345L; vul <- -999
t0 <- Sys.time()
masker <- as.matrix(read.table(file.path(W, "newmaskm.dat"), sep = ",", header = FALSE)); binnen <- !is.na(masker)[, ny:1]
cel <- subset(read.table(file.path(W, "cells_hires_RD_all.dat"), header = TRUE), land == 1)
I <- (cel$rdx - 10725) / 1000 + 1; J <- (cel$rdy - 291793) / 1000 + 1
ij <- function(cellnr) { k <- match(cellnr, cel$cellnr); cbind(I[k], J[k]) }
dagen <- seq(as.Date(sprintf("%d-01-01", jaar)), as.Date(sprintf("%d-12-31", jaar)), by = "day")
label <- function(t) format(t, "%Y-%m-%d %H:%M", tz = "GMT")
lees <- function(p) { nc <- nc_open(p); on.exit(nc_close(nc)); ncvar_get(nc, "Precipitation", raw_datavals = TRUE) }

# ---- A. lezen ----
cat(sprintf("H1 jaar %d: nieuw %s, NDB2 %s\n", jaar, W, O))
som_n <- som_o <- matrix(0, nx, ny)
maand_n <- maand_o <- array(0, c(nx, ny, 12))
pu <- data.frame(uur = character(0))
rij_uur <- list(); ontbreekt <- character(0)
EV <- c("2014-03-31", "2014-06-09", "2014-06-13", "2014-07-19")         # validatie-events in dit jaar (H3, H8)
cab <- NULL
for (d in seq_along(dagen)) {
  dd <- format(dagen[d], "%Y%m%d")
  pn <- file.path(W, "output", jaar, sprintf("NDB2_%s.nc", dd)); po <- file.path(O, sprintf("NDB2_%s.nc", dd))
  if (!file.exists(pn) || !file.exists(po)) { ontbreekt <- c(ontbreekt, dd); next }
  an <- lees(pn); ao <- lees(po)
  m <- as.integer(format(dagen[d], "%m"))
  for (h in 1:24) {
    ln <- an[, , h]; lo <- ao[, , h]
    ok <- binnen & ln != vul & lo != vul
    vn <- ln[ok] / 100; vo <- lo[ok] / 100
    if (length(vn) < 3) next                                # laag (nog) leeg, bijv. tijdens een lopende run
    rij_uur[[length(rij_uur) + 1]] <- c(gem_n = mean(vn), gem_o = mean(vo), max_n = max(vn), max_o = max(vo),
                                        r = if (sd(vn) > 0 && sd(vo) > 0) cor(vn, vo) else NA_real_)
    names(rij_uur)[length(rij_uur)] <- label(as.POSIXct(dagen[d], tz = "GMT") + 3600 * h)
  }
  an[an == vul] <- 0; ao[ao == vul] <- 0
  dn <- rowSums(an, dims = 2) / 100; do <- rowSums(ao, dims = 2) / 100
  som_n <- som_n + dn; som_o <- som_o + do
  maand_n[, , m] <- maand_n[, , m] + dn; maand_o[, , m] <- maand_o[, , m] + do
  if (format(dagen[d]) %in% c(EV, format(as.Date(EV) - 1))) cab[[format(dagen[d])]] <- list(n = an, o = ao)   # event en de dag ervoor
}
pu <- data.frame(uur = names(rij_uur), do.call(rbind, rij_uur), row.names = NULL)
pu$verhouding <- pu$gem_n / pu$gem_o
# statuscodes uit de sessielogs
codes <- do.call(rbind, lapply(1:12, function(m) {
  p <- file.path(W, "output", sprintf("kriging_session_for_year_%d_%d.log", jaar, m))
  if (file.exists(p)) read.csv(p, comment.char = "#", colClasses = "character") else NULL }))
pu$code <- codes$statuscode[match(pu$uur, codes$timestamp)]
write.csv(pu, file.path(uit, "per_uur.csv"), row.names = FALSE)
cat(sprintf("dagen ontbrekend (nieuw of NDB2): %s\n", if (length(ontbreekt)) paste(ontbreekt, collapse = ",") else "geen"))
ms_n <- som_n[binnen]; ms_o <- som_o[binnen]
cat(sprintf("A. jaarsom binnen het masker (%d cellen): nieuw %.1f mm, NDB2 %.1f mm, verhouding %.3f, ruimtelijke correlatie %.3f\n",
            sum(binnen), mean(ms_n), mean(ms_o), mean(ms_n) / mean(ms_o), cor(ms_n, ms_o)))
q <- quantile(ms_n - ms_o, c(0.01, 0.05, 0.5, 0.95, 0.99))
cat("   verschil jaarsom per cel (nieuw - NDB2, mm) p1/p5/p50/p95/p99:", paste(sprintf("%.1f", q), collapse = " / "), "\n")
nat <- pu$gem_o >= 0.05 | pu$gem_n >= 0.05
cat(sprintf("   %d uren, %d nat: correlatie per uur mediaan %.3f (p10 %.3f); verhouding per uur mediaan %.3f (p10 %.3f, p90 %.3f)\n",
            nrow(pu), sum(nat), median(pu$r[nat], na.rm = TRUE), quantile(pu$r[nat], 0.1, na.rm = TRUE),
            median(pu$verhouding[nat], na.rm = TRUE), quantile(pu$verhouding[nat], 0.1, na.rm = TRUE), quantile(pu$verhouding[nat], 0.9, na.rm = TRUE)))
cat("   per maand: som nieuw / NDB2 (mm), verhouding, ruimtelijke correlatie maandsom\n")
pm <- data.frame(maand = 1:12, nieuw = NA, ndb2 = NA, r = NA)
for (m in 1:12) { a <- maand_n[, , m][binnen]; b <- maand_o[, , m][binnen]
  pm[m, 2:4] <- c(mean(a), mean(b), if (sd(a) > 0 && sd(b) > 0) cor(a, b) else NA)
  cat(sprintf("     %02d  %6.1f / %6.1f  %.3f  r %.3f\n", m, pm$nieuw[m], pm$ndb2[m], pm$nieuw[m] / pm$ndb2[m], pm$r[m])) }
write.csv(pm, file.path(uit, "per_maand.csv"), row.names = FALSE)
cat("   per statuscode: uren, som landelijk gem. nieuw / NDB2 (mm), mediaan correlatie\n")
for (cd in sort(unique(pu$code))) { g <- pu$code == cd & !is.na(pu$code)
  cat(sprintf("     code %s: %5d uren  %7.2f / %7.2f  r %.3f\n", cd, sum(g), sum(pu$gem_n[g]), sum(pu$gem_o[g]), median(pu$r[g], na.rm = TRUE))) }
top <- pu[order(abs(pu$gem_n - pu$gem_o), decreasing = TRUE)[1:12], ]
cat("   grootste verschillen landelijk uurgemiddelde (uur, code, nieuw, NDB2 mm, r, max nieuw / NDB2):\n")
for (i in seq_len(nrow(top))) cat(sprintf("     %s %s %6.3f %6.3f r %6.3f max %6.1f / %6.1f\n", top$uur[i], top$code[i], top$gem_n[i],
                                          top$gem_o[i], top$r[i], top$max_n[i], top$max_o[i]))
vm <- som_n - som_o; vm[!binnen] <- NA
o12 <- order(abs(vm), decreasing = TRUE, na.last = NA)[1:12]; idx <- arrayInd(o12, dim(vm))
cat("   cellen met het grootste verschil in de jaarsom ([i,j], RD x / y linkeronderhoek, nieuw, NDB2 mm):\n")
for (k in seq_along(o12)) cat(sprintf("     [%3d,%3d] %6d %6d  %7.1f %7.1f\n", idx[k, 1], idx[k, 2], 10725 + 1000 * (idx[k, 1] - 1),
                                      291793 + 1000 * (idx[k, 2] - 1), som_n[o12[k]], som_o[o12[k]]))
png(file.path(uit, "jaarsom.png"), width = 2000, height = 1400, res = 150)
par(mfrow = c(1, 4), mar = c(2, 2, 3, 5))
toon <- function(m, titel, zlim, kl) { m[!binnen] <- NA; image.plot(m, zlim = zlim, col = kl, main = titel, axes = FALSE, asp = ny / nx) }
zm <- c(0, quantile(c(ms_n, ms_o), 0.995)); rb <- colorRampPalette(c("darkred", "white", "darkblue"))(64)
toon(pmin(som_n, zm[2]), sprintf("nieuw %d (mm)", jaar), zm, tim.colors(64))
toon(pmin(som_o, zm[2]), sprintf("NDB2 %d (mm)", jaar), zm, tim.colors(64))
gr <- max(abs(quantile(ms_n - ms_o, c(0.01, 0.99)))); toon(pmax(pmin(vm, gr), -gr), "nieuw - NDB2 (mm)", c(-gr, gr), rb)
vh <- log2(som_n / pmax(som_o, 1)); vh[som_o < 20] <- NA; toon(pmax(pmin(vh, 0.5), -0.5), "log2(nieuw / NDB2)", c(-0.5, 0.5), rb)
invisible(dev.off())

# ---- B en C. stations ----
lees_db <- function(p) { con <- dbConnect(SQLite(), p, flags = SQLITE_RO); on.exit(dbDisconnect(con))
  list(w = dbGetQuery(con, sprintf("SELECT station_id, datetime, value FROM neerslag WHERE datetime > '%d-01-01 00:00' AND datetime <= '%d-01-01 00:00'", jaar, jaar + 1)),
       st = dbGetQuery(con, "SELECT id, rdx, rdy, cellnrs FROM stations")) }
oud <- lees_db(OUD_DB); nw <- lees_db(file.path(W, "stations", sprintf("%d_uurwaarden.db", jaar)))
mm <- function(v) ifelse(v == -1, 0.025, v / 10)
som_st <- function(w) { w <- w[w$value >= -1, ]; aggregate(cbind(mm = mm(w$value), n = 1) ~ station_id, w, sum) }
s <- merge(som_st(oud$w), som_st(nw$w), by = "station_id", suffixes = c("_oud", "_nieuw"))
s$groep <- cut(s$station_id, c(-Inf, 5999, 6999, 199999, Inf), labels = c("NL hand", "AWS", "DE uur", "DE dag"))
s$cel <- nw$st$cellnrs[match(s$station_id, nw$st$id)]
pos <- ij(s$cel); s <- s[!is.na(pos[, 1]), ]; pos <- pos[!is.na(pos[, 1]), , drop = FALSE]
s$binnen <- binnen[pos]; s$kaart_nieuw <- som_n[pos]; s$kaart_ndb2 <- som_o[pos]
write.csv(s, file.path(uit, "stations.csv"), row.names = FALSE)
v <- s[s$binnen & s$n_oud >= 0.95 * 8760 & s$n_nieuw >= 0.95 * 8760, ]
cat("\nB. AWS (>= 95 % van de uren): jaarsom station / kaart nieuw / kaart NDB2 (gem. mm), gem. |kaart - station|\n")
a <- v[v$groep == "AWS", ]
cat(sprintf("   n = %d: station %.1f, nieuw %.1f, NDB2 %.1f; |nieuw - station| %.1f, |NDB2 - station(oud)| %.1f mm\n", nrow(a), mean(a$mm_nieuw),
            mean(a$kaart_nieuw), mean(a$kaart_ndb2), mean(abs(a$kaart_nieuw - a$mm_nieuw)), mean(abs(a$kaart_ndb2 - a$mm_oud))))
for (r in order(abs(a$kaart_nieuw - a$mm_nieuw), decreasing = TRUE)[1:min(6, nrow(a))])
  cat(sprintf("     AWS %d: station nieuw %7.1f (oud %7.1f)  kaart nieuw %7.1f  NDB2 %7.1f\n", a$station_id[r], a$mm_nieuw[r], a$mm_oud[r], a$kaart_nieuw[r], a$kaart_ndb2[r]))
cat("C. stations oud (productie-db) tegen nieuw, jaarsom per groep: n, oud / nieuw (gem. mm), verhouding, stations > 2 %% verschil\n")
for (g in levels(v$groep)) { x <- v[v$groep == g, ]; if (!nrow(x)) next
  cat(sprintf("   %-8s n = %3d  %7.1f / %7.1f  %.3f  %3d\n", g, nrow(x), mean(x$mm_oud), mean(x$mm_nieuw), sum(x$mm_nieuw) / sum(x$mm_oud),
              sum(abs(x$mm_nieuw / x$mm_oud - 1) > 0.02))) }
v$d_st <- v$mm_nieuw - v$mm_oud; v$d_k <- v$kaart_nieuw - v$kaart_ndb2
cat(sprintf("   kaartverschil in de stationscel tegen stationsverschil: correlatie %.3f, helling %.2f (n = %d); |kaartverschil| %.1f -> %.1f mm na aftrek\n",
            cor(v$d_k, v$d_st), coef(lm(d_k ~ d_st, v))[2], nrow(v), mean(abs(v$d_k)), mean(abs(v$d_k - v$d_st))))
cat(sprintf("   stations met data: oud %d, nieuw %d, in beide %d\n", length(unique(oud$w$station_id[oud$w$value >= -1])),
            length(unique(nw$w$station_id[nw$w$value >= -1])), nrow(s)))
reeks <- function(w) { w <- w[w$station_id < 6000 & w$value >= 0, ]; tapply(w$value / 10, w$datetime, mean) }
ro <- reeks(oud$w); rn <- reeks(nw$w); tt <- intersect(names(ro), names(rn)); ro <- ro[tt]; rn <- rn[tt]
lag <- -12:12; rl <- sapply(lag, function(L) { a <- rn[pmin(pmax(seq_along(rn) + L, 1), length(rn))]; cor(a, ro) })
cat(sprintf("   timing handregenmeters (landelijk uurgemiddelde oud tegen nieuw): hoogste correlatie %.3f bij %+d uur (0 uur: %.3f)\n",
            max(rl), lag[which.max(rl)], rl[lag == 0]))
# per maand de timing (de vaste starturen in productie, #128, kunnen per periode verschillen)
mnd <- substr(tt, 6, 7)
for (m in sort(unique(mnd))) { g <- mnd == m; rlm <- sapply(lag, function(L) { a <- rn[g][pmin(pmax(seq_len(sum(g)) + L, 1), sum(g))]; cor(a, ro[g]) })
  if (lag[which.max(rlm)] != 0) cat(sprintf("     maand %s: hoogste correlatie bij %+d uur (%.3f; 0 uur %.3f)\n", m, lag[which.max(rlm)], max(rlm), rlm[lag == 0])) }

# ---- D. ontbrekende radaruren ----
na_uren <- function(w) { w <- w[w$station_id < 6000, ]; t <- tapply(w$value == -999, w$datetime, mean); names(t)[t == 1] }
no <- na_uren(oud$w); nn <- na_uren(nw$w)
cat(sprintf("\nD. radar ontbreekt (alle handregenmeters -999): productie %d uren, nieuw %d, beide %d; alleen productie: %s; alleen nieuw: %s\n",
            length(no), length(nn), length(intersect(no, nn)), paste(head(setdiff(no, nn), 10), collapse = ","), paste(head(setdiff(nn, no), 10), collapse = ",")))

# ---- E. clutter ----
clut <- as.matrix(read.table(file.path(W, "cluttermap_hires_v3.dat"), sep = ",", header = FALSE))
cs <- read.csv(file.path(W, sprintf("clutterstats_%d_hires_v5.dat", jaar)))
is_cl <- clut[cbind(cel$col, 805 - cel$row)] == 1
f_cl <- cs$Factor[match(paste(cel$col, 805 - cel$row), paste(cs$Row, cs$Col))]
A <- matrix(FALSE, nx, ny); A[cbind(I, J)[is_cl & !is.na(f_cl) & f_cl > 1, , drop = FALSE]] <- TRUE
afst <- matrix(Inf, nx, ny); pa <- which(A, arr.ind = TRUE)
for (r in 0:5) for (di in -r:r) for (dj in -r:r) { if (max(abs(di), abs(dj)) != r) next
  ii <- pa[, 1] + di; jj <- pa[, 2] + dj; ok <- ii >= 1 & ii <= nx & jj >= 1 & jj <= ny; afst[cbind(ii[ok], jj[ok])] <- pmin(afst[cbind(ii[ok], jj[ok])], r) }
ta <- sum(abs(vm[binnen]))
cat("\nE. clutter: zone (afstand tot gecorrigeerde cluttercel), cellen, gem. nieuw / NDB2 (mm), gem. verschil, aandeel som |verschil|\n")
for (z in list(list("cel zelf", afst == 0), list("1 km", afst == 1), list("2-5 km", afst %in% 2:5), list("> 5 km", !is.finite(afst)))) {
  g <- z[[2]] & binnen
  cat(sprintf("   %-9s %6d  %7.1f / %7.1f  %+6.1f  %5.1f %%\n", z[[1]], sum(g), mean(som_n[g]), mean(som_o[g]), mean(vm[g]), 100 * sum(abs(vm[g])) / ta)) }

# ---- F. spaken ----
rs <- numeric(nrow(cel))
for (m in 1:12) { con <- file(file.path(W, "radar", sprintf("%d_data_01h_%d.dat", jaar, m)), "r")
  repeat { x <- readLines(con, n = 100); if (!length(x)) break
    for (r in x) { vv <- suppressWarnings(as.numeric(strsplit(r, ",", fixed = TRUE)[[1]])); vv[is.na(vv) | vv < 0] <- 0; rs <- rs + vv } }
  close(con) }
RA <- matrix(NA_real_, nx, ny); RA[cbind(I, J)] <- rs / 100
sp <- read.csv(file.path(W, sprintf("spokestats_%d_hires_v5.dat", jaar))); sp <- sp[!is.na(sp[, 10]) & sp[, 10] > 1, ]
cat("\nF. spaken: spaaktekort = omgeving (niet-spaak, <= 2 cellen) / spaakcel op de jaarsom; 1 = geen streep, > 1 spaak te laag, < 1 te hoog\n")
varianten <- list("code (rij = 805 - Col, kol = Row)" = cbind(805 - sp$Col, sp$Row), "zonder spiegeling (rij = Col, kol = Row)" = cbind(sp$Col, sp$Row),
                  "getransponeerd (rij = Row, kol = Col)" = cbind(sp$Row, sp$Col))
for (vn in names(varianten)) {
  rc <- varianten[[vn]]; k <- match(paste(rc[, 1], rc[, 2]), paste(cel$row, cel$col)); f <- sp[!is.na(k), 10]; k <- k[!is.na(k)]
  S <- matrix(FALSE, nx, ny); S[cbind(I[k], J[k])] <- TRUE
  tekort <- function(M) sapply(seq_along(k), function(q) { i <- I[k[q]]; j <- J[k[q]]
    ii <- max(1, i - 2):min(nx, i + 2); jj <- max(1, j - 2):min(ny, j + 2)
    o <- M[ii, jj][!S[ii, jj] & binnen[ii, jj]]; o <- o[!is.na(o)]
    if (length(o) < 3 || !binnen[i, j] || mean(o) < 20) NA else mean(o) / max(M[i, j], 0.1) })
  tr <- tekort(RA); tn <- tekort(som_n); to <- tekort(som_o); ok <- !is.na(tr) & !is.na(tn) & !is.na(to)
  vh <- (som_n[cbind(I[k], J[k])] / pmax(som_o[cbind(I[k], J[k])], 0.1))[ok]
  cat(sprintf("   [%s] cellen op land %d, bruikbaar %d: radar %.3f | nieuw %.3f | NDB2 %.3f; correlatie factor - nieuw/NDB2 %.3f\n", vn,
              length(k), sum(ok), median(tr[ok]), median(tn[ok]), median(to[ok]), cor(f[ok], vh)))
  b <- cut(f[ok], c(1, 1.03, 1.06, 1.10, 1.20, Inf))
  for (lv in levels(b)) { g <- b == lv; if (!any(g)) next
    cat(sprintf("       factor %-11s n %5d  nieuw/NDB2 %.3f  tekort radar %.3f  nieuw %.3f  NDB2 %.3f\n", lv, sum(g), median(vh[g]),
                median(tr[ok][g]), median(tn[ok][g]), median(to[ok][g]))) }
  if (vn == names(varianten)[1]) cat(sprintf("       correlatie per cel: tekort radar (jaar) tegen oude factor %.3f\n", cor(tr[ok], f[ok])))
}

# ---- G. events ----
cat("\nG. validatie-events: per uur landelijk gemiddelde nieuw / NDB2 (mm), statuscode; Cabauw (AWS 6348): station nieuw (oud) / kaart nieuw / NDB2\n")
c6348 <- ij(nw$st$cellnrs[nw$st$id == 6348])
wn <- nw$w[nw$w$station_id == 6348, ]; wo <- oud$w[oud$w$station_id == 6348, ]
for (e in intersect(EV, names(cab))) {
  vorige <- format(as.Date(e) - 1)
  an <- cab[[e]]$n; ao <- cab[[e]]$o
  cat(sprintf("   %s: dagsom landelijk nieuw %.2f / NDB2 %.2f mm; Cabauw dagsom kaart nieuw %.1f / NDB2 %.1f mm\n", e,
              mean(rowSums(an, dims = 2)[binnen]) / 100, mean(rowSums(ao, dims = 2)[binnen]) / 100,
              sum(an[c6348[1], c6348[2], ]) / 100, sum(ao[c6348[1], c6348[2], ]) / 100))
  for (hh in 1:48) {                                        # dag ervoor 01:00 t/m eventdag 24:00
    dg <- if (hh <= 24) vorige else e; h <- (hh - 1) %% 24 + 1
    if (is.null(cab[[dg]])) next
    an <- cab[[dg]]$n; ao <- cab[[dg]]$o
    lab <- label(as.POSIXct(dg, tz = "GMT") + 3600 * h)
    gn <- mean(an[, , h][binnen]) / 100; go <- mean(ao[, , h][binnen]) / 100
    sn_ <- wn$value[wn$datetime == lab]; so_ <- wo$value[wo$datetime == lab]
    kn <- an[c6348[1], c6348[2], h] / 100; ko <- ao[c6348[1], c6348[2], h] / 100
    if (gn >= 0.05 || go >= 0.05 || kn >= 0.5 || ko >= 0.5)
      cat(sprintf("     %s code %s  land %6.2f / %6.2f   Cabauw station %5s (%5s)  kaart %6.2f / %6.2f\n", lab, pu$code[pu$uur == lab], gn, go,
                  if (length(sn_)) format(mm(sn_)) else "-", if (length(so_)) format(mm(so_)) else "-", kn, ko))
  }
}
cat(sprintf("\nklaar: %.1f min; uitvoer in %s (per_uur.csv, per_maand.csv, stations.csv, jaarsom.png)\n",
            as.numeric(difftime(Sys.time(), t0, units = "mins")), uit))
