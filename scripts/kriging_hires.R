# read year value from first argument:

args <- commandArgs(TRUE)
# 2026-10-16: R kent geen len(); stopte hier (#1)
# if(len(args)>1){
if(length(args)>1){
  year <- as.integer(args[1])
  month <- as.integer(args[2])
  pad <- args[3]
}else{
  year <- 2009
  month <- 1
  pad <- 'D:/MB/'
}
setwd(pad)
cat("Performing kriging with external drift for ",year,"-",month,".\n",sep="")

require(sp)
require(gstat)
require(RSQLite)
require(ncdf4)
# 2026-10-16: spectralGP niet beschikbaar; image.plot komt uit fields (#126)
# require(spectralGP)
require(fields)

#source("get.cellnumber.R")
source("scripts/netcdf.R")
source("scripts/corrections.R")

# define file paths
output.path     <- file.path("output/")
# if the out folder does not exist yet, create it and add a png subfolder for plots
dir.create(output.path)
dir.create(file.path(output.path,paste(year,'/',sep="")))
dir.create(file.path(output.path,paste(year,'/',sep=""),'png/'))
dir.create(file.path(output.path,paste(year,'/',sep=""),'png/voor/'))
dir.create(file.path(output.path,paste(year,'/',sep=""),'png/na/'))

radar.path      <- file.path("radar/")
if(!file.exists(radar.path)) return('Error: pad naar radardata bastaat niet.\n')
station.path    <- file.path('stations/')
if(!file.exists(station.path)) return('Error: pad naar grondstation-data bastaat niet.\n')

uurwaarden.db   <- file.path(station.path,paste(year,"_uurwaarden.db",sep=""))

rastersize <- c(804,748) # this has changed due to reprojection to RD

ghost_threshold <- 0.1  # if the  minimum value (KED's b) occurs more than this percentage of the non-NA pixels, it's set to 0.

### ----------------------------------------------------------------------- 
### STEP 0: prepare logfile
### ----------------------------------------------------------------------- 
LOGFILE <- file.path(output.path,
    paste("kriging_session_for_year_",year,"_",month,".log",sep="")
    )

# add a header with the date and time at which this session started:
cat("# Session started at ",format(Sys.time(),format="%Y-%m-%d %H:%M %Z"),"\n",sep="",file=LOGFILE,append=FALSE)
# add column names to the logfile:
cat("timestamp,statuscode\n",file=LOGFILE,append=TRUE)

### ----------------------------------------------------------------------- 
# We use a binary representation for the different if statements.
tree <- rep(0,8)
# 0 = no (nee), 1 = yes (ja)
#
# Order of decisions:
# 1: Geen grondstations, maar radar regen gemeten? (radar ingevuld)
# 2: radar geen regen gemeten maar grondstations wel? (IDW ingevuld)
# 3: KED geslaagd?
# 4: radar & grondstations > 0? 
# 5: IDW geslaagd?
# 6: grondstations > 0?
# 7: radar beschikbaar?
# 8: gronddata beschikbaar?

# Example: if tree = c(0,0,0,1,1,0,0,0), then sum(tree) = 24 => only 
# radardata is stored.
### ----------------------------------------------------------------------- 

### ----------------------------------------------------------------------- 
### STEP 1: create interpolation grid as a SpatialGrid
### ----------------------------------------------------------------------- 

# load cell data from 1km x 1km (hires) grid:
cells <- read.table(file=file.path("cells_hires_RD_all.dat"),header=TRUE ) # new land mask!! RD and including surface water
# select only those cells located above land:
cells <- subset(cells,land==1)
# extract X- and Y-coordinates in RD projection:
xy <- data.frame(x=cells$rdx/1e3,y=cells$rdy/1e3)
# create a SpatialPoints object (see the 'sp' package):
xy.sp <- SpatialPoints(xy)
# generate a GridTopology object:
#suppressWarnings(gt <- points2grid(xy.sp))
suppressWarnings(gridded(xy.sp) <- TRUE)
interpolation.grid <- xy.sp
xy.coord <- as.data.frame(interpolation.grid)

### ----------------------------------------------------------------------- 
### STEP 2: create SpatialPoints object with coordinates of the data
###         (required in step 3)
### ----------------------------------------------------------------------- 

# 'ii' zijn de celnummers van de radarcellen boven land in het originele, maar geherprojecteerde
# raster van 804 rijen en 748 kolommen:
ii <- cells$cellnr
# remove data no longer required:
rm(xy)

# 'jj' is essentially used, later on, to resample the low resolution raster
# into a high resolution raster, but in this case we use a simple sequence
# to keep the high resolution raster the same:
jj <- seq(length(ii))

### ----------------------------------------------------------------------- 
### STEP 3: perform kriging core algorithm
### ----------------------------------------------------------------------- 

# load radar data + the associated timestamps:
cat("Now loading radar data...\n ")
datamatrix <- read.table(
     file=file.path(radar.path,paste(year,"_data_01h_",month,".dat",sep="")),
     header=FALSE,
     colClasses="integer", # untested (MJK @ 2013-05-02)
     sep=","
)
#datamatrix <- matrix(NA,nrow=8760,ncol=length(ii))
datetimes <- read.table(
    file=file.path(radar.path,paste(year,"_datetimes_",month,".dat",sep="")),
   header=TRUE,
    sep="\t",
    colClasses="character"
)$datetimes

n <- length(datetimes)

# start timer:
tic <- Sys.time()
duration <- 0

# we have to add the first timestep of the next year, unless it's the very last.
# 2026-10-22: einde niet meer vast op 2013-12 (#7). De reeks loopt nu t/m 2018 en het volgende
# maandbestand bestaat altijd (2014_data_01h_1.dat voor 2013-12, 2019_data_01h_1.dat voor 2018-12);
# zonder deze wijziging ontbreekt het uur 2013-12-31 23-24 UTC (laag 24 van NDB2_20131231.nc).
# if(year==2013 & month==12) add<-0 else add<-1
add<-1

# load data for corrections
clutmap <- read.table(file.path("cluttermap_hires_v3.dat"),header=F,sep=",")
clutterstats <- read.table(file.path(paste("clutterstats_",year,"_hires_v5.dat",sep="")),header=T,sep=",")
#spokemap <- read.table(file.path("spokemap_hires_v3.dat"),header=F,sep=",")
spokestats <- read.table(file.path(paste('spokestats_',year,'_hires_v5.dat',sep="")),header=T,sep=",")
distmap_bilt <- read.table(file.path("distmap_debilt_hires.dat"),header=F,sep=",")
distmap_held <- read.table(file.path("distmap_denhelder_hires.dat"),header=F,sep=",")
radius <- 10

# loop over every timestamp:
for (u in seq(from=1,to=n+add)) {
  
    # the date determines many aspects of this script: (format should be "YYYY-mm-dd HH:MM")
    # if it's the last time step of the year (12-31 23:00), the first step of the next year is loaded as 12-31 24:00    
    if(u==n+1) {
      if(month==12){
        current.date <- paste(year+1,'-','01','-01 00:00',sep="")
      }else{
        current.date <- paste(year,'-',strftime(as.Date(paste('1900-',month+1,'-01',sep="")),'%m'),'-01 00:00',sep="")
      }
    }else{
      current.date <- substr(datetimes[u],1,16)   
    }
    # output progress to the command window:
    cat("Currently kriging ",current.date,"\n",sep="")
    # extract a DateTime and Date object:
    timestamp <- as.POSIXct(current.date,tz="GMT")
    datestamp <- as.Date(timestamp)
    # the hour (1 - 24) is used to save the output grid to the correct layer in the NetCDF file:
    hour <- as.integer(format(timestamp,"%H"))
    # the NetCDF file to output to (format is "NDB2_YYYYmmdd.nc"):
    if (hour == 0) {
        # current data belongs to hour 24 of the previous day!
        hour <- 24
        datestamp <- datestamp - 1
    }
    # the year will be used to save the output in the correct folder:
    yearstring <- format(datestamp,"%Y")
    monthstring <- format(datestamp,"%m")
    # skip the very first time (yyyy-01-01 00:00) because it belongs to the previous year:
    if(u==1 & hour==24) { next}
    # if we have processed all datetimes, take the first line of the next year and load that in yyyy-12-31 24:00
    if(u == (n+1)){
      rm(datamatrix)
      if(month==12){
        extrafile <- file.path(radar.path,paste(year+1,"_data_01h_1.dat",sep="")) 
      }else{
        extrafile <- file.path(radar.path,paste(year,"_data_01h_",month+1,'.dat',sep=""))
      }
      datamatrix <- read.table(extrafile, header=F,sep=",")  
      uu<-1
      cat(paste('Adding the first line of next month of hour 24 from file',extrafile,'\n'))
    }else{ uu<-u }
    
    # full path to the output file:
    ncfilename <- createEmptyNetCDF(datestamp,file.path(output.path,yearstring))

    # read radar data from matrix:    
    values_raw <- data.frame(precipitation=as.numeric(datamatrix[uu,]))
    
    # changed from the original. There are always NA values, so allRadarDataAvailable was irrelevant. If there are NA's, we have to mix in IDW
    missingRadarData <- any(is.na(values_raw))
    # there's not radar data at all
    noRadarData <- all(is.na(values_raw))
    # if there is one value > 0, then the radar has observed rain:
    radarMeasuredRain <- any(values_raw > 0,na.rm=TRUE)
    
    # ADDED: correct for spokes and clutter. Correction factors and locations are previously defined based on 5-year sums (see Wagner et al., HESS)
    # (val_in, rastersize, cells, clutmap, spokemap, spokestats, radius,ystr,mstr)
    values <-  Corrections(values_raw, rastersize, cells, clutmap,clutterstats, distmap_bilt,distmap_held, spokestats, yearstring)    
    # End of addition
        
    # create a vector with the radar data:
    radar.data <- rep(0,prod(rastersize))
    radar.data[ii] <- values$precipitation
        
    ### ----------------------------------------------------------------------- 
    ### STEP 4: read groundstation data
    ### ----------------------------------------------------------------------- 
    drv <- dbDriver("SQLite")
    conn <- dbConnect(drv,dbname=file.path(uurwaarden.db))

    query <- paste("SELECT stations.rdx AS x, stations.rdy AS y, stations.cellnrs AS radarcel, neerslag.value AS ground, neerslag.station_id as id
          FROM neerslag 
          INNER JOIN stations ON stations.id = neerslag.station_id 
          WHERE neerslag.datetime = \"",current.date,"\" AND neerslag.value >= -1",sep="")
        
    metingen <- dbGetQuery(conn,query)

    dbDisconnect(conn)
    dbUnloadDriver(drv)
    
    # kriging tends to not like duplicates. SOme Hourly and daily stations are in the same radar box. 
    # In the database, hourly values come first, so if we find the duplicates and remove them, 
    # only the hourly statons are used, which is reasonable.
    duplicates <- duplicated(metingen$radarcel)
    metingen <- cbind(metingen, duplicates)
    metingen <- metingen[which(metingen$duplicates==FALSE),]
    
    metingen$x <- metingen$x/1e3
    metingen$y <- metingen$y/1e3
    
    # besides, KNMI's -1 values are still included. Replace them by 0.025
    metingen$ground[which(metingen$ground==-1)] <- 0.25
    
    # for the interpolation, we need the measurements of at least 2 groundstations:
    groundDataAvailable <- nrow(metingen) > 1
    if (groundDataAvailable) {
        # if any value > 0, then the groundstations have observed rain:
        groundMeasuredRain <- any(metingen$ground > 0,na.rm=TRUE)
    } else {
        groundMeasuredRain <- FALSE
    }

    ### ----------------------------------------------------------------------- 
    ### STEP 5: interpolate using Kriging with External Drift
    ### ----------------------------------------------------------------------- 
    source("kriging_core_algorithm.R")

    # Fill NA values in the KED or radar matrices with IDW values.
    result.matrix <- ked.matrix
    result.matrix[which(is.na(result.matrix))] <- idw.matrix[which(is.na(result.matrix))]
        
    ### ----------------------------------------------------------------------- 
    ### STEP 6: store results
    ### ----------------------------------------------------------------------- 

    # if a precipitation prediction is available, then we write this result to a NetCDF file:
    if (exists("result.matrix")) {
        # round to 0.01 mm:
        result.matrix <- round(result.matrix)
        # remove predictions of negative rainfall amounts:
        result.matrix[which(result.matrix < 0)] <- 0
        
        ###
        # KED produces an artefact if the radar only measures rain in part of the country. The trend (y=ax+b) is then
        # applied to the entire country, so that large areas get the value 'b' if it doesn't rain in radar or stations.
        #
        # Theoretically, setting the argument 'nmax' in krige would fix this (Schuurmans et al. used 40), but then 
        # it can't establish a trend in areas without rain (identical values, so singular matrices) and it fails (entirely)
        #         
        # So we have to fix it afterwards, i.e. now: 
        ###
        
        # quick test figure to see what the 'ghost pattern' looks like...
        # 2026-10-16: PNG's per uur uit; image.plot stopt bij een veld zonder waarden > 0 (log10 = -Inf), o.a.
        # 2014-06-02 00:00. De figuur is alleen ter controle; de NetCDF verandert niet.
        # png(paste(file.path(output.path,yearstring),'/png/voor/',gsub("-","",gsub(":","",gsub(" ","",current.date))),'_voor.png',sep=""),res=600, width=8, height=10, units="cm", pointsize=4)
        # image.plot(log10(result.matrix/100),col=topo.colors(256),zlim=c(-2,2))
        # dev.off()
        
        maskNL <- read.table(file.path('newmaskm.dat'),sep=",",header=F)                 
        
        # als het minimum meer dan dit percentage van de non-NA pixels voorkomt, is het het spookpatroon en kan het weg
        # one case where this doesn't work: IDW is put into missing radar cells, which can be 0....which is less than the ghost pattern.
        # this is fixed by setting 0 to NA prior to testing
        test.matrix <- result.matrix
        test.matrix[which(test.matrix==0)] <- NA
        if(length(which(test.matrix==min(test.matrix,na.rm=T)))>=(ghost_threshold * length(which(!is.na(maskNL))))){
          result.matrix[which(test.matrix==min(test.matrix,na.rm=T))] <- 0
        }
        
        # cut out NL-mask
        # 2026-10-22: NL-masker uit; het product bevat net als NDB2 ook de randstrook in DE/BE (landcellen buiten
        # newmaskm.dat, tot 16 km, #138). Binnen NL verandert niets: de spookcorrectie hierboven gebeurt vóór deze regel.
        # result.matrix[which(is.na(maskNL))] <- NA
        
        # .. and another one to see whether it's fixed.
        # 2026-10-16: PNG's per uur uit (zie hierboven)
        # png(file=paste(file.path(output.path,yearstring),'/png/na/',gsub("-","",gsub(":","",gsub(" ","",current.date))),'_na.png',sep=""),res=600, width=8, height=10, units="cm", pointsize=4)
        # image.plot(log10(result.matrix/100),col=topo.colors(256),zlim=c(-2,2))
        # dev.off()
                
        # write to NetCDF:        
        writeToNetCDF(result.matrix,ncfilename,hour)
                
        # remove results (very important!):
        rm(result.matrix)
    }

    # output status code to logfile:
    statuscode <- sum(tree*c(1,2,4,8,16,32,64,128))
    cat(format(current.date),",",statuscode,"\n",sep="",file=LOGFILE,append=TRUE)
    # reset binary representation of decision tree:
    tree <- rep(0,8)

    toc <- Sys.time()
    # registreer de totale duur (in minuten) tot nu toe:
    duration <- as.numeric(difftime(toc,tic,units="mins"))
    cat("Now ",u,"/",n," hours completed. Approximate time remaining: ",
        (n-u)*duration/u," minutes (year is ",year,")\n\n",sep="")

} # end of loop over 'u' (all datetimes)

rm(datamatrix)

# vim: ft=r
