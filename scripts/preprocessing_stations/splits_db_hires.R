# splits databases naar jaarlijks
require(RSQLite)

# 2026-10-14: setwd uit; het script draait in de werkmap van stap 13 (output/work/stations/stap13/)
# setwd('R:/pr/2197_50/stations/')

# 2026-10-14: periode 2013-2018 (#106; was: years <- seq(200,2013), dat maakte ~1 800 lege db's)
years <- seq(2013,2018)
# 2026-11-10: optie --jaren=2014,2015: alleen db's voor die jaren (notebook per periode)
optie_jaren <- grep("^--jaren=", commandArgs(trailingOnly = TRUE), value = TRUE)
if (length(optie_jaren) > 0) {
  years <- sort(as.integer(strsplit(sub("^--jaren=", "", optie_jaren[1]), ",", fixed = TRUE)[[1]]))
  stopifnot(!anyNA(years), all(years %in% 2013:2018))
}

# 2026-10-14: db van 2013-2018 (was: db_in <- '2008-2013_uurwaarden.db')
db_in <- '2013-2018_uurwaarden.db'

drv <- dbDriver("SQLite")

conn.in <- dbConnect(drv,dbname=db_in)  
stations_table <- dbGetQuery(conn.in, statement="SELECT * FROM stations")

for(year in years){
  
  if(file.exists(paste(year,'_uurwaarden.db',sep=""))) file.remove(paste(year,'_uurwaarden.db',sep=""))
  
  if(year==2008) startdate <- paste(year,'-03-17 14:00',sep="") else startdate <- paste(year,'-01-01 00:00',sep="")
  # 2026-10-14: uitzondering voor het laatste productiejaar 2013 uit; nu loopt elk jaar t/m 01-01 00:00 van het
  # volgende jaar, ook 2018 (t/m 2019-01-01 00:00, I-2018)
  # if(year==2013) enddate <- paste(year,'-12-31 23:00',sep="") else enddate <- paste(year+1,'-01-01 00:00',sep="")
  enddate <- paste(year+1,'-01-01 00:00',sep="")
  
  db_out <- paste(year,'_uurwaarden.db',sep="")
  conn.out <- dbConnect(drv, dbname=db_out)
  dbWriteTable(conn.out,"stations",stations_table,append=FALSE,row.names=FALSE)      
  
  query <- paste("SELECT * FROM neerslag WHERE datetime BETWEEN \"",startdate,"\" AND \"",enddate,"\"",sep="")  
  jaartabel <- dbGetQuery(conn.in,query)
  
  dbWriteTable(conn.out,"neerslag",jaartabel,append=FALSE,row.names=FALSE)      
  dbDisconnect(conn.out)
  
}

dbDisconnect(conn.in)
dbUnloadDriver(drv)


