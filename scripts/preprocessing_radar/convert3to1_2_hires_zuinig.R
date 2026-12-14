###############################################################################
# Zuinige variant van stap 3 (2026-10-13): draait convert3to1_2_hires.R ONGEWIJZIGD, met een zuinigere read.table.
#
# Gebruik: Rscript convert3to1_2_hires_zuinig.R <jaar> <pad/>   (zelfde argumenten als het origineel)
#
# Waarom: het origineel leest <jaar>_data_03h.dat met read.table() zonder colClasses. R leest dan eerst alle
# 8 760 x 50 752 waarden als tekst in en zet ze daarna om; dat kost voor een heel jaar ~8 GB werkgeheugen
# (gemeten 2013). Deze variant definieert een eigen read.table() die het bestand in blokken direct als gehele
# getallen inleest in een matrix (uren x cellen, ~1,8 GB; het hele proces ~2,2 GB). Omdat die functie in de
# globale omgeving staat, gebruikt het origineel (via source) deze in plaats van utils::read.table.
#
# Waarom gelijk: het origineel gebruikt van 'data' alleen nrow(data), ncol(data) en data[, col]. Voor deze
# integer-matrix geven die dezelfde getallen als voor het data.frame van read.table (alle kolommen integer).
# Getoetst 2026-10-13: tempres_2019.asc byte voor byte gelijk (md5) aan de uitvoer van het origineel; 2013: de
# eerste 553 cellen gelijk aan een (afgebroken) run van het origineel.
###############################################################################

read.table <- function(file, sep = ",", ...) {
  # aantal regels tellen zonder het bestand in het geheugen te laden
  con <- file(file, "rb")
  n_regels <- 0
  repeat {
    blok <- readBin(con, "raw", 64 * 1024^2)
    if (length(blok) == 0) break
    n_regels <- n_regels + sum(blok == as.raw(10L))
  }
  close(con)
  n_kol <- length(strsplit(readLines(file, n = 1), sep, fixed = TRUE)[[1]])
  cat(sprintf("zuinig inlezen: %d regels x %d kolommen\n", n_regels, n_kol))
  m <- matrix(NA_integer_, nrow = n_regels, ncol = n_kol)
  con <- file(file, "r")
  rij <- 0
  repeat {
    regels <- readLines(con, n = 200)
    if (length(regels) == 0) break
    v <- scan(text = regels, what = integer(), sep = sep, quiet = TRUE)
    if (length(v) != length(regels) * n_kol) {
      close(con)
      stop("onverwacht aantal waarden in regel ", rij + 1, "-", rij + length(regels))
    }
    m[rij + seq_along(regels), ] <- matrix(v, ncol = n_kol, byrow = TRUE)
    rij <- rij + length(regels)
  }
  close(con)
  if (rij != n_regels) stop("gelezen regels ", rij, ", verwacht ", n_regels)
  m
}

# het origineel staat in dezelfde map als dit script
eigen_pad <- sub("^--file=", "", grep("^--file=", commandArgs(trailingOnly = FALSE), value = TRUE))
origineel <- file.path(dirname(normalizePath(eigen_pad)), "convert3to1_2_hires.R")

invisible(gc(reset = TRUE))
t0 <- Sys.time()
source(origineel)
g <- gc()
cat(sprintf("klaar: jaar %s, %.1f min, piekgeheugen R %.0f MB\n", commandArgs(trailingOnly = TRUE)[1],
            as.numeric(difftime(Sys.time(), t0, units = "mins")), sum(g[, ncol(g)])))
