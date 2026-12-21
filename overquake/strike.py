# SPDX-License-Identifier: GPL-2.0-or-later
# Blender 3.6 Cycles. blender -b --factory-startup -P strike.py -- output_dir 0 119
import bpy as b, math, os, random, sys
from math import sin, cos, radians as rad, exp, pi
from mathutils import Vector, Matrix
from pathlib import Path
args=sys.argv[sys.argv.index('--')+1:]
out=Path(args[0]).resolve()
out.mkdir(exist_ok=True,parents=True)
b.ops.wm.read_factory_settings(use_empty=True)
S=b.context.scene
S.render.engine='CYCLES'
pr=b.context.preferences.addons['cycles'].preferences
pr.compute_device_type='OPTIX'
pr.get_devices()
for dev in pr.devices:
    dev.use=dev.type=='OPTIX'
    print(dev.name,dev.use)
if any(d.use for d in pr.devices) and not os.environ.get('OQ_CYCLES_CPU'):
    S.cycles.device='GPU'
S.cycles.samples=9
S.cycles.max_bounces=5
S.cycles.diffuse_bounces=1
S.cycles.glossy_bounces=4
S.cycles.use_denoising=True
S.cycles.use_adaptive_sampling=False
S.render.use_persistent_data=True
S.render.resolution_x=1536
S.render.resolution_y=864
S.render.image_settings.file_format='JPEG'
S.render.image_settings.quality=96
S.view_settings.view_transform='Filmic'
S.view_settings.look='Medium High Contrast'
S.world=b.data.worlds.new('Night')
S.world.color=(.004,.003,.003)
S.use_nodes=True
T=S.node_tree
T.nodes.clear()
img=T.nodes.new('CompositorNodeRLayers')
g=T.nodes.new('CompositorNodeGlare')
g.glare_type='FOG_GLOW'
g.quality='MEDIUM'
g.size=8
g.threshold=1.25
g.mix=-.64
T.links.new(img.outputs[0],g.inputs[0])
T.links.new(g.outputs[0],T.nodes.new('CompositorNodeComposite').inputs[0])
def create(name,data,group=None):
    obj=b.data.objects.new(name,data)
    S.collection.objects.link(obj)
    obj.parent=group
    return obj
def alloy(name,c,metal,rough,grain,depth):
    m=b.data.materials.new(name)
    m.use_nodes=True
    tree=m.node_tree
    p=tree.nodes.get('Principled BSDF')
    p.inputs['Base Color'].default_value=(*c,1.)
    p.inputs['Metallic'].default_value=metal
    p.inputs['Roughness'].default_value=rough
    noise=tree.nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value=grain
    noise.inputs['Detail'].default_value=5
    noise.inputs['Roughness'].default_value=.65
    tree.links.new(tree.nodes.new('ShaderNodeTexCoord').outputs['Object'],noise.inputs[0])
    bump=tree.nodes.new('ShaderNodeBump')
    bump.inputs['Distance'].default_value=depth
    bump.inputs['Strength'].default_value=.32
    tree.links.new(noise.outputs[0],bump.inputs['Height'])
    tree.links.new(bump.outputs[0],p.inputs['Normal'])
    r=tree.nodes.new('ShaderNodeMapRange')
    r.inputs[3].default_value=rough-.13
    r.inputs[4].default_value=rough+.13
    tree.links.new(noise.outputs[0],r.inputs[0])
    tree.links.new(r.outputs[0],p.inputs['Roughness'])
    return m
steel=alloy('Titanium',(.46,.433,.406),.89,.32,76,.0034)
black=alloy('Gunmetal',(.09,.076,.068),.9,.24,45,.003)
water=alloy('Obsidian',(.046,.041,.039),.68,.31,2.4,.074)
def plate(path,group,mat,deep,bev,z=0,holes=()):
    cv=b.data.curves.new('profile','CURVE')
    cv.dimensions='2D'
    cv.fill_mode='BOTH'
    cv.extrude=deep
    cv.bevel_depth=bev
    cv.bevel_resolution=4
    cv.resolution_u=1
    for points in [path,*holes]:
        sp=cv.splines.new('POLY')
        sp.points.add(len(points)-1)
        for v,(x,y) in zip(sp.points,points):v.co=(x,y,0,1)
        sp.use_cyclic_u=True
    cv.materials.append(mat)
    o=create('plate',cv,group)
    o.location.z=z
    return o
logo=create('Orbit',None)
flash=create('Strike',None)
title=create('Inscription',None)
sys.path.insert(0,str(Path(__file__).parent))
from strike_shapes import ring,bolt,lines,points,circle,rim_shape
# The launcher, executable resource and cinematic share one enamel badge.
silver=steel.node_tree.nodes.get('Principled BSDF')
silver.inputs['Base Color'].default_value=(.92,.89,.83,1)
silver.inputs['Metallic'].default_value=.62
silver.inputs['Emission'].default_value=(.38,.35,.32,1)
silver.inputs['Emission Strength'].default_value=1.13
red=alloy('Vermilion',(.4,.01,.004),.56,.31,49,.001)
tree=red.node_tree
coat=tree.nodes.get('Principled BSDF')
coord=tree.nodes.new('ShaderNodeTexCoord')
xyz=tree.nodes.new('ShaderNodeSeparateXYZ')
tree.links.new(coord.outputs['Generated'],xyz.inputs[0])
ramp=tree.nodes.new('ShaderNodeValToRGB')
colors=ramp.color_ramp
colors.interpolation='EASE'
colors.elements[0].color=(.38,.024,.002,1)
colors.elements[1].color=(.99,.104,.006,1)
for y,r,g,blue in [(.11,.155,.009,.0006),(.34,.028,.0009,.0001),(.58,.142,.004,.0005),(.86,.61,.031,.002)]:
    colors.elements.new(y).color=(r,g,blue,1)
tree.links.new(xyz.outputs['Y'],ramp.inputs[0])
for name in ('Base Color','Emission'):tree.links.new(ramp.outputs[0],coat.inputs[name])
coat.inputs['Emission Strength'].default_value=.53
plate(circle(1.46),logo,black,.12,.032,-.18)
plate(rim_shape,logo,steel,.103,.017,.022)
plate(circle(1.39),logo,red,.085,.039,-.018)
plate(ring,logo,steel,.023,.012,.119)
plate(bolt,flash,steel,.022,.009,.108)
for off,loops in lines:plate(points(off,loops[0]),title,steel,.037,.007,0,[points(off,h) for h in loops[1:]])
b.ops.mesh.primitive_plane_add(size=480,location=(0,-1.95,0),rotation=(-pi/2,0,0))
b.context.object.data.materials.append(water)
# Keep a contact plane for occlusion and the original launcher artwork.
# In both intro tracks the camera sees only the scattered pieces on black.
if args[1] not in ('launcher','banner','icon'):
    b.context.object.visible_camera=False
cam=create('Lens',b.data.cameras.new('Lens'))
S.camera=cam
cam.data.lens=55 if args[1]=='launcher' else 27.5
def aim(o,xyz,target=(0,.24,0)):
    o.location=xyz
    z=(Vector(xyz)-Vector(target)).normalized()
    x=Vector((0,1,0)).cross(z).normalized()
    o.rotation_euler=Matrix((x,z.cross(x),z)).transposed().to_euler()
def box(xyz,r,h,color):
    data=b.data.lights.new('Strip','AREA')
    data.color=color
    data.shape='RECTANGLE'
    data.size=r
    data.size_y=h
    o=create('Light',data)
    aim(o,xyz)
    return o
key=box((-3,3.5,4),4,.9,(1,.95,.9))
fill=box((3,-.48,3),1,4,(1,.22,.064))
rim=box((0,2,-2),5,.35,(1,.135,.038))
front=box((0,1.04,5),6,1.7,(1,.976,.945))
floor=box((0,-1.5,-1.4),3,.3,(1,.51,.29))
shock=box((1,1,2),1.5,2,(1,.78,.53))
def light(name,color,watts):
    m=b.data.materials.new(name)
    m.use_nodes=True
    tr=m.node_tree
    em=tr.nodes.new('ShaderNodeEmission')
    em.inputs[0].default_value=(*color,1)
    em.inputs[1].default_value=watts
    tr.links.new(em.outputs[0],tr.nodes.get('Material Output').inputs[0])
    return m
arc=light('Ionization',(1,.65,.33),84)
ember=light('Filament',(1,.34,.08),14)
def stroke(pts,width,m):
    cv=b.data.curves.new('spark','CURVE')
    cv.dimensions='3D'
    cv.bevel_depth=width
    cv.bevel_resolution=1
    sp=cv.splines.new('POLY')
    sp.points.add(len(pts)-1)
    for v,pt in zip(sp.points,pts):v.co=(*pt,1.)
    cv.materials.append(m)
    return create('spark',cv)
def jag(a,d,n):
    if not n:return [a,d]
    c=(a+d)/2+Vector([random.uniform(-1,1) for i in range(3)])*(a-d).length*.185
    c.z=max(.21,c.z)
    return jag(a,c,n-1)[:-1]+jag(c,d,n-1)
def ease(x):
    u=min(1,max(0,x))
    return u*u*(3-2*u)
impact=None
if args[1]=='impact':
    from strike_impact import prepare
    impact=prepare(args[2],create,alloy)
def frame(i):
    t=i/36
    d=(i-69)/36
    u=0
    fade=1
    hit=(exp(-d*11)+.56*exp(-abs(d-.133)*42)) if d>=0 else 0
    # One fixed composition for both tracks, including the lightning frame.
    aim(cam,(0,1.08,25.7),(0,.11,0))
    # The runner is drawn live over solid black. Only the leader is visible
    # until the discharge makes the scene and the lettering visible together.
    for group in (logo,flash,title):
        for mesh in group.children:mesh.hide_render=i<69
    logo.location=(0,.77,0)
    flash.location=(0,.77,.03)
    title.location=(0,-1.33,.01)
    title.scale=(1.075,)*3
    aim(key,(-3+sin(t*2)*2,3.6-1.7*ease(d),4))
    key.data.energy=fade*(210+180*sin(t*1.2)**2)
    fill.data.energy=fade*132
    rim.data.energy=fade*(340+hit*770)
    front.data.energy=fade*(21+81*ease((d+.11)/.6))
    floor.data.energy=0
    shock.data.energy=hit*1500
    if args[1]!='launcher':
        aim(shock,(1.85,-.72,3.3),(1.84,-1.95,2.55))
    if i<69:
        for lamp in (key,fill,rim,front,floor,shock):lamp.data.energy=0
        S.world.color=(0,0,0)
    else:S.world.color=(.004,.003,.003) if args[1] in ('launcher','banner','icon') else (0,0,0)
    active=[]
    if impact:impact(i-69)
    if i in (66,67,68,69,70,71,74,75,79):
        random.seed(204 if i<=70 else 170+i//2)
        dest=Vector((-.515,1.311,.27))
        # A steep descending leader follows the emblem from shoulder to tip.
        # Its ground contact is just beyond the runner on the camera side.
        path=[Vector((-3.64,10.67,.61)),Vector((-3.10,8.32,.49)),Vector((-2.41,7.87,.49)),Vector((-2.06,5.54,.46)),Vector((-1.80,4.09,.44)),Vector((-1.47,3.08,.40)),Vector((-1.53,2.77,.42)),Vector((-1.04,2.14,.36)),dest,
              Vector((.33,.71,.33)),Vector((.06,.80,.35)),Vector((1.23,-.662,.39)),Vector((1.74,-1.38,1.64)),Vector((2.05,-1.945,2.79))]
        pts=[]
        for a,z in zip(path,path[1:]):pts.extend(jag(a,z,4)[:-1])
        pts.append(path[-1])
        pts=pts[:{66:42,67:80,68:124}.get(i,len(pts))]
        strength={64:.1,65:.22,66:.23,67:.31,68:.42,69:1,70:.65,71:.32,74:.6,75:.22,79:.1}[i]
        active.append(stroke(pts,.020*strength,arc))
        for p in pts[6:104:9]:
            end=p+Vector((random.uniform(-1.3,.56),-random.uniform(.4,2.2),.14))
            active.append(stroke(jag(p,end,4),.005*strength,arc))
    if d>=0 and args[1]!='icon':
        random.seed(77)
        for j in range(140):
            a=random.uniform(0,2*pi)
            vel=Vector((cos(a),sin(a),random.uniform(0,.28)))*random.uniform(2,11)
            life=random.uniform(.18,1.25)
            size=random.uniform(.002,.008)
            if life<=d:continue
            def at(s):
                if j<100:return Vector((2.05,-1.917-8.35*s*s,2.79))+Vector((vel.x-1.6,abs(vel.y),vel.z-.95))*s
                return Vector((-.515,1.311-4*s*s,.28))+vel*s
            if at(d).y>-1.9:active.append(stroke([at(d),at(d+.014)],size*(1-d/life),ember))
    if args[1]=='icon':
        S.cycles.samples=48
        S.render.resolution_x=S.render.resolution_y=768
        S.render.image_settings.file_format='PNG'
        S.render.image_settings.color_mode='RGBA'
        S.render.film_transparent=True
        S.view_settings.view_transform='Standard'
        S.view_settings.look='None'
        S.view_settings.exposure=-.07
        for mesh in title.children:mesh.hide_render=True
        for obj in S.objects:
            if obj.type=='MESH' and obj.parent is None:obj.hide_render=True
        cam.data.type='ORTHO'
        cam.data.ortho_scale=3.10
        aim(cam,(0,.743,10),(0,.743,0))
        key.data.energy=225
        rim.data.energy=420
        front.data.energy=48
        floor.data.energy=47
        fill.data.energy=95
        shock.data.energy=0
        S.render.filepath=str(out/'strike-icon.png')
    elif args[1]=='banner':
        S.cycles.samples=40
        S.render.resolution_x=2304
        S.render.resolution_y=1296
        S.render.image_settings.file_format='JPEG'
        S.render.image_settings.quality=95
        S.render.image_settings.color_mode='RGB'
        logo.location=(-3.38,.48,0)
        flash.location=(-3.38,.48,.03)
        logo.scale=flash.scale=(.69,)*3
        title.scale=(1.16,)*3
        title.location=(1.25,.46,.01)
        front.data.energy=75
        key.data.energy=470
        floor.data.energy=160
        rim.data.energy=600
        aim(cam,(0,.12,11.22),(0,-1.21,0))
        random.seed(117)
        path=jag(Vector((-7.2,3.45,.54)),Vector((-3.73,.85,.25)),6)
        stroke(path,.011,arc)
        for p in path[6:60:7]:
            stroke(jag(p,p+Vector((random.uniform(-1.4,.78),-random.uniform(.35,1.27),.05)),4),.0024,arc)
        for j in range(110):
            p=Vector((random.uniform(-7.0,7.0),random.uniform(-1.8,2.75),random.uniform(-.8,.48)))
            stroke([p,p+Vector((.016,.011,0))*random.uniform(.14,3.5)],random.uniform(.001,.0055),ember)
        S.render.filepath=str(out/'launcher.jpg')
    elif args[1]=='launcher':
        S.cycles.samples=48
        S.render.resolution_x=816
        S.render.resolution_y=1088
        S.render.image_settings.file_format='BMP'
        S.render.image_settings.color_mode='RGB'
        title.scale=(.78,.78,.78)
        title.location.y=-1.55
        key.data.energy=240
        front.data.energy=61
        shock.data.energy=36
        floor.data.energy=56
        aim(cam,(0,.66,11.42),(0,.25,0))
        random.seed(199)
        lightning=jag(Vector((-2.98,4.6,.32)),Vector((-.515,1.311,.28)),6)
        stroke(lightning,.008,arc)
        for p in lightning[8:60:8]:
            stroke(jag(p,p+Vector((random.uniform(-.9,1.1),-1,.03)),4),.002,arc)
        S.render.filepath=str(out/'strike.bmp')
    else:S.render.filepath=str(out/('%03d.jpg'%i))
    b.ops.render.render(write_still=True)
    for obj in active:
        data=obj.data
        b.data.objects.remove(obj,do_unlink=True)
        b.data.curves.remove(data)
if impact:
    for i in (list(map(int,args[3:])) if len(args)>3 else range(69,183)):frame(i)
elif args[1] in ('launcher','banner'):frame(88)
elif args[1]=='icon':frame(104)
else:
    for i in (range(int(args[1]),int(args[2])+1) if len(args)==3 else map(int,args[1:])):frame(i)
