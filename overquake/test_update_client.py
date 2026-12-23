# SPDX-License-Identifier: GPL-2.0-or-later
"""Use tiny offline archives. No launcher, game, network or login changes."""
import hashlib
import base64
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import tarfile
import zipfile
from types import SimpleNamespace
from unittest import mock


def expect_error(fn, *args):
    try:
        fn(*args)
    except (OSError,ValueError):
        return
    raise AssertionError("Unexpected success")


def exercise(path, windows):
    spec = importlib.util.spec_from_file_location("updater", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    for code in (404, 503):
        failure = mod.urllib.error.HTTPError("https://example.invalid",code,"Unavailable",{},None)
        with mock.patch.object(mod, "request", side_effect=failure):
            try:
                mod.lookup(False)
            except ValueError as exc:
                assert code == 404 and "public update channel" in str(exc)
            except mod.urllib.error.HTTPError as exc:
                assert exc is failure and code == 503
            else:
                raise AssertionError("Missing feed accepted")
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    key = Ed25519PrivateKey.generate()
    mod.PUBLIC_KEY = key.public_key().public_bytes_raw()
    mod.WINDOWS = windows
    higher = mod.VERSION[:-1] + (mod.VERSION[-1]+1,)
    plat = "Windows" if windows else "Linux"
    suffix = "-Windows-x64-Update.zip" if windows else "-Linux-x64-Update.tar.gz"
    ver = ".".join(map(str,higher))
    archive_name = mod.PROJECT+"-v"+ver+suffix
    item = dict(id=21,state="uploaded",name=archive_name)
    release = dict(draft=False,prerelease=False,tag_name="v"+ver, assets=[item])
    assert mod.newest([release])==(higher,item)
    short = dict(item,name=archive_name.replace("-Update.","."))
    assert mod.newest([dict(release,assets=[short])])==(higher,short)
    server = dict(item,name=archive_name.replace("-Update.","-Dedicated."))
    assert mod.newest([dict(release,assets=[server])])==((),None)
    for badpart in ("1000000", "9"*4800):
        badver = "9."+badpart+".0"
        invalid = dict(release,tag_name="v"+badver,assets=[
            dict(item,name=mod.PROJECT+"-v"+badver+suffix)])
        assert mod.newest([invalid,release])==(higher,item)
    for language in ("de","fr","it","es"):
        with mock.patch.object(mod,"UPDATE_LANG",language):
            error = "Previous update requires recovery."
            assert mod.update_label(error) != error
    with mock.patch.object(sys, "argv", ["update_client.py","--startup"]), \
         mock.patch.object(mod, "single_update", return_value=mod.contextlib.nullcontext(True)), \
         mock.patch.object(mod, "recover", side_effect=ValueError("Previous update requires recovery.")), \
         mock.patch.object(mod, "message") as notify:
        assert mod.main()==1
        notify.assert_called_once()
    for bad in (dict(draft=True),dict(prerelease=True),dict(tag_name="v0.1"),
                dict(assets=[dict(item,name="other.zip")]),dict(assets=[dict(item,state="pending")])):
        assert mod.newest([{**release,**bad}])==((),None)
    assert mod.newest([dict(release,tag_name="v0.9.9",assets=[
        dict(item,name="OpenVampArena-v0.9.9"+suffix)])])==((),None)
    def files(version):
        values = {n: ("data "+str(version)+n).encode() for n in mod.entrypoints()}
        values["docs/fixed.txt"]=b"unchanged"
        values["docs/legacy.txt" if version==mod.VERSION else "docs/current.txt"]=b"versioned"
        info = dict(project=mod.PROJECT,version=version,platform=plat,
             files={k:hashlib.sha256(v).hexdigest() for k,v in values.items()})
        info["signature"] = key.sign(mod.manifest_bytes(info)).hex()
        expect_error(mod.verify_manifest,dict(info,project="Other"))
        expect_error(mod.verify_manifest,dict(info,signature=""))
        expect_error(mod.verify_manifest,dict(info,signature="00"*64))
        values[mod.MANIFEST] = json.dumps(info).encode()
        return values
    def bundle(entries):
        blob=io.BytesIO()
        if windows:
            with zipfile.ZipFile(blob,"w") as out:
                for n,data in entries.items():
                    out.writestr(n,data)
        else:
            with tarfile.open(fileobj=blob,mode="w:gz") as out:
                for n,data in entries.items():
                    entry=tarfile.TarInfo(n if mod.OVA else "OverQuake/app/"+n)
                    entry.size=len(data)
                    entry.mode=0o755
                    out.addfile(entry,io.BytesIO(data))
        return blob.getvalue()
    with tempfile.TemporaryDirectory(prefix="client update ") as tmp:
        root=Path(tmp).resolve()/"client"
        mod.ROOT=root
        original, new = files(mod.VERSION), files(higher)
        for n,data in {**original,"profiles/custom.cfg":b"my cfg","userdata/local.pk3":b"private"}.items():
            dst=root/n
            dst.parent.mkdir(parents=True,exist_ok=True)
            dst.write_bytes(data)
        def snapshot():
            return {p.relative_to(root).as_posix():p.read_bytes() for p in root.rglob("*") if p.is_file() and p.name not in ("update-state.json","update-policy.json")}
        before=snapshot()
        payload=bundle(new)
        item.update(digest="sha256:"+hashlib.sha256(payload).hexdigest(),size=len(payload))
        calls=[]
        release.update(immutable=True)
        now=int(mod.time.time())
        def signed(values):
            return json.dumps(dict(values,signature=key.sign(mod.manifest_bytes(values)).hex())).encode()
        info=dict(type="client-release-v2",repo=mod.REPO,project=mod.PROJECT,platform=plat,
                  version=higher,name=item["name"],size=len(payload),issued=now-10,expires=now+300,
                  manifest=hashlib.sha256(new[mod.MANIFEST]).hexdigest(),sha256=item["digest"][7:])
        leaf=Ed25519PrivateKey.generate()
        pub=leaf.public_key().public_bytes_raw().hex()
        cert=json.loads(signed(dict(type="release-key-v1",project=mod.PROJECT,repo=mod.REPO,
                         version=higher,platform=plat,key=pub)))
        def sidecar():
            record=dict(info,delegation=cert)
            return json.dumps(dict(record,signature=leaf.sign(mod.manifest_bytes(record)).hex())).encode()
        policy=dict(project=mod.PROJECT,repo=mod.REPO,platform=plat,type="release-policy-v1",
                    issued=now-5,expires=now+400,sequence=1,version=higher,revoked=[],
                    key=pub,release=hashlib.sha256(sidecar()).hexdigest())
        body=(info["sha256"]+"  "+info["name"]+"\n# signature-v2 ").encode()+base64.b64encode(sidecar())+b"\n"
        index=dict(id=999,state="uploaded",name=mod.SUMS,size=len(body),
                   digest="sha256:"+hashlib.sha256(body).hexdigest())
        release["assets"].append(index)
        assert mod.release_record(body,item["name"])==sidecar()
        for bad in (b"",body+body,body[:-8],body.replace(info["sha256"].encode(),b"0"*64),
                    body.replace(info["name"].encode(),b"other.zip")):
            expect_error(mod.release_record,bad,item["name"])
        for bad in (dict(project="other"),dict(repo="other"),dict(expires=now-1),
                    dict(issued=now+1000),dict(version=mod.VERSION),dict(size=5),dict(name="x")):
            expect_error(mod.signed_index,signed(dict(info,**bad)),higher,item)
        expect_error(mod.signed_index,json.dumps(info).encode(),higher,item)
        expect_error(mod.signed_index,signed(info),mod.VERSION,item)
        mod.request=lambda route,out,limit,**kw:out.write(signed(policy) if route.startswith("/policy/") else body if route=="/assets/999" else json.dumps([release]).encode() if route.startswith("?") else payload)
        with tempfile.TemporaryDirectory() as pd:
            private=Path(pd)
            (private/"runtime").mkdir()
            signed_release=mod.signed_index(sidecar(),higher,item)
            mod.check_policy(private,signed_release,sidecar())
            policy.update(sequence=2,revoked=[pub])
            expect_error(mod.check_policy,private,signed_release,sidecar())
            policy.update(sequence=1,revoked=[])
            expect_error(mod.check_policy,private,signed_release,sidecar())
            policy.update(sequence=3)
            expect_error(mod.check_policy,private,signed_release,sidecar())
            policy.update(sequence=1)
        mod.message=lambda text,ask=False:calls.append(("offer",ask)) or False
        mod.restart_launcher=lambda *args:calls.append(("restart",True))
        args=SimpleNamespace(startup=True,launcher_pid=0,portable=False)
        mod.check(args)
        mod.check(args)
        assert calls==[("offer",True)]*2 and before==snapshot()
        mod.message=lambda text,ask=False:True
        good=item["digest"]
        item["digest"]="sha256:"+"0"*64
        expect_error(mod.check,args)
        assert before==snapshot()
        item["digest"]=good
        for bad in ("../outside","profiles/x.cfg","a/../../x",r"a\..\x","C:/data","CON","models/aux.txt","a/COM1.cfg","photos:stream","userdata/autoexec.cfg","a/Pak00.pk3"):
            expect_error(mod.checked,root,bad)
        for i, bad in enumerate(({"../outside":b"bad"},{"docs/hidden.txt":b"x"},
                                  {"docs/fixed.txt":b"wrong"},{"docs/FIXED.txt":b"case"})):
            archive=Path(tmp)/"rejected"
            archive.write_bytes(bundle({**new,**bad}))
            expect_error(mod.extract,archive,Path(tmp)/str(i),higher)
        assert before==snapshot()
        with mock.patch.object(mod,"restart_launcher",side_effect=OSError("restart failed")):
            expect_error(mod.check,args)
            assert before==snapshot()
        # Simulate a process death after the first replacement: no exception
        # handler has run. Recovery comes from a new invocation.
        work=Path(tempfile.mkdtemp(prefix=".client-update-",dir=root))
        for n, fileset in [("original",original),("incoming",new)]:
            (work/n).write_bytes(fileset[mod.MANIFEST])
        first=mod.entrypoints()[0]
        backup=work/"backup"/first
        backup.parent.mkdir(parents=True)
        backup.write_bytes(original[first])
        (root/first).write_bytes(new[first])
        marker=root/"runtime/transaction.json"
        marker.write_text(json.dumps({"directory":work.name}))
        mod.recover(root)
        assert not marker.exists() and (root/first).read_bytes()==original[first]
        mod.shutil.rmtree(work)
        assert snapshot()==before
        fixed=root/"docs/fixed.txt"
        fixed.write_bytes(b"local edit")
        expect_error(mod.check,args)
        assert fixed.read_bytes()==b"local edit"
        fixed.write_bytes(original["docs/fixed.txt"])
        assert before==snapshot()
        first=root/mod.entrypoints()[0]
        first.write_bytes(b"custom")
        expect_error(mod.check,args)
        assert first.read_bytes()==b"custom"
        first.write_bytes(original[mod.entrypoints()[0]])
        args.startup=False
        mod.check(args)
        assert snapshot()=={**new,"profiles/custom.cfg":b"my cfg","userdata/local.pk3":b"private"}
        assert calls[-1]==("restart",True)
        print(mod.PROJECT,plat,"PASS: stable selection, decline, retry, hash, paths, rollback, local data, upgrade")


if __name__=="__main__":
    for file in sys.argv[1:] or [str(Path(__file__).with_name("update_client.py"))]:
        for target in (True,False):
            exercise(Path(file),target)
