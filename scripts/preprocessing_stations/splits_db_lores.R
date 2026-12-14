# splits databases naar jaarlijks
require(RSQLite)

setwd('D:/Archief/2197.10/data_warta/Ruud/2000R:/pr/2197_50/stations/')

years <- seq(2000,2008)

db_in <- '2000-2008_uurwaarden.db'

drv <- dbDriver("SQLite")

conn.in <- dbConnect(drv,dbname=db_in)  
stations_table <- dbGetQuery(conn.in, statement="SELECT * FROM stations")

for(year in years){
  
  if(file.exists(paste(year,'_uurwaarden_lores.db',sep=""))) file.remove(paste(year,'_uurwaarden_lores.db',sep=""))
  
  if(year==2000) startdate <- paste(year,'-01-01 01:00',sep="") else startdate <- paste(year,'-01-01 00:00',sep="")
  if(year==2008) enddate <- paste(year,'-03-18 00:00',sep="") else enddate <- paste(year+1,'-01-01 00:00',sep="")
  
  db_out <- paste(year,'_uurwaarden_lores.db',sep="")
  conn.out <- dbConnect(drv, dbname=db_out)
  dbWriteTable(conn.out,"stations",stations_table,append=FALSE,row.names=FALSE)      
  
  query <- paste("SELECT * FROM neerslag WHERE datetime BETWEEN \"",startdate,"\" AND \"",enddate,"\"",sep="")  
  jaartabel <- dbGetQuery(conn.in,query)
  
  dbWriteTable(conn.out,"neerslag",jaartabel,append=FALSE,row.names=FALSE)      
  dbDisconnect(conn.out)
  
}

dbDisconnect(conn.in)
dbUnloadDriver(drv)


