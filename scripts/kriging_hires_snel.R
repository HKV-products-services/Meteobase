###############################################################################
# Snelle variant van de kriging (2026-10-16): draait kriging_hires.R en kriging_core_algorithm.R ONGEWIJZIGD,
# met een eigen krige() die het rekenwerk overslaat in uren waarin KED toch niets oplevert.
#
# Gebruik: Rscript kriging_hires_snel.R <jaar> <maand> <pad/>   (zelfde argumenten als het origineel)
#
# Waarom: kriging_core_algorithm.R (r.74) draait KED, krige(ground~1+radar, ...), ook in uren waarin de radarwaarde
# op alle gebruikte stations 0 is. Het trendstelsel is dan singulier: gstat::krige rekent ~260-700 s per uur en geeft
# voor alle cellen var1.pred = NA, zonder fout of waarschuwing. kriging_hires.R (r.264-265) vult die NA daarna met
# IDW, dus het uurresultaat is de IDW-kaart. In 2014 vallen 295 van 8 760 uren in deze groep (radar op alle stations
# 0); ze kosten ~3/4 van de rekentijd. Deze variant definieert een eigen krige() die in dat geval direct het object
# teruggeeft dat gstat::krige zou geven (zelfde klasse, grid en kolommen var1.pred en var1.var, alles NA). Omdat de
# functie in de globale omgeving staat, gebruikt het origineel (via source) deze in plaats van gstat::krige. In alle
# andere gevallen wordt gstat::krige ongewijzigd aangeroepen. idw() wordt niet geraakt: die roept binnen gstat zijn
# eigen krige aan. Alleen radar = 0 wordt overgeslagen: bij een constante radar ongelijk aan 0 geeft gstat soms wel
# waarden (constante 7 en 0,01) en soms alles NA (constante 1); die gevallen gaan dus naar gstat::krige.
#
# Waarom gelijk: getoetst 2026-10-16 (gstat 2.1.2, sp 2.1.4, R 4.1.3). Voor 2014-06-01 07:00 (overgeslagen) en 08:00
# (gewone KED) zijn ked.matrix, idw.matrix en result.matrix identical() aan die van het origineel. Voor 3 andere
# uren met radar 0 op de stations (2014-09-17 09:00, 2014-01-22 01:00, 2014-12-18 08:00; 1, 5 en 36 natte
# stations) gaf gstat::krige alles NA en was het volledige krige-object identical() aan krige_alles_na(). Op deelgrids
# ook identical() met NA-radar in gridcellen. NDB2_20140601.nc lagen 1-16 (01:00-16:00) en de statuscodes in het
# sessielog zijn identiek aan een run van het origineel.
###############################################################################

# Object dat gstat::krige (gstat 2.1.2, predict.gstat zonder nsim) teruggeeft als alle voorspellingen NA zijn,
# voor newdata als SpatialPixelsDataFrame (geen fullgrid). Volgt predict.gstat stap voor stap, ook de route voor
# gridcellen met NA in een voorspeller (valid.pattern), want die geeft andere rij- en coordinaatnamen.
krige_alles_na <- function(formula, locations, newdata, ...) {
  loc <- sp::coordinates(newdata)
  namen <- dimnames(loc)[[2]]
  voorspellers <- all.vars(formula[[3]])
  geldig <- !apply(is.na(cbind(loc, as.matrix(newdata@data[, voorspellers, drop = FALSE]))), 1, any)
  if (all(geldig)) {
    ret <- data.frame(cbind(loc, matrix(NA_real_, nrow(loc), 2)))
  } else {
    ret_geldig <- data.frame(cbind(as.matrix(loc[geldig, ]), matrix(NA_real_, sum(geldig), 2)))
    ret <- data.frame(matrix(NA, length(geldig), ncol(ret_geldig)))
    ret[, 1:ncol(loc)] <- loc
    ret[geldig, ] <- ret_geldig
  }
  names(ret) <- c(namen, "var1.pred", "var1.var")
  sp::coordinates(ret) <- namen
  ret <- methods::new("SpatialPixelsDataFrame",
                      methods::new("SpatialPixels", methods::as(ret, "SpatialPoints"), grid = newdata@grid,
                                   grid.index = newdata@grid.index, bbox = newdata@bbox),
                      data = ret@data, coords.nrs = ret@coords.nrs)
  methods::slot(ret, "proj4string") <- methods::slot(newdata, "proj4string")
  ret
}

# Alleen overslaan in het geval dat getoetst is: radar op alle stations 0 (niet NA), newdata een
# SpatialPixelsDataFrame zonder fullgrid, en minstens 2 gridcellen met geldige voorspellers. Een constante radar
# ongelijk aan 0 gaat wel naar gstat::krige: die geeft dan geen NA (getoetst 2026-10-16, constante 7).
krige <- function(formula, locations, newdata, ...) {
  radar <- if (methods::is(locations, "Spatial") && "radar" %in% names(locations)) locations$radar else NULL
  overslaan <- length(radar) >= 2 && !anyNA(radar) && all(radar == 0) &&
    methods::is(newdata, "SpatialPixelsDataFrame") && !sp::fullgrid(newdata) &&
    all(all.vars(formula[[3]]) %in% names(newdata)) &&
    sum(stats::complete.cases(newdata@data[, all.vars(formula[[3]]), drop = FALSE])) >= 2
  if (overslaan) {
    cat("\t snel: KED overgeslagen, radar constant op stations\n")
    return(krige_alles_na(formula, locations, newdata, ...))
  }
  gstat::krige(formula, locations, newdata, ...)
}

# het origineel staat in dezelfde map als dit script
eigen_pad <- sub("^--file=", "", grep("^--file=", commandArgs(trailingOnly = FALSE), value = TRUE))
origineel <- file.path(dirname(normalizePath(eigen_pad)), "kriging_hires.R")

t0 <- Sys.time()
source(origineel)
cat(sprintf("klaar: jaar %s maand %s, %.1f min\n", commandArgs(trailingOnly = TRUE)[1],
            commandArgs(trailingOnly = TRUE)[2], as.numeric(difftime(Sys.time(), t0, units = "mins"))))
