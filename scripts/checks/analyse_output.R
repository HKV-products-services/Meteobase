# analyse output. 
# Make maps of annual sums, and differences between old/new product.

setwd('D:/Hitte_droogte/SPEI/daily/')
require(fields)
require(ncdf4)

year <- 2018
#years <- seq(2000,2013,1)
#
# plot old and new png
# keep track of maxima
# write annual maxima as asci-grids


# for(year in years){
cat(file=paste("maxima_",year,".csv",sep=""),paste('Date','Hour','Max P nieuw','Max P oud','\n',sep=","),append=F)
files <- list.files(file.path(year),'*.nc')
count <- 1
for(file in files){
  print(file)
  date <- substr(file,6,13)    
  nc <- nc_open(file.path(year,file))
  prec <- ncvar_get(nc,"daily_precip")    
  nc_close(nc)
  
  prec[prec<0]<-0
  prec <- prec / 100 # to  mm/h    
  
  cat(file=paste("maxima_",year,".csv",sep=""),paste(date,h,max(precip,na.rm=T),max(precip_oud,na.rm=T),'\n',sep=","),append=T)      
  png(paste('png/prec_',date,'.png',sep=""),res=600, width=13, height=10, units="cm", pointsize=4)       
  par(mfrow=c(1,2))
  image.plot(log10(precip),zlim=c(-2,2))      
  dev.off()      
  # for summation, set NA to 0
  precip[which(is.na(precip))] <- 0
  
  if(count==1) sumprec <- precip else sumprec <- sumprec + precip
  count <- count + 1
}

sumprec[which(is.na(sumprec))] <- -999
sumprec_oud[which(is.na(sumprec_oud))] <- -999
cat(file=paste('sumprec_',year,'.asc',sep=""),paste('ncol',dim(sumprec)[2],'\n'),append=F)
cat(file=paste('sumprec_',year,'.asc',sep=""),paste('nrow',dim(sumprec)[1],'\n'),append=T)
cat(file=paste('sumprec_',year,'.asc',sep=""),paste('xllcorner',-100000,'\n'),append=T)
cat(file=paste('sumprec_',year,'.asc',sep=""),paste('yllcorner',100000,'\n'),append=T)
cat(file=paste('sumprec_',year,'.asc',sep=""),paste('cellsize',1000,'\n'),append=F)
cat(file=paste('sumprec_',year,'.asc',sep=""),paste('NODATA_value',-999,'\n'),append=F)
write.table(sumprec,file=paste('sumprec_',year,'.asc',sep=""),row.names=F,col.names=F,append=T)

sumprec[which(sumprec==0)]<-NA  
sumprec_oud[which(sumprec_oud==0)]<-NA
png(paste('sumpng/sumprec_',year,'.png',sep=""),res=600, width=13, height=10, units="cm", pointsize=4)       
par(mfrow=c(1,2))
#maxval <- max(c(max(prec,na.rm=T),max(precip_oud,na.rm=T)))
image.plot(sumprec,zlim=c(600,1200))      
image.plot(sumprec_oud,zlim=c(600,1200))      
dev.off()      
# }
