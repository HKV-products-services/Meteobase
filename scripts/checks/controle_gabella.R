# Formaatcontrole van een gefilterd radarjaarbestand (Gabella-filter, collega) tegen het origineel (stap 4), 2026-10-22.
#
# Gebruik (vanuit de hoofdmap van de repo):
#   pixi run Rscript scripts/checks/controle_gabella.R <origineel> <gefilterd> <datetimes> <cellen> [<uitmap>]
#   <origineel>  <jaar>_data_01h.dat uit stap 4 (uur x 50 752 landcellen, gehele getallen in 0,01 mm, NA = ontbrekend)
#   <gefilterd>  hetzelfde bestand na het Gabella-filter
#   <datetimes>  <jaar>_datetimes.dat (kop "datetimes", een regel per uur, einde van het uur in UTC)
#   <cellen>     locaties/cells_hires_RD_all.dat (kolom k = de k-de rij met land == 1)
#   <uitmap>     optioneel: per_cel.csv (jaarsom origineel en gefilterd per landcel), verschil.png (kaart)
#
# Controles (FOUT = de controle mislukt, exit 1); daarna kan stap 6 (jaar -> maanden) het bestand gebruiken:
#   1. evenveel regels als het origineel en als de tijdas (aantal uren)
#   2. elke regel 50 752 waarden, gescheiden door komma's (zelfde opbouw als het origineel)
#   3. alleen gehele getallen >= 0 of NA (geen decimalen, geen negatieve waarden, geen andere tekst)
#   4. waar het origineel NA heeft (geen radar), heeft het gefilterde bestand ook NA
# Ter informatie (geen FOUT):
#   5. nieuwe NA's (in het origineel een getal), aantal veranderde, verlaagde en verhoogde waarden; uren met een
#      verandering; som over alle cellen en uren origineel / gefilterd
#   6. per cel: de cellen waarin het filter de jaarsom het meest verlaagt (met RD en lat/lon), en de vaste
#      toetspunten: IJsselstein (#142), Cabauw (AWS 6348, #133), Petten (bij handregenmeter 16), en de clutterkaart v3
# Leest alleen; schrijft alleen in <uitmap>.

args <- commandArgs(trailingOnly = TRUE)
if (!length(args) %in% c(4, 5)) stop("gebruik: <origineel> <gefilterd> <datetimes> <cellen> [<uitmap>]")
p_oud <- args[1]; p_nieuw <- args[2]; p_dt <- args[3]; p_cel <- args[4]; uit <- if (length(args) == 5) args[5] else NA
for (p in c(p_oud, p_nieuw, p_dt, p_cel)) if (!file.exists(p)) stop("bestand ontbreekt: ", p)
t0 <- Sys.time()

cel <- subset(read.table(p_cel, header = TRUE), land == 1)
n_kol <- nrow(cel)
dt <- readLines(p_dt, warn = FALSE)
if (dt[1] != "datetimes") stop("tijdas zonder kop 'datetimes': ", p_dt)
dt <- dt[-1]

geslaagd <- TRUE
meld <- function(ok, tekst) { cat(if (ok) "  OK   " else "  FOUT ", tekst, "\n", sep = ""); if (!ok) geslaagd <<- FALSE }
info <- function(tekst) cat("  info ", tekst, "\n", sep = "")
lijst <- function(x, n = 6) if (length(x) == 0) "-" else paste0(paste(head(x, n), collapse = ", "), if (length(x) > n) sprintf(" ... (%d)", length(x)) else "")

cat(sprintf("Formaatcontrole Gabella: %s\n  tegen %s\n  %d landcellen, %d uren in de tijdas (%s t/m %s)\n", p_nieuw, p_oud, n_kol, length(dt),
            substr(dt[1], 1, 16), substr(dt[length(dt)], 1, 16)))

som_oud <- som_nieuw <- numeric(n_kol)
regels_oud <- regels_nieuw <- 0
fout_kol <- fout_tekst <- fout_na <- integer(0)
n_nieuw_na <- n_anders <- n_lager <- n_hoger <- 0
uur_anders <- integer(0)
c_oud <- file(p_oud, "r"); c_nieuw <- file(p_nieuw, "r")
repeat {
  a <- readLines(c_oud, n = 200); b <- readLines(c_nieuw, n = 200)
  regels_oud <- regels_oud + length(a); regels_nieuw <- regels_nieuw + length(b)
  if (length(a) == 0 && length(b) == 0) break
  m <- min(length(a), length(b))
  if (m == 0) next
  for (q in seq_len(m)) {
    u <- regels_oud - length(a) + q                                   # uurnummer (regel)
    xa <- suppressWarnings(as.numeric(strsplit(a[q], ",", fixed = TRUE)[[1]]))
    som_oud <- som_oud + ifelse(is.na(xa), 0, xa)                     # origineel telt altijd mee, ook bij een afgekeurde regel
    if (grepl("[^0-9NA,]", b[q]) || grepl("N(?!A)|(?<!N)A", b[q], perl = TRUE)) { fout_tekst <- c(fout_tekst, u); next }
    vb <- strsplit(b[q], ",", fixed = TRUE)[[1]]
    if (length(vb) != n_kol) { fout_kol <- c(fout_kol, u); next }
    xb <- suppressWarnings(as.numeric(vb))
    if (any(vb != "NA" & is.na(xb))) { fout_tekst <- c(fout_tekst, u); next }
    if (any(is.na(xa) & !is.na(xb))) fout_na <- c(fout_na, u)
    nieuw_na <- !is.na(xa) & is.na(xb)
    n_nieuw_na <- n_nieuw_na + sum(nieuw_na)
    beide <- !is.na(xa) & !is.na(xb)
    d <- xb[beide] - xa[beide]
    n_anders <- n_anders + sum(d != 0); n_lager <- n_lager + sum(d < 0); n_hoger <- n_hoger + sum(d > 0)
    if (any(d != 0) || any(nieuw_na)) uur_anders <- c(uur_anders, u)
    xb[is.na(xb)] <- 0
    som_nieuw <- som_nieuw + xb
  }
}
close(c_oud); close(c_nieuw)

cat("1. Aantal regels\n")
meld(regels_nieuw == regels_oud && regels_nieuw == length(dt),
     sprintf("gefilterd %d regels, origineel %d, tijdas %d uren", regels_nieuw, regels_oud, length(dt)))
cat("2. Opbouw per regel\n")
meld(length(fout_kol) == 0, sprintf("elke regel %d waarden (afwijkend in %d regels: %s)", n_kol, length(fout_kol), lijst(fout_kol)))
cat("3. Waarden\n")
meld(length(fout_tekst) == 0, sprintf("alleen gehele getallen >= 0 of NA (afwijkend in %d regels: %s)", length(fout_tekst), lijst(fout_tekst)))
cat("4. Ontbrekende radar blijft ontbrekend\n")
meld(length(fout_na) == 0, sprintf("NA in het origineel is NA in het gefilterde bestand (afwijkend in %d regels: %s)", length(fout_na),
                                   lijst(if (length(fout_na)) substr(dt[fout_na], 1, 16) else character(0))))

cat("5. Wat het filter veranderde (ter informatie)\n")
info(sprintf("veranderde waarden: %.0f (lager %.0f, hoger %.0f); nieuwe NA's: %.0f; uren met een verandering: %d van %d",
             n_anders, n_lager, n_hoger, n_nieuw_na, length(unique(uur_anders)), regels_nieuw))
info(sprintf("som over alle cellen en uren: origineel %.0f mm, gefilterd %.0f mm (verhouding %.4f); landelijk gemiddelde jaarsom %.1f -> %.1f mm",
             sum(som_oud) / 100, sum(som_nieuw) / 100, sum(som_nieuw) / max(sum(som_oud), 1), mean(som_oud) / 100, mean(som_nieuw) / 100))
if (n_hoger > 0) info("LET OP: het filter verhoogt waarden; Gabella hoort clutter alleen te verwijderen of te verlagen")

cat("6. Per cel (ter informatie)\n")
d_cel <- (som_nieuw - som_oud) / 100
o <- order(d_cel)[1:min(12, sum(d_cel < 0))]
if (length(o) && sum(d_cel < 0) > 0) {
  info("cellen met de grootste verlaging van de jaarsom (kolom, RD x / y, lat / lon, origineel -> gefilterd mm):")
  for (k in o) info(sprintf("   %5d  %6d %6d  %.3f %.3f  %8.1f -> %8.1f", k, cel$rdx[k], cel$rdy[k], cel$lat[k], cel$lon[k], som_oud[k] / 100, som_nieuw[k] / 100))
} else info("geen cel met een lagere jaarsom")
toetspunt <- function(naam, rdx, rdy) {
  k <- which.min((cel$rdx - rdx)^2 + (cel$rdy - rdy)^2)
  info(sprintf("   %-32s kolom %5d: %8.1f -> %8.1f mm", naam, k, som_oud[k] / 100, som_nieuw[k] / 100))
}
info("vaste toetspunten (jaarsom origineel -> gefilterd):")
toetspunt("IJsselstein (#142)", 133725, 447793)
toetspunt("Cabauw, AWS 6348 (#133)", 122725, 441793)
toetspunt("Petten, cel naast handregenmeter 16", 104725, 529793)
p_clut <- file.path(dirname(p_cel), "cluttermap_hires_v3.dat")
if (file.exists(p_clut)) {
  clut <- as.matrix(read.table(p_clut, sep = ",", header = FALSE))
  is_cl <- clut[cbind(cel$col, 805 - cel$row)] == 1                    # oriëntatie van Corrections()
  info(sprintf("clutterkaart v3 (%d landcellen): jaarsom gemiddeld %.1f -> %.1f mm; overige cellen %.1f -> %.1f mm", sum(is_cl),
               mean(som_oud[is_cl]) / 100, mean(som_nieuw[is_cl]) / 100, mean(som_oud[!is_cl]) / 100, mean(som_nieuw[!is_cl]) / 100))
}

if (!is.na(uit)) {
  dir.create(uit, recursive = TRUE, showWarnings = FALSE)
  write.csv(data.frame(kolom = seq_len(n_kol), cellnr = cel$cellnr, rdx = cel$rdx, rdy = cel$rdy, lat = cel$lat, lon = cel$lon,
                       origineel_mm = som_oud / 100, gefilterd_mm = som_nieuw / 100), file.path(uit, "per_cel.csv"), row.names = FALSE)
  if (requireNamespace("fields", quietly = TRUE)) {
    nx <- 282L; ny <- 345L
    M <- matrix(NA_real_, nx, ny); M[cbind((cel$rdx - 10725) / 1000 + 1, (cel$rdy - 291793) / 1000 + 1)] <- d_cel
    g <- max(abs(quantile(d_cel, c(0.001, 0.999))), 1)
    png(file.path(uit, "verschil.png"), width = 1200, height = 1400, res = 150)
    fields::image.plot(pmax(pmin(M, g), -g), zlim = c(-g, g), col = colorRampPalette(c("darkred", "white", "darkblue"))(64),
                       main = "jaarsom gefilterd - origineel (mm)", axes = FALSE, asp = ny / nx)
    invisible(dev.off())
  }
  info(sprintf("uitvoer: %s (per_cel.csv, verschil.png)", uit))
}
info(sprintf("controle: %.1f min", as.numeric(difftime(Sys.time(), t0, units = "mins"))))
cat(if (geslaagd) "\nALLE CONTROLES GESLAAGD\n" else "\nEEN OF MEER CONTROLES MISLUKT\n")
quit(status = if (geslaagd) 0 else 1)
