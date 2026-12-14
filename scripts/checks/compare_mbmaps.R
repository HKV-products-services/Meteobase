# compare maps
require(spectralGP)

setwd('R:/pr/2197_50/')
years <- seq(2000,2013)


for(year in years){
  fnoc <- paste('out_nocorrection/sumprec_',year,'.asc',sep="")
  fcor <- paste('out3/sumprec_',year,'.asc',sep="")
  dnoc <- read.table(fnoc,skip=1)
  dcor <- read.table(fcor,skip=1)
  dnoc[dnoc==0] <- NA
  dcor[dcor==0] <- NA
  dif <- dcor - dnoc
  
  png(paste('summaps_final_',year,'.png',sep=""),res=600, width=9, height=5, units="cm", pointsize=4)       
  par(mfrow=c(1,3))  
  image.plot(as.matrix(dnoc),zlim=c(600,1200),main=paste(year,'no correction'))
  image.plot(as.matrix(dcor),zlim=c(600,1200),main=paste(year,'with correction'))
  image.plot(as.matrix(dif),zlim=c(-100,100),main=paste(year,'Difference: Cor. - No cor.'))
  dev.off()                                       
}
  
