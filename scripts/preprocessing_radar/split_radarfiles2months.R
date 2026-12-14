# split data files into months to reduce memory load and parallelize.

# 
args <- commandArgs(TRUE)
year<-args[1]
month <- args[2]
pad <- args[3]

#pad  <- 'R:/pr/2197_50/'
#year <- 2013

setwd(pad)

#calculate number of days in the relevant years
leaps <- seq(1904,2096,4)
dim <- c(31,28,31,30,31,30,31,31,30,31,30,31)
if(length(which(leaps==year))>0) dim[2] <- 29

print(paste("Now loading radar data for",year))
datamatrix <- read.table(file=paste(year,"_data_01h.dat",sep=""), header=FALSE,  colClasses="integer", sep=",")
#datamatrix <- matrix(NA,nrow=8760,ncol=1000)
dt <- read.table(file=paste(year,"_datetimes.dat",sep=""), header=TRUE, sep="\t")
times <- dt$datetimes
months <- as.integer(substring(times,6,7))

#if(year==2008) start <- 3 else start <- 1
#for(m in seq(start,12,1)){
print(paste('Extracting month',month))
indices <- which(months==month)
subset <- datamatrix[indices,]
print(paste('Test: dimensions: ',dim(subset)))
subset2 <- times[indices]
outfile_data <- paste(year,'_data_01h_',month,'.dat',sep="")
outfile_dt <- paste(year,'_datetimes_',month,'.dat',sep="")
names(subset2) <- c("datetimes")
write.table(subset,file=outfile_data,append=F,sep=",",row.names=F,col.names=F,quote=F)
cat("datetimes\n",file=outfile_dt,append=F)
write.table(subset2,file=outfile_dt,append=T,sep="\t",row.names=F,col.names=F,quote=F)
print('Klaar!!')
 # rm(subset)
#  rm(subset2)
#}



