lower.tridiag <- function(n) {
    if (n > 2) {
        A <- diag(n)
        A[2:n,1:(n-1)] <- A[2:n,1:(n-1)] + diag(n-1)
        A[3:n,1:(n-2)] <- A[3:n,1:(n-2)] + diag(n-2)
    } 
    if (n == 2) {
        A <- diag(n)
        A[2,1] <- 1
    }
    if (n == 1) {
        A <- 1
    }
    return(A)
}

# vim: ft=r
