###############################################################################
# Author        : M.J. Kallen
# Contact       : Ruud Hurkmans (hurkmans@hkv.nl)
# Date          : 2012-05-03
# Description   : Function to convert 3-hour cumulative precipitation values to 
#                 1-hour values. Conversion is done per year.
###############################################################################
library(bigmemory)
options(bigmemory.typecast.warning=FALSE)

library(nnls)

args   		<- commandArgs(trailingOnly = TRUE)    
yearnumber		<- args[1]
pad <- args[2]
#yearnumber <- 2013
#pad <- 'R:/pr/2554_30/testR/'
print(paste('Calling convert 3to1 with arguments',yearnumber,pad))

path2package <- pad
source(paste(path2package,'convert_series.R',sep=""))

# the following is a personal library created by M.J. Kallen (i.e. it's not available
# on CRAN!)
#library(radar3to1)

#wd <- "D:/2197.50/scripts/"
setwd(path2package)

#years <- seq(from=2008,to=2010,by=1) # this may crash your system, please do one year at a time!!!
years <- yearnumber

for (year in years) {    
    data <- read.table(paste(pad, year, "_data_03h_lores.dat", sep=""),sep=",")
    
    m <- nrow(data)
    k <- ncol(data)

    # create a new big matrix to store the converted data:
    #res <- filebacked.big.matrix(m,k,type="integer",init=0,backingfile="tempres.bin",descriptorfile="tempres.desc")

    # do the conversion:
    for (col in seq(k)) {
        cat("Converting series ",col,"/",k,"...\n",sep="")
        # the following statement is no longer required for radar3to1 version 0.1-2:
        #res[,col] <- as.integer(round(convert.series(data[,col])))
        v <- data[,col]
        ii <- which(v == -999)
        v[ii] <- NA
        v2 <- convert.series(v,path2package)
        rm(v,ii)
        # this is the output file but transposed
        write.table(t(v2),sep=",",append=T,file=paste('tempres_',yearnumber,'_lores.asc',sep=""),row.names=F,col.names=F)
        # cat("\n",append=T,file=paste('tempres_',yearnumber,'.asc',sep=""))
        rm(v2)
    }

    # save converted data in matrix format:
    #cat("Writing 1h data to file, please wait.\n")
    #write.big.matrix(res,file=paste(pad,year,"_data_01h.dat",sep=""))

    # clean up:
    rm(data)
    
    # transpose output file
    #data <- read.table(paste('tempres_',yearnumber,'.asc',sep=""),sep=",",header=F)
    # write.big.matrix(t(data),file=paste(pad,year,"_data_01h.dat",sep=""),quote=F,row.names=F,sep=",")
    # file.remove(paste('tempres_',yearnumber,'.asc',sep=""))
}