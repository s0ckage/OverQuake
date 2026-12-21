# SPDX-License-Identifier: GPL-2.0-or-later
# Source geometry is the free OVA effects pack only. Never open Steam data here.
from math import sin,cos,pi,atan2,sqrt,exp
import struct, zipfile, random
from mathutils import Vector
import bpy as b
def prepare(pack,create,alloy):
    blood=alloy('Wet crimson',(.188,.001,.002),.05,.215,9,.006)
    flesh=alloy('Organic',(.235,.006,.011),.05,.36,6,.18)
    chunks=[]
    # Project OVA decal alpha onto the metal in world space. The surface
    # itself clips the stain to the rim and bolt, including their bevels.
    import tempfile
    from pathlib import Path
    def project_stains(material):
        tree=material.node_tree
        nodes=tree.nodes
        link=tree.links.new
        mix=nodes.new('ShaderNodeMixShader')
        link(nodes.get('Principled BSDF').outputs[0],mix.inputs[1])
        wet=nodes.new('ShaderNodeBsdfPrincipled')
        wet.inputs['Base Color'].default_value=(.153,.001,.003,1)
        wet.inputs['Roughness'].default_value=.24
        link(wet.outputs[0],mix.inputs[2])
        link(mix.outputs[0],nodes.get('Material Output').inputs[0])
        src=nodes.new('ShaderNodeTexCoord')
        src.object=create('Projector',None)
        def mathnode(op,l,r):
            m=nodes.new('ShaderNodeMath')
            m.operation=op
            link(l,m.inputs[0])
            if isinstance(r,float):m.inputs[1].default_value=r
            else:link(r,m.inputs[1])
            return m
        with zipfile.ZipFile(pack) as z,tempfile.TemporaryDirectory() as tmp:
            layer=None
            for k,(x,y,size) in enumerate([(-1.17,.26,1.98),(.20,.65,2.15),(-.88,1.76,1.82),(.14,-1.49,.96)]):
                path=Path(tmp)/('%d.tga'%k)
                path.write_bytes(z.read('gfx/ova_gore/user_blood/neutral_0%d.tga'%(1+k)))
                im=nodes.new('ShaderNodeTexImage')
                im.image=b.data.images.load(str(path))
                im.image.pack()
                im.extension='CLIP'
                uv=nodes.new('ShaderNodeMapping')
                uv.inputs['Scale'].default_value=(1/size,1/size,1)
                uv.inputs['Location'].default_value=(.5-x/size,.5-y/size,0)
                link(src.outputs['Object'],uv.inputs[0])
                link(uv.outputs[0],im.inputs[0])
                a=im.outputs['Alpha']
                layer=mathnode('MAXIMUM',layer,a).outputs[0] if layer else a
            strength=mathnode('MULTIPLY',layer,0.)
            link(strength.outputs[0],mix.inputs[0])
        return strength
    stains=[project_stains(b.data.materials[m]) for m in ('Titanium','Vermilion')]
    with zipfile.ZipFile(pack) as z:
        for name in ('arm','heart','lungs','leg','hand','torso','foot'):
            data=z.read('models/ova_gore/animated/'+name+'.md3')
            assert data[:4]==b'IDP3'
            offset=struct.unpack_from('<I',data,100)[0]
            vs,fs=[],[]
            while offset<len(data):
                nv,nt,indices,_,_,points,length=struct.unpack_from('<7I',data,offset+80)
                assert length and offset+length<=len(data)
                fs.extend([tuple(len(vs)+v for v in struct.unpack_from('<3I',data,offset+indices+12*j)[::-1]) for j in range(nt)])
                vs.extend([tuple(x/64 for x in struct.unpack_from('<3h',data,offset+points+8*j)) for j in range(nv)])
                offset+=length
            mesh=b.data.meshes.new(name)
            mesh.from_pydata(vs,[],fs)
            for face in mesh.polygons:face.use_smooth=True
            mesh.materials.append(flesh)
            chunks.append(mesh)
    # Each mesh gets a rigid transform, including rolling around its actual
    # support vertex. Low speed impacts lose spin through wet contact.
    from mathutils import Quaternion
    import bmesh
    for mesh in chunks:
        bm=bmesh.new()
        bm.from_mesh(mesh)
        bmesh.ops.holes_fill(bm,edges=[e for e in bm.edges if e.is_boundary],sides=0)
        bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
        bm.to_mesh(mesh)
        bm.free()
    tr=flesh.node_tree
    surface=tr.nodes.get('Principled BSDF')
    veins=tr.nodes.new('ShaderNodeTexNoise')
    veins.inputs['Scale'].default_value=5
    veins.inputs['Detail'].default_value=6
    ramp=tr.nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position=.31
    ramp.color_ramp.elements[0].color=(.021,.0003,.0004,1)
    ramp.color_ramp.elements[1].position=.74
    ramp.color_ramp.elements[1].color=(.58,.127,.071,1)
    ramp.color_ramp.elements.new(.6).color=(.246,.005,.004,1)
    tr.links.new(veins.outputs[0],ramp.inputs[0])
    tr.links.new(ramp.outputs[0],surface.inputs['Base Color'])
    surface.inputs['Roughness'].default_value=.29
    b.ops.mesh.primitive_ico_sphere_add(subdivisions=2,radius=1)
    ball=b.context.object.data
    ball.materials.append(blood)
    for face in ball.polygons:face.use_smooth=True
    b.data.objects.remove(b.context.object,do_unlink=True)
    rng=random.Random(2358)
    r=rng.uniform
    flights=[]
    pools=[]
    def pool(x,z,size,delay):
        phase=r(0,6.28)
        pts=[(0,.011,0)]
        faces=[]
        n=64
        for k in range(3):
            for j in range(n):
                a=j*2*pi/n
                radius=(.73,.97,1)[k]*(1+.18*sin(3*a+phase)+.12*sin(5*a-phase)+.052*cos(11*a+phase)+.036*sin(19*a))
                pts.append((cos(a)*radius,(.009,.007,-.003)[k],sin(a)*radius))
                p=1+k*n+j
                q=1+k*n+(j+1)%n
                faces.append((0,q,p) if k==0 else (p-n,q-n,q,p))
        m=b.data.meshes.new('Spill')
        m.from_pydata(pts,[],faces)
        for poly in m.polygons:poly.use_smooth=True
        m.materials.append(blood)
        obj=create('Spill',m)
        obj.location=(x,-1.947+r(0,.002),z)
        pools.append((obj,size,r(.45,1),delay))
    # Camera at +Z. The strike lands in front of the runner at (2.05, -1.95, 2.79).
    # Guide a subset of trajectories to the face of the metal with a ballistic
    # initial velocity. The others scatter from the same off-centre impulse.
    stuck=[(-1.2,.26,1.22),(-.54,-.39,.88),(.24,.68,1.63),(-.85,1.70,1.93),
           (-1.21,.98,.64),(-.12,-.48,1.43),(-.19,1.21,1.11),(-1.0,-.04,1.72)]
    for j in range(212):
        big=j<38
        obj=create('Fragment',chunks[j%7].copy() if big else ball)
        obj.rotation_mode='QUATERNION'
        if big:
            mod=obj.modifiers.new('Smooth','SUBSURF')
            mod.render_levels=1
        radius=r(.074,.18) if big else r(.006,.034)
        home=Vector((r(.21,.68),r(-1.69,-.58),r(2.05,2.39)))
        pos=home.copy()
        normal=(home-Vector((2.05,-1.95,2.79))).normalized()
        speed=Vector((1.95,0,0))+normal*r(4.9,7.7)+Vector((r(-2.7,2.6),r(.7,4.2),r(-.4,2.1)))
        if not big:speed*=1.34
        catch=j<len(stuck) or 38<=j<108
        if catch:
            x,y,at=stuck[j%len(stuck)]
            if not big:
                x+=r(-.135,.135)
                y+=r(-.11,.11)
                at+=r(-.24,.16)
            target=Vector((x,y,.156+radius*.42))
            arrival=r(.15,.26) if big else r(.105,.21)
            launch=(target-home)/arrival+Vector((0,8.35*arrival,0))
        seq=[]
        rot=Quaternion(Vector((r(-1,1),.3,r(-1,1))).normalized(),r(0,6))
        omega=Vector((r(-14,14),r(-11,11),r(-14,14)))
        verts=[v.co*(radius/7) for v in obj.data.vertices] if big else []
        rest=False
        landed=False
        # OVA contact response in scene units (48 game units per metre).
        rolling=j%4!=0
        mass=max(.2,min(64,(radius*48/8)**3))
        friction=min(.7,.35+.025*mass)
        supported=False
        compression=rate=0

        for k in range(118):
            t=k/36
            # A damped contact mode stores and dissipates impact energy.
            rate+=(-410*compression-22*rate)/36
            compression=max(-.07,min(.38,compression+rate/36))
            grip=False
            if catch and t<at:
                if t<arrival:
                    pos=home+launch*t-Vector((0,8.35*t*t,0))
                    speed=launch-Vector((0,16.7*t,0))
                    rot=Quaternion(omega.normalized(),omega.length/36)@rot
                else:
                    grip=True
                    if t-arrival<1/36:
                        omega*=.16
                        if big:
                            target.z=.156+.89*max(-(rot@v).z for v in verts)
                    pos=target-Vector((0,.11*((t-arrival)/(at-arrival))**3,0))
                    speed=Vector((launch.x*.029,-.33/(at-arrival),-launch.z*.057))
            elif not rest:
                for tick in range(3):
                    if not supported:speed.y-=16.7/108
                    pos+=speed/108
                    if big and omega.length>.005:
                        rot=Quaternion(omega.normalized(),omega.length/108)@rot
                    if speed.z<0 and pos.z<.154+radius and pos.z-speed.z/108>=.154+radius:
                        ring=0<=sqrt(pos.x**2+(pos.y-.77)**2)<=1.47
                        metal=-.82<pos.y<1.37 and abs(pos.x+.90*(pos.y-.77)-.18)<.21
                        if ring or metal:
                            pos.z=.154+radius
                            speed.z*=-.26
                            speed.x*=.65
                            speed.y*=.7
                            omega*=.63
                    depth=radius
                    if big and (supported or pos.y< -1.54):
                        n=rot.inverted()@Vector((0,-1,0))
                        depth=max(.018,max(n.dot(v) for v in verts))
                    if supported or pos.y<=-1.95+depth:
                        if not big:
                            rest=True
                            break
                        if not supported:
                            if not landed and abs(pos.x)<5:pool(pos.x,pos.z,r(.45,1.12),t)
                            # Only one short rebound for a light piece hitting hard.
                            hop=not landed and not rolling and mass<1.5 and speed.y< -5
                            landed=True
                            rate=min(3.7,abs(speed.y)*.55)
                            speed.y=min(1.875,-speed.y*.125) if hop else 0
                            supported=speed.y<40/48
                            if supported:speed.y=0
                            loss=1-friction*(.65 if rolling else 1)
                            speed.x*=loss
                            speed.z*=loss
                            omega*=.28
                        pos.y=-1.95+depth*.91
                        if not supported:continue
                        tangent=speed.length
                        f=max(0,1-16.7*friction*(.52 if rolling else .78)/108/max(.001,tangent))
                        speed*=f
                        axis=Vector((speed.z,0,-speed.x))
                        turn=min(17.45,speed.length*(.86 if rolling else .28)/radius)
                        roll=axis.normalized()*turn*min(1,speed.length/.80)
                        omega=omega.lerp(roll,.21)
                        if speed.length<.07 and omega.length<.18:
                            rest=True
                            if abs(pos.x)<5:pool(pos.x,pos.z,r(.28,.66),t)
                            break
            seq.append((pos.copy(),rot.copy(),rest,grip,compression,speed.copy()))
        flights.append((obj,radius,seq,big,verts))
    for j in range(18):pool(r(-2.7,.94),r(.29,1.45),r(.62,1.46),r(.38,.87))
    drops=[]
    for j in range(39):
        a=r(-.49,4.97)
        u=r(1.14,1.39)
        for k in range(12):
            radius=r(.023,.058) if k==0 else r(.004,.017)
            aa=a+r(-.13,.13)
            rr=u+r(-.095,.095)
            if rr<.88+radius or rr>1.466-radius or not -.52<aa<4.98:continue
            o=create('Stain',ball)
            o.location=(rr*cos(aa),.77+rr*sin(aa),.153 if rr<=1.15 else .107)
            drops.append((o,radius,r(1,1.8),r(.125,.28)))
    trails=[]
    for x in (-1.33,-1.18,-1.13,-.84,-.71,-.64,-.36,-.29,-.19,.04,.18,.35,.48):
        edge=.77-sqrt(1.47**2-x*x)
        top=edge+r(.08,.12)
        thin=r(.009,.026)
        start=r(.22,.71)
        duration=r(.49,1.42)
        bead=create('Drop',ball)
        neck=create('Rivulet',ball)
        trails.append((x,edge,top,thin,start,duration,bead,neck))
        pool(x,.31,thin*7,start+duration+.48)
    # The camera looks slightly down. Fragments behind the spill can appear
    # suspended against black, even at rest. Keep the left fan in the same
    # shallow depth band and provide a wet contact patch at each resting foot.
    # This is a presentation transform after the rigid-body simulation.
    for obj,radius,seq,big,verts in flights:
        if not big:
            continue
        end,rot,rest,_,_,velocity=seq[113]
        if end.x>=-3.7:
            continue
        assert rest and abs(velocity.y)<.01
        assert abs(end.y+min((rot@v).y for v in verts)+1.95)<.035
        for pos,_,_,_,_,_ in seq:
            weight=max(0,min(1,(-pos.x-2.7)/1.6))
            weight=weight*weight*(3-2*weight)
            pos.z+=max(0,1.06-pos.z)*weight
        contact=next(k for k,(p,q,*_) in enumerate(seq)
                     if p.y+min((q@v).y for v in verts)<=-1.94)
        pool(end.x,end.z,radius*3.2,contact/36)
    side=b.data.lights.new('Wet contact','AREA')
    side.energy=108
    side.color=(1,.62,.5)
    side.shape='RECTANGLE'
    side.size=6
    side.size_y=.45
    create('Left contact strip',side).location=(-6,-1.25,3.6)
    def impact(frame):
        t=frame/36
        for strength in stains:strength.inputs[1].default_value=1.22*min(1,max(0,(frame-4)/4))
        for obj,radius,seq,big,base in flights:
            pos,spin,rest,grip,squash,velocity=seq[frame]
            obj.location=pos
            obj.rotation_quaternion=spin
            s=radius/7 if big else radius
            obj.scale=(s,s,.48*s if grip else s)
            if big:
                # Keep the body rigid. Only vertices pushing into the contact
                # plane yield, including the last attached and first free frame.
                obj.rotation_quaternion=(1,0,0,0)
                obj.scale=(1,1,1)
                world=[spin@p for p in base]
                if pos.y< -1.5:
                    low=min(p.y for p in world)
                    if pos.y+low<=-1.95:
                        obj.location.y=-1.95-low*(.91-min(.055,max(0,squash)))
                for v,p in zip(obj.data.vertices,world):
                    p.y=max(p.y,-1.95-obj.location.y)
                    if grip:p.z=max(p.z,.154-obj.location.z)
                    v.co=p
                obj.data.update()
            if rest and not big:
                obj.rotation_quaternion=(1,0,0,0)
                obj.location.y=-1.941
                obj.scale=(s*3.6,.008,s*2.8)
        for obj,size,aspect,at in pools:
            u=max(0,t-at)
            a=size*(1-exp(-3*u))**.61
            obj.hide_render=u<=0
            obj.scale=(a,1,a*aspect)
        for o,s,aspect,at in drops:
            k=max(.00001,min(1,(t-at)*15))
            o.scale=(s*k,s*aspect*k,.008*k)
        for x,edge,top,w,start,duration,bead,neck in trails:
            u=max(0,(t-start)/duration)
            drop=max(0,t-start-duration)
            y=top-(top-edge+.054)*min(1,u)**1.7
            neck.hide_render=u<=0
            neck.scale=(w,max(.001,(top-y)/2),.009)
            neck.location=(x,(top+y)/2,.148)
            bead.location=(x,y-8.35*drop**2,.163+.26*drop)
            bead.scale=(w*1.6,w*(1.9+min(2,drop*6)),w*1.6)
            bead.hide_render=u<=0 or bead.location.y< -1.95
    return impact
