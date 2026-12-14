# -*- coding: utf-8 -*-
"""
Created on Mon May 11 15:51:14 2015

@author: hurkmans
"""

# get RD coordinates of DWD stations
from pyproj import Proj, transform

wgs84 = Proj(init='epsg:4326')
rd = Proj(init='epsg:28992')
# knmi radar projection
radproj = "+proj=stere +x_0=0 +y_0=0 +lat_0=90 +lon_0=0 +lat_ts=60 +a=6378.388 +b=6356.906" 
rad = Proj(radproj)

fid = open(r'D:\2197.50\locations\uurstations_DE.csv','r')
fid2 = open(r'D:\2197.50\locations\uurstations_DE_rd.csv','w')
fid2.write('%s,%s,%s,%s,%s,%s,%s,%s\n' % ('ID','Start','Stop','Alt','X [m]','Y [m]','Lon','Lat'))
#fid.readline()
line = fid.readline()
while(line<>""):
    line = fid.readline()
    if(line==""):
        break    
    id, start, stop, alt, lat,lon= line.rstrip('\n').strip().split(",")[0:6]
    x, y, z = transform(wgs84,rd,float(lon),float(lat),int(alt))    
    fid2.write('%s,%s,%s,%6.2f,%12.2f,%12.2f,%7.2f,%7.2f\n' % (id, start, stop, z, x, y, float(lon), float(lat)))
    print(line)
fid.close()
fid2.close()