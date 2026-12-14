library(RSQLite)

setwd('D:/3366.10/3260.20/check_1415/scripts/2014-2016/data/stationdata/db/')


years <- seq(2016,2016)
year<-2016
# hires radar starts at 2008-03-17 14:00
timestampsNL <- seq(from=ISOdate(years[1],1,1,9),to=ISOdate(years[length(years)],12,31,8),by=3600)
timestampsDE <- seq(from=ISOdate(years[1],1,1,7),to=ISOdate(years[length(years)],12,31,6),by=3600)
uurwaarden <- read.table(paste("../../",year,"_data_01h_dagstations.dat", sep=""), header=F,sep=",")
starthourNL <- 10 # from 14:00 to 9:00 the next morning
starthourDE <- 8   
if(year==2016) {
  db_dag <- paste(year,'_dagwaarden.db',sep="")
}else{ db_dag <- paste('2014-2015_dagwaarden.db',sep="")}
db_uur <- paste(year,'_uurwaarden2.db',sep="")
dagstations <- read.table(paste("../../dagstations_met_kolomnrs_hires.csv", sep=""),header=T,sep=",")
allestations <- read.table(paste("../../alle_stations_met_kolomnrs_hires.csv", sep=""),header=T,sep=",")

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
  #if(lores & y==2008) diys[c] <- 31+29+17
  #if(hires & y==2008) diys[c] <- 14+30+31+30+31+31+30+31+30+31
  c<-c+1
}
ndays <- sum(diys)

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
    query <- paste("SELECT value FROM neerslag WHERE station_id = ",id,
         " AND datetime BETWEEN \"",year,"-01-01 09:00\" AND \"",year,"-12-31 08:00\"",sep="")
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
    if(j==208 & id==572){
      print( 'stop')
    }
     dagwaarde <- dagwaarden[j]
     #print(dagwaarde)
     x <- as.numeric(as.vector(uw.radar[seq(from=(j-1)*24+1,to=j*24,by=1)]))
     if (dagwaarde == -999 || any(is.na(x))) {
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


