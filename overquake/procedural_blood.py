# SPDX-License-Identifier: GPL-2.0-or-later
"""Build neutral RGBA splashes for vertex tinting. No artwork or game files required."""
import argparse
import math
from pathlib import Path
import random
import struct

SIZE = 256
# Major deposits (position, principal radii, rotation). Each impact has
# its own contact shape, direction, gaps, and broken secondary lobes.
STYLES = (
    ((-22,6,67,48,.20),(29,-11,39,22,-.55),(50,-40,22,15,-.35)),
    ((-47,-18,38,23,.46),(-6,1,55,21,.33),(33,20,30,13,.65),(72,41,11,7,.46)),
    ((-20,-16,41,60,-.7),(8,1,51,28,1.2),(40,47,33,16,.13)),
    ((-48,27,45,24,-.9),(-9,-5,48,43,.34),(25,17,36,32,.4),(46,48,21,9,1.26)),
    ((5,-28,28,60,.40),(-10,11,26,39,.54),(-43,49,27,17,-.45),(47,23,18,9,.32)),
    ((-38,-20,43,57,.42),(7,9,60,57,-.27),(42,-27,31,30,.53),(-47,36,17,34,-.68)),
    ((0,-3,34,37,.82),(-44,31,39,13,-.55),(39,-35,43,9,-.64),(40,8,24,10,.17)),
    ((12,-3,76,48,1.14),(-25,16,39,58,-.58),(21,26,49,33,.28),(-51,-28,32,14,.95)),
)

def noise(rng, period, size=SIZE):
    """Bilinear value noise. Offset each octave to avoid an aligned grid."""
    span = size // period + 3
    field = [rng.uniform(-1,1) for _ in range(span*span)]
    shift_x,shift_y = rng.random(),rng.random()
    out = []
    for y in range(size):
        v = y / period + shift_y
        row = int(v) * span
        t = v - int(v)
        for x in range(size):
            u = x / period + shift_x
            i = row + int(u)
            k = u - int(u)
            out.append(((1-k)*field[i]+k*field[i+1])*(1-t)
                       + ((1-k)*field[i+span]+k*field[i+span+1])*t)
    return out


def render(index):
    rng = random.Random(0xD47B2500 + index)
    lobes = STYLES[index-1]
    liquid = [0.] * SIZE**2

    def ellipse(x,y,a,b,angle,dose):
        c,s = math.cos(angle), math.sin(angle)
        span = math.ceil(max(a,b)+1)
        for iy in range(max(0,int(y)-span),min(SIZE,int(y)+span+1)):
            for ix in range(max(0,int(x)-span),min(SIZE,int(x)+span+1)):
                dx,dy = ix-x,iy-y
                r = 1-((dx*c+dy*s)/a)**2-((dy*c-dx*s)/b)**2
                if r>0:
                    liquid[iy*SIZE+ix] += dose*r*r

    # Broad gravity pools, scattered wall impacts and thin directional deposits
    # share a torn capillary fringe. No old image or sampled outline is used.
    pool = index in (1,8)
    if pool:
        ellipse(124,126,109 if index==1 else 94,91 if index==1 else 104,.24,3.1)
    else:
        ellipse(128,128,87,64+(index%3)*8,.64*index,.56)
    for x,y,a,b,angle in lobes:
        ellipse(128+x,128+y,a*1.15,b*1.22,angle,1.48)
        c,d = math.cos(angle),math.sin(angle)
        for _ in range(int(a+b)*2):
            t = rng.random()*math.tau
            f = rng.uniform(.4,1.38)
            u,v = a*f*math.cos(t),b*f*math.sin(t)
            w = rng.uniform(.85,1+min(a,b)*.24)
            ellipse(128+x+c*u-d*v,128+y+d*u+c*v,w,w*rng.uniform(.6,1.4),t,rng.uniform(.15,1.25))
    # Short asymmetric jets separate into droplets. No uniform circular halo.
    heading = math.atan2(lobes[-1][1]-lobes[0][1],lobes[-1][0]-lobes[0][0])
    for i in range(14+index):
        aim = heading+rng.gauss(0,.65) if i%3 else rng.random()*math.tau
        reach = rng.uniform(66,118)
        for _ in range(rng.randint(12,37)):
            t = aim+rng.gauss(0,.045 if i%2 else .16)
            f = rng.random()**.83
            d = 18+(reach-18)*f
            w = .9+(1.4-f)*rng.random()**2*4
            ellipse(128+d*math.cos(t),128+d*math.sin(t),w*rng.uniform(1,1.95),w,t,rng.uniform(.6,3.1))
    for _ in range(750):
        t = rng.random()*math.tau
        d = rng.uniform(42,116)
        w = rng.uniform(.7,2.35)
        ellipse(128+d*math.cos(t),128+d*math.sin(t),w,w,t,rng.uniform(.35,1.6))
    warp_x,warp_y,grain,fine = [noise(rng,n) for n in (13,17,6,2)]
    data = bytearray(struct.pack('<BBBHHBHHHHBB',0,0,2,0,0,0,0,0,SIZE,SIZE,32,8))
    for i in range(SIZE*SIZE):
        y,x = divmod(i,SIZE)
        edge = min(x,y,SIZE-1-x,SIZE-1-y)
        if edge<4:
            data.extend(b'\0\0\0\0')
            continue
        # Continuous sampling avoids the cut pixels of nearest-neighbour warping.
        mix = min(1.,(edge-2)/14.)
        u = x + mix*(10*warp_x[i]+2.6*fine[i])
        v = y + mix*(9*warp_y[i]+2.0*grain[i])
        x0,y0 = math.floor(u),math.floor(v)
        fx,fy = u-x0,v-y0
        j = y0*SIZE+x0
        amount = (1-fy)*((1-fx)*liquid[j]+fx*liquid[j+1]) + fy*((1-fx)*liquid[j+SIZE]+fx*liquid[j+SIZE+1])
        # Vary depth instead of clipping large areas to a single opaque red.
        density = max(.03,.88+.45*grain[i]+.37*fine[i]+.26*warp_y[i])
        wet = 1-math.exp(-amount*density*(1.85 if pool else 1.05))
        alpha = round(252*(wet**.69)*min(1.,(edge-4)/11.))
        # Keep highlights in the vertex tint range, with darker dense areas.
        tone = round(60-16*wet+9*grain[i]+6*fine[i]+5*warp_x[i]+rng.uniform(-3,3))
        data.extend((tone,tone,tone,alpha) if alpha else (0,0,0,0))
    # Normal XY, specular reflectivity, roughness. The row order is
    # bottom-up TGA. The sign of dV accounts for the texture loader.
    height = [math.sqrt(x/255.) for x in data[21::4]]
    visibility = wet_visibility(height,SIZE,2.3)
    layer = bytearray(data[:18])
    for i,h in enumerate(height):
        dx = (height[i-1]-height[i+1])*.48 if h else 0
        dy = (height[i+SIZE]-height[i-SIZE])*.48 if h else 0
        scale = 127/math.sqrt(1+dx*dx+dy*dy)
        shade = .44+.56*visibility[i]
        offset = 18+4*i
        data[offset:offset+3] = bytes([round(data[offset]*shade)])*3
        layer.extend((round((7+h*30)*shade),round(128+dy*scale),round(128+dx*scale),
                      round(151-89*h+17*grain[i])))
    return bytes(data), bytes(layer)


def wet_visibility(height, size, relief):
    """Cosine-weighted horizon rays over the liquid's own height field.

    March from each texel out to the local contact radius. A hemisphere
    above the highest slope remains visible. No fixed light direction is
    baked into the result. Only the asset build needs NumPy.
    """
    import numpy as np
    z = np.asarray(height, dtype=np.float32).reshape(size,size) * relief
    padded = np.pad(z,12)
    shadow = np.zeros_like(z)
    for ray in range(16):
        theta = ray*math.tau/16
        slope = np.zeros_like(z)
        for distance in (1,2,3,4,6,8,12):
            dx = round(distance*math.cos(theta))
            dy = round(distance*math.sin(theta))
            neighbour = padded[12+dy:12+dy+size,12+dx:12+dx+size]
            np.maximum(slope,(neighbour-z)/math.hypot(dx,dy),out=slope)
        shadow += 1.-1./(1.+slope*slope)
    return (1.-shadow/16.).ravel().tolist()


def barrel_film(tier, grain, fine, size):
    """Incoming jets breaking into fine drops across the muzzle plane."""
    rng=random.Random(31097)
    depth=[0.]*(size*size)

    def spray(x,y,width,stretch,angle,force):
        c,s=math.cos(angle),math.sin(angle)
        span=math.ceil(1.28*width*stretch)
        for j in range(max(0,int(y)-span),min(size,int(y)+span+1)):
            for k in range(max(0,int(x)-span),min(size,int(x)+span+1)):
                i=j*size+k
                along=((k-x)*c+(j-y)*s)/(width*stretch)
                across=((j-y)*c-(k-x)*s)/width
                # Thin and break up the trailing edge. The same film
                # defines the colour, surface slopes and wet highlight.
                across+=.19*grain[i]
                neck=max(.22,.85-.46*along)
                pressure=1.-along*along-(across/neck)**2+.37*grain[i]+.18*fine[i]
                if pressure>0.:
                    depth[i]+=force*pressure**.62

    # A broad front strikes the entire lip. Secondary splashes carry a
    # fraction of the film backwards along the metal before breaking up.
    # Sample frequency, reach and thickness decay independently. Reuse
    # every deposit exactly when advancing to the next level.
    for stage in range(tier+1):
        for n in range(205):
            y=rng.uniform(.015,.985)
            x=.80+rng.gauss(0.,.065+stage*.012)
            angle=math.pi+rng.gauss(0.,.36)
            spray(x*size,y*size,rng.uniform(2.,6.),rng.uniform(1.15,2.65),
                  angle,rng.uniform(.75,1.65))
        for jet in range(64):
            y=rng.uniform(.035,.965)
            travel=.08+(.44+.06*stage)*rng.random()**2.1
            x=.80-travel
            angle=math.pi+rng.gauss(0.,.19)
            for n in range(12):
                offset=rng.triangular(-.061,.084,-.021)
                spread=rng.gauss(0.,.011+.11*abs(offset))
                width=(1.25+3.4*rng.random()**2)*(1.-.96*travel)
                spray((x-offset)*size,(y+offset*math.sin(angle)+spread)*size,
                      width,rng.uniform(1.2,2.9),angle+rng.gauss(0.,.23),
                      rng.uniform(.66,1.65)*(1.-.79*travel))
        for _ in range(435):
            distance=rng.random()**2
            spray((.8-.67*distance)*size,rng.uniform(.02,.98)*size,
                  .94+1.85*rng.random()**3,rng.uniform(1.15,2.4),
                  math.pi+rng.gauss(0.,.40),rng.uniform(.78,1.48)*(1.-.56*distance))
    return depth


def disc_film(tier,ripple,grain,fine,flow,rng):
    depth = [0.]*(SIZE*SIZE)
    for stage in range(tier+1):
        for i in range(SIZE**2):
            y,x=divmod(i,SIZE)
            d=math.hypot(x-128,y-128)/128
            edge=(.63,.50,.35)[stage]
            film=(d-edge+.099*ripple[i]+.056*grain[i]+.03*fine[i])
            depth[i]+=max(0.,min(1.,film*11))*1.48
        for cluster in range(13+stage*4):
            angle=rng.random()*math.tau
            r=rng.uniform(.64-stage*.14,1.)
            cx=128+125*r*math.cos(angle)
            cy=128+125*r*math.sin(angle)
            for n in range(31):
                cx1=cx+rng.gauss(0,14)
                cy1=cy+rng.gauss(0,14)
                size=rng.uniform(4,11) if n<2 else .9+5.4*rng.random()**3
                strength=rng.uniform(.8,3.5)
                span=math.ceil(1.6*size)
                for y in range(max(0,int(cy1)-span),min(SIZE,int(cy1)+span+1)):
                    for x in range(max(0,int(cx1)-span),min(SIZE,int(cx1)+span+1)):
                        i=y*SIZE+x
                        f=1-((x-cx1)/size)**2-((y-cy1)/size)**2+.5*grain[i]+.28*fine[i]
                        if f>0:depth[i]+=strength*f
    return depth


def coating(blade,tier):
    """Accumulate impacts in model space. Each step retains all previous drops."""
    rng = random.Random(31097+blade)
    size = SIZE if blade else 2*SIZE
    mask = bytearray(struct.pack('<BBBHHBHHHHBB',0,0,2,0,0,0,0,0,size,size,32,8))
    layer = bytearray(mask)
    ripple,grain,fine,flow = [noise(rng, n*(size//SIZE), size) for n in (21,5,2,12)]
    depth = (disc_film(tier,ripple,grain,fine,flow,rng) if blade
             else barrel_film(tier,grain,fine,size))
    height=[]
    for i,t in enumerate(depth):
        thickness=1-math.exp(-1.8*t)
        if not blade:
            y,x=divmod(i,size)
            thickness*=max(0.,min(1.,(x-8)/26.,(size-9-x)/16.,y/6.,(size-1-y)/6.))
        ridges=.17*ripple[i]+.18*grain[i]+.08*fine[i]+.11*flow[i]
        h=math.sqrt(thickness)*(1+ridges)
        if not blade:
            # A thick droplet has a convex meniscus. Keep shallow stains thin.
            h*=.40+.70*(1.-math.exp(-.55*t))
        height.append(h)
        tone=round(135-44*thickness+65*ridges+16*grain[i])
        if not blade:
            # Deep centre, a narrow occlusion rim, and a thin translucent edge.
            tone=max(35,min(180,round(tone-60*thickness*(1.-thickness)+28*(h-.80))))
        mask.extend((tone,tone,tone,round((243 if blade else 223)*thickness)))
    visibility = wet_visibility(height,size,2.6 if blade else 3.25)
    # RG slope, B specular, A roughness. Keep empty texels neutral.
    for i,h in enumerate(height):
        y,x=divmod(i,size)
        strength=.65 if blade else 2.25
        dx=strength*(height[i-(x>0)]-height[i+(x<size-1)])
        dy=strength*(height[i+size*(y<size-1)]-height[i-size*(y>0)])
        weight=min(1.,h)
        scale=127/math.sqrt(1+dx*dx+dy*dy)
        # A thin, darker contact rim and small glossy convex crowns.
        # Pack visibility into the neutral base and attenuate indirect glints.
        shade=.35+.65*visibility[i]
        offset=18+4*i
        mask[offset:offset+3]=bytes([round(mask[offset]*shade)])*3
        crown=max(0.,min(1.,1.-.38*(abs(dx)+abs(dy))))
        gloss=(9+(36 if blade else 60+19*crown)*weight)*shade
        rough=159-(99 if blade else 92+21*crown)*weight+15*grain[i]
        layer.extend((round(gloss),round(128+dy*scale),round(128+dx*scale),round(rough)))
    return bytes(mask),bytes(layer)


def projections():
    # Asset-independent coordinates on the actual MD3. Bucket widths in
    # model units are selected from the registered bounds in cgame.
    for n in range(3):
        for blade in (False,True):
            kind = 'blade' if blade else 'muzzle'
            for bucket in range(3 if blade else 12):
                if blade:
                    factor=(.104,.082,.059)[bucket]
                    vectors=f'( 0 {factor} 0 ) ( 0 0 {factor} )'
                    x=.5
                else:
                    # Bounded longitudinal projection. Only the foremost
                    # part of a long gun is exposed to the returning spray.
                    scale=.0625
                    # In the single-sample fallback, project across the
                    # barrel. Equal lateral and vertical coefficients collapse
                    # a visible shoulder of a round barrel into a single row.
                    vectors=f'( {scale:.7f} 0 .008 ) ( .003 .077 .006 )'
                    x=.78-bucket*4*scale
                yield f"""gore/{kind}{n}_{bucket}
{{
 nopicmip
 {{
  clampmap gfx/ova_gore/user_blood/{kind}{n}.tga
  tcGen vector {vectors}
  tcMod transform 1 0 0 1 {x:.4f} .5
  depthFunc equal
  blendFunc blend
  rgbGen entity
  alphaGen entity
 }}
}}
"""


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destination',type=Path)
    root = parser.parse_args().destination
    root.mkdir(parents=True,exist_ok=True)
    for index in range(1,9):
        diffuse,wet=render(index)
        (root / f'neutral_{index:02}.tga').write_bytes(diffuse)
        (root / f'wet_{index:02}.tga').write_bytes(wet)
    for n in range(3):
        for blade in (False,True):
            kind='blade' if blade else 'muzzle'
            mask,wet=coating(blade,n)
            (root / f'{kind}{n}.tga').write_bytes(mask)
            (root / f'wet_{kind}{n}.tga').write_bytes(wet)
    script=root.parents[2]/'scripts/weapon_blood.shader'
    script.parent.mkdir(parents=True,exist_ok=True)
    script.write_text(''.join(projections()), encoding='ascii',newline='\n')
