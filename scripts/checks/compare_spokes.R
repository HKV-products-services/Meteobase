# plot jaarsommen
require(spectralGP)

setwd('R:/pr/2197_50/')
years <- seq(2000,2007)
for(year in years){
  cor <- read.table(paste('out2/sumprec_',year,'.asc',sep=""),skip=1)
  nc <-   read.table(paste('out_nocorrection/sumprec_',year,'.asc',sep=""),skip=1)
  dif <- cor - nc
  png(filename=paste('summaps2_',year,'.png',sep=""), res=600, width=10, height=5, units="cm", pointsize=4)    
  par(mfrow=c(1,3))
  image.plot(as.matrix(nc),zlim=c(600,1200),main=paste(year,'no correction'))
  image.plot(as.matrix(cor),zlim=c(600,1200),main=paste(year,'with correction'))
  image.plot(as.matrix(dif),zlim=c(-100,100),main=paste(year,'difference: cor. - no cor.'))
  dev.off()
}