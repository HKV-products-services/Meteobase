# 2026-10-13: hires-versie van combine_monthly_files_lores.R (ontbrekende stap 2, #42).
# Voegt de maandbestanden van read_project_radardata_hires(_snel).R samen tot een jaarbestand met
# 3-uurssommen, de invoer van convert3to1_2_hires.R. Gebruik: Rscript combine_monthly_files_03h_hires.R <jaar> <pad/>
# [--maanden=1,2,3] (2026-11-09: optioneel alleen die maanden)
# Verschillen met het lores-script: bestandsnamen zonder '_lores'; 2019 alleen januari (jaargrens 2018,
# zie 11_stappenplan I-2018) in plaats van de uitzondering voor 2008; de data als tekst samenvoegen met
# file.append (inhoud identiek, ~100x sneller dan read.table/write.table). Niet te verwarren met
# combine_monthly_files_hires.R, dat 1-uursbestanden samenvoegt (#58, #59).
# monthly files were processed on the cluster (suffixes _1 through _12). 
# Combine them into 1 annual file for the 3-to-1 conversion. Otherwise we run into trouble every beginning of the month.

args   		<- commandArgs(trailingOnly = TRUE)
# 2026-11-09: optie --maanden=1,2,3: alleen die (aaneensluitende) maanden samenvoegen (notebook per maand);
# zonder optie zoals voorheen
optie_maanden <- grep("^--maanden=", args, value = TRUE)
args <- setdiff(args, optie_maanden)
yearnumber		<- args[1]
pad <- args[2]

#setwd('R:/pr/2554_30/testR/')
year <- yearnumber
# 2026-10-13: 2019 alleen januari (was: 2008 maand 1-3, lores)
if(year==2019){
	months <- c(1)
}else{
	months <- c(1,2,3,4,5,6,7,8,9,10,11,12)
}
if (length(optie_maanden) > 0) {   # 2026-11-09
  months <- sort(as.integer(strsplit(sub("^--maanden=", "", optie_maanden[1]), ",", fixed = TRUE)[[1]]))
  stopifnot(!anyNA(months), all(months %in% 1:12), all(diff(months) == 1))   # aaneensluitend: doorlopende tijdas
}

#3h-datafiles (2026-10-13: als tekst samenvoegen; de inhoud verandert niet)
output <- paste(pad,year,"_data_03h.dat",sep="")
file.create(output)                     # leeg beginnen (geen dubbele regels bij opnieuw draaien)
for(m in seq(length(months))){
  print(paste('Adding month',m,'of',length(months)))
  file <- paste(pad,year,"_data_03h_",months[m],".dat",sep="")
  if(!file.append(output,file)) stop(paste("samenvoegen mislukt:",file))
}
# datetime-files
print("Merging datatime files...")
output <- paste(pad,year,"_datetimes.dat",sep="")
for(m in seq(length(months))){
  file <- paste(pad,year,"_datetimes_",months[m],".dat",sep="")
  data <- read.table(file,sep=",",header=T)     
  if(m==1){    
    write.table(data,file=output,row.names=F,append=F,col.names=T,quote=F)
  }else{
    write.table(data,file=output,row.names=F,append=T,col.names=F,quote=F)      
  } 
}

print("Done.")