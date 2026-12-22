from pathlib import Path
from zipfile import ZipFile
from io import BytesIO
import sys,os,hashlib,json,re
sys.path.insert(0,str(Path(__file__).resolve().parent))
from PIL import Image,ImageOps
import argparse,sys
from concurrent.futures import ProcessPoolExecutor
import prepare_local_hq as h,prepare_ql_weapon_materials as m
def libraries():
 if os.environ.get("QL_PATH"):
    yield Path(os.environ["QL_PATH"])
    return
 if os.name=="nt":
    import winreg
    roots=[Path(os.environ.get("ProgramFiles(x86)",r"C:\Program Files (x86)"))/"Steam"]
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r"Software\Valve\Steam") as key:
            roots.insert(0,Path(winreg.QueryValueEx(key,"SteamPath")[0]))
    except OSError:pass
 else:
    roots=[Path.home()/x for x in (".steam/steam",".local/share/Steam",".var/app/com.valvesoftware.Steam/data/Steam")]
 for root in roots:
    yield root/"steamapps/common/Quake Live"
    try:text=(root/"steamapps/libraryfolders.vdf").read_text(encoding="utf8")
    except OSError:continue
    for folder in re.findall(r'"path"\s*"([^"]+)"',text,re.I):
        yield Path(folder.replace("\\\\","\\"))/"steamapps/common/Quake Live"

def signature(archive):
 h=hashlib.sha256()
 for p in sorted(Path(__file__).parent.glob("*.py")):h.update(p.read_bytes())
 with ZipFile(archive) as z:
    for name in ("default.cfg","scripts/factories.txt","maps/campgrounds.bsp","models/weapons2/shotgun/shotgun.md3"):
        if not z.getinfo(name).file_size:raise ValueError(name)
    for f in z.infolist():h.update(repr((f.filename,f.CRC,f.file_size)).encode())
 return h.hexdigest()

def main():
 parser=argparse.ArgumentParser()
 parser.add_argument('installation',type=Path)
 parser.add_argument('profile',type=Path)
 parser.add_argument('--cache',type=Path)
 args=parser.parse_args()
 if str(args.installation)=="auto":
    args.installation=next((p for p in libraries() if (p/"baseq3/pak00.pk3").is_file()),None)
    if not args.installation:sys.exit(42)
 args.installation=args.installation.resolve()
 if any(x in str(args.installation) for x in ('"',"+","\n","\r")):sys.exit(42)
 args.profile.mkdir(parents=True,exist_ok=True)
 stamp=args.profile/"oq-local.json"
 pk=args.profile/"oq_private_weapons.pk3"
 try:key=signature(args.installation/"baseq3/pak00.pk3")
 except Exception:sys.exit(42)
 root_path=args.profile/"oq-steam.txt"
 def ready():
    root_path.write_text(str(args.installation),encoding="utf8")
    print(args.installation)
 current={"installation":str(args.installation),"key":key}
 def remember():
    current["digest"]=hashlib.sha256(pk.read_bytes()).hexdigest()
    tmp=stamp.with_suffix("."+str(os.getpid())+".tmp")
    tmp.write_text(json.dumps(current),encoding="utf8")
    tmp.replace(stamp)
 try:
    prev=json.loads(stamp.read_text(encoding="utf8"))
    if prev["key"]==key and prev["digest"]==hashlib.sha256(pk.read_bytes()).hexdigest():
        if prev["installation"]!=str(args.installation):remember()
        ready()
        return
 except (OSError,ValueError,KeyError,TypeError):pass
 cache=args.cache or args.profile/'cache/oq-build'
 cache.mkdir(exist_ok=True,parents=True)
 with ZipFile(args.installation/'baseq3/pak00.pk3') as z:inventory=list(m.stock_materials(z))
 with ProcessPoolExecutor(4) as ex:
    h.prepare(args.installation,cache,[],cache_dir=cache,executor=ex,workers=4)
    m.prepare(args.installation,cache,inventory,lambda *x:None,executor=ex,workers=4)
 from tempfile import TemporaryDirectory
 profile=args.profile
 profile.mkdir(exist_ok=True,parents=True)
 temp=TemporaryDirectory(dir=profile)
 args.profile=Path(temp.name)
 with ZipFile(cache/'weapons-lod3.pk3') as z:
    for name in z.namelist():
        if not name.endswith(('_hq.md3','_h0.md3','_h1.md3','_h2.md3')):continue
        target=args.profile/'oqhq'/name.split('weapons2/')[1]
        target.parent.mkdir(exist_ok=True,parents=True)
        target.write_bytes(z.read(name))
 with ZipFile(cache/'weapons-materials-v1.pk3') as z:
    for name,models,image,body in inventory:
        stem=name.split('weapons2/')[1]
        def load(channel):return Image.open(BytesIO(z.read(m.ROOT+stem+'_'+channel+'.tga'))).convert('RGB')
        n=load('n')
        smooth,metal,_=load('p').split()
        ambient=load('a').getchannel(0)
        spec=load('s').getchannel(0).resize(n.size).point(lambda v:min(254,129+round(v*126/41)))
        n.putalpha(spec)
        ormh=Image.merge('RGBA',(ambient,ImageOps.invert(smooth),metal,Image.new('L',n.size,128)))
        target=args.profile/'oqwm'/stem
        target.parent.mkdir(exist_ok=True,parents=True)
        n.save(str(target)+'.n.png')
        ormh.save(str(target)+'.m.png')
 from zipfile import ZIP_DEFLATED
 localpk=args.profile/'oq_private_weapons.pk3'
 files=[p for p in args.profile.rglob('*') if p.is_file()]
 with ZipFile(localpk,'w',compression=ZIP_DEFLATED) as package:
    for p in files:package.write(p,p.relative_to(args.profile))
 localpk.replace(pk)
 remember()
 temp.cleanup()
 ready()
if __name__=='__main__':main()

