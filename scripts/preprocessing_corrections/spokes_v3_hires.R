# test spokecorrection on sums
require(raster)
setwd('R:/pr/2197_50/')
source("corrections.R")

args <- commandArgs(TRUE)
year <- as.integer(args[1])
# year <- 2011

writeASCII <- function(rast,filename,fillvalue){
  cat(paste('ncols',dim(rast)[2],'\n'),file=filename,append=F)
  cat(paste('nrows',dim(rast)[1],'\n'),file=filename,append=T) 
  box <- bbox(extent(rast))
  cat(paste('xllcorner',box[1,1],'\n'),file=filename,append=T) 
  cat(paste('yllcorner',box[2,1],'\n'),file=filename,append=T) 
  cat(paste('cellsize',(box[2,2]-box[2,1])/dim(rast)[1],'\n'),file=filename,append=T)
  cat(paste('NODATA_value',fillvalue,'\n'),file=filename,append=T)
  grid <- as.matrix(rast)  
  grid[is.na(grid)] <- fillvalue
  write.table(grid,file=filename,append=T,row.names=F,col.names=F) 
}
azirast <- raster(Roteer2(as.matrix(read.table('azimap_debilt_hires.dat',sep=",")),748,804))
writeASCII(azirast,'azimap_test.asc',0)
drast <- raster(Roteer2(as.matrix(read.table('distmap_debilt_hires.dat',sep=",")),748,804))
writeASCII(drast,'distmap_test.asc',0)

# radar coordinates in reprojected radar-images (748x804)
bilt <- c(140774,456772)/1e3
helder <- c(112550,544075)/1e3
bilt_rc <- c(floor(bilt[1]-(-241275.4)/1e3)+1, floor(bilt[2]-(101792.9)/1e3)+1)
helder_rc <- c(floor(helder[1]-(-241275.4)/1e3)+1, floor(helder[2]-(101792.9)/1e3)+1)
azimap_bilt <- as.matrix(read.table('azimap_debilt_hires.dat',header=F,sep=","))
azimap_held <- as.matrix(read.table('azimap_denhelder_hires.dat',header=F,sep=","))
distmap_bilt <- as.matrix(read.table('distmap_debilt_hires.dat',header=F,sep=","))
distmap_held <- as.matrix(read.table('distmap_denhelder_hires.dat',header=F,sep=","))

# read precip sums and spokemap_v1, convert to arcascii
sumhires <- raster(as.matrix(read.table('spoke_analysis/precip_in_sum_2009-2013.dat',sep=",")))
#writeASCII(sumhires,'D:/2197.50/p_sumhires.asc',0)
spokehires_v1 <- raster(Roteer2(as.matrix(read.table('spoke_analysis/spaakmap_3.dat',sep=",")),748,804))
#writeASCII(spokehires_v1,'D:/2197.50/spokes_hires.asc',0)

# identify clutter pixels
crad <-10
thresholds <- c(1.15,2000)
prec <- Roteer(sumhires,804)/5. #mm/y
cluttermap <- prec * 0
for(i in seq(dim(prec)[1])){
  for(j in seq(dim(prec)[2])){
    if(!is.na(prec[i,j])){
      sub1 <- prec[seq(i-crad,i+crad,1),]
      sub2 <- sub1[,seq(j-crad,j+crad,1)]
      bgmean <- mean(sub2,na.rm=T)
      if(((prec[i,j]/bgmean)>thresholds[1])|prec[i,j]>thresholds[2]) {
        cluttermap[i,j] <- 1
      }
    }
  }    
}
 write.table(cluttermap,file='cluttermap_hires_v3.dat',sep=",",row.names=F,col.names=F)
cluthires_v1 <- raster(Roteer2(as.matrix(read.table('cluttermap_hires_v3.dat',sep=",")),748,804))
# writeASCII(cluthires_v1,'D:/2197.50/clutter_hires.asc',0)

# adjust spokes for De Bilt
spaakmap1 <- Roteer(as.matrix(spokehires_v1),804)
spaakmap2 <- spaakmap1
azimap <- azimap_bilt
azires <- 0.25
for(deg in seq(0+azires,360-azires,azires)){
  if((length(which(spaakmap1[which(azimap==deg,arr.ind=T)]==1))>0)) {
    print(paste('De bilt',deg))
    for(i in seq(0,1/azires)) spaakmap2[which(azimap==(deg-0.5+i*azires))] <- 1
  }
  if(deg==90.5 | deg==90.75) {
    spaakmap2[which(azimap==deg)] <- 1
  }
  if((deg>=193.0) & (deg<=195.0)) spaakmap2[which(azimap==deg)] <- 1
  if(deg==219.0|deg==219.25) spaakmap2[which(azimap==deg)] <- 1  
  if((deg>=233.25)&(deg<=233.75)) spaakmap2[which(azimap==deg)] <- 1  
  if((deg>=242.5)&(deg<=244.5)) spaakmap2[which(azimap==deg)] <- 1  
  if((deg>=243.25)&(deg<=244.0)) spaakmap2[which(azimap==deg)] <- 1  
  if((deg>=246.25)&(deg<=251.)) spaakmap2[which(azimap==deg)] <- 1  
  #if((deg>=249.25)&(deg<=251.)) spaakmap2[which(azimap==deg)] <- 1  
}
for(deg in seq(0+azires,360-azires,azires)){  
    if((deg>=220.75)&(deg<=221.5)) {
      spaakmap2[which(azimap==deg)] <- 0  
    }
}
# and Den Helder
spaakmap3 <- spaakmap2
azimap <- azimap_held
for(deg in seq(0+azires,360-azires,azires)){
  if((length(which(spaakmap2[which(azimap==deg,arr.ind=T)]==2))>0)) {
    print(paste('Den Helder',deg))
    for(i in seq(0,2/azires)) spaakmap3[which(azimap==(deg-1+i*azires))] <- 2
    if(deg>=62.5&deg<=62.75) spaakmap3[which(azimap==deg)] <- 2      
  }
}
# writeASCII(raster(Roteer2(as.matrix(spaakmap3),748,804)),'D:/2197.50/spokes_hires_v2.asc',0)

print('Calculating factors for De Bilt')

 cat(paste('Year','Row','Col','Val', 'Surr','Factor','\n',sep=","),file=paste('clutterstats_',year,'_hires_v5.dat',sep=""),append=F)      
 stfn <- paste('spokestats_',year,'_hires_v5.dat',sep="")  
 cat(paste('radar','spoke','Ngb1','Ngb2','Dist','Row','Col','SurMed','AziMed','Sur/Azi','\n',sep=","),file=stfn,append=F)

if(year==2008) start=3 else start=1
cells <- read.table('cells_hires_RD_all.dat',header=T)
cells <- subset(cells,land==1)
for(m in seq(start,12)){   
  print(paste(year,'-',m))
  # make a map of the monthly sums
  file <- paste('data/',year,'_data_01h_',m,'.dat',sep="")
  data <- read.table(file,sep=",",header=F)  
  sums <- colSums(data,na.rm=T)/100.
  if(m == start) asums <- sums else asums <- asums + sums
}
mat <- matrix(nrow=804,ncol=748)
for(i in seq(length(cells$cellnr))){
  mat[cells$row[i],cells$col[i]] <- asums[i]        
}
map2 <- as.matrix(Roteer(mat,804))            
# write.table(map2,file='temp_jaarsom2011.dat',sep=",",row.names=F,col.names=F)
#map2 <- read.table('temp_jaarsom2011.dat',header=F,sep=",")
# clutter  
inds <- which(cluttermap==1, arr.ind=T)
for(i in seq(length(inds[,1]))){
  subarea <- map2[seq(inds[i,1]-crad,inds[i,1]+crad,1),]
  subarea <- subarea[,seq(inds[i,2]-crad,inds[i,2]+crad,1)]
  subclut <- cluttermap[seq(inds[i,1]-crad,inds[i,1]+crad,1),]
  subclut <- subclut[,seq(inds[i,2]-crad,inds[i,2]+crad,1)]
  subarea[which((subarea==0) | (subclut==1) ,arr.ind=T)] <- NA    
  factor <- map2[inds[i,1],inds[i,2]] / mean(subarea,na.rm=T)
  cat(paste(year,inds[i,1],inds[i,2],map2[inds[i,1],inds[i,2]],mean(subarea,na.rm=T),factor,'\n',sep=","),file=paste('clutterstats_',year,'_hires_v3.dat',sep=""),append=T)      
  #print(cluttermap[inds[i,1],inds[i,]])
}    
      
spaakmap_numbered <- spaakmap3 *NA

# # calculate correction factors for each spoke  
 azimap <- azimap_bilt
 distmap <- distmap_bilt
  cellist<-c(0)
  spaaknr <- 0
spyn<-FALSE
for(deg in seq(0+azires,360-azires,azires)){
  print(paste(year,'De Bilt',deg,'degrees'))
  # check if spoke
  if(length(which(spaakmap3[which(azimap==deg,arr.ind=T)]==1))>0) spyn<-TRUE else spyn<-FALSE
  # check whether the neigbours are spokes. If that's the case move until a non-spoke is found
  if(spyn){    
    pspyn<-T
    pspc<-0
    while(pspyn){
      pspc<-pspc+1
      if(length(which(spaakmap3[which(azimap==deg-pspc*azires,arr.ind=T)]==1))>0) pspyn<-T else pspyn <- F
    }      
    nspyn<-T
    nspc<-0
    while(nspyn){
      nspc<-nspc+1
      if(length(which(spaakmap3[which(azimap==deg+nspc*azires,arr.ind=T)]==1))>0) nspyn<-T else nspyn <- F
    }      
    # increment to make a spoke iD map
    spaaknr <- spaaknr + 1
    spaakmap_numbered[which((azimap>deg-1.0 & azimap<deg+1.0)&(spaakmap3==1))] <- spaaknr
    # distances for this spoke      
    rcs <- which((azimap>deg-1.0 & azimap<deg+1.0)&(spaakmap3==1),arr.ind=T)
    dists <- sort(unique(round(sqrt((rcs[,1] - bilt_rc[1])^2 + (rcs[,2]-bilt_rc[2])^2))),decreasing=F)
    dnr <- 0
    for(d in dists){      
      dnr <- dnr + 1
      # indices to correct
      i1 <- which((azimap>deg-2*azires) & (azimap<deg+2.0*azires) & (distmap>d-2) & (distmap<d+2) & (spaakmap3==1),arr.ind=T)
      i2 <- which((azimap>(deg-pspc*azires*azires)-2.*azires) & (azimap<(deg-pspc*azires*azires)+2.0*azires)& (distmap>d-2) & (distmap <d+2) & (spaakmap3==0),arr.ind=T)
      i2 <- rbind(i2,which((azimap>(deg+nspc*azires)-2*azires) & (azimap<(deg+nspc*azires)+2.0*azires) & (distmap>d-2) & (distmap<d+2) & (spaakmap3==0), arr.ind=T))              
            
      #         print(paste(deg,d,nrow(i1),nrow(i2),i1[1],i1[2]))
      if(length(i2)<2 | length(i1)==0) next        
      val1 <- seq(length(i1[,1]))*NA
      for(s in seq(length(i1[,1]))){
        val1[s] <- map2[i1[s,1],i1[s,2]]
      } 
      val2 <- seq(length(i2[,1]))*NA
      for(s in seq(length(i2[,1]))){
        val2[s] <-map2[i2[s,1],i2[s,2]]
      }
      factor <- median(val2,na.rm=T)/median(val1,na.rm=T)        
      if(!is.na(factor)){
        for(ii in seq(dim(i1)[1])){
          cel <- i1[ii,1]*1000 + i1[ii,2]
          if(length(which(cellist==cel))==0){           
           cat(paste(1,spaaknr,pspc,nspc,d,i1[ii,1],i1[ii,2],median(val1,na.rm=T),median(val2,na.rm=T),factor,'\n',sep=","),file=stfn,append=T)
            cellist <- rbind(cellist,cel)
          }
        }
      }
    }
  }
}  
azimap <- azimap_held  
distmap <- distmap_held
spyn<-FALSE
for(deg in seq(0+azires,360-azires,azires)){  
  # check if spoke
  if(length(which(spaakmap3[which(azimap==deg,arr.ind=T)]==2))>0) spyn<-TRUE else spyn<-FALSE  
  # check whether the neigbours are spokes. If that's the case move until a non-spoke is found
  if(spyn){    
    print(paste(spaaknr, year,'Den Helder',deg,'degrees'))
    pspyn<-T
    pspc<-0
    while(pspyn){
      pspc<-pspc+1
      if(length(which(spaakmap3[which(azimap==deg-pspc*azires,arr.ind=T)]==2))>0) pspyn<-T else pspyn <- F
    }      
    nspyn<-T
    nspc<-0
    while(nspyn){
      nspc<-nspc+1
      if(length(which(spaakmap3[which(azimap==deg+nspc*azires,arr.ind=T)]==2))>0) nspyn<-T else nspyn <- F
    }      
    # increment to make a spoke iD map
    spaaknr <- spaaknr + 1
    spaakmap_numbered[which((azimap>deg-1.0 & azimap<deg+1.0)&(spaakmap3==2))] <- spaaknr
    # distances for this spoke      
    rcs <- which((azimap>deg-1.0 & azimap<deg+1.0)&(spaakmap3==2),arr.ind=T)
    dists <- unique(round(sqrt((rcs[,1] - helder_rc[1])^2 + (rcs[,2]-helder_rc[2])^2)))
    dnr <- 0
    for(d in dists){      
      dnr <- dnr + 1
      # indices to correct
      i1 <- which((azimap>deg-2.0*azires) & (azimap<deg+2.0*azires) & (distmap>d-2) & (distmap<d+2) & (spaakmap3==2),arr.ind=T)
      i2 <- which((azimap>(deg-pspc*azires)-2.*azires) & (azimap<(deg-pspc*azires)+2.0*azires )& (distmap>d-2) & (distmap <d+2) & (spaakmap3==0),arr.ind=T)
      i2 <- rbind(i2,which((azimap>(deg+nspc*azires)-2.0*azires) & (azimap<(deg+nspc*azires)+2.0*azires) & (distmap>d-2) & (distmap<d+2) & (spaakmap3==0), arr.ind=T))              
      #cat(paste(deg,d,dim(i1)[1],dim(i2)[1],'\n',sep=","),file="D:/temp.dat",sep=",",append=T)
      if(length(i2)<2 | length(i1)==0) next
      val1 <- seq(length(i1[,1]))*NA
      for(s in seq(length(i1[,1]))){
        val1[s] <- map2[i1[s,1],i1[s,2]]
      } 
      val2 <- seq(length(i2[,1]))*NA
      for(s in seq(length(i2[,1]))){
        val2[s] <-map2[i2[s,1],i2[s,2]]
      }
      factor <- median(val2,na.rm=T)/median(val1,na.rm=T)
      
      if(!is.na(factor)){
        for(ii in seq(dim(i1)[1])){          
          cel <- i1[ii,1]*1000 + i1[ii,2]
#           if(cel == 480508){
#              print('wacht effe')
#           }
          if(length(which(cellist==cel))==0){          
            cat(paste(2,spaaknr,pspc,nspc,d,i1[ii,1],i1[ii,2],median(val1,na.rm=T),median(val2,na.rm=T),factor,'\n',sep=","),file=stfn,append=T)
            cellist<-rbind(cellist,cel)
          }
        }
      }
    }
  }
}    
# #write.table(spaakmap_numbered,file="spokemap_hires_v3.dat",row.names=F,col.names=F,append=F,sep=",")

print('Ready. Now check correction for this year.')

stats <- read.table(paste('spokestats_',year,'_hires_v5.dat',sep=""),sep=",",header=T)
map3 <- map2
for(ss in seq(dim(stats)[1])){
  statrow <- stats[ss,]
  if(!is.na(statrow[10])&(statrow[10]>1)){    
    map3[as.numeric(statrow[6]),as.numeric(statrow[7])] <- map2[as.numeric(statrow[6]),as.numeric(statrow[7])] * as.numeric(statrow[10])
  }
}

# 
writeASCII(raster(Roteer2(as.matrix(map2),748,804)),paste('R:/pr/2197_50/',year,'_test_voor.asc',sep=""),0)
writeASCII(raster(Roteer2(as.matrix(map3),748,804)),paste('R:/pr/2197_50/',year,'_test_na.asc',sep=""),0)
dnoc <- map2
dcor <- map3
dif <- map3-map2
png(paste('testcorr2_',year,'.png',sep=""),res=600, width=9, height=5, units="cm", pointsize=4)       
par(mfrow=c(1,3))  
image.plot(as.matrix(dnoc),zlim=c(400,1200),main=paste(year,'no correction'))
image.plot(as.matrix(dcor),zlim=c(400,1200),main=paste(year,'with correction'))
image.plot(as.matrix(dif),zlim=c(-200,200),main=paste(year,'Difference: Cor. - No cor.'))
dev.off()    
