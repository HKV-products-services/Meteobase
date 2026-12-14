# based on the netcdf output, make a  hes (2008-2013) and lores (2000-2008) map of precipitation sums. 

# Also select some rainfall rates, and keep track of how often they occur.
require(ncdf4)
require(spectralGP)
        
AziMap <- function(dims,radarxy,degrees,distances){
  # for each radar, make a map of the azimuths
  d2r <- pi/180  
  res <- 1.4
  map <- matrix(0,nrow=dims[1],ncol=dims[2])
  for(deg in degrees){
    dc<-1
    
    xy <- matrix(NA,nrow=length(distances)*10,ncol=2)
    for(subdeg in seq(deg,deg+0.9,0.1)){        
      for(dist in distances){
        xy[dc,] <- c(round(radarxy[1] + sin(subdeg*d2r)*dist) , round(radarxy[2] + cos(subdeg*d2r)*dist))
        dc<-dc+1
      }
    }
    xy <- xy[which(xy[,1]>0 & xy[,2]>0 & xy[,1] <= dim(sumprec)[1]& xy[,2] <= dim(sumprec)[2]),]  
    map[xy] <- deg  
  }
  return(map)
}
GetDataOut <- function(years,thresholds){
  count <- 1
  for(year in years){
    files <- list.files(file.path(year),'*.nc')
    for(file in files){
      print(file)
      nc <- nc_open(file.path(year,file))
      prec <- ncvar_get(nc,"Precipitation")    
      nc_close(nc)
      prec[prec<0]<-0
      prec <- prec / 100 # to  mm/h    
      for(h in seq(24)){
        if(all(is.na(prec[,,h]))) next
        if(count==1){
          sumprec <- prec[,,h]        
          freq <- array(0,dim=c(dim(prec)[1],dim(prec)[2],length(thresholds)))
          for(t in seq(length(thresholds))){
            freq[,,t] <- (prec[,,h] > thresholds[t])*1
          }        
        } else {
          sumprec <- sumprec + prec[,,h]     
          for(t in seq(length(thresholds))){
            freq[,,t] <- freq[,,t]+(prec[,,h] > thresholds[t])*1
          }        
        }      
        count <- count + 1
        #print(max(prec[,,h],na.rm=T))      
        if(max(prec[,,h],na.rm=T)<0) stop(max(prec[,,h]))
      }
    }
  }
  # save output
  print('Writing output')
  for(t in seq(length(thresholds))){
   outfn <- paste('occurrences_lores_T',thresholds[t],'.dat')  
  }
  write.table(sumprec,file='precip_sum_2000-2007.dat',row.names=F,col.names=F,append=F,sep=",")  
}

GetDataIn <- function(years,thresholds){  
  ycount <- 1  
  for(year in years){      
      file <- paste('../',year,'_data_01h_lores.dat',sep="")
      data <- read.table(file,sep=",",header=F)  
      print(paste(year))
      if(ycount==1){
        sumprect <- colSums(data,na.rm=T)/100
        freqst <- matrix(0,nrow=length(sumprect),ncol=length(thresholds))
        for(tr in seq(length(thresholds))){
          for(i in seq(dim(data)[2])){
            freqst[i,tr] <- length(which(data[,i]/100 > thresholds[tr]))
          }
        }
      }else{
        sumprect <- sumprect + colSums(data,na.rm=T)/100
        for(tr in seq(length(thresholds))){
          for(i in seq(dim(data)[2])){
            freqst[i,tr] <- freqst[i,tr] + length(which(data[,i]/100 > thresholds[tr]))
          }
        }
      } 
      ycount <- ycount + 1
  }
  cells <- read.table('../cells_lores_RD_all.dat',header=T)
  cells <- subset(cells,land==1)
  freqs <- array(0,dim=c(277,277,length(thresholds)))
  sumprec <- matrix(NA,nrow=277,ncol=277)
  for(i in seq(length(cells$cellnr))){
    sumprec[cells$row[i],cells$col[i]] <- sumprect[i]
    for(t in seq(length(thresholds))){
      freqs[cells$row[i],cells$col[i],t] <- freqst[i,t]
    }
  }
  # save output
  print('Writing output')
  for(t in seq(length(thresholds))){
    outfn <- paste('occurrences_in_lores_T',thresholds[t],'.dat')  
    write.table(freqs[,,t],file=outfn,sep=",",row.names=F,col.names=F,append=F)  
  }
  write.table(sumprec,file='precip_in_sum_2000-2007.dat',row.names=F,col.names=F,append=F,sep=",")  
}

Roteer <- function(map){
  testdata <- t(as.matrix(map))
  testdata2 <- testdata
  for(i in seq(1,277)) testdata2[,i] <- testdata[,278-i]
  data<-testdata2
  rm(testdata2)
  #image.plot(testdata)
  data[which(data==0)] <- NA
  return(data)
}

SpokeIdent <- function(azimap,datamap,value,spokemap,drempel){
  #   idenfity first, corrrection factors later
  #drempel <- 0.05
  for(deg in seq(3,357,1)){
    azi_med <- median(datamap[which(azimap==deg)],na.rm=T)
    comp_med <- median(datamap[which(azimap==deg-5|azimap==deg-4|azimap==deg-3|azimap==deg-2|azimap==deg-1|azimap==deg+1|azimap==deg+2|azimap==deg+3|azimap==deg+4|azimap==deg+5)],na.rm=T)
    if(is.na(azi_med)|is.na(comp_med)) next
    if(abs(azi_med-comp_med)/comp_med > drempel) {    
      if(azi_med<comp_med) {  
        spokemap[azimap==deg] <- value
      } 
    }  
  }
  return(spokemap)
}

setwd('R:/pr/2197_50/spoke_analysis')
years <- seq(2000,2007)
thresholds <- c(1,2,5,7.5,10,15,20,30,40,50)

# this takes a long time , do it only if needed
#GetDataOut(years,thresholds)
#GetDataIn(years,thresholds)

# read data
sumprec <- read.table('precip_in_sum_2000-2007.dat',sep=",",header=F)
freqs <- array(0,dim=c(dim(sumprec)[1],dim(sumprec)[2],length(thresholds)))
for(t in seq(length(thresholds))){
  outfn <- paste('occurrences_in_lores_T',thresholds[t],'.dat')    
  temp <- read.table(outfn,sep=",",header=F)  
  freqs[,,t] <- as.matrix(temp)
}

##################################################################################
# CLUTTER
#testdata <- as.matrix(freqs[,,8])




##################################################################################
# SPOKES

#corrfacs <- matrix(1,nrow=dim(testdata)[1],ncol=dim(testdata)[2])

# get radar coordinates
bilt <- c(140774,456772)/1e3
helder <- c(112550,544075)/1e3

# radar coordinates in meteobase output
#nc <- nc_open(file.path(2009,'NDB2_20090102.nc'))
#x <- ncvar_get(nc,"x")    
#y <- ncvar_get(nc,"y")
#nc_close(nc)
#bilt_rc <- c(which(abs(x-bilt[1])==min(abs(x-bilt[1]))),which(abs(y-bilt[2])==min(abs(y-bilt[2]))))
#helder_rc <- c(which(abs(x-helder[1])==min(abs(x-helder[1]))),which(abs(y-helder[2])==min(abs(y-helder[2]))))

# radar coordinates in reprojected radar-images (277*277)
# extent_hires: -241275.4, 506724.6, 101792.9, 905792.9 hires (804x748)
# extent_lores: -245472.2, 447027.8, 145488.7, 837988.7 lores (277x277)
bilt_rc <- c(floor((bilt[1]-(-245472.2)/1e3)/2.5)+1, floor((bilt[2]-(145488.7)/1e3)/2.5)+1)
helder_rc <- c(floor((helder[1]-(-245472.2)/1e3)/2.5)+1, floor((helder[2]-(145488.7)/1e3)/2.5)+1)

degrees <- seq(0.25,359.75,0.25)
distances <- seq(0,250)
sumprec2 <- Roteer(sumprec)
azi_bilt <- AziMap(dim(sumprec2),bilt_rc, degrees, distances)
azi_helder <- AziMap(dim(sumprec2),helder_rc, degrees, distances)
#image.plot(azi_bilt)
#image.plot(azi_helder)
write.table(azi_bilt,file='azimap_lores_debilt.dat',row.names=F,col.names=F,sep=",",append=F)
write.table(azi_helder,file='azimap_lores_denhelder.dat',row.names=F,col.names=F,sep=",",append=F)
# de bilt
# Try: compare median of a spoke with that of the surrounding 6. If more than 10% difference: spoke. 

alle_spaken <- freqs2 <- array(0,dim=c(277,277,length(thresholds)+1))
spaken <- sumprec2 * 0
spaken <- SpokeIdent(azi_bilt,sumprec2,1,spaken,0.10)
spaken <- SpokeIdent(azi_helder,sumprec2,2,spaken,0.10)
alle_spaken[,,1] <- spaken

freqs2 <- array(0,dim=c(277,277,length(thresholds)+1))
for(t in seq(length(thresholds))){
  rot_temp <- Roteer(freqs[,,t])
  freqs2[,,t] <- rot_temp
  spaken <- rot_temp * 0
  spaken <- SpokeIdent(azi_bilt,freqs2[,,t],1,spaken,0.10)
  spaken <- SpokeIdent(azi_helder,freqs2[,,t],2,spaken,0.10)    
  #image.plot(as.matrix(spaken))
  alle_spaken[,,1+t] <- spaken
}

for(t in seq(length(thresholds)+1)){
  write.table(alle_spaken[,,t],file=paste('spaakmap_lores_',t,'.dat',sep=""),row.names=F,col.names=F,sep=",",append=F)  
  if(max(alle_spaken[,,t],na.rm=T)>0){
    png(filename=paste('spaken_lores_',t,'.png',sep=""), res=600, width=8, height=5, units="cm", pointsize=4)    
    image.plot(as.matrix(alle_spaken[,,t]))
    dev.off()
  }
}

print('Klaar.')

