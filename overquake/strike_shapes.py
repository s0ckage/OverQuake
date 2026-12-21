# SPDX-License-Identifier: GPL-2.0-or-later
from math import cos,sin,radians as rad
def orbit(r,a):return r*cos(rad(a)),r*sin(rad(a))
def circle(radius):
    return [orbit(radius,360*j/256) for j in range(256)]
def open_arc(radius,width,clearance,lift=0):
    # Cut both edges of the O parallel to the tail. Widen the slot at the
    # inner ring to maintain separation at Windows small-icon sizes.
    from math import asin,degrees
    # Offset the circular counter upward. This keeps the crown thin, the
    # foot broad and both sides of the tail cut exactly parallel.
    def at(r,u,cy):
        shift=cy*cos(rad(-49.5))
        start=degrees(asin((clearance-shift)/r))
        stop=360-degrees(asin((clearance+shift)/r))
        x,y=orbit(r,-49.5+start+u*(stop-start))
        return x,y+cy
    return [at(radius,j/256,0) for j in range(257)]+[at(radius-width,j/256,lift) for j in reversed(range(257))]
rim_shape=open_arc(1.467,.075,.223)
ring=open_arc(1.157,.188,.345,.122)
bolt=[(-.515,.541),(-.013,.541),(.522,-.078),(.208,-.078),(1.23,-1.432),(-.399,.126),(-.091,.126)]
# Hand-built lettering. Ten units high, clipped corners, forward rake.
O='0,2 2,0 9,0 11,2 11,8 9,10 2,10 0,8'
eye='3,3 3.6,2.4 7.4,2.4 8,3 8,7 7.4,7.6 3.6,7.6 3,7'
glyph={
'O':(O,eye),
'V':('0,10 3.2,10 5.75,3.1 8.5,10 11.6,10 7.3,0 4.1,0',),
'E':('0,0 9.6,0 9.6,2.35 3,2.35 3,4 8,4 8.7,6.15 3,6.15 3,7.65 9.6,7.65 9.6,10 0,10',),
'R':('0,0 3,0 3,3.15 5,3.15 7.6,0 11.2,0 8.3,3.45 9,3.45 10.5,5 10.5,8.3 8.8,10 0,10','3,5.6 7.1,5.6 7.55,6 7.55,7.2 7.1,7.65 3,7.65'),
'Q':('0,2 2,0 6.7,0 9,-2.1 12.4,-2.1 10,.4 11,1.6 11,8 9,10 2,10 0,8','3,3 3.6,2.4 5.4,2.4 4.1,4.05 6.9,4.05 8,3 8,7 7.4,7.6 3.6,7.6 3,7'),
'U':('0,10 0,2 2,0 8.8,0 10.8,2 10.8,10 7.8,10 7.8,3 7.2,2.4 3.6,2.4 3,3 3,10',),
'A':('0,0 3.1,0 3.85,1.85 8.3,1.85 9,0 12.3,0 8,10 4.3,10','4.55,4 7.55,4 6.05,7.55'),
'K':('0,0 3,0 3,3.5 4.45,4.5 7.8,0 11.45,0 6.55,6.15 11,10 7.15,10 3,6.3 3,10 0,10',)}
def decode(s):return [tuple(map(float,p.split(','))) for p in s.split()]
lines=[]
x=0
for l in 'OVERQUAKE':
    loops=list(map(decode,glyph[l]))
    lines.append((x,loops))
    x+=max(u for u,v in loops[0])+(1.2 if l=='Q' else 1.8)
def points(off,ps):return [((off+u+.155*v-x/2)*.049,(v-5)*.049) for u,v in ps]
