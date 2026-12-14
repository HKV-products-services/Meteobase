# monthly files were processed on the cluster (suffixes _1 through _12). 
# Combine them into 1 annual file for the 3-to-1 conversion. Otherwise we run into trouble every beginning of the month.

args   		<- commandArgs(trailingOnly = TRUE)    
yearnumber		<- args[1]
pad <- args[2]

#setwd('R:/pr/2554_30/testR/')
year <- yearnumber
if(year==2008){
	months <- c(1,2,3)
}else{
	months <- c(1,2,3,4,5,6,7,8,9,10,11,12)
}

#3h-datafiles
output <- paste(pad,year,"_data_03h_lores.dat",sep="")
for(m in seq(length(months))){
  print(paste('Adding month',m,'of',length(months)))
  file <- paste(pad,year,"_data_03h_lores_",months[m],".dat",sep="")
  data <- read.table(file,sep=",",header=F)     
  if(m==1){    
    write.table(data,file=output,row.names=F,append=F,col.names=F,quote=F,sep=",")
  }else{
    write.table(data,file=output,row.names=F,append=T,col.names=F,quote=F,sep=",")      
  } 
}
# datetime-files
print("Merging datatime files...")
output <- paste(pad,year,"_datetimes_lores.dat",sep="")
for(m in seq(length(months))){
  file <- paste(pad,year,"_datetimes_lores_",months[m],".dat",sep="")
  data <- read.table(file,sep=",",header=T)     
  if(m==1){    
    write.table(data,file=output,row.names=F,append=F,col.names=T,quote=F)
  }else{
    write.table(data,file=output,row.names=F,append=T,col.names=F,quote=F)      
  } 
}

print("Done.")