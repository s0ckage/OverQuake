# SPDX-License-Identifier: GPL-2.0-or-later
"""Bake support poses from the free OVA gore meshes. No game installation needed."""
from pathlib import Path
import struct
import sys
import zipfile

def supported(src):
    data=bytearray(src)
    if data[:4]!=b'IDP3': raise ValueError('Expected MD3')
    off=struct.unpack_from('<I',data,100)[0]
    while off<len(data):
        frames,_,nv,_,_,_,_,xyz,length=struct.unpack_from('<9I',data,off+72)
        if length<108 or off+length>len(data):raise ValueError('Invalid surface')
        for frame in range(frames):
            start=off+xyz+frame*nv*8
            for i in range(nv):
                p=start+i*8
                x,y,z,n=struct.unpack_from('<hhhH',data,p)
                # Redistribute material outward near the supporting plane.
                # All support models share a lower bound of -3.375 units.
                w=max(0,min(1,(-z+36)/252))
                newz=max(-216,round(z*.93))
                if newz==-216:n=128 # encoded MD3 normal along -Z
                struct.pack_into('<hhhH',data,p,round(x*(1+.14*w)),round(y*(1+.21*w)),newz,n)
        off+=length
    # Include the widened footprint in every frame's culling bounds.
    frames,_,_,_,pos=struct.unpack_from('<5I',data,76)
    for i in range(frames):
        struct.pack_into('<6f',data,pos+56*i,-18,-12,-3.375,18,12,12)
        struct.pack_into('<f',data,pos+56*i+36,28.)
    return data

def bake(path):
    tmp=path.with_suffix('.contact')
    with zipfile.ZipFile(path) as source,zipfile.ZipFile(tmp,'w') as out:
        for entry in source.infolist():
            name=entry.filename
            if name.endswith('_support.md3') or name=='licenses/ova_gore/CONTACT.txt':continue
            raw=source.read(entry)
            out.writestr(entry,raw)
            if name.endswith('_contact2.md3'):
                out.writestr(name.replace('_contact2','_support'),supported(raw),compress_type=zipfile.ZIP_DEFLATED)
        out.writestr('licenses/ova_gore/CONTACT.txt','Support meshes derived from the OVA contact2 models by overquake/contact_models.py. See ASSET_SOURCES.md for the original credits.\n')
    with zipfile.ZipFile(tmp) as z:
        if z.testzip() or sum(n.endswith('_support.md3') for n in z.namelist())!=9:raise ValueError('Invalid contact set')
    tmp.replace(path)

if __name__=='__main__':
    for p in sys.argv[1:]:bake(Path(p))
