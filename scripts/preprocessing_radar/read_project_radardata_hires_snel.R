###############################################################################
# SNELLE VARIANT van read_project_radardata_hires.R (2026-10-13)
# Zelfde argumenten (jaar, maand, pad), werkmap en uitvoer als het origineel.
# Verschil: de ligging van de landcellen in het radarbeeld is elk uur gelijk.
# Die wordt daarom EEN keer berekend (BepaalLigging), op dezelfde manier als
# raster::projectRaster dat per uur doet (rooster, rgdal::rawTransform). Per uur
# wordt alleen nog dezelfde bilineaire interpolatie gedaan (raster:::.bilinearValue),
# en alleen voor de 50 752 landcellen in plaats van alle 601 392 RD-cellen.
# Toets: uitvoer byte voor byte gelijk aan het origineel; ~30x sneller.
# Let op: gebruikt interne raster-functies (:::); versie vast via pixi.lock.
###############################################################################
# Author        : M.J. Kallen
# Date          : 2012-04-27
# Description   : Function to convert 3-hour cumulative precipitation values to 
#                 1-hour values. Conversion is done per year.
#                 Note: change the index in the FOR loop each time you have
#                 finished converting a single year. Then close R, delete the
#                 tempdata.* and tempres.* files. Restart R and run again for
#                 the next year.

# New version: Ruud Hurkmans (hurkmans@hkv.nl)
# Adjustments:
# -Based on new land mask cells_hires_RD_all, including water surfaces (in RD!)
# -Radar images are first reprojected to RD (at first the end-product was in radar projection)
###############################################################################
#library(bigmemory)
#options(bigmemory.typecast.warning=FALSE)

# start with 2013 as test
library(hdf5r)
library(raster)

args   		<- commandArgs(trailingOnly = TRUE)    
yearnumber		<- args[1]
monthnumber <- args[2]
pad <- args[3]
#yearnumber <- 2013
#monthnumber <- 10
#pad='R:/pr/2554_30/testR/'
#setwd(pad)  
print(paste('Calling Read_project_radar.R with arguments',yearnumber,'and',pad))
#setwd('D:/2197.50/scripts')

readRadarImageData <- function(file) {
    # A function to simplify reading the radar data matrix from the KNMI HDF5 files.
    # 
    # Input:
    #   file    = full path to the HDF5 file to be read
    #
	#require(h5r)
	#h5 <- H5File(file,'r')
  h5 <- H5File$new(file,'r')
  data <- h5[["image1"]][['image_data']][,]
  #d <- getH5Dataset(getH5Group(h5,"image1"),"image_data")
    if (length(dim(data) == 2)) {
        # unlike the venerable 'hdf5' package, 'h5r' isn't very smart with arrays.
        # HDF5 arrays are stored in row major order, whereas R assumes the data to be 
        # in column major order. So we need to fix this first by loading the data
        # in a 700 by 765 element matrix and then transposing this matrix.
        #data <- t(array(readH5Data(d),dim=c(700,765)))
        data <- t(data)
        return(data)
    } else {
        stop(paste('data read from ',file,' is not a 2-dimensional array.',sep=""))
    }
}

# 2026-10-13 (snelle variant): projecties buiten de functie, zodat BepaalLigging ze ook gebruikt.
proj4_rd <- "+proj=sterea +lat_0=52.15616055555555 +lon_0=5.38763888888889 +k=0.9999079 +x_0=155000 +y_0=463000 +ellps=bessel +units=m +no_defs +<>"
proj4_rad <- "+proj=stere +x_0=0 +y_0=0 +lat_0=90 +lon_0=0 +lat_ts=60 +a=6378137 +b=6356752 +units=km"

# Het radarbeeld als raster in de radarprojectie (zelfde stappen als ProjectRadarImage, zonder projectRaster).
MaakRadarRaster <- function(h5data){
  xs = 0.0 + 1.0*seq(700) - 1.0
  ys = -3650. + -1.*seq(765) - -1.
  h5data[which(h5data==65535)] <- NA
  radar <- raster(h5data)
  extent(radar) <- c(min(xs),max(xs)+1,min(ys)-1,max(ys))
  crs(radar) <- proj4_rad
  return(radar)
}

# Eenmalig: de ligging (radarcoordinaten) van de middens van de landcellen, zoals projectRaster die bepaalt.
BepaalLigging <- function(cells){
  radar <- MaakRadarRaster(matrix(0L, nrow=765, ncol=700))      # waarden doen er niet toe
  doel <- projectRaster(radar, res=1000, crs=proj4_rd)          # zelfde RD-rooster (804 x 748)
  rij <- (cells-1) %% nrow(doel) + 1                            # cellnr loopt per kolom (#29)
  kol <- (cells-1) %/% nrow(doel) + 1
  xy <- xyFromCell(doel, cellFromRowCol(doel, rij, kol))
  wkt_van <- get("wkt", envir=asNamespace("raster"))
  van <- wkt_van(raster:::.getCRS(radar))
  naar <- wkt_van(raster:::.getCRS(proj4_rd))
  xy_src <- rgdal::rawTransform(naar, van, nrow(xy), xy[,1], xy[,2], wkt=TRUE)
  return(cbind(xy_src[[1]], xy_src[[2]]))
}

# Origineel, alleen nog als referentie (niet gebruikt in de lus):
ProjectRadarImage <- function(h5data){
  # define projections
  proj4_rd <- "+proj=sterea +lat_0=52.15616055555555 +lon_0=5.38763888888889 +k=0.9999079 +x_0=155000 +y_0=463000 +ellps=bessel +units=m +no_defs +<>"
  proj4_wgs <- "+proj=longlat +datum=WGS84 +no_defs"       
  # 2026-10-13: ellipsoide in meter met +units=km; PROJ >= 7 weigert a/b in km ("celestial body").
  # De coordinaten blijven in km. Oud:
  # proj4_rad <- "+proj=stere +x_0=0 +y_0=0 +lat_0=90 +lon_0=0 +lat_ts=60 +a=6378.137 +b=6356.752"
  proj4_rad <- "+proj=stere +x_0=0 +y_0=0 +lat_0=90 +lon_0=0 +lat_ts=60 +a=6378137 +b=6356752 +units=km"
  
  # coordinates (radar-projection of image)
  column_offset <- 0.0
  row_offset <- -3650.
  column_inc <- 1.0
  row_inc <- -1.
  #dus bv. rij,kolom 323,127: x,y = column_offset + column_inc*323-column_inc/2, row_offset + row_inc * 127-row_inc/2
  xs = column_offset + column_inc*seq(700)-column_inc
  ys = row_offset + row_inc*seq(765)-row_inc  
  h5data[which(h5data==65535)] <- NA
  # reproject radar data to RD
  radar <- raster(h5data)
  extent(radar) <- c(min(xs),max(xs)+1,min(ys)-1,max(ys))
  crs(radar) <- proj4_rad
  radar_rd <- projectRaster(radar, res=1000, crs=proj4_rd)
  # 2026-10-13 (#29): als matrix teruggeven. De celnummers in cells_hires_RD_all.dat lopen
  # per kolom (cellnr = (col-1)*804 + row); een RasterLayer telt per rij, waardoor h5_rd[cells]
  # verkeerde cellen gaf (toets 2014-07-28 18:00: correlatie met de radarpixel 0,03 i.p.v. 0,97).
  return(as.matrix(radar_rd))
  #return(radar_rd)
}

# 2026-10-13 (#28): vast testbestand uitgeschakeld; het bestaat niet en stopte het script.
#file <- 'D:/3663.10/knmi_radar/RAD_NL25_RAC_03H_201901021900.h5'
#data <- readRadarImageData(file)
#dat <- ProjectRadarImage(data)

# write error and warning messages to a logfile:
log.file <- paste(format(Sys.time(),format="%Y%m%d_%H%M"),"_read.log",sep="")

# data frame with the first and last datetime for each year to be processed:
leaps <- seq(1904,2096,4)
dims <- c(31,28,31,30,31,30,31,31,30,31,30,31)
if(length(which(leaps==yearnumber))>0) dims[2] = 29
if(monthnumber<10) month <- paste("0",monthnumber,sep="") else month<-paste(monthnumber,sep="")
if(yearnumber==2008&monthnumber==3){
	dateranges <- data.frame(
    		year=c(yearnumber),
    		start= c(paste(yearnumber,"-",month,"-17 14:00",sep="")),        
	        end= c(paste(yearnumber,"-",month,"-",dims[as.numeric(monthnumber)]," 23:00",sep=""))        
	)
}else{
	dateranges <- data.frame(
    		year=c(yearnumber),
    		start= c(paste(yearnumber,"-",month,"-01 00:00",sep="")),        
	        end= c(paste(yearnumber,"-",month,"-",dims[as.numeric(monthnumber)]," 23:00",sep=""))        
	)
}
print(dateranges)

n <- nrow(dateranges)

# read file which identifies the cells in the high resolution radar product:
cells <- read.table(file="cells_hires_RD_all.dat",header=TRUE)
# save only the indices of the cells above land:
cells <- subset(cells,land == 1)$cellnr
k <- length(cells)
# 2026-10-13 (snelle variant): ligging van de landcellen eenmalig berekenen
ligging <- BepaalLigging(cells)

# for (j in seq(from=1, to=nrow(dateranges))) { # this is the ideal solution, but does not work
for (j in c(1)) { # manually change for every year (c(1) = 2011, c(2) = 2012)
    # create a sequence with all the hours for which we have radar data:
    startdate <- strptime(dateranges$start[j],format="%Y-%m-%d %H:%M",tz="GMT")
    enddate <- strptime(dateranges$end[j],format="%Y-%m-%d %H:%M",tz="GMT")
    datetimes <- seq(from=startdate,to=enddate,by=3600)

    m <- length(datetimes)

    cat("Number of cells k = ", k,", number of timestamps m = ", m, "\n", sep="")

    #data <- big.matrix(m,k,type="integer",init=0)
    #data <- matrix(0,nrow=m,ncol=k)
    #data <- array(0,dim=c(m,k))

    for (i in seq(m)) {
        datetime <- datetimes[i]
        doorgaan <- TRUE
        cat("Currently executing ",format(datetime,"%Y-%m-%d %H:%M")," (",i,"/",m,")...\n",sep="")

        year <- format(datetime,"%Y")
        month <- format(datetime,"%m")

        folder <- file.path(pad,"radar", year, month)
        filename <- paste("RAD_NL25_RAC_03H_",format(datetime,"%Y%m%d%H%M"),".h5",sep="")
        h5file <- file.path(folder,filename)

        # load the data from the HDF5 file and catch any errors or warnings:
        tryCatch(
            h5data <- readRadarImageData(h5file),
            error=function(w) {
                cat("--- Datum:",format(datetime),"---\n","Foutmelding:\n",
                    conditionMessage(w),"\n",file=log.file,append=T)
                doorgaan <<- FALSE
            },
            warning=function(w) {
                cat("--- Datum:",format(datetime),"---\n","Waarschuwing:\n",
                    conditionMessage(w),"\n",file=log.file,append=T)
            },
            finally=if (!doorgaan) {
                cat("Skipping",format(datetime),"\n\n")
                missing <- rep(-999,length(cells))
                write.table(t(as.integer(missing)),file=paste(pad,dateranges$year[j],"_data_03h_",monthnumber,".dat",sep=""),append=T,sep=",",row.names=F,col.names=F)
                next
            }
        )    

        # so far so good; now select the appropriate cells:
        #h5data <- h5$image1$image_data[cbind(cells$row,cells$col)]
        # 2026-10-13 (snelle variant): alleen de bilineaire interpolatie, op de vooraf berekende ligging.
        # Origineel: h5_rd <- ProjectRadarImage(h5data); h5_rd <- h5_rd[cells]
        h5_rd <- raster:::.bilinearValue(MaakRadarRaster(h5data), ligging, layer=1, n=1)
        h5_rd[which(is.na(h5_rd))] <- -999
        # write data to the big matrix:
        #data[i,] <- as.integer(h5_rd)
        write.table(t(as.integer(h5_rd)),file=paste(pad,dateranges$year[j],"_data_03h_",monthnumber,".dat",sep=""),append=T,sep=",",row.names=F,col.names=F)        
    }
    rm(h5data)
    rm(h5_rd)

    # save the original data in matrix format:
    # cat("Writing 3h data to file, please wait.\n")
    # write.big.matrix(data,file=paste(pad,dateranges$year[j],"_data_03h.dat",sep=""))
    # write.table(data,file=paste(dateranges$year[j],"_data_03h.txt",sep=""),sep=",",row.names=F,col.names=F,quote=F,append=F)

    write.table(as.data.frame(datetimes),file=paste(pad,dateranges$year[j],"_datetimes_",monthnumber,".dat",sep=""),sep=",",append=F,quote=F,row.names=F)
    #rm(data)
}