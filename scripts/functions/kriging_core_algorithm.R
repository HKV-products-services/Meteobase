# We do the IDW interpolation 
if (groundDataAvailable) {
  # grounddata is available:
  tree[8] <- 1  
  if (groundMeasuredRain) {
    # ground stations registered rain, so perform an IDW interpolation:
    tree[6] <- 1
    coordinates(metingen) <- ~x+y
    
    # probeer de IDW interpolatie:
    idw_succeeded <- TRUE
    cat('\t Running IDW...\n')
    tryCatch(      
      result.grid <- idw(ground~1,locations=metingen,newdata=interpolation.grid,idp=2,debug.level=0),
      error=function(w) {
        idw_succeeded <<- FALSE
      },
      finally=if (!idw_succeeded) {
        cat(">>> IDW interpolatie niet gelukt, geen neerslaggegevens voor ",format(current.date),"\n")
      }
    ) # end of try-catch statement    
    if (idw_succeeded) {
      tree[5] <- 1
      idw.matrix <- as.matrix(result.grid["var1.pred"])
      rm(result.grid)
      cat("\t IDW interpolatie uitgevoerd.\n")
    }    
  } else {
    # ground stations registered no rain
    result.grid <- cbind(xy.coord,data.frame(var1.pred=rep(0,nrow(xy.coord))))
    coordinates(result.grid) <- ~x+y
    suppressWarnings(gridded(result.grid) <- TRUE)
    idw.matrix <- as.matrix(result.grid)
    rm(result.grid)    
    cat("\t Waarschuwing: grondstations hebben geen neerslag geregistreerd, dus nullen ingevuld voor IDW waarden.\n")
  }
  # stations measure in 0.1 mm/h, output is in 0.01 mm/h
  idw.matrix <- idw.matrix*10
}


if(!noRadarData) tree[7]<-1

# do KED if ground data and some radar data are available
if (groundDataAvailable && !noRadarData) {
    # both ground and at least some of the radardata are available    
    if (groundMeasuredRain && radarMeasuredRain) {
        # the radars have measured rain, therefore we try a regular KED:
        tree[4] <- 1
        metingen <- cbind(metingen,data.frame(radar=radar.data[metingen$radarcel]))
        metingen <- subset(metingen,select=-radarcel)
        metingen <- subset(metingen,select=-duplicates)
        metingen <- subset(metingen,select=-id)
            
        # grondstations meten 0.1 mm en de radar 0.01 mm:
        metingen <- transform(metingen,ground=10*ground)
        # the 'krige' function doesn't like NA's in the 'radar' attribute:
        metingen <- subset(metingen,!is.na(radar))
        

        g.vgm <- vgm(var(metingen$ground - metingen$radar),"Exp",10,0)
        
        # maak een SpatialPointsDataFrame van de metingen:
        coordinates(metingen) <- ~x+y

        # voeg radar gegevens toe aan het interpolatie grid (dit is nodig voor KED):
        kriging.grid <- cbind(xy.coord,data.frame(radar=values$precipitation[jj]))
        coordinates(kriging.grid) <- ~x+y
        suppressWarnings(gridded(kriging.grid) <- TRUE)

        kriging_succeeded <- TRUE
        cat("\t Running KED...\n")
        tryCatch(            
            result.grid <- krige(ground~1+radar,metingen,kriging.grid,model=g.vgm,debug.level=0),
            error=function(w) {
              cat("--- Datum:",format(current.date),"---\n","    Foutmelding: ",
                    conditionMessage(w),"\n")
                kriging_succeeded <<- FALSE
            },
            finally=if (!kriging_succeeded) {
                cat(">>> KED interpolatie niet gelukt. Alleen radargegevens worden gebruikt voor",format(current.date),"\n")
            }
        ) # end of try-catch statement

        # extract the prediction result as a matrix (necessary to round the results and remove 
        # predictions of negative rainfall amounts):
        if (kriging_succeeded) {
            tree[3] <- 1
            ked.matrix <- as.matrix(result.grid["var1.pred"])
            cat("\t KED succeeded.\n")
            rm(result.grid)
        } else {
            # if the kriging does not succeed, we put in the radar data instead:
            ked.matrix <- as.matrix(kriging.grid)
            rm(kriging.grid)            
        } # KED done.
    } else {
        # NOT both radar and stations measured rain
        if(groundMeasuredRain && !radarMeasuredRain){
          # if the groundstations did, but the radar dit not observe any rain, write the IDW results
          tree[2]<-1
          ked.matrix <- idw.matrix      
          cat("\t Waarschuwing: radar heeft geen neerslag geregistreerd maar grondstations wel, dus IDW interpolatie gebruikt.\n")
        } else {        
          # if the groundstations (and possibly the radar) didn't observe rain, write the radar values
          result.grid <- cbind(xy.coord,data.frame(radar=values$precipitation[jj]))
          coordinates(result.grid) <- ~x+y
          suppressWarnings(gridded(result.grid) <- TRUE)
          ked.matrix <- as.matrix(result.grid)
          rm(result.grid)
          cat("\t Waarschuwing: grondstations hebben geen neerslag geregistreerd, dus radar waarden gebruikt.\n")
        }
    } # end of check whether rain was measured.
} else { # not both datasets are available.
  if(groundDataAvailable && noRadarData){     
    ked.matrix <- idw.matrix
    cat("\t Waarschuwing: geen gegevens van radar beschikbaar, dus IDW interpolatie gebruikt.\n")
  }
  if(!groundDataAvailable && !noRadarData){    
    # no ground data avaible, but there's readar
    if (radarMeasuredRain) {
      # ground station data is missing, but radar is available and rain is measured so store radar data:   
      tree[1] <- 1
      result.grid <- cbind(xy.coord,data.frame(var1.pred=values$precipitation[jj]))
      coordinates(result.grid) <- ~x+y
      suppressWarnings(gridded(result.grid) <- TRUE)
      ked.matrix <- as.matrix(result.grid)
      rm(result.grid)
      cat("\t Waarschuwing: geen gegevens van grondstations beschikbaar, dus radar gebruikt.\n")
    } else {      
      # ground station data is missing, but radar is available and measured NO rain:
      result.grid <- cbind(xy.coord,data.frame(var1.pred=rep(0,nrow(xy.coord))))
      coordinates(result.grid) <- ~x+y
      suppressWarnings(gridded(result.grid) <- TRUE)
      ked.matrix <- as.matrix(result.grid)
      rm(result.grid)
      cat("\t Waarschuwing: geen gegevens van grondstations beschikbaar, en radar heeft geen neerslag geregistreerd: nullen ingevuld.\n")
    } # check whether radar >0 if ground NA
  }    
}
