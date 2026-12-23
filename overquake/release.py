# SPDX-License-Identifier: GPL-2.0-or-later
"""Local owner console. No action publishes by default."""
import argparse
import base64
import getpass
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import zipfile

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from pyrage import passphrase
import update_client as client
from sign_manifest import encode, emit, prepared, private_path, signer
from release_layout import archive, bridge, MANIFEST, payload_manifest

PROJECT = client.PROJECT
VERSION = ".".join(map(str, client.VERSION))
REPO = client.REPO
BASELINE = "0.9.9.1" if client.OVA else "1.0.1"
PLATFORMS = ("Windows", "Linux")


def require(condition, text):
    if not condition:
        raise ValueError(text)


def unlock(blob, phrase):
    with zipfile.ZipFile(io.BytesIO(passphrase.decrypt(blob, phrase))) as vault:
        identity = json.loads(vault.read("identity.json"))
        require(identity["project"] == PROJECT and identity["repo"] == REPO, "Wrong vault")
        key = Ed25519PrivateKey.from_private_bytes(vault.read("owner.ed25519"))
        require(key.public_key().public_bytes_raw() == client.PUBLIC_KEY, "Wrong trust anchor")
        for name, sha in identity["tools"].items():
            require(hashlib.sha256(vault.read("kit/"+name)).hexdigest() == sha, "Damaged tools")
    return key


def owner(file):
    require(sys.stdin.isatty() and sys.stderr.isatty(), "Use a local interactive terminal")
    return unlock(file.read_bytes(), getpass.getpass("Recovery code (hidden): ").strip())


def raw_sign(key, obj):
    return encode(dict(obj, signature=key.sign(client.manifest_bytes(obj)).hex()))


def authorization(key, platform, version):
    leaf = Ed25519PrivateKey.generate()
    pub = leaf.public_key().public_bytes_raw().hex()
    cert = dict(type="release-key-v1", project=PROJECT, repo=REPO, platform=platform,
                version=list(version), key=pub)
    return signer(leaf, platform, json.loads(raw_sign(key, cert))), pub


def make_policy(key, platform, metadata, previous=None, revoke=None):
    previous = dict(previous or {})
    if previous:
        client.verify_ed25519(previous, client.PUBLIC_KEY)
        require(previous["type"] == "release-policy-v1" and previous["repo"] == REPO
                and previous["project"] == PROJECT and previous["platform"] == platform,
                "Mismatched previous policy")
    now = int(time.time())
    denied = set(previous.get("revoked", []))
    if revoke:
        require(re.fullmatch("[0-9a-f]{64}", revoke), "Expected a full public key")
        denied.add(revoke)
    if metadata is not None:
        index = json.loads(metadata)
        client.verify_manifest(index)
        require(index["repo"] == REPO and index["project"] == PROJECT and
                index["platform"] == platform and index["type"] == "client-release-v2" and
                index["issued"] <= now < index["expires"], "Wrong or expired release")
        leaf, version, digest = index["delegation"]["key"], index["version"], hashlib.sha256(metadata).hexdigest()
        require(leaf not in denied, "Cannot reactivate a revoked key")
        if previous:
            require(client.version_tuple(previous["version"]) <= client.version_tuple(version),
                    "Release rollback refused")
            if previous["version"] == version:
                require(previous["release"] == digest, "Version already assigned")
    else:
        # An initial Client release has no Update delegation. A renewal
        # must keep that exact empty policy, never clear a later approval.
        initial = (VERSION == BASELINE and previous.get("version") == list(client.VERSION)
                   and previous.get("key") == "" and previous.get("release") == "")
        require(previous and (revoke or initial), "Need a matching signed policy or release")
        leaf, version, digest = previous["key"], previous["version"], previous["release"]
    return raw_sign(key, dict(type="release-policy-v1", repo=REPO, project=PROJECT,
        platform=platform, issued=now, expires=now+30*86400, sequence=previous.get("sequence",0)+1,
        version=version, key=leaf, release=digest, revoked=sorted(denied)))


def check_audio_notice(raw):
    # Validate decoded strings, including JSON-escaped platform paths.
    for row in json.loads(raw)["sources"]:
        args = row["conversion"]
        for idx, field in ((0, "member"), (-1, "output")):
            require(re.fullmatch(r"[A-Za-z0-9_.-]+", args[idx]) and
                    args[idx] == row[field].split("/")[-1], "Nonportable audio provenance")


def check_presentation_pack(content):
    """Verify the exact build inputs before signing, including their notices."""
    source = Path(__file__).resolve().parents[1] / "content" / "pak01"
    for name in ("sound/hrtf/kemar.hrtf", "sound/hrtf/KEMAR-MIT.txt",
                 "gfx/overquake/two_tone_alpha.tga", "licenses/ova_player_twotone/LICENSE.txt",
                 "licenses/ova_player_twotone/PROVENANCE.json"):
        matches = [i for i in content.infolist() if i.filename.casefold() == name.casefold()]
        require(len(matches) == 1 and matches[0].filename == name, "Missing or ambiguous resource " + name)
        expected = (source / name).read_bytes()
        require(matches[0].file_size == len(expected) and content.read(matches[0]) == expected,
                "Mismatched resource " + name)


def check_audio_inputs(root):
    for path in root.rglob("DRIP_SOUND_SOURCE.json"):
        check_audio_notice(path.read_bytes())
    for name in ("openvamparena/ova10.pk3", "openvamparena/openvamparena.pk3",
                 "baseqz/pak01.pk3", "engines/quakezero/baseqz/pak01.pk3"):
        path = root / name
        if path.is_file():
            with zipfile.ZipFile(path) as content:
                for member in content.infolist():
                    if member.filename.lower().endswith("/drip_sound_source.json"):
                        check_audio_notice(content.read(member))


def archive_name(platform, role):
    suffix = ".zip" if platform == "Windows" else ".tar.gz"
    # 1.1.0 discovers the transition package by its literal -Update suffix.
    tail = "" if not client.OVA and role == "Update" and client.VERSION > (1, 1, 1) else "-" + role
    return f"{PROJECT}-v{VERSION}-{platform}-x64{tail}{suffix}"


def package(root, out, platform, key, dedicated=False):
    root = root.resolve(strict=True)
    check_audio_inputs(root)
    win = platform == "Windows"
    client.WINDOWS = win
    require(not (root/"runtime/update-policy.json").exists(),"Staging contains runtime state")
    signed, leaf = authorization(key, platform, client.VERSION)
    files, extra, prefix = {}, {}, ""
    if dedicated:
        require(client.OVA, "No server for this project")
        install = json.loads((root/"runtime/INSTALL-MANIFEST.json").read_bytes())
        require(install["platform"] == platform.lower(), "Wrong server platform")
        for n, item in install["files"].items():
            file = client.checked(root,n)
            require(not private_path(n), "Unexpected private file")
            content = file.read_bytes()
            require(hashlib.sha256(content).hexdigest() == item["sha256"] and
                    len(content) == item["bytes"] and type(item["executable"]) is bool,
                    "Incorrect server file")
            files[n] = (content, 0o755 if item["executable"] else 0o644)
        files["runtime/INSTALL-MANIFEST.json"] = ((root/"runtime/INSTALL-MANIFEST.json").read_bytes(), 0o644)
        server = json.loads(files["runtime/BUILD-INFO.json"][0])
        require(server.get("sourceCommit") == install["source"] and
                server.get("role") == "Dedicated" and server.get("platform") == platform and
                server.get("version") == VERSION, "Wrong server build")
        roles = {"Dedicated":files}
    else:
        files = prepared(root, platform)
        if not client.OVA:
            pak = files.get("engines/quakezero/baseqz/pak01.pk3" if win else "baseqz/pak01.pk3")
            require(pak is not None, "Missing engine content")
            with zipfile.ZipFile(io.BytesIO(pak[0])) as content:
                check_presentation_pack(content)
        require(files["runtime/update_client.py"][0].replace(b"\r\n", b"\n") ==
                Path(client.__file__).read_bytes().replace(b"\r\n", b"\n"), "Wrong release helper")
        if not win and not client.OVA:
            prefix = "OverQuake/app/"
            for n in ("install.sh","README.md"):
                require(not (root.parent/n).is_symlink(), "Linked wrapper")
                extra["OverQuake/"+n] = ((root.parent/n).read_bytes(), 0o755 if n.endswith(".sh") else 0o644)
            files.pop("SHA256SUMS.txt",None)
            files["SHA256SUMS.txt"] = ("".join(hashlib.sha256(files[n][0]).hexdigest()+"  "+n+"\n"
                                               for n in sorted(files)).encode(), 0o644)
        manifest = signed(payload_manifest(files, PROJECT, platform, client.VERSION))
        files[MANIFEST] = (manifest, 0o644)
        if VERSION == BASELINE:
            # One installable Client also satisfies the legacy updater's file contract.
            roles = {"Client":bridge(files, PROJECT, platform, client.VERSION,
                                      lambda record: raw_sign(key, record))}
        else:
            roles = {"Update":files}
    out.mkdir(parents=True,exist_ok=True)
    for role, members in roles.items():
        target = out/archive_name(platform, role)
        data = {prefix+n:v for n,v in members.items()} | extra
        with target.open("xb") as stream:
            archive(data,stream,win)
        if win:
            with zipfile.ZipFile(target) as z:
                require(len(z.infolist()) == len(data) and all(z.read(n) == v[0] for n,v in data.items()),
                        "ZIP verification failed")
        else:
            import tarfile
            with tarfile.open(target, "r|gz") as t:
                left = set(data)
                for entry in t:
                    left.remove(entry.name)
                    require(entry.isfile() and t.extractfile(entry).read() == data[entry.name][0],
                            "Tar verification failed")
                require(not left, "Incomplete archive")
        now = int(time.time())
        record = dict(project=PROJECT, repo=REPO, platform=platform, name=target.name, version=list(client.VERSION),
                      type="client-release-v2" if role == "Update" else "archive-release-v2",
                      issued=now, expires=now+90*86400, sha256=client.sha(target), size=target.stat().st_size)
        if not dedicated:
            record["manifest"] = hashlib.sha256(manifest).hexdigest()
        raw = raw_sign(key, record) if dedicated else signed(record)
        index = out/client.SUMS
        require(not index.is_symlink(), "Linked checksum file")
        with index.open("ab") as stream:
            stream.write(checksum_entry(target.name, record["sha256"], raw))
        print("Verified",target.name,record["sha256"])


def checksum_entry(name, digest, raw):
    return (digest+"  "+name+"\n# signature-v2 ").encode("ascii")+base64.b64encode(raw)+b"\n"


def records(out):
    index = out/client.SUMS
    require(index.is_file() and not index.is_symlink() and index.stat().st_size<=client.SUMS_LIMIT,
            "Invalid release index")
    return client.release_records(index.read_bytes())


def policy_metadata(out, platform):
    if VERSION == BASELINE:
        return None
    return records(out)[archive_name(platform, "Update")]


def verify(out):
    metadata = records(out)
    files = []
    expected = set()
    for platform in PLATFORMS:
        for role in ((["Client"] if VERSION == BASELINE else ["Update"]) +
                     (["Dedicated"] if client.OVA else [])):
            name = archive_name(platform, role)
            path = out/name
            require(path.is_file() and not path.is_symlink() and name in metadata, "Missing release file")
            info = json.loads(metadata[name])
            if role == "Dedicated":
                require("delegation" not in info, "Owner signature required")
            client.verify_manifest(info)
            require(info["type"] == ("client-release-v2" if role == "Update" else "archive-release-v2"),
                    "Invalid artifact purpose")
            require(info["name"]==name and info["project"]==PROJECT and info["repo"]==REPO and
                    info["version"]==list(client.VERSION) and info["platform"]==platform and
                    info["issued"] <= time.time() < info["expires"] <= info["issued"]+90*86400 and
                    info["size"]==path.stat().st_size and info["sha256"]==client.sha(path),
                    "Artifact mismatch")
            files.append(path)
            expected.add(name)
    require(set(metadata)==expected and {p.name for p in out.iterdir()} == expected | {client.SUMS},
            "Unexpected release files")
    return files+[out/client.SUMS]


def github(*args, body=None):
    env = dict(os.environ, GH_HOST="github.com", GH_PROMPT_DISABLED="1")
    return subprocess.run(["gh",*args],env=env,input=body,stdout=subprocess.PIPE,check=True).stdout


def api(route, body=None):
    opts = ["api","--hostname","github.com","repos/"+REPO+route]
    if body is not None:
        opts += ["--method","PUT","--input","-"]
    return json.loads(github(*opts,body=body))


def policy_change(key, platform, metadata, revoke=None):
    path="/contents/updates/"+platform+".json"
    record=api(path)
    previous=json.loads(base64.b64decode(record["content"]))
    status=make_policy(key,platform,metadata,previous,revoke)
    return path,dict(message="Update approved release policy for "+platform,
                     content=base64.b64encode(status).decode(),sha=record["sha"])


def confirm(action):
    require(sys.stdin.isatty(), "Owner confirmation requires a terminal")
    line=f"{action} {REPO} v{VERSION}"
    require(input("Type "+line+" to proceed: ") == line, "Cancelled")
    user=json.loads(github("api","--hostname","github.com","user"))
    require(user["login"].casefold()==REPO.split("/")[0].casefold(),"Wrong GitHub owner")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("prepare","verify","publish","renew","revoke"))
    parser.add_argument("--out",type=Path,default=Path("release"))
    parser.add_argument("--stage",type=Path)
    parser.add_argument("--vault",type=Path)
    parser.add_argument("--revision")
    parser.add_argument("--platform",choices=PLATFORMS)
    parser.add_argument("--key-id")
    args=parser.parse_args()
    out=args.out.resolve()
    if args.action=="verify":
        print("Verified",len(verify(out)),"release files")
        return
    key=owner(args.vault)
    if args.action=="prepare":
        root=args.stage.resolve(strict=True)
        require(not args.vault.resolve().is_relative_to(root) and not args.vault.resolve().is_relative_to(out)
                and not out.is_relative_to(root), "Separate keys, staging and output")
        require(not out.exists(), "Select a fresh output directory")
        for plat in PLATFORMS:
            package(root/plat/"Client"/("app" if plat=="Linux" and not client.OVA else "."),out,plat,key)
            if client.OVA:
                package(root/plat/"Dedicated",out,plat,key,True)
        verify(out)
        return
    if args.action=="publish":
        paths=verify(out)
        require(re.fullmatch("[a-f0-9]{40}",args.revision or ""), "Exact reviewed commit required")
        require(api("/immutable-releases").get("enabled") is True,"Immutable releases must be enabled")
        require(api("/commits/"+args.revision)["sha"]==args.revision,"Unknown source commit")
        for p in paths:
            print(p.name,client.sha(p))
        print("Reviewed source",args.revision)
        confirm("PUBLISH")
        changes=[]
        if VERSION == BASELINE:
            for p in PLATFORMS:
                path="/contents/updates/"+p+".json"
                stamp=int(time.time())
                init=raw_sign(key,dict(type="release-policy-v1",repo=REPO,project=PROJECT,
                     platform=p,issued=stamp,expires=stamp+30*86400,sequence=1,
                     version=list(client.VERSION),key="",release="",revoked=[]))
                changes.append((path,dict(message="Initialize "+p+" signing policy",
                                content=base64.b64encode(init).decode())))
        else:
            for p in PLATFORMS:
                changes.append(policy_change(key,p,policy_metadata(out,p)))
        # Draft first. A failed transfer leaves a private draft for inspection.
        tag="v"+VERSION
        github("release","create",tag,*map(str,paths),"--repo",REPO,"--target",args.revision,
               "--draft","--title",PROJECT+" "+VERSION,"--notes","See README for installation.")
        draft, = (row for row in api("/releases?per_page=100") if row["tag_name"] == tag and row["draft"])
        require(draft["target_commitish"] == args.revision and {x["name"]:x["digest"] for x in draft["assets"]}==
                {p.name:"sha256:"+client.sha(p) for p in paths},"Draft mismatch")
        github("release","edit",tag,"--repo",REPO,"--draft=false")
        require(api("/releases/tags/"+tag)["immutable"] is True,"Release is not immutable")
        for path,body in changes:
            api(path,encode(body))
        return
    require(args.platform,"Select the affected platform")
    if args.action=="revoke":
        require(re.fullmatch("[0-9a-f]{64}",args.key_id or ""),"Expected a complete public key")
        path,body=policy_change(key,args.platform,None,args.key_id)
    else:
        verify(out)
        path,body=policy_change(key,args.platform,policy_metadata(out,args.platform))
    confirm(args.action.upper())
    api(path,encode(body))


if __name__=="__main__":
    main()

