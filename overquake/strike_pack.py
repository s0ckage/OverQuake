# SPDX-License-Identifier: GPL-2.0-or-later
# Python 3, Numpy and Pillow. Run from source root with the Blender frames directory.
from pathlib import Path
import sys,struct,zipfile
import numpy as np
from PIL import Image
from strike_shapes import ring,bolt,rim_shape

def icons():
    # Render launcher resources straight from the profiles used by Cycles.
    paths=[[(64+x*41.29,62.89-y*41.29) for x,y in p] for p in (rim_shape,ring,bolt)]
    outline=' '.join('M'+' '.join('%.3f,%.3f'%pt for pt in path)+'Z' for path in paths)
    svg=f"""<svg xmlns="http://www.w3.org/2000/svg" width="512" height="512" viewBox="0 0 128 128">
<defs>
<linearGradient id="alloy" x2="0" y2="1"><stop stop-color="#fffdf6"/><stop offset="1" stop-color="#f5e5d7"/></linearGradient>
<linearGradient id="enamel" x2="0" y2="1">
<stop stop-color="#cf3714"/><stop offset=".36" stop-color="#811611"/>
<stop offset=".68" stop-color="#34100b"/><stop offset="1" stop-color="#91220e"/>
</linearGradient></defs>
<circle cx="64" cy="62.89" r="61.5" fill="#2d1210"/>
<circle cx="64" cy="62.89" r="58.1" fill="url(#enamel)"/>
<path fill="url(#alloy)" d="{outline}"/>
</svg>
"""
    Path('overquake/overquake.svg').write_bytes(svg.encode())
    # The transparent Cycles pass contains only the clean enamel emblem.
    pic=Image.open("overquake/strike-icon.png").convert("RGBA")
    pic.save('misc/overquake.ico',sizes=[(n,n) for n in (16,20,24,32,40,48,64,96,128,256)])
    raw=pic.resize((64,64),Image.Resampling.LANCZOS).tobytes()
    code='static const struct {unsigned int width,height,bytes_per_pixel; unsigned char pixel_data[64*64*4];} CLIENT_WINDOW_ICON = {64,64,4,{\n'
    for i in range(0,len(raw),32):code+=','.join(map(str,raw[i:i+32]))+',\n'
    Path('code/sdl/sdl_icon.h').write_bytes((code+'}};\n').encode())

def thunder():
    # Original stereo synthesis. Rising charge, ionization, shock wave and late echoes.
    hz=44100
    t=np.arange(hz*9//2)/hz
    rng=np.random.default_rng(9314)
    def noise(cut):
        n=rng.normal(size=len(t))
        f=np.fft.rfftfreq(len(t),1/hz)
        n=np.fft.irfft(np.fft.rfft(n)/(1+(f/cut)**4))
        return n/n.std()
    d=t-69/36
    tau=np.maximum(d,0)
    charge=np.clip(1+d/.64,0,1)**2*np.exp(-tau*180)
    rise=charge*(.13*noise(720)+.09*np.sin(6.283*(52*t+29*t**3))+.11*noise(145))
    air=noise(10500)
    crack=air*sum(np.where(d>=a,np.exp(-np.maximum(0,d-a)*k)*amp,0)
                  for a,k,amp in [(-.048,160,.16),(0,29,.93),(.065,58,.31),(.132,34,.46),(.24,44,.12)])
    bass=np.sin(6.283*(39*tau+4.3*(1-np.exp(-tau*21))))*np.exp(-tau*5.4)
    boom=(d>=0)*(1.28*bass+.79*noise(270)*np.exp(-3.8*tau)+.48*noise(98)*np.exp(-1.76*tau))
    # Band-limit the bright return strokes for 22.05 kHz output devices.
    freq=np.fft.rfftfreq(len(t),1/hz)
    band=np.exp(-(freq/8850)**12)*(1-np.exp(-(freq/3250)**6))
    snap=np.fft.irfft(np.fft.rfft(air)*band,n=len(t))
    snap/=snap.std()
    edge=sum(np.where(d>=a,np.exp(-np.maximum(0,d-a)*k)*level,0)
             for a,k,level in [(0,46,.86),(.024,94,.42),(.068,49,.36),(.132,36,.43),(.239,28,.17)])
    body=.90*boom+crack+rise+snap*edge
    def channel():
        x=body.copy()
        for dt in (.051,.084,.152,.208,.317,.424,.553,.737,.943):
            shift=int((dt+rng.uniform(-.011,.011))*hz)
            x[shift:]+=.24*np.exp(-dt*1.8)*body[:-shift]
        x+=.22*noise(160)*np.exp(-tau*1.55)*(d>0)
        return np.tanh(1.27*x)*np.clip((4.42-t)*3,0,1)
    return (np.column_stack((channel(),channel()))*28400).astype('<i2').tobytes()

def pack(folder,impact):
    name=Path('overquake/z_oq_intro.pk3')
    with zipfile.ZipFile(name,'w') as z, z.open('video/strike.oqv','w') as stream:
        stream.write(b'OQS2'+thunder())
        for i in range(66,120):
            path=folder/('%03d.jpg'%i)
            with Image.open(path) as img:
                assert img.size==(1536,864) and img.format=='JPEG'
                img.load()
            jpg=path.read_bytes()
            assert 0<len(jpg)<=512*1024
            stream.write(struct.pack('<I',len(jpg))+jpg)

    with zipfile.ZipFile(name,'a') as z:
        write_impacts(z, impact)


def write_impacts(archive, directory):
    with archive.open('video/impact.oqv','w') as stream:
        for i in range(69,183):
            path=directory/f'{i:03}.jpg'
            jpg=path.read_bytes()
            with Image.open(path) as img:
                if img.size!=(1536,864) or img.format!='JPEG' or not 0<len(jpg)<=512*1024:
                    raise ValueError(f'Invalid impact frame {path}')
                img.load()
            stream.write(struct.pack('<I',len(jpg))+jpg)


def replace_impacts(original, directory, output):
    # Keep the existing logo and stereo mix bit-for-bit. Never modify the input.
    with zipfile.ZipFile(original) as src:
        base=src.read('video/strike.oqv')
        if not base.startswith(b'OQS2') or set(src.namelist())!={'video/strike.oqv','video/impact.oqv'}:
            raise ValueError('Unexpected intro package')
    from io import BytesIO
    result=BytesIO()
    with zipfile.ZipFile(result,'w') as z:
        z.writestr(zipfile.ZipInfo('video/strike.oqv'),base)
        write_impacts(z,directory)
    with output.open('xb') as dst:
        dst.write(result.getvalue())


if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='--impact-only':
        if len(sys.argv)!=5:
            raise SystemExit('Usage: strike_pack.py --impact-only original.pk3 frames new.pk3')
        replace_impacts(*map(Path,sys.argv[2:]))
        raise SystemExit(0)
    icons()
    if len(sys.argv)>1:pack(Path(sys.argv[1]),Path(sys.argv[2]))
