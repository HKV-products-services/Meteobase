###############################################################################
# Zuinige variant van stap 4 (2026-10-14): draait write_matrix_asrows.R ONGEWIJZIGD, met een zuinigere read.table.
#
# Gebruik: Rscript write_matrix_asrows_zuinig.R <jaar> <pad/>   (zelfde argumenten als het origineel)
#
# Waarom: het origineel leest tempres_<jaar>.asc (50 752 cellen x 8 760 uren) met read.table() zonder colClasses.
# R leest dan eerst alles als tekst in; dat kost voor een heel jaar ~8 GB werkgeheugen (gemeten bij hetzelfde
# inlezen in stap 3). Deze variant definieert een eigen read.table() die in blokken direct gehele getallen inleest
# in een matrix (cellen x uren, ~1,8 GB). Omdat die functie in de globale omgeving staat, gebruikt het origineel
# (via source) deze in plaats van utils::read.table.
#
# Waarom gelijk: tempres_<jaar>.asc bevat alleen gehele getallen en NA (stap 3 rondt af met round(); gecontroleerd
# 2026-10-14 voor alle jaren). Het origineel gebruikt van 'data' alleen dim(data)[2] en data[, d]; voor deze
# integer-matrix geven die dezelfde getallen als voor het data.frame van read.table.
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
    v <- scan(text = regels, what = integer(), sep = sep, quiet = TRUE)   # "NA" wordt NA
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
origineel <- file.path(dirname(normalizePath(eigen_pad)), "write_matrix_asrows.R")

invisible(gc(reset = TRUE))
t0 <- Sys.time()
source(origineel)
g <- gc()
cat(sprintf("klaar: jaar %s, %.1f min, piekgeheugen R %.0f MB\n", commandArgs(trailingOnly = TRUE)[1],
            as.numeric(difftime(Sys.time(), t0, units = "mins")), sum(g[, ncol(g)])))
