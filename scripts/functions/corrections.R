# corrections.R
# 2026-10-16: spectralGP niet beschikbaar en hier niet gebruikt (#126)
#  require(spectralGP)
# 2026-10-16: setwd uit; de kriging draait in de werkmap (#2)
#  setwd('R:/pr/2197_50/')
# 2026-10-16: get.cellnumber() wordt niet aangeroepen (#2)
#  source("get.cellnumber.R")
 require(sp)
 require(gstat)

# correct for spokes and clutter, using previously defined correction factors / clutter maps

Roteer <- function(map,rows){
  testdata <- t(as.matrix(map))  
  testdata2 <- testdata
  for(i in seq(1,rows)) testdata2[,i] <- testdata[,rows+1-i]  
  data <- testdata2
  rm(testdata2)
  #image.plot(testdata)  
  return(data)
}

Roteer2 <- function(map,rows,cols){
  testdata <- t(as.matrix(map))  
  testdata2 <- testdata
  for(i in seq(1,rows)) testdata2[,i] <- testdata[,rows+1-i]  
  for(i in seq(1,cols)) testdata2[i,] <- testdata[cols+1-i,]  
  data <- testdata2
  rm(testdata2)
  #image.plot(testdata)  
  return(data)
}


# # # ###### test data lores
#  datamatrix <- read.table(file="R:/pr/2197_50/data/2009_data_01h_1.dat", header=FALSE,  colClasses="integer",sep=",")
#  val_in <- data.frame(precipitation=as.numeric(datamatrix[64,]))
#  rastersize <- c(804,748)
# # rastersize <- c(277,277)
#  clutmap <- read.table("R:/pr/2197_50/cluttermap_hires.dat",header=F,sep=",")
#  spokemap <- read.table("R:/pr/2197_50/spokemap_hires_v2.dat",header=F,sep=",")
#  spokestats <- read.table('R:/pr/2197_50/spokestats_2009_hires_v2.dat',header=T,sep=",")
#  distmap_bilt <- read.table('R:/pr/2197_50/distmap_debilt_hires.dat',header=F,sep=",")
#  distmap_held <- read.table('R:/pr/2197_50/distmap_denhelder_hires.dat',header=F,sep=",")
#  clutterstats <- read.table('R:/pr/2197_50/clutterstats_2009_hires_v2.dat',header=T,sep=",")
#  ystr <- '2009' 
#  cells_hires <- read.table(file=file.path("r:/pr/2197_50/cells_hires_RD_all.dat"),header=TRUE ) # new land mask!! RD and including surface water
#  cells_hires <- subset(cells_hires,land==1)
#  xy <- data.frame(x=cells_hires$rdx/1e3,y=cells_hires$rdy/1e3)
#  xy.sp <- SpatialPoints(xy)
#  suppressWarnings(gridded(xy.sp) <- TRUE)
#  interpolation.grid <- xy.sp
#  xy.coord <- as.data.frame(interpolation.grid)
# # cellnumbers <- get.cellnumber(coordinates(interpolation.grid)[,1],coordinates(interpolation.grid)[,2])
# # cells_lores <- read.table(file=file.path("r:/pr/2197_50/cells_lores_RD_all.dat"),header=TRUE ) # new land mask!! RD and including surface water
# # cells_lores <- subset(cells_lores,land==1)
# # xy <- data.frame(x=cells_lores$rdx/1e3,y=cells_lores$rdy/1e3)
# # xy.sp <- SpatialPoints(xy)
# # suppressWarnings(gridded(xy.sp) <- TRUE)
# # jj<- match(cellnumbers,cells_hires$cellnr)
#  cells <- cells_hires
# # ######
# 

Corrections <- function(val_in, rastersize, cells, clutmap, clutterstats, distmap_bilt,distmap_held, spokestats, ystr){
  
  # make a map of the input data
  mat <- matrix(NA,nrow=rastersize[1],ncol=rastersize[2])
  for(i in seq(length(cells$cellnr))){
    mat[cells$row[i],cells$col[i]] <- val_in$precipitation[i]        
  }
  map2 <- as.matrix(Roteer(mat,rastersize[1]))            

#  png(filename=paste('D:/test.png',sep=""), res=600, width=8, height=5, units="cm", pointsize=4)    
#  image.plot(test,zlim=c(-60,60))                                               
#  dev.off()
#  
  map3 <- map2
  
  # 2026-10-16: cluttercorrectie uit; vervalt door het Gabella-filter
  # (pijplijntest 2014: geen cluttercorrectie, geen Gabella)
  # # remove the clutter by averaging over radius x radius area centered over each clutterpixel
  # inds <- which(clutmap==1,arr.ind=T)
  # for(i in seq(1,nrow(inds))){
  #   statrow <- which(clutterstats[,1]==ystr & clutterstats[,2]==inds[i,1] & clutterstats[,3]==inds[i,2])
  #   if(clutterstats[statrow,6] > 1) map3[inds[i,1],inds[i,2]] <- map2[inds[i,1],inds[i,2]] / clutterstats[statrow,6]
  # }

#  png(filename=paste('D:/test2.png',sep=""), res=600, width=8, height=5, units="cm", pointsize=4)    
#  image.plot(map3,zlim=c(100,300))                                               
#  dev.off()
#  png(filename=paste('D:/test2.png',sep=""), res=600, width=8, height=5, units="cm", pointsize=4)    
#  image.plot(test,zlim=c(-10,3))                                               
#  dev.off()
 
  map4 <- map3
  stats <- spokestats
  for(ss in seq(dim(stats)[1])){
    statrow <- stats[ss,]
    if(!is.na(statrow[10])&(statrow[10]>1)){
     # print(paste(ss,spokemap[as.numeric(statrow[6]),as.numeric(statrow[7])]))
      map4[as.numeric(statrow[6]),as.numeric(statrow[7])] <- map3[as.numeric(statrow[6]),as.numeric(statrow[7])] * as.numeric(statrow[10])
    }
  }
#   # apply correction factors for each spoke
#   for(r in seq(2)){
#     if(r==1) distmap <- distmap_bilt
#     if(r==2) distmap <- distmap_held
#     for(st in seq(1,max(spokemap,na.rm=T))){
#       for(d in seq(250)){
#         statrow <- which((stats[,1]==r)&(stats[,2]==st)&(stats[,5]==d))
#         if(length(statrow)>0){
#           loc <- c(stats[statrow,6],stats[statrow,7]) 
#           if(!is.na(stats[statrow,10]) & (stats[statrow,10]>1)){
#             # print(paste('Correcting location',loc[1],',',loc[2],'with factor',stats[statrow,10]))
#             map4[loc[1],loc[2]] <- map3[loc[1],loc[2]] * stats[statrow,10]            
#           }
#         }        
#       }
#     }
#   }
  
  outmap <- Roteer2(as.matrix(map4),rastersize[2],rastersize[1])

  # and convert map back to vector
  val_out <- val_in 
  val_out$precipitation[seq(length(cells$cellnr))] <- outmap[cells$cellnr]
  print(paste('Correction done. Mean in: ',mean(val_in$precipitation,na.rm=T),'. Mean out: ',mean(val_out$precipitation,na.rm=T),'.'))
 
#   # voeg radar gegevens toe aan het interpolatie grid (dit is nodig voor KED):
#   kriging.grid <- cbind(xy.coord,data.frame(radar=val_out$precipitation[jj]))
#   coordinates(kriging.grid) <- ~x+y
#   suppressWarnings(gridded(kriging.grid) <- TRUE)

   return(val_out)
}
 
   
