# zoek de cellnummers van het gereprojecteerde radarbeeld bij alle dagstations 

setwd('D:/2197.50/')

hires=F
lores=T

if(lores) res <- 2500
if(hires) res <- 1000
# lees cellnummers met coordinaten in
if(hires) cells <- read.table('locations/cells_hires_RD_all.dat',header=T)
if(lores) cells <- read.table('locations/cells_lores_RD_all.dat',header=T)
cells <- subset(cells,land == 1)

# lees coordinaten van dagstations (combineer NL en DE)
dagstationsNL <- read.table('locations/dagstations_NL.csv',header=T,sep=",")
dagstations <- dagstationsNL[,c("id","rdx","rdy")]
dagstationsDE <- read.table('DWD/dagstations_selectie.csv',header=T,sep=",")
dagstationsDE <- dagstationsDE[,c("ID","X..m.","Y..m.")]
dagstationsDE$ID <- dagstationsDE$ID+200000
names(dagstationsDE) <- names(dagstations)
dagstations <- rbind(dagstations,dagstationsDE)

# KED heeft ook radar data op uurstations nodig. Voeg die toe,
uurstationsNL <- read.table('locations/uurstations_NL.csv',header=T,sep=",")
uurstations <- uurstationsNL[,c("id","rdx","rdy")]
uurstationsDE <- read.table('DWD/uurstations_selectie.csv',header=T,sep=",")
uurstationsDE <- uurstationsDE[,c("ID","X..m.","Y..m.")]
uurstationsDE$ID <- uurstationsDE$ID+100000
names(uurstationsDE) <- names(uurstations)
uurstations <- rbind(uurstations,uurstationsDE)

allestations <- rbind(dagstations,uurstations)

cellnrs <- allestations$rdx * 0
kolomnummer <- allestations$rdx *0
for(s in seq(dim(allestations)[1])){
  #print(paste("Searching station",s,"of",dim(dagstations)[1]))
  # calculate Euclidean distance
  d <- sqrt( (allestations$rdx[s] - (cells$rdx+res/2))^2 + (allestations$rdy[s] - (cells$rdy+res/2))^2 )
  mind <- min(d,na.rm=T)
  index <- which(d==mind)  
  cellnrs[s] <- cells$cellnr[index]  
  kolomnummer[s] <- index
  #print(cells[index,])
}
allestations <- cbind(allestations,cellnrs)
allestations <- cbind(allestations,kolomnummer)

if(hires) write.table(allestations, file='locations/alle_stations_met_kolomnrs_hires.csv', sep=",",append=F,row.names=F,col.names=T)
if(lores) write.table(allestations, file='locations/alle_stations_met_kolomnrs_lores.csv', sep=",",append=F,row.names=F,col.names=T)


