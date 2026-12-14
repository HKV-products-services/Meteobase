# merge files with radar data at station locatinos

# 2026-10-14: setwd uit; het script draait in de werkmap output/work/radar/stap12/ met kopieën van de jaarbestanden
# setwd('R:/pr/2197_50/')

# hires
# 2026-10-14: periode 2013-2018 (was: years <- seq(2008,2013))
years <- seq(2013,2018)
# 2026-11-10: optie --jaren=2014,2015 (aaneensluitend): alleen die jaren samenvoegen (notebook per periode)
optie_jaren <- grep("^--jaren=", commandArgs(trailingOnly = TRUE), value = TRUE)
if (length(optie_jaren) > 0) {
  years <- sort(as.integer(strsplit(sub("^--jaren=", "", optie_jaren[1]), ",", fixed = TRUE)[[1]]))
  stopifnot(!anyNA(years), all(years %in% 2013:2018), all(diff(years) == 1))
}
outf <- paste('data_01h_dagstations_hires.dat')
ending <- '_data_01h_dagstations.dat'

# lores
# 2026-10-14: lores-blok uit; het overschreef het hires-blok hierboven (#127)
# years <- seq(2000,2008)
# outf <- paste('data_01h_dagstations_lores.dat')
# ending <- '_data_01h_dagstations_lores.dat'

for(year in years){  
  print(year)
  uurwaarden <- read.table(paste(year,ending, sep=""), header=F,sep=",")
  stations <- as.vector(uurwaarden[1,])
  uurwaarden <- uurwaarden[2:nrow(uurwaarden),]
  if(year==years[1]){
    write.table(stations,file=outf, row.names=F, col.names=F, sep=",",quote=F,append=F)
    write.table(uurwaarden, file=outf, row.names=F, col.names=F, quote=F, sep=",",append=T)
  }else{
    write.table(uurwaarden, file=outf, row.names=F, col.names=F, quote=F, sep=",",append=T)    
  }
}