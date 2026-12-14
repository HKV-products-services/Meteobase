skip.nonzeros <- function(x,i,n) {
###############################################################################
# Wrapper function for skip_nonzeros.c
# Returns the number of non-zero values in vector 'x' starting at index 'i'.
###############################################################################
    if (i < 1) stop("\"i\" must me greater or equal to 1.")

    k <- 0

#    k <- .Call(skip_nonzeros,
#        as.double(x),
#        as.integer(i),
#        as.integer(n),
#       as.integer(k),
#        NAOK=TRUE
#    )
  
# dit doet totaal wat anders...
#call naar de c-functie vervangen door R-code    
#idx <- which(x > 0.001 & !is.na(x))    
#k <- length(idx)

# en nu correct:  
  while ((x[i] > 0.001)&(!is.na(x[i]))&(i<=n)){
    i<-i+1
    k<-k+1
  }
  return(k)
}
