# test spokecorrection on sums
require(raster)
setwd('R:/pr/2197_50/')
source("corrections.R")

args <- commandArgs(TRUE)
year <- as.integer(args[1])
# year <- 2004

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

# radar coordinates in reprojected radar-images (748x804)
# get this form the other script
bilt <- c(140774,456772)/1e3
helder <- c(112550,544075)/1e3
bilt_rc <- c(floor((bilt[1]-(-245472.2)/1e3)/2.5)+1, floor((bilt[2]-(145488.7)/1e3)/2.5)+1)
helder_rc <- c(floor((helder[1]-(-245472.2)/1e3)/2.5)+1, floor((helder[2]-(145488.7)/1e3)/2.5)+1)
azimap_bilt <- as.matrix(read.table('azimap_lores_debilt.dat',header=F,sep=","))
azimap_held <- as.matrix(read.table('azimap_lores_denhelder.dat',header=F,sep=","))
distmap_bilt <- as.matrix(read.table('distmap_debilt_lores.dat',header=F,sep=","))
distmap_held <- as.matrix(read.table('distmap_denhelder_lores.dat',header=F,sep=","))

# read precip sums and spokemap_v1, convert to arcascii
sumlores <- raster(as.matrix(read.table('spoke_analysis/precip_in_sum_2000-2007.dat',sep=",")))
#writeASCII(sumlores,'D:/2197.50/p_sumlores.asc',0)
spokelores_v1 <- raster(Roteer2(as.matrix(read.table('spoke_analysis/spaakmap_lores_3.dat',sep=",")),277,277))
#writeASCII(spokelores_v1,'D:/2197.50/spokes_lores.asc',0)

# #writeASCII(raster(Roteer2(azimap_bilt,277,277)),'D:/2197.50/azibilt.asc',0)

# identify clutter pixels
crad <-4
thresholds <- c(1.15,2000)
prec <- Roteer(sumlores,277)/8. #mm/y
prec[which(prec==0)] <- NA
cluttermap <- prec * 0
for(i in seq(dim(prec)[1])){
  for(j in seq(dim(prec)[2])){
    if(!is.na(prec[i,j])){
      sub1 <- prec[seq(i-crad,i+crad,1),]
      sub2 <- sub1[,seq(j-crad,j+crad,1)]
      bgmean <- mean(sub2,na.rm=T)
      if(bgmean>0){
        if(((prec[i,j]/bgmean)>thresholds[1])|prec[i,j]>thresholds[2]) {
          cluttermap[i,j] <- 1
        }
      }
    }
  }    
}
write.table(cluttermap,file='cluttermap_lores_v3.dat',sep=",",row.names=F,col.names=F)
clutlores_v1 <- raster(Roteer2(as.matrix(read.table('cluttermap_lores_v3.dat',sep=",")),277,277))
#writeASCII(clutlores_v1,'D:/2197.50/clutter_lores.asc',0)

# adjust spokes for De Bilt
spaakmap1 <- Roteer(as.matrix(spokelores_v1),277)
spaakmap2 <- spaakmap1
azimap <- azimap_bilt
azires <- 0.25
for(deg in seq(0+azires,360-azires,azires)){
  if((length(which(spaakmap1[which(azimap==deg,arr.ind=T)]==1))>0)) {
    print(paste('De bilt',deg))
    for(i in seq(0,3/azires)) spaakmap2[which(azimap==(deg-1.5+i*azires))] <- 1
  }
  if((deg>=190)&(deg<=192.25)){
    spaakmap2[which(azimap==deg)] <- 1
  }  
  if((deg>=224)&(deg<=233.0)){
    spaakmap2[which(azimap==deg)] <- 1
  } 
  if((deg>=243)&(deg<=250.0)){
    spaakmap2[which(azimap==deg)] <- 1
  } 
}
# and Den Helder
spaakmap3 <- spaakmap2
azimap <- azimap_held
for(deg in seq(0+azires,360-azires,azires)){
  if((length(which(spaakmap2[which(azimap==deg,arr.ind=T)]==2))>0)) {
    print(paste('Den Helder',deg))
    for(i in seq(0,4/azires)) spaakmap3[which(azimap==(deg-2+i*azires))] <- 2   
  }
}
#writeASCII(raster(Roteer2(as.matrix(spaakmap3),277,277)),'D:/2197.50/spokes_lores_v3.asc',0)

print('Calculating factors for De Bilt')

 cat(paste('Year','Row','Col','Val', 'Surr','Factor','\n',sep=","),file=paste('clutterstats_',year,'_lores_v5.dat',sep=""),append=F)      
 stfn <- paste('spokestats_',year,'_lores_v5.dat',sep="")  
 cat(paste('radar','spoke','Ngb1','Ngb2','Dist','Row','Col','SurMed','AziMed','Sur/Azi','\n',sep=","),file=stfn,append=F)
cells <- read.table('cells_lores_RD_all.dat',header=T)
cells <- subset(cells,land==1)

file <- paste('data/',year,'_data_01h_lores.dat',sep="")
data <- read.table(file,sep=",",header=F)  
asums <- colSums(data,na.rm=T)/100.

mat <- matrix(nrow=277,ncol=277)
for(i in seq(length(cells$cellnr))){
  mat[cells$row[i],cells$col[i]] <- asums[i]        
}
map2 <- as.matrix(Roteer(mat,277))            
# 
# # clutter  
inds <- which(cluttermap==1, arr.ind=T)
for(i in seq(length(inds[,1]))){
  subarea <- map2[seq(inds[i,1]-crad,inds[i,1]+crad,1),]
  subarea <- subarea[,seq(inds[i,2]-crad,inds[i,2]+crad,1)]
  subclut <- cluttermap[seq(inds[i,1]-crad,inds[i,1]+crad,1),]
  subclut <- subclut[,seq(inds[i,2]-crad,inds[i,2]+crad,1)]
  subarea[which(subarea==0 | subclut==1)] <- NA    
  factor <- map2[inds[i,1],inds[i,2]] / mean(subarea,na.rm=T)
  cat(paste(year,inds[i,1],inds[i,2],map2[inds[i,1],inds[i,2]],mean(subarea,na.rm=T),factor,'\n',sep=","),file=paste('clutterstats_',year,'_lores_v5.dat',sep=""),append=T)      
  #print(cluttermap[inds[i,1],inds[i,]])
}    
#       
# #spaakmap_numbered <- spaakmap3 *NA
# 
 # calculate correction factors for each spoke  
 azimap <- azimap_bilt
 distmap <- distmap_bilt
 spaaknr <- 0
spyn<-FALSE
cellist <- c(0)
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
 
     # distances for this spoke 
     spaaknr <- spaaknr+1
     rcs <- which((azimap>deg-1.0 & azimap<deg+1.0)&(spaakmap3==1),arr.ind=T)
     dists <- sort(unique(round(sqrt((rcs[,1] - bilt_rc[1])^2 + (rcs[,2]-bilt_rc[2])^2))),decreasing=F)
     dnr <- 0
     for(d in dists){      
       dnr <- dnr + 1
       # indices to correct
       i1 <- which((azimap>deg-2.0*azires) & (azimap<deg+2.0*azires) & (distmap>d-2) & (distmap<d+2) & (spaakmap3==1),arr.ind=T)
       i2 <- which((azimap>(deg-pspc*azires)-2.*azires) & (azimap<(deg-pspc*azires)+2.0*azires )& (distmap>d-2) & (distmap <d+2) & (spaakmap3==0),arr.ind=T)
       i2 <- rbind(i2,which((azimap>(deg+nspc*azires)-2.0*azires) & (azimap<(deg+nspc*azires)+2.0*azires) & (distmap>d-2) & (distmap<d+2) & (spaakmap3==0), arr.ind=T))              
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
  print(paste(year,'Den Helder',deg,'degrees'))
  # check if spoke
  if(length(which(spaakmap3[which(azimap==deg,arr.ind=T)]==2))>0) spyn<-TRUE else spyn<-FALSE
  # check whether the neigbours are spokes. If that's the case move until a non-spoke is found
#   if(deg>90) break
  if(spyn){    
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
#     spaakmap_numbered[which((azimap>deg-1.0 & azimap<deg+1.0)&(spaakmap3==2))] <- spaaknr
    # distances for this spoke      
    rcs <- which((azimap>deg-1.0 & azimap<deg+1.0)&(spaakmap3==2),arr.ind=T)
    dists <- unique(round(sqrt((rcs[,1] - helder_rc[1])^2 + (rcs[,2]-helder_rc[2])^2)))
    dnr <- 0
    for(d in dists){      
      dnr <- dnr + 1
      # indices to correct
      i1 <- which((azimap>deg-1.0*azires) & (azimap<deg+1.0*azires) & (distmap>d-2) & (distmap<d+2) & (spaakmap3==2),arr.ind=T)
      i2 <- which((azimap>(deg-pspc*azires)-1.*azires) & (azimap<(deg-pspc*azires)+1.0*azires )& (distmap>d-2) & (distmap <d+2) & (spaakmap3==0),arr.ind=T)
      i2 <- rbind(i2,which((azimap>(deg+nspc*azires)-1.0*azires) & (azimap<(deg+nspc*azires)+1.0*azires) & (distmap>d-2) & (distmap<d+2) & (spaakmap3==0), arr.ind=T))              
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
            cat(paste(2,spaaknr,pspc,nspc,d,i1[ii,1],i1[ii,2],median(val1,na.rm=T),median(val2,na.rm=T),factor,'\n',sep=","),file=stfn,append=T)
            celllist <- rbind(cellist,cel)
          }
        }
      }
    }
  }
}    

print('Ready. Now check correction for this year.')
# 
stats <- read.table(paste('spokestats_',year,'_lores_v5.dat',sep=""),sep=",",header=T)
map3 <- map2
for(ss in seq(dim(stats)[1])){
  statrow <- stats[ss,]
  if(!is.na(statrow[10])&(statrow[10]>1)){    
    map3[as.numeric(statrow[6]),as.numeric(statrow[7])] <- map2[as.numeric(statrow[6]),as.numeric(statrow[7])] * as.numeric(statrow[10])
  }
}


writeASCII(raster(Roteer2(as.matrix(map2),277,277)),paste('R:/pr/2197_50/',year,'test_voor.asc',sep=""),0)
writeASCII(raster(Roteer2(as.matrix(map3),277,277)),paste('R:/pr/2197_50/',year,'test_na.asc',sep=""),0)
dnoc <- map2
dcor <- map3
dif <- map3-map2
png(paste('testcorr2_',year,'.png',sep=""),res=600, width=9, height=5, units="cm", pointsize=4)       
par(mfrow=c(1,3))  
image.plot(as.matrix(dnoc),zlim=c(400,1200),main=paste(year,'no correction'))
image.plot(as.matrix(dcor),zlim=c(400,1200),main=paste(year,'with correction'))
image.plot(as.matrix(dif),zlim=c(-200,200),main=paste(year,'Difference: Cor. - No cor.'))
dev.off()    
