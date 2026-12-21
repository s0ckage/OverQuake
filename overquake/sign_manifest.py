# SPDX-License-Identifier: GPL-2.0-or-later
"""Owner-operated offline signing. Never import this module in a client or CI job."""
import argparse
import getpass
import hashlib
import json
import os
from pathlib import Path
import re
import time
from cryptography.hazmat.primitives import serialization as fmt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import update_client as trust
from release_layout import MANIFEST, archive, payload_manifest, bridge


def encode(record):
    return (json.dumps(record, sort_keys=True, indent=2, ensure_ascii=True) + "\n").encode()


def emit(path, data):
    with path.open("xb") as output:
        output.write(data)


def keysafe(path):
    if path.is_symlink() or path.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
        raise ValueError("Use offline key storage outside source and distribution trees.")


def private(path):
    keysafe(path)
    if os.name == "posix" and path.stat().st_mode & 0o077:
        raise ValueError("Owner-only key permissions required.")
    key = fmt.load_pem_private_key(path.read_bytes(), password=getpass.getpass("Key passphrase: ").encode())
    if not isinstance(key, Ed25519PrivateKey):
        raise ValueError("Ed25519 required.")
    return key


def store(key, path):
    keysafe(path)
    password = getpass.getpass("New key passphrase: ")
    if len(password) < 16 or password != getpass.getpass("Repeat passphrase: "):
        raise ValueError("Use a matching passphrase of at least 16 characters.")
    ciphertext = key.private_bytes(fmt.Encoding.PEM, fmt.PrivateFormat.PKCS8,
                                   fmt.BestAvailableEncryption(password.encode()))
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL |
                           getattr(os, "O_BINARY", 0), 0o600), "wb") as out:
        out.write(ciphertext)
    print("Public Ed25519", key.public_key().public_bytes_raw().hex())


def signer(key, platform, certificate=None):
    if certificate is None and key.public_key().public_bytes_raw() != trust.PUBLIC_KEY:
        raise ValueError("Wrong signing root.")
    def sign(record):
        body = dict(record)
        if certificate is not None:
            body["delegation"] = certificate
        elif body.get("type") not in (None, "release-key-v1"):
            raise ValueError("Use a delegated key for release metadata.")
        body["signature"] = key.sign(trust.manifest_bytes(body)).hex()
        trust.verify_manifest(dict(body))
        if (body["project"] != trust.PROJECT or body["version"] != list(trust.VERSION)
                or body["platform"] != platform):
            raise ValueError("Mismatched package.")
        return encode(body)
    return sign


def private_path(name):
    """Reject operator material in any staging subdirectory before signing."""
    for raw in name.split("/"):
        part = raw.casefold()
        if (part in {".git", ".hg", ".svn", ".ssh", ".gnupg", ".aws", ".config",
                     "__pycache__", ".env", ".netrc", "_netrc", "id_ed25519",
                     "id_ecdsa", "id_rsa", "id_dsa", "known_hosts", "authorized_keys"}
                or part.startswith((".env.", "id_ed25519_", "id_rsa_"))
                or part.endswith((".pem", ".key", ".pfx", ".p12", ".ppk", ".ed25519",
                                  ".age", ".dpapi", ".env", ".kdbx", ".jks", ".keystore",
                                  ".log", ".bak", ".pdb", ".pyc", ".dmp", ".old", "~"))):
            return True
    return False


def prepared(root, platform, signed=False):
    files = {}
    seen = set()
    for file in sorted(root.rglob("*")):
        name = file.relative_to(root).as_posix()
        if file.is_symlink() or name.casefold() in seen or trust.checked(root, name) != file:
            raise ValueError("Invalid staging path " + name)
        seen.add(name.casefold())
        if file.is_dir():
            continue
        if (not file.is_file() or name in ("runtime/transaction.json", "runtime/update-state.json",
            "runtime/launcher-update.lock", "docs/client-files.json") or
            private_path(name) or (not signed and name == MANIFEST)):
            raise ValueError("Unexpected release content " + name)
        files[name] = (file.read_bytes(), file.stat().st_mode)
    if not all(n in files for n in trust.entrypoints()):
        raise ValueError("Missing client entrypoint.")
    if signed:
        manifest = trust.read_manifest(root, trust.VERSION)
        if manifest != {n: hashlib.sha256(blob).hexdigest() for n,(blob,_) in files.items()}:
            raise ValueError("Staging differs from signed manifest.")
    return files


def run():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("action", choices=("generate", "seal-existing", "delegate", "manifest",
                                      "transition", "metadata", "verify"))
    ap.add_argument("--key", type=Path)
    ap.add_argument("--output", type=Path)
    ap.add_argument("--root", type=Path)
    ap.add_argument("--platform", choices=("Windows", "Linux"))
    ap.add_argument("--certificate", type=Path)
    ap.add_argument("--public")
    ap.add_argument("--package", type=Path)
    ap.add_argument("--role", choices=("Client", "Dedicated", "Portable"), default="Client")
    args = ap.parse_args()
    if args.action in ("generate", "seal-existing"):
        if args.action == "generate":
            key = Ed25519PrivateKey.generate()
        else:
            keysafe(args.key)
            key = Ed25519PrivateKey.from_private_bytes(args.key.read_bytes())
            if key.public_key().public_bytes_raw() != trust.PUBLIC_KEY:
                raise ValueError("Mismatched legacy owner key.")
        store(key, args.output)
        return
    if not args.platform:
        ap.error("Select the target platform.")
    trust.WINDOWS = args.platform == "Windows"
    identity = dict(project=trust.PROJECT, repo=trust.REPO, platform=args.platform,
                    version=list(trust.VERSION))
    root = args.root.resolve(strict=True) if args.root else None
    if root and args.key and args.key.resolve().is_relative_to(root):
        raise ValueError("Never place a key in staging.")
    if args.action == "delegate":
        if not re.fullmatch("[0-9a-f]{64}", args.public or ""):
            ap.error("Provide the public key of the release signer.")
        sign = signer(private(args.key), args.platform)
        emit(args.output, sign(dict(identity, type="release-key-v1", key=args.public)))
        return
    if args.action == "transition":
        if args.certificate:
            ap.error("Legacy transition requires the offline owner root.")
        old = bridge(prepared(root, args.platform, True), trust.PROJECT, args.platform,
                     trust.VERSION, signer(private(args.key), args.platform))
        if not trust.WINDOWS and not trust.OVA:
            old = {"OverQuake/app/" + n: row for n,row in old.items()}
            for name in ("README.md", "install.sh"):
                old["OverQuake/" + name] = (root.parent.joinpath(name).read_bytes(), 0o755 if name.endswith(".sh") else 0o644)
        with args.output.open("xb") as stream:
            archive(old, stream, trust.WINDOWS)
        return
    if args.action == "manifest":
        if not args.certificate:
            ap.error("Use a delegated key.")
        files = prepared(root, args.platform)
        sign = signer(private(args.key), args.platform, json.loads(args.certificate.read_bytes()))
        record = payload_manifest(files, trust.PROJECT, args.platform, trust.VERSION)
        emit(root / MANIFEST, sign(record))
        return
    package = args.package
    suffix = ".zip" if trust.WINDOWS else ".tar.gz"
    version = ".".join(map(str,trust.VERSION))
    name = f"{trust.PROJECT}-v{version}-{args.platform}-x64-{args.role}{suffix}"
    if package.name != name or package.is_symlink() or not 0 < package.stat().st_size <= trust.MAX_BYTES:
        raise ValueError("Wrong or oversized release artifact.")
    record = dict(identity, name=name, size=package.stat().st_size, sha256=trust.sha(package),
                  type="client-release-v2" if args.role == "Client" else "archive-release-v2")
    if root and args.role != "Dedicated":
        prepared(root, args.platform, True)
        record["manifest"] = trust.sha(root / MANIFEST)
    elif args.role == "Client":
        ap.error("Client metadata requires a verified signed installation tree.")
    target = package.with_name(package.name + ".release.json")
    if args.action == "verify":
        actual = json.loads(target.read_bytes())
        trust.verify_manifest(actual)
        now = int(time.time())
        if not (actual["issued"] <= now < actual["expires"] <= actual["issued"]+90*86400):
            raise ValueError("Expired or future metadata.")
        if any(actual.get(k) != v for k,v in record.items()):
            raise ValueError("Artifact does not match signed release.")
        print("Verified", package.name)
    else:
        sign = signer(private(args.key), args.platform, json.loads(args.certificate.read_bytes()))
        t = int(time.time())
        emit(target, sign(dict(record, issued=t, expires=t + 90*86400)))


if __name__ == "__main__":
    run()

