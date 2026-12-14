createEmptyNetCDF <- function(date,path=getwd()) {
# Function which creates an 'empty' NetCDF file to store 24 hours of
# grids. If the file already exists, this function simply returns the
# path to the existing file.
# 
# Input:
#   date    = 'Date' object
#   path    = full path to where the NetCDF file should be created
#             (default is current working directory)
#
# Output:
#   full path (including file name) to the new (or existing) NetCDF file

require(ncdf4)

if (missing(date)) stop("argument 'date' is missing")
if (class(date) != "Date") stop("argument 'date' must be of class \"Date\"")

datestring <- format(date,"%Y%m%d")
ncfilename <- file.path(path,paste("NDB2_",datestring,".nc",sep=""))
# if the file already exists, we simply return the full path to the file:
if (file.exists(ncfilename)) return(ncfilename)

# create a vector with timestamps for all 24 hours to be stored in the NetCDF file:
timestamps <- as.POSIXct(date,tz="GMT")+60*60*seq(24)

# The NetCDF file is initially filled with the missing value '-999':
data <- array(-999,dim=c(345,282,24))

# STEP 1: define dimensions and variables
x <- ncdim_def(
    name="x",
    units="m",
    vals=seq(from=10725,by=1000,length.out=282), #########!!!!!!!!!!!!!!!
    longname="x-coordinate in RD-projection"
    )
y <- ncdim_def(
    name="y",
    units="m",
    vals=seq(from=291793,by=1000,length.out=345),########!!!!!!!!!!!!!
    longname="y-coordinate in RD-projection"
    )
t <- ncdim_def(
    name="time",
    units="seconds since 1970-01-01 0:0:0",
    vals=as.integer(timestamps),
    calendar="gregorian"
    )   
precipitation <-ncvar_def(
    name="Precipitation",
    units="1e-2 kg m-2",
    dim=list(x,y,t),
    missval=-999,
    prec="integer"
    )

# STEP 2: create NetCDF file with previously defined variables
ncfile <- nc_create(
    filename=ncfilename,
    vars=list(precipitation)
    )
ncvar_put(ncfile,precipitation,vals=data,verbose=F)
ncatt_put(ncfile,precipitation,"standard_name","rainfall_amount")

# STEP 3: add some global attributes
ncatt_put(ncfile,0,"title","Hourly precipitation amounts")
ncatt_put(ncfile,0,"institution","HKV Lijn in water BV")
ncatt_put(ncfile,0,"source","Kriging with External Drift using GSTAT and R. Source data are ground and radar measurements provided by the Royal Netherlands Meteorological Institute (KNMI)")
ncatt_put(ncfile,0,"Conventions","CF-1.4")
#ncatt_put(ncfile,0,"comment","Data is in a polar stereographic projection used by KNMI.\nProj.4 string is +proj=stere +x_0=0 +y_0=0 +lat_0=90 +lon_0=0 +lat_ts=60 +a=6378.388 +b=6356.906\nSee http://www.knmi.nl/~beekhuis/rad_proj.html for details.\nUpper-left corner is at (245,-3901) in this projection.")
ncatt_put(ncfile,0,"comment","Data is in RD-projection (Rijksdriehoeksstelsel).\nProj.4 string is +proj=sterea +lat_0=52.15616055555555 +lon_0=5.38763888888889 +k=0.9999079 +x_0=155000 +y_0=463000 +ellps=bessel +units=m +no_defs +<>\nUpper-left corner is at (10725,635793) in this projection.")
# STEP 4: close NetCDF file and return the full path to the file
nc_close(ncfile)
return(ncfilename)

} # end of function 'createEmptyNetCDF'

writeToNetCDF <- function(data,filename,hour) {
# Function to write the grid data of a single hour to the given
# NetCDF file.
#
# Input:
#   data        = a matrix with 282 rows and 345 columns
#   filename    = full path (incl. file name) to NetCDF file
#   hour        = integer from 1 to 24 indicating the hour of the day
#
# Output:
#   NULL

require(ncdf4)

if (!is.matrix(data)) stop("argument 'data' must be a matrix")
if (nrow(data) != 282 || ncol(data) != 345) stop("argument 'data' must be a 282 by 345 matrix")
if (!file.exists(filename)) stop("file \"",file,"\" does not exist")
if (hour < 1 || hour > 24) stop("argument 'hour' must be an integer from 1 to 24")

# we must 'flip' the data along the Y-axis: 
# (see also the vignette with the 'sp' package on the function 'as.matrix')
out <- data[,dim(data)[2]:1]
#out <- data
ncfile <- nc_open(filename,write=TRUE)
tryCatch(ncvar_put(ncfile,"Precipitation",out,start=c(1,1,hour),count=c(-1,-1,1)),
    error=function(e) {
        stop("An error occurred while writing to file \"",ncfile,"\":\n",conditionMessage(e),sep="")
    },
    finally=nc_close(ncfile)
)

} # end of function 'writeToNetCDF'

# vim: ft=r
