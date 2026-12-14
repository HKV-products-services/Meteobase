require(ncdf4)
setwd('R:/pr/2197_50/')
source("netcdf2.R")
#years <- seq(2000,2000)

args <- commandArgs(TRUE)
year <- as.integer(args[1])


#for(year in years){
	files = list.files(file.path('out3',year),pattern='*.nc')
	for( file in files){
		f <- nc_open(paste('out3/',year,'/',file,sep=""))
		d <- ncvar_get(f,"Precipitation")
		nc_close(f)
		datestamp <- as.Date(substr(file,6,13),format="%Y%m%d") 
		ncfilename <- createEmptyNetCDF(datestamp,file.path('out4/',year))
		for(hour in seq(24)){
		  writeToNetCDF(d[,,hour],ncfilename,hour)
		}
		print(file)
	}
#}