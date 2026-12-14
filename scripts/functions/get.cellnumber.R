#&r

get.cellnumber <- function(x,y,cellsize=2.5) {
### Function to determine the cellnumber for coordinates 'x' and 'y'.

    # x and y may be vectors, but they must be of equal length:
    if (length(x) != length(y)) stop("Coordinate vectors r and y not of equal length")

    if (cellsize == 2.5) {
    # cellsize = 2.5km
        if (any(x < -245.4722 | x > 444.5278)) 
            stop("One or more of the x coordinates are outside the range ")
        if (any(y > 835.4887 | y < 145.4887))
            stop("One or more of the y coordinates are outside the range ") 

        mid <- array(seq(277*277),dim=c(277,277))
        i <- (835.4887 - y) %/% 2.5 + 1
        j <- (x+245.4722) %/% 2.5 + 1

    } else {
    # cellsize = 1km
        if (any(x < -241.2754 | x > 506.7246))
            stop("One or more of the x coordinates are outside the range ")
        if (any(y > 905.7929 | y < 101.7929))
            stop("One or more of the y coordinates are outside the range ") 

        mid <- array(seq(748*804),dim=c(748,804))
        i <- (904.7929 - y) %/% 1 + 1
        j <- (x+2412.754) %/% 1 + 1
    }
    out <- mid[cbind(i,j)]
    out
}
