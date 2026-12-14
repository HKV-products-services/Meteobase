
# adapted from original package to avoid c-code and trouble, and fixed an error + symantic error.
# (r replacement code in skip_nonzeros.R did something different). Don't know whether that was used.
# So skip_zeros is not used any more (replaced by lines 87-90 in this script)
# Skip_nonzeros is changed. NNLS package is called now. Not sure where it was called before. 

# It didn't seem like it could have worked before....

# adapted by Ruud Hurkmans (hurkmans@hkv.nl) , june 2015.

convert.series <- function(y, path_rad3to1) {
  # y : vector met 3-uur cumulatieve neerslaghoeveelheden

	#sourcen van de dependencies, zie commentaar in convert.R
	source(paste(path_rad3to1, "lower_tridiag.R", sep=""))
	#source(paste(path_rad3to1, "skip_zeros.R", sep=""))
	source(paste(path_rad3to1, "skip_nonzeros.R", sep=""))
	library(nnls)
	
  n <- length(y)
  
  # uurwaarden initialiseren:
  x <- rep(0,n)

  # daar waar y == NA, zetten we ook x == NA (NA = missing value):
  is.na(x) <- is.na(y)

  # (2) conversie uitvoeren:

  i <- 1
  previous.unknown <- TRUE
  if (any(y > 0,na.rm=TRUE)) {
      # tenminste 1 element in de reeksv is niet gelijk aan 0 of is
      # een missing value:
      while (i <= n) {
          k <- 0  
          # als y[i] missing is: ga naar de volgende
          while (is.na(y[i]) & i <= n) {
              i <- i + 1
              previous.unknown <- TRUE
          }          
          
          k <- skip.nonzeros(y,i,n)
          i <- i + k   

          # 'i' staat nu op een 0 of op een 'na' (missing value);
          # 'k' bevat het aantal opeenvolgende uurwaarden die groter zijn dan 0;

          if (previous.unknown) {
            # de 3-uurwaarden voorafgaand van deze reeks zijn onbekend
            if (k > 1) {
              A <- lower.tridiag(k)
              # voeg twee kolommen aan A toe:
              a <- array(0,dim=c(1,k))
              a[1] <- -1
              A <- matrix(c(A,a),nrow=k)
              a[2] <- -1
              A <- matrix(c(A,a),nrow=k)
              b <- y[seq(from=(i-k),to=(i-1))]
              res <- nnls(A,b)$x[seq(k)]
              x[seq(from=(i-k),to=(i-1))] <- round(res)
              previous.unknown <- FALSE
            } 
            if (identical(k,1)) {
              x[i-1] <- 0
              previous.unknown <- TRUE
            }
          } else {            
            # de 3-uurwaarden voorafgaand van deze reeks zijn bekend
            # (in feite zijn ze gelijk aan 0)
            if (k > 1) {
              A <- lower.tridiag(k)
              b <- y[seq(from=(i-k),to=(i-1))]
              res <- nnls(A,b)$x[seq(k)]
              x[seq(from=(i-k),to=(i-1))] <- round(res)
              previous.unknown <- FALSE
            } 
            if (identical(k,1)) {
              x[i-1] <- round(y[i-1])
              previous.unknown <- TRUE
            }
          }
          # sla nullen over:
          #DEBUGcat("i = ",i,", u[i] = ",u[i],", nu nullen overslaan...\n",sep="")
          #if (i <= n) {
          #    i <- skip.zeros(y,i,n)
          #} else {
          #  break
          #}
          #DEBUGcat("... i = ",i,"\n",sep="")
          while ((identical(y[i],as.integer(0)))&(i <= n)){
            # zolang er een 0 staat, schuiven we verder op
            i <- i + 1
          }
        }
    } 
    # resultaat als vector uitvoeren:
    return(as.integer(x))

}

# testing:
#v <- read.table('D:/test.dat')
#path_rad3to1 <- 'D:/2197.50/scripts/radar3to1-generic_Ruud/R/'
#res <- convert.series(t(v),path_rad3to1)

