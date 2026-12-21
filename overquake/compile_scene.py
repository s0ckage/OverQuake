from pathlib import Path
import re,subprocess,sys,tempfile
s=Path('code/renderervk/shaders')
c=s/'spirv/shader_data.c'
t=c.read_text()
def compile(name,src,defs=[]):
 with tempfile.TemporaryDirectory() as tmp:
    out=Path(tmp)/'shader.spv'
    subprocess.run([sys.argv[1],'-V','-S',src.split('.')[-1],*['-D'+x for x in defs],str(s/src),'-o',out],check=True)
    data=out.read_bytes()
    return f'const unsigned char {name}[{len(data)}] = {{\n\t'+',\n\t'.join(', '.join(f'0x{x:02X}' for x in data[i:i+16]) for i in range(0,len(data),16))+'\n};'
dest=s/'spirv/oq_scene.inc'
dest.write_text('\n'.join(compile('scene_effects_'+stage+'_spv','scene_effects.'+stage) for stage in ['vert','frag']))
