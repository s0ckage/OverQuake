"""Restore standalone signing tools on a clean machine. No private files are extracted."""
from pathlib import Path,PurePosixPath
import hashlib,io,json,getpass,zipfile,sys,os
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from pyrage import passphrase


def restore(vault, code, target):
    with zipfile.ZipFile(io.BytesIO(passphrase.decrypt(vault.read_bytes(),code))) as z:
        identity=json.loads(z.read("identity.json"))
        key=Ed25519PrivateKey.from_private_bytes(z.read("owner.ed25519"))
        public=key.public_key()
        if public.public_bytes_raw().hex()!=identity["public"]:
            raise ValueError("Incorrect owner key")
        challenge=os.urandom(64)
        public.verify(key.sign(challenge),challenge)
        files={}
        for name,digest in identity["tools"].items():
            path=PurePosixPath(name)
            if (not path.parts or ".." in path.parts or path.is_absolute() or ":" in name or
                    "\\" in name or path.suffix.lower() not in (".py",".md",".txt",".sh",".ps1",".json",".cmd")):
                raise ValueError("Invalid kit entry")
            data=z.read("kit/"+name)
            if hashlib.sha256(data).hexdigest()!=digest:raise ValueError("Bad tool digest")
            files[path]=data
        if identity["public"].encode() not in files[PurePosixPath("update_client.py")]:
            raise ValueError("Launcher trust anchor mismatch")
        if target:
            target.mkdir(parents=True,exist_ok=False)
            for name,data in files.items():
                dest=target/name
                dest.parent.mkdir(parents=True,exist_ok=True)
                with dest.open("xb") as stream:stream.write(data)
        print(identity["project"],identity["version"],len(files),"tools and documents verified")
        print("Public key fingerprint (SHA-256)",hashlib.sha256(public.public_bytes_raw()).hexdigest())


if __name__=="__main__":
    if not sys.stdin.isatty() or not sys.stderr.isatty() or len(sys.argv) not in (2,3):
        raise SystemExit("Use an interactive terminal: python restore.py BACKUP.age [NEW-DIRECTORY]")
    try:
        restore(Path(sys.argv[1]),getpass.getpass("Recovery code (hidden): ").strip(),
                Path(sys.argv[2]) if len(sys.argv)==3 else None)
    except Exception:
        raise SystemExit("Restore failed. Check file, code and destination.")


