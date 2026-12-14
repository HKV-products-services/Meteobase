#library(bigmemory)
#options(bigmemory.typecast.warning=FALSE)

args   		<- commandArgs(trailingOnly = TRUE)    
yearnumber		<- args[1]
pad <- args[2]

print('Arguments:')
print(yearnumber)
print(pad)


setwd(pad)

data <- read.table(paste('tempres_',yearnumber,'_lores.asc',sep=""),sep=",",header=F)

#write.big.matrix(t(data),file=paste(pad,year,"_data_01h_lores.dat",sep=""),row.names=F,sep=",")
outfile <- paste(yearnumber,"_data_01h_lores.dat",sep="")
if(file.exists(outfile)) file.remove(outfile)
for(d in seq(dim(data)[2])){
  print(paste('Writing timestep',d,'of',dim(data)[2]))
  vec <- data[,d]
  write.table(t(vec),file=outfile,sep=",",append=T,col.names=F,row.names=F) 
  #cat(file=outfile,"\n",append=T)
}
