# klein script om alle (geconverteerde) uurwaarden uit de radarbeelden boven
# de dagstations uit te lezen en weg te schrijven in een data frame.


args   		<- commandArgs(trailingOnly = TRUE)    
year		<- args[1]
pad <- args[2]

#pad <- "D:/2197.50/scripts/"
#year <- 2013

if(year<2008) res <- 'lores' else res <- 'hires'

fname <- paste(pad,"dagstations_met_kolomnrs_",res,".csv", sep="") 
dagstations <- read.table(fname, header=T, sep=",")

print(paste("Reading ",year,"...\n"))
if(res=='hires'){
  fname<- paste(pad,year,"_data_01h.dat", sep="")
}else{
  fname<- paste(pad,year,"_data_01h_lores.dat", sep="")
}
data <- read.table(fname, header=F, colClasses="integer", sep=",")
print('Done reading')


selection <- data[,dagstations$kolomnummer]
rm(data)  
selection <- as.data.frame(selection)
names(selection) <- sprintf("id%03d",dagstations$id)
print('Writing output')
fname_out <- paste(pad,year,"_data_01h_dagstations.dat", sep="")
write.table(selection, file=fname_out, row.names=F, col.names=T, quote=F, sep=",")
print('Done.')