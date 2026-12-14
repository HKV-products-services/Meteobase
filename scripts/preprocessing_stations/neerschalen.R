library(RSQLite)

# 2026-10-14: setwd uit; het script draait in de werkmap output/work/stations/stap13/ met kopieën van de db's
# setwd('D:/2197.50/scripts')

# 2026-10-14: hires aan, lores uit (#127) (was: hires=F, lores=T)
hires=T
lores=F

# 2026-11-10: optie --jaren=2014,2015 (aaneensluitend, binnen 2013-2018): alleen die jaren neerschalen (notebook per
# periode; de radar van stap 12 bevat dan alleen die jaren). Zonder optie 2013-2018, zoals voorheen. Aan de randen
# van de gekozen jaren vallen de vensters weg die over de jaargrens lopen (1 jan 01-08 h, 31 dec 09-24 h).
optie_jaren <- grep("^--jaren=", commandArgs(trailingOnly = TRUE), value = TRUE)

if(hires){
  # 2026-10-14: periode 2013-2018 (was: years <- seq(2008,2013))
  years <- seq(2013,2018)
  if (length(optie_jaren) > 0) {   # 2026-11-10
    years <- sort(as.integer(strsplit(sub("^--jaren=", "", optie_jaren[1]), ",", fixed = TRUE)[[1]]))
    stopifnot(!anyNA(years), all(years %in% 2013:2018), all(diff(years) == 1))
  }
  # 2026-11-16: optie --periode=2014-04,2014-08 (eerste en laatste maand van de radar in data_01h_dagstations_hires.dat):
  # alleen de dagwaarden van die maanden neerschalen. Het radarbestand begint dan bij het uur dat eindigt op de 1e van
  # de eerste maand 00:00 (zonder optie: 1 januari van het eerste jaar). Gaat voor --jaren.
  van_dag <- as.Date(sprintf("%d-01-01", years[1]))
  tot_dag <- as.Date(sprintf("%d-12-31", years[length(years)]))
  optie_periode <- grep("^--periode=", commandArgs(trailingOnly = TRUE), value = TRUE)
  if (length(optie_periode) > 0) {
    p <- strsplit(sub("^--periode=", "", optie_periode[1]), ",", fixed = TRUE)[[1]]
    stopifnot(length(p) == 2)
    van_dag <- as.Date(paste0(p[1], "-01"))
    tot_dag <- seq(as.Date(paste0(p[2], "-01")), by = "month", length.out = 2)[2] - 1   # laatste dag van de maand
    stopifnot(!is.na(van_dag), !is.na(tot_dag), van_dag < tot_dag)
    years <- seq(as.integer(format(van_dag, "%Y")), as.integer(format(tot_dag, "%Y")))
    stopifnot(all(years %in% 2013:2018))
  }
  # hires radar starts at 2008-03-17 14:00
  # 2026-10-14: eerste venster 2013-01-01 09:00 (NL) / 07:00 (DE), laatste 2018-12-31 08:00 / 06:00
  # timestampsNL <- seq(from=ISOdate(years[1],3,18,9),to=ISOdate(years[length(years)],12,31,8),by=3600)
  # timestampsDE <- seq(from=ISOdate(years[1],3,18,7),to=ISOdate(years[length(years)],12,31,6),by=3600)
  # 2026-11-16: van_dag en tot_dag (--periode); zonder optie gelijk aan de twee regels hieronder
  # timestampsNL <- seq(from=ISOdate(years[1],1,1,9),to=ISOdate(years[length(years)],12,31,8),by=3600)
  # timestampsDE <- seq(from=ISOdate(years[1],1,1,7),to=ISOdate(years[length(years)],12,31,6),by=3600)
  timestampsNL <- seq(from=as.POSIXct(paste(van_dag,"09:00"),tz="GMT"),to=as.POSIXct(paste(tot_dag,"08:00"),tz="GMT"),by=3600)
  timestampsDE <- seq(from=as.POSIXct(paste(van_dag,"07:00"),tz="GMT"),to=as.POSIXct(paste(tot_dag,"06:00"),tz="GMT"),by=3600)
  uurwaarden <- read.table(paste("data_01h_dagstations_hires.dat", sep=""), header=F,sep=",")
  # 2026-10-14: het radarbestand begint bij het uur dat eindigt op 2013-01-01 00:00 (rij 1), dus 09:00 = rij 10 en
  # 07:00 = rij 8 (#128)
  # starthourNL <- 20 # from 14:00 to 9:00 the next morning
  # starthourDE <- 18
  starthourNL <- 10
  starthourDE <- 8
  # 2026-10-14: db's van 2013-2018 (was: '2008-2013_dagwaarden.db', '2008-2013_uurwaarden.db')
  db_dag <- '2013-2018_dagwaarden.db'
  db_uur <- '2013-2018_uurwaarden.db'
  dagstations <- read.table(paste("dagstations_met_kolomnrs_hires.csv", sep=""),header=T,sep=",")
  allestations <- read.table(paste("alle_stations_met_kolomnrs_hires.csv", sep=""),header=T,sep=",")
}
if(lores){
  #lores radar ends at 2008-03-17 13:00
  years <- seq(2000,2008)
  timestampsNL <- seq(from=ISOdate(years[1],1,1,9),to=ISOdate(years[length(years)],03,17,8),by=3600)
  timestampsDE <- seq(from=ISOdate(years[1],1,1,7),to=ISOdate(years[length(years)],03,17,6),by=3600)
  uurwaarden <- read.table(paste("data_01h_dagstations_lores.dat", sep=""), header=F,sep=",")
  starthourNL <- 10
  starthourDE <- 8
  db_dag <- '2000-2008_dagwaarden.db'
  db_uur <- '2000-2008_uurwaarden.db'
  dagstations <- read.table(paste("dagstations_met_kolomnrs_lores.csv", sep=""),header=T,sep=",")
  allestations <- read.table(paste("alle_stations_met_kolomnrs_lores.csv", sep=""),header=T,sep=",")
}

# split between Dutch and German daily stations
stations <- as.vector(uurwaarden[1,])
stat <- rep(NA,length(stations))
for(i in seq(length(stations))){ 
  stat[i] <- as.numeric(substr(as.vector(stations[[i]]),3,nchar(as.vector(stations[[i]] ))))
}
indNL <- which(stat<2e5)
indDE <- which(stat>2e5)
uurwaarden <- uurwaarden[2:nrow(uurwaarden),]
uurwaardenNL <- uurwaarden[,indNL]
uurwaardenDE <- uurwaarden[,indDE]
stationsNL <- stations[indNL]
stationsDE <- stations[indDE]
rm(uurwaarden)

# calculate number of days in the relevant years
leaps <- seq(1904,2096,4)
diys <- years*0
c<-1
for(y in years){  
  if(length(which(leaps==y))>0) diys[c]<- 366 else diys[c] <- 365 
  if(lores & y==2008) diys[c] <- 31+29+17
  if(hires & y==2008) diys[c] <- 14+30+31+30+31+31+30+31+30+31
  c<-c+1
}
ndays <- sum(diys)
# 2026-11-16: aantal dagen van de periode (--periode); zonder optie gelijk aan sum(diys)
if (hires) ndays <- as.integer(tot_dag - van_dag) + 1

# select the corresponding rows from 'uurwaarden':
uurwaardenNL <- uurwaardenNL[seq(from=starthourNL,length.out=(ndays-1)*24),]
uurwaardenDE <- uurwaardenDE[seq(from=starthourDE,length.out=(ndays-1)*24),]
# ndays is the length of 'timestamps' which contains exactly the number of "days" 
# (i.e. 24 hours between 8UTC-8UTC) within the selected years.
# 'uurwaarden' actually starts at "2011-01-01 00:00", which is the first radar
# product available in the dataset. However, for downscaling we need to start
# at "2011-01-01 09:00" which contains the first hour of the period 
# 2011-01-01 08:00 (UTC) to 2011-01-02 08:00.

uurwaarden_dagstationsNL <- array(0,dim=dim(uurwaardenNL))
uurwaarden_dagstationsDE <- array(0,dim=dim(uurwaardenDE))

n <- nrow(dagstations)

drv <- dbDriver("SQLite")

#****** combine station tables
db.in <- file.path(paste(db_dag,sep=""))
conn.in <- dbConnect(drv,dbname=db.in)  
# read table with coordinate stations
# coord_dagstations <- dbGetQuery(conn.in, statement="SELECT * FROM stations")
# uurwaarden already contains hourly stations from KNMI and DWD
db.out <- file.path(paste(db_uur,sep=""))
# read the hourly stations and remove the table
conn.out <- dbConnect(drv,dbname=db.out)
#coord_uurstations <- dbGetQuery(conn.out, statement="SELECT * FROM stations")
dbRemoveTable(conn.out, "stations")
# then insert the full table
#alle_stations <- rbind(coord_uurstations,coord_dagstations)
allestations$rdx <- round(allestations$rdx,0)
allestations$rdy <- round(allestations$rdy,0)
dbWriteTable(conn.out,"stations",allestations,append=FALSE,row.names=FALSE)  
#*******
      
for (i in seq(from=1,to=n)) {
  id <- dagstations$id[i]
  cat("Station ",id,"\n")
  # 1. load daily precipitation values from dagwaarden.db (length should be 730*24) (we miss one day at the ends)            
#   if(as.numeric(id)>2e5){   
#     if(hires) query <- paste("SELECT value FROM neerslag WHERE station_id = ",id,
#          " AND datetime BETWEEN \"2008-03-18 07:00\" AND \"2013-12-31 06:00\"",sep="")
#     if(lores) query <- paste("SELECT value FROM neerslag WHERE station_id = ",id,
#          " AND datetime BETWEEN \"2000-01-01 07:00\" AND \"2008-03-17 06:00\"",sep="")      
#   }else{      
    # 2026-10-14: periode 2013-2018 (was: BETWEEN \"2008-03-18 09:00\" AND \"2013-12-31 08:00\")
    # 2026-11-10: grenzen uit 'years' (--jaren); zonder optie dezelfde grenzen als hieronder
    # if(hires) query <- paste("SELECT value FROM neerslag WHERE station_id = ",id,
    #      " AND datetime BETWEEN \"2013-01-01 09:00\" AND \"2018-12-31 08:00\"",sep="")
    # 2026-11-16: grenzen uit van_dag en tot_dag (--periode); zonder optie dezelfde grenzen als hieronder
    # if(hires) query <- paste("SELECT value FROM neerslag WHERE station_id = ",id,
    #      " AND datetime BETWEEN \"",years[1],"-01-01 09:00\" AND \"",years[length(years)],"-12-31 08:00\"",sep="")
    if(hires) query <- paste("SELECT value FROM neerslag WHERE station_id = ",id,
         " AND datetime BETWEEN \"",van_dag," 09:00\" AND \"",tot_dag," 08:00\"",sep="")
    if(lores) query <- paste("SELECT value FROM neerslag WHERE station_id = ",id,
         " AND datetime BETWEEN \"2000-01-01 09:00\" AND \"2008-03-17 08:00\"",sep="")      
#  }      
  
  dagwaarden <- dbGetQuery(conn.in,query)$value
    
  if (length(dagwaarden) != (ndays-1)) {
     print(paste("Het aantal dagwaarden",length(dagwaarden),"klopt niet. We slaan dit station over.\n"))
     next
  }
  #  2. select relevant column from 'uurwaarden'
  if(as.numeric(id)>2e5){ 
    timestamps <- timestampsDE
    uw.radar <- uurwaardenDE[,which(stationsDE==sprintf("id%06d",id))]
  }else{
    timestamps <- timestampsNL
    uw.radar <- uurwaardenNL[,which(stationsNL==sprintf("id%03d",id))]
  } 
  uw.station <- rep(0,n)
     
  # 3. loop over j in seq(ndays) and downscale daily values
  for (j in seq(ndays-1)) {
     dagwaarde <- dagwaarden[j]
     #print(dagwaarde)
     x <- as.numeric(as.vector(uw.radar[seq(from=(j-1)*24+1,to=j*24,by=1)]))
     # 2026-10-28: ontbreekt de radar in hooguit 3 uren van het venster en is de dagwaarde bekend, dan wordt de
     # dagwaarde verdeeld over de uren mét radar, volgens het radarpatroon. Voorheen kreeg het station in dat geval de
     # radarwaarden als uurwaarden en bleef de dagwaarde ongebruikt (#136).
     # 2026-10-29: de ontbrekende uren krijgen -999 (was 0), zodat het station in die uren niet als droog meetelt.
     # Ontbreekt de dagwaarde, dan krijgt het station die dag in alle 24 uren -999; de kriging laat het dan weg
     # (kriging_hires.R r.233: value >= -1). Voorheen kreeg het station de radarwaarden in zijn cel als uurwaarden (#94,
     # #136). Ontbreekt de radar in meer dan 3 uren: ongewijzigd (radarwaarden, ontbrekend = -999).
     n_mis <- sum(is.na(x))
     if (dagwaarde == -999) {
         y <- rep(-999,24)
     # if (dagwaarde != -999 && n_mis >= 1 && n_mis <= 3) {
     } else if (n_mis >= 1 && n_mis <= 3) {
         x0 <- x
         x0[is.na(x0)] <- 0
         if (sum(x0) > 0) {
             y <- round(dagwaarde*x0/sum(x0))
         } else {
             y <- rep(0,24)                     # zoals hieronder bij een radarsom van 0 (#130)
         }
         y[is.na(x)] <- -999                    # 2026-10-29
     # } else if (dagwaarde == -999 || any(is.na(x))) {
     } else if (any(is.na(x))) {
         # if any value is missing, insert hourly values 
         # (convert from 0.01 mm to 0.1 mm first):
         y <- round(x/10)
         y[is.na(y)] <- -999
     } else {
        # avoid division by zero if no precipitation is present:
        if (sum(x) > 0 ) {
            y <- round(dagwaarde*x/sum(x))
        } else {
            y <- rep(0,24)
        }
     }
     uw.station[seq(from=(j-1)*24+1,to=j*24,by=1)] <- y
  }
     
  # 4. store result in uurwaarden.db
  out <- data.frame(
     datetime=format(timestamps,"%Y-%m-%d %H:%M"),
     value=as.integer(uw.station),
     station_id=as.integer(id)
  )
  #print(head(out))
  cat("Writing to database... ")
     
  success <- dbWriteTable(conn.out,"neerslag",out,append=TRUE,row.names=FALSE)
  if (success) { 
     cat("Done.\n")    
  } else {
     cat("DATA NOT WRITTEN TO DATABASE!\n")
  }
}
dbDisconnect(conn.in)
dbDisconnect(conn.out)
dbUnloadDriver(drv)


