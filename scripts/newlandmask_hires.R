# make a new cell information file, based on a new landmask. Can't find the script using which the old one is built.
# (the old one is cells_hires_extra.txt)
#
#
# The new landmask is based on the 'bestuurlijke grenzen provincies', including water surfaces.
# This shapefile is dissolved and gridded (1000m, RD) in qgis. 
#
# This program constructs a new version of the radar cell file (cells_hires_RD_all.txt): 
# based on RD and with a new landmask.Coordinates in row/col (in RD), RD, lat/lon, and radar projection are stored.

setwd('P:/Pr/2197.50/Werkmap Ruud/scripts/neerslag/')

require(raster)

matrix2raster <- function(matrix,xvec, yvec, projection, resol){
  rast <- raster(apply(t(matrix),2,rev),xmn=xvec[1]-resol/2,xmx=xvec[length(xvec)]+resol/2,ymn=yvec[1]-resol/2,ymx=yvec[length(yvec)]+resol/2,crs=projection,template=NULL)      
  projection(rast) <- projection
  extent(rast)<-c(xvec[1]-resol/2,xvec[length(xvec)]+resol/2,yvec[1]-resol/2,yvec[length(yvec)]+resol/2)  
  return(rast)
}

## Read an ArcASCII grid and return a raster with all attributes #################################
ReadASCII <- function(filename,outres,projection){
  con <- file(filename)
  open(con)
  header <- read.table(con,nrow=6)
  header$V2 <- as.numeric(as.vector(header$V2))
  close(con)
  grid <- read.table(filename, header=F, skip=6)
  if(is.na(grid[1,1])){
    grid <- grid[,2:dim(grid)[2]]
  }
  grid[grid==header$V2[6]] <- NA
  grid <- t(apply(grid,2,rev)) # twist so that raster turns out right
  xvec <- seq(from=header$V2[3]+header$V2[5]/2,to=header$V2[3]+(header$V2[1])*header$V2[5],by=header$V2[5])
  yvec <- seq(from=header$V2[4]+header$V2[5]/2,to=header$V2[4]+(header$V2[2])*header$V2[5],by=header$V2[5])
  rast <- matrix2raster(grid, xvec, yvec, projection, outres )   
  return(rast)
}

readRadarImageData <- function(file) {
  # A function to simplify reading the radar data matrix from the KNMI HDF5 files.
  # 
  # Input:
  #   file    = full path to the HDF5 file to be read
  #
  require(h5r)
  h5 <- H5File(file,'r')
  d <- getH5Dataset(getH5Group(h5,"image1"),"image_data")
  if (length(dim(d) == 2)) {
    # unlike the venerable 'hdf5' package, 'h5r' isn't very smart with arrays.
    # HDF5 arrays are stored in row major order, whereas R assumes the data to be 
    # in column major order. So we need to fix this first by loading the data
    # in a 700 by 765 element matrix and then transposing this matrix.
    data <- t(array(readH5Data(d),dim=c(700,765)))
    return(data)
  } else {
    stop(paste('data read from ',file,' is not a 2-dimensional array.',sep=""))
  }
}

# in/output
radarfile <- '../data/radar_raw/2013/01/RAD_NL25_RAC_03H_201301010000.h5' # only coordinates are used, doesn't matter which one (as long as it's HiRes)
maskfile <- '../landmasker/landmasker3.asc'
outfile <- '../locations/cells_hires_RD_all.dat'

# define projections
proj4_rd <- "+proj=sterea +lat_0=52.15616055555555 +lon_0=5.38763888888889 +k=0.9999079 +x_0=155000 +y_0=463000 +ellps=bessel +units=m +no_defs +<>"
proj4_wgs <- "+proj=longlat +datum=WGS84 +no_defs"       
proj4_rad <- "+proj=stere +x_0=0 +y_0=0 +lat_0=90 +lon_0=0 +lat_ts=60 +a=6378.137 +b=6356.752" 

# radar product gegevens van de bovenhoek en resolutie (in km radarprojectie)
column_offset <- 0.0
row_offset <- 3650.*(-1.0)
column_inc <- 1.0
row_inc <- -1.0
#dus bv. rij,kolom 323,127: x,y = column_offset + column_inc*323-column_inc/2, row_offset + row_inc * 127-row_inc/2
#row <- 323
#col <- 127
xs = column_offset + column_inc*seq(700)-column_inc
ys = row_offset + row_inc*seq(765)-row_inc

# read one radar image and get all the cells and coordinates.
h5data <- readRadarImageData(radarfile)
# large numbers will disrupt the blinear reprojection : set to NA
h5data[which(h5data==65535)] <- NA
# make a raster object out of the hDF data
radar <- raster(h5data)
extent(radar) <- c(min(xs),max(xs)+1,min(ys)-1,max(ys))
crs(radar) <- proj4_rad
# and reproject it to RD
radar_rd <- projectRaster(radar, res=1000, crs=proj4_rd)

#read the new landmask in ArcASCII format (output is raster...)
mask <- ReadASCII(maskfile,1000,proj4_rd)
# ..which should be a matrix)
maskmatrix <- as.matrix(mask)
# this is the lower left corner of the mask grid in the radar image
minrow <- round((bbox(extent(radar_rd))[2,2] - bbox(extent(mask))[2,2])/1000.)+1
mincol <- round((bbox(extent(mask))[1,1] - bbox(extent(radar_rd))[1,1])/1000.)+1
# make a radar-image sized mask
largemask <- as.matrix(radar_rd) * 0
largemask[minrow:(minrow+dim(mask)[1]-1),mincol:(mincol+dim(mask)[2]-1)] <- maskmatrix

# additional mask to cut out NL at the end
setwd('P:/Pr/2197.50/Werkmap Ruud/locations')
maskfileNL <- 'masker/landmasker3_nobuf.asc'
maskNL <- ReadASCII(maskfileNL,1000,proj4_rd)
xs=seq(from=10.725,by=1,length.out=282)*1e3
ys=seq(from=291.793,by=1,length.out=345)*1e3
newmask <- raster(nrow=345,ncol=282)
extent(newmask) <- c(min(xs),max(xs)+1e3,min(ys),max(ys)+1e3)
crs(newmask) <- proj4_rd
newmask <- resample(maskNL,newmask,method='ngb')
newmaskm <- as.matrix(newmask)
write.table(t(newmaskm),file='newmaskm.dat',row.names=F,col.names=F,sep=",")

# make matrix of cell numbers
cellnrs <- matrix(seq(dim(largemask)[1]*dim(largemask)[2]),dim(largemask)[1],dim(largemask)[2])

# write the output file. Loop over the pixels and if it's in reach of a radar, list the coordinates and land/sea
cat(file=outfile,paste('cellnr','land','row','col','rdy','rdx','lat','lon','rady','radx','\n',sep="\t"),append=F)
for(x in seq(dim(largemask)[2])){
  print(paste('Writing column',x,'of',dim(largemask)[2]))
  for(y in seq(dim(largemask)[1])){
    if(!is.na(largemask[y,x])){
      cellnr <- cellnrs[y,x]
      land <- largemask[y,x]
      row <- y
      col <- x
      xrd <- bbox(extent(radar_rd))[1,1] + 1000.*(x-1)
      yrd <- bbox(extent(radar_rd))[2,2] - 1000.*(y-1)-1000. # we start from the upper edge, but need the lower corner      
      lonlat <- project(t(c(xrd,yrd)),proj4_rd,inv=T)           
      xyrad <- project(lonlat,proj4_rad,inv=F)
      cat(file=outfile,paste(cellnr,land,row,col,round(yrd,0),round(xrd,0),round(lonlat[2],3),round(lonlat[1],3),round(xyrad[2],2),round(xyrad[1],2),'\n',sep="\t"),append=T)    
    }
  }
}

#write.table(as.matrix(radar_rd),row.names=F,col.names=F,file='D:/image_orig.asc',append=F)

print('Done.')

