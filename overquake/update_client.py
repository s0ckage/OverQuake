# SPDX-License-Identifier: GPL-2.0-or-later
"""Public release checks and user-approved, reversible client updates."""
import argparse
import base64
import contextlib
import ctypes
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import ntpath
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
import threading
import urllib.error
import urllib.request
import zipfile

PROJECT = "OverQuake"
VERSION = (1, 1, 6)
OVA = PROJECT == "OpenVampArena"
WINDOWS = os.name == "nt"
ROOT = Path(__file__).resolve().parents[1]
REPO = "s0ckage/" + PROJECT
MANIFEST = "runtime/client-files.json"
MAX_BYTES = 4 * 1024**3
CHUNK = 512 * 1024


# Trust anchor for this product. Never retrieve a replacement key from a release.
PUBLIC_KEY = bytes.fromhex("535488f32bbb66821af57753dd04a68d338cef277aa19725070810f7f62cfd3d")


def manifest_bytes(info):
    return b"client-manifest-v1\n" + json.dumps(
        info, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def verify_manifest(info):
    key = PUBLIC_KEY
    if "delegation" in info:
        # The owner may authorize a distinct signing key for a single build.
        cert = dict(info["delegation"])
        verify_ed25519(cert, PUBLIC_KEY)
        if (cert.get("type") != "release-key-v1" or cert["project"] != PROJECT or
                cert["repo"] != REPO or cert["platform"] != info["platform"] or
                cert["version"] != info["version"] or
                not re.fullmatch("[a-f0-9]{64}", cert["key"])):
            raise ValueError("Invalid signing authority.")
        key = bytes.fromhex(cert["key"])
    verify_ed25519(info, key)


def verify_ed25519(info, public_key):
    """Verify with OpenSSL EVP, using the same library as the isolated Python runtime."""
    signature = info.pop("signature", "")
    if not isinstance(signature, str) or not re.fullmatch(r"[a-f0-9]{128}", signature):
        raise ValueError("Missing release signature.")
    import _ssl
    library = Path(_ssl.__file__)
    if os.name == "nt":
        library = library.with_name("libcrypto-3.dll")
        if not library.is_file():
            library = library.with_name("libcrypto-3-x64.dll")
    lib = ctypes.CDLL(str(library))
    ptr, size, integer = ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int

    def function(name, result, *args):
        fn = getattr(lib, name)
        fn.restype, fn.argtypes = result, args
        return fn

    nid = function("OBJ_txt2nid", integer, ctypes.c_char_p)(b"ED25519")
    new_key = function("EVP_PKEY_new_raw_public_key", ptr, integer, ptr, ptr, size)
    release_key = function("EVP_PKEY_free", None, ptr)
    new_ctx = function("EVP_MD_CTX_new", ptr)
    release_ctx = function("EVP_MD_CTX_free", None, ptr)
    init = function("EVP_DigestVerifyInit", integer, ptr, ptr, ptr, ptr, ptr)
    verify = function("EVP_DigestVerify", integer, ptr, ptr, size, ptr, size)
    message = manifest_bytes(info)
    key = new_key(nid, None, public_key, len(public_key))
    ctx = new_ctx()
    try:
        if (not key or not ctx or init(ctx, None, None, None, key) != 1 or
                verify(ctx, bytes.fromhex(signature), 64, message, len(message)) != 1):
            raise ValueError("Release signature verification failed.")
    finally:
        release_ctx(ctx)
        release_key(key)


class GitHubRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        from urllib.parse import urlsplit
        target = urlsplit(newurl)
        if (target.scheme != "https" or target.username is not None or target.port not in (None, 443)
                or target.hostname not in {"api.github.com", "github.com",
                   "release-assets.githubusercontent.com", "objects.githubusercontent.com"}):
            raise ValueError("Unexpected GitHub redirect.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


UPDATE_LANG = 'en'
UPDATE_TEXT = {
    "Local test build. Updates require a signed release.": ["Lokale Testversion. Updates benötigen eine signierte Version.", "Version de test locale. Les mises à jour nécessitent une version signée.", "Versione di prova locale. Gli aggiornamenti richiedono una versione firmata.", "Versión de prueba local. Las actualizaciones requieren una versión firmada."],
    "This client is up to date.": ["Der Client ist aktuell.", "Le client est à jour.", "Il client è aggiornato.", "El cliente está actualizado."],
    "No stable client release is available.": ["Es ist keine stabile Version verfügbar.", "Aucune version stable disponible.", "Nessuna versione stabile disponibile.", "No hay una versión estable disponible."],
    "An update check is already running.": ["Es wird bereits nach Updates gesucht.", "Une recherche de mises à jour est en cours.", "Ricerca aggiornamenti già in corso.", "Ya se están buscando actualizaciones."],
    "Update verified. Exit the launcher and any running game to finish.": ["Update geprüft. Zum Abschließen Launcher und Spiel beenden.", "Mise à jour vérifiée. Fermez le lanceur et le jeu pour terminer.", "Aggiornamento verificato. Chiudi il launcher e il gioco per terminare.", "Actualización verificada. Cierra el lanzador y el juego para terminar."],
    "Update unavailable.": ["Update nicht verfügbar.", "Mise à jour indisponible.", "Aggiornamento non disponibile.", "Actualización no disponible."],
    "The public update channel is unavailable. Please try again later.": ["Der Updatekanal ist nicht erreichbar. Bitte später erneut versuchen.", "Le canal de mise à jour est inaccessible. Réessayez plus tard.", "Canale di aggiornamento non disponibile. Riprova più tardi.", "Canal de actualización no disponible. Inténtalo más tarde."],
    "Checking signed update...": ["Prüfe signiertes Update…", "Vérification de la mise à jour signée…", "Verifica aggiornamento firmato…", "Verificando la actualización firmada…"],
    "Checking SHA-256...": ["Prüfe SHA-256…", "Vérification de SHA-256…", "Verifica SHA-256…", "Verificando SHA-256…"],
    "Unpacking and verifying files...": ["Entpacke und prüfe Dateien…", "Extraction et vérification des fichiers…", "Estrazione e verifica dei file…", "Extrayendo y verificando archivos…"],
    "Restarting launcher...": ["Starte Launcher neu…", "Redémarrage du lanceur…", "Riavvio del launcher…", "Reiniciando el lanzador…"],
    "Installing update...": ["Installiere Update…", "Installation de la mise à jour…", "Installazione aggiornamento…", "Instalando actualización…"],
    "Download": ["Download", "Téléchargement", "Download", "Descarga"],
    "Update": ["Aktualisieren", "Mettre à jour", "Aggiorna", "Actualizar"],
    "Later": ["Später", "Plus tard", "Più tardi", "Más tarde"],
    "New version": ["Neue Version", "Nouvelle version", "Nuova versione", "Nueva versión"],
    "Download, verify and install it now? The launcher will restart. Your profiles and local game data will be kept.": ["Jetzt herunterladen, prüfen und installieren? Der Launcher startet neu. Profile und lokale Spieldaten bleiben erhalten.", "Télécharger, vérifier et installer maintenant ? Le lanceur redémarrera. Les profils et les données locales seront conservés.", "Scaricare, verificare e installare ora? Il launcher si riavvierà. I profili e i dati locali verranno conservati.", "¿Descargar, verificar e instalar ahora? Se reiniciará el lanzador. Se conservarán los perfiles y los datos locales."],
    "Choose No to update later using Update client.": ["Mit Nein kannst du später über die Update-Schaltfläche aktualisieren.", "Choisissez Non pour mettre à jour plus tard depuis le lanceur.", "Scegli No per aggiornare più tardi dal launcher.", "Elige No para actualizar más tarde desde el lanzador."],
    "Insufficient space for a safe update.": ["Zu wenig Speicherplatz für ein sicheres Update.", "Espace insuffisant pour une mise à jour sûre.", "Spazio insufficiente per un aggiornamento sicuro.", "Espacio insuficiente para una actualización segura."],
    "Local file changed. Back it up before updating.": ["Lokale Datei geändert. Vor dem Update sichern.", "Fichier local modifié. Sauvegardez-le avant la mise à jour.", "File locale modificato. Salvalo prima dell'aggiornamento.", "Archivo local modificado. Haz una copia antes de actualizar."],
    "Please exit the game and try the update again.": ["Bitte das Spiel beenden und das Update erneut starten.", "Quittez le jeu et relancez la mise à jour.", "Chiudi il gioco e riprova l'aggiornamento.", "Cierra el juego y vuelve a intentar la actualización."],
    "Launcher still in use. No files were changed.": ["Launcher noch in Gebrauch. Es wurden keine Dateien geändert.", "Lanceur encore utilisé. Aucun fichier n'a été modifié.", "Launcher ancora in uso. Nessun file è stato modificato.", "Lanzador aún en uso. No se ha modificado ningún archivo."],
    "Previous update requires recovery.": ["Das vorherige Update muss wiederhergestellt werden.", "La mise à jour précédente doit être restaurée.", "L'aggiornamento precedente richiede un ripristino.", "La actualización anterior requiere una recuperación."],
    "Restore interrupted. Previous files are in": ["Wiederherstellung unterbrochen. Die bisherigen Dateien liegen in", "Restauration interrompue. Les anciens fichiers se trouvent dans", "Ripristino interrotto. I file precedenti si trovano in", "Restauración interrumpida. Los archivos anteriores están en"],
}

def update_label(text):
    if UPDATE_LANG=='en' or text not in UPDATE_TEXT:
        return text
    return UPDATE_TEXT[text][('de','fr','it','es').index(UPDATE_LANG)]

def message(text, ask=False):
    text = '\n'.join(update_label(line) for line in text.split('\n'))
    if WINDOWS:
        flags = 0x24 | 0x100 if ask else 0x40
        return ctypes.windll.user32.MessageBoxW(None, text, PROJECT, flags) == 6
    if shutil.which("zenity"):
        cmd = ["zenity", "--question" if ask else "--info", "--no-markup",
               "--text", text, "--title", PROJECT]
        if ask:
            cmd += ["--default-cancel", "--ok-label="+update_label("Update"), "--cancel-label="+update_label("Later")]
        return subprocess.run(cmd).returncode == 0
    print(text, flush=True)
    return bool(ask and sys.stdin.isatty() and input("Update now? [y/N] ").lower() == "y")



class Progress:
    def __init__(self):
        self.state = None

    def update(self, value, en, de):
        self.state = value, update_label(en)

    def __enter__(self):
        import threading
        self.stop = threading.Event()
        self.update(1, "Checking signed update...", "Update wird geprüft...")
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def __exit__(self, *exc):
        self.stop.set()
        self.thread.join(2)
        self.state = None

    def run(self):
        import subprocess
        import shutil
        try:
            if WINDOWS:
                self.window()
                return
            proc = None
            if shutil.which("zenity") and (os.getenv("DISPLAY") or os.getenv("WAYLAND_DISPLAY")):
                proc = subprocess.Popen(["zenity","--progress","--no-cancel","--auto-close",
                                         "--width=420","--title",PROJECT], stdin=subprocess.PIPE,text=True)
            last = None
            try:
                while not self.stop.is_set():
                    current = self.state
                    if last != current:
                        value, label = current
                        if proc:
                            print(f"# {label}\n{value}", file=proc.stdin, flush=True)
                        elif sys.stderr:
                            print(f"\r{value:3}% {label:<54}", end="", file=sys.stderr, flush=True)
                        last = current
                    self.stop.wait(.1)
            finally:
                if proc:
                    proc.stdin.close()
                    proc.wait(timeout=2)
        except (OSError, ValueError, subprocess.TimeoutExpired):
            pass  # Display errors must never interrupt a transaction.

    def window(self):
        import ctypes as c
        from ctypes import wintypes as w
        u = c.WinDLL("user32")
        c.WinDLL("comctl32").InitCommonControls()
        create = u.CreateWindowExW
        create.restype = w.HWND
        create.argtypes = [w.DWORD,w.LPCWSTR,w.LPCWSTR,w.DWORD]+[c.c_int]*4+[w.HWND,w.HMENU,w.HINSTANCE,c.c_void_p]
        # A top-level STATIC draws its caption again inside the client area.
        # Use a native dialog, with exactly one status line and one progress bar.
        style = 0x82C00000  # WS_POPUP | WS_CAPTION | WS_CLIPCHILDREN
        dpi = getattr(u, "GetDpiForSystem", lambda: 96)() or 96
        def px(n):
            return (n*dpi + 48)//96
        bounds = w.RECT(0, 0, px(440), px(84))
        u.AdjustWindowRect(c.byref(bounds), style, False)
        width, height = bounds.right-bounds.left, bounds.bottom-bounds.top
        win = create(0,"#32770",PROJECT+" Update",style,
                     (u.GetSystemMetrics(0)-width)//2,(u.GetSystemMetrics(1)-height)//2,
                     width,height,None,None,None,None)
        if not win:
            return
        font = None
        try:
            # SS_CENTER | SS_CENTERIMAGE | SS_NOPREFIX
            label = create(0,"STATIC","",0x50000281,px(12),px(6),px(416),px(32),win,None,None,None)
            bar = create(0,"msctls_progress32","",0x50000000,px(18),px(44),px(404),px(20),win,None,None,None)
            if not label or not bar:
                return
            gdi = c.WinDLL("gdi32")
            gdi.CreateFontW.restype = w.HANDLE
            font = gdi.CreateFontW(-px(15),0,0,0,400,0,0,0,1,0,0,5,0,"Segoe UI")
            if font:
                u.SendMessageW(w.HWND(label),0x30,w.WPARAM(font),0)
            u.SetWindowTextW(w.HWND(label), self.state[1])
            u.ShowWindow(w.HWND(win),4)
            msg = w.MSG()
            last = None
            while not self.stop.is_set():
                current = self.state
                if current != last:
                    value, text = current
                    u.SetWindowTextW(w.HWND(label), text)
                    u.SendMessageW(w.HWND(bar),0x402,value,0)
                    last = current
                while u.PeekMessageW(c.byref(msg),None,0,0,1):
                    u.TranslateMessage(c.byref(msg))
                    u.DispatchMessageW(c.byref(msg))
                self.stop.wait(.06)
        finally:
            u.DestroyWindow(w.HWND(win))
            if font:
                gdi.DeleteObject(w.HANDLE(font))


progress = Progress()


def newest(releases):
    suffix = "-Windows-x64-Update.zip" if WINDOWS else "-Linux-x64-Update.tar.gz"
    pattern = re.compile(re.escape(PROJECT) + r"-v([0-9]+(?:\.[0-9]+){1,3})" + re.escape(suffix).replace(r"\-Update",r"(?:-Update)?"))
    choices = []
    for release in releases:
        if release.get("draft") or release.get("prerelease"):
            continue
        for asset in release.get("assets", []):
            match = pattern.fullmatch(asset.get("name", ""))
            if not match or asset.get("state") != "uploaded":
                continue
            version = match[1]
            if release.get("tag_name") not in ("v"+version, version):
                continue
            # Reject oversized components before conversion or ranking.
            # One malformed release must not mask another valid update.
            parts = version.split(".")
            if any(len(component) > 6 for component in parts):
                continue
            choices.append((tuple(map(int, parts)), asset))
    return max(choices, key=lambda item: item[0], default=((), None))


def request(route, output, limit, binary=False, private=False):
    if route in ("/policy/Windows.json", "/policy/Linux.json"):
        route = "repos/" + REPO + "/contents/updates/" + route.rsplit("/",1)[1]
        accept = "application/vnd.github.raw+json"
    else:
        route = "repos/" + REPO + "/releases" + route
        accept = "application/octet-stream" if binary else "application/vnd.github+json"
    if private:
        raise ValueError("Only the public release channel is supported.")
    req = urllib.request.Request("https://api.github.com/"+route,
                                 headers={"Accept": accept, "User-Agent": PROJECT+"-launcher"})
    with urllib.request.build_opener(GitHubRedirect()).open(req, timeout=60 if binary else 10) as stream:
        if not stream.geturl().startswith("https://"):
            raise ValueError("Update requires HTTPS.")
        while block := stream.read(CHUNK):
            if output.tell() + len(block) > limit:
                raise ValueError("Unexpected response size.")
            output.write(block)
            if binary and progress.state and getattr(output, "name", None) and not isinstance(output.name, int):
                done = output.tell()
                label = update_label("Download")+f" {done*100//limit}%   {done/1048576:.1f} / {limit/1048576:.1f} MiB"
                progress.update(4+done*70//limit, label, label)


SUMS = "SHA256SUMS.txt"
SUMS_LIMIT = 32768


def release_records(data):
    """Pair standard checksum lines with signed, byte-exact approval records."""
    if not data or len(data) > SUMS_LIMIT:
        raise ValueError("Invalid checksum list size.")
    records = {}
    lines = data.splitlines()
    if not lines or len(lines) % 2:
        raise ValueError("Incomplete checksum list.")
    for line, note in zip(lines[::2], lines[1::2]):
        match = re.fullmatch(rb"([0-9a-f]{64})  ([A-Za-z0-9_.-]+)", line)
        if not match or not note.startswith(b"# signature-v2 "):
            raise ValueError("Malformed checksum list.")
        digest, name = (v.decode("ascii") for v in match.groups())
        raw = base64.b64decode(note[len(b"# signature-v2 "):], validate=True)
        info = json.loads(raw)
        if (not isinstance(info, dict) or name in records or info.get("name") != name or
                info.get("sha256") != digest or info.get("project") != PROJECT or info.get("repo") != REPO):
            raise ValueError("Conflicting checksum or release identity.")
        # Consumers still verify the signed record and their own approval policy.
        records[name] = raw
    return records


def release_record(data, name):
    raw = release_records(data).get(name)
    if raw is None:
        raise ValueError("Missing archive signature.")
    return raw


def lookup(startup):
    with tempfile.TemporaryFile() as output:
        private = False
        route = "?per_page=50"
        try:
            request(route, output, 8*1024**2)
        except urllib.error.HTTPError as exc:
            if exc.code != 404:
                raise
            # A private repository has no anonymous release feed. Do not
            # treat that response as a successful check, or request a token.
            raise ValueError("The public update channel is unavailable. Please try again later.") from None
        output.seek(0)
        releases = json.load(output)
        version, asset = newest(releases)
        if asset and version_tuple(version) > version_tuple(VERSION):
            release, = (row for row in releases if asset in row.get("assets", []))
            if release.get("immutable") is not True:
                raise ValueError("Update release is not immutable.")
            index, = (x for x in release["assets"] if x.get("name") == SUMS
                      and x.get("state") == "uploaded" and 0 < x.get("size", 0) <= SUMS_LIMIT)
            asset = dict(asset, _release=index)
        return version, asset, private


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(CHUNK), b""):
            h.update(block)
    return h.hexdigest()


def download(asset, file, private):
    expected = asset.get("digest") or ""
    size = asset["size"]
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", expected) or not 0 < size <= MAX_BYTES:
        raise ValueError("Release has no valid size or SHA-256 digest.")
    with file.open("xb") as stream:
        request("/assets/"+str(int(asset["id"])), stream, size, binary=True, private=private)
    if progress.state:
        progress.update(75,"Checking SHA-256...", "Prüfe SHA-256...")
    if file.stat().st_size != size or "sha256:"+sha(file) != expected:
        raise ValueError("Download failed integrity verification.")


def entrypoints():
    if OVA:
        return ("OpenVampArena.exe" if WINDOWS else "play.sh",
                "bin/openvamparena.x64"+(".exe" if WINDOWS else ""), "runtime/update_client.py",
                "baseoa/ova00.pk3", "openvamparena/ova11.pk3", "openvamparena/ova10.pk3")
    base = "engines/quakezero/" if WINDOWS else ""
    return ("OverQuake.exe" if WINDOWS else "overquake",
            base+"quakezero.x86_64"+(".exe" if WINDOWS else ""), "runtime/update_client.py",
            base+"baseqz/qzbin.pk3", base+"baseqz/pak01.pk3")


def reserved_component(name):
    # Test Windows package paths even when the verifier runs on Linux.
    if hasattr(ntpath, "isreserved"):
        return ntpath.isreserved(name)
    return PureWindowsPath(name).is_reserved()


def checked(root, name):
    parts = name.split("/")
    if (not name or len(name)>768 or any(c in name for c in ("\\",":","\x00")) or
            any(p in ("",".","..") or p.rstrip(" .") != p or reserved_component(p)
                or p.lower() in ("profiles","userdata","demos","screenshots","videos",
                                 "autoexec.cfg","qzconfig.cfg","ova-profile.cfg","pak00.pk3")
                for p in parts) or parts[0].startswith(".")):
        raise ValueError("Invalid or protected update path.")
    path = root
    for part in parts:
        path = path / part
        if path.is_symlink() or (path.exists() and getattr(path.lstat(),"st_file_attributes",0) & 1024):
            raise ValueError("Linked update path.")
    if not path.resolve().is_relative_to(root.resolve()):
        raise ValueError("Invalid update path.")
    return path


def extract(archive, stage, version):
    stage.mkdir()
    seen = set()
    total = 0
    def add(name, length, mode, stream):
        nonlocal total
        if not WINDOWS and not OVA:
            if name in ("OverQuake/README.md", "OverQuake/install.sh"):
                return
            if not name.startswith("OverQuake/app/"):
                raise ValueError("Unexpected Linux client layout.")
            name = name[len("OverQuake/app/"):]
        path = checked(stage, name)
        total += length
        if name.casefold() in seen or length < 0 or total > MAX_BYTES or len(seen) >= 20000:
            raise ValueError("Duplicate or oversized update payload.")
        seen.add(name.casefold())
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as out:
            shutil.copyfileobj(stream, out, CHUNK)
        if path.stat().st_size != length:
            raise ValueError("Incomplete update entry.")
        if not WINDOWS:
            path.chmod(0o755 if mode & 0o111 else 0o644)

    if WINDOWS:
        with zipfile.ZipFile(archive) as package:
            for item in package.infolist():
                if item.is_dir():
                    continue
                if stat.S_IFMT(item.external_attr >> 16) not in (0,stat.S_IFREG):
                    raise ValueError("Unsupported archive entry.")
                with package.open(item) as stream:
                    add(item.filename, item.file_size, 0, stream)
    else:
        with tarfile.open(archive, "r|gz", bufsize=CHUNK) as package:
            for item in package:
                if item.isdir():
                    continue
                if not item.isfile():
                    raise ValueError("Unsupported archive entry.")
                with package.extractfile(item) as stream:
                    add(item.name, item.size, item.mode, stream)
    files = read_manifest(stage, version)
    if {p.casefold() for p in files} != seen or len(seen) != len(files):
        raise ValueError("Update manifest does not match the package.")
    for name, digest in files.items():
        if sha(checked(stage,name)) != digest:
            raise ValueError("Incorrect package contents.")
    return files


def read_manifest(root, version):
    manifest = checked(root, MANIFEST)
    if manifest.stat().st_size > 8*1024**2:
        raise ValueError("Oversized update manifest.")
    info = json.loads(manifest.read_bytes())
    verify_manifest(info)
    if (info["project"] != PROJECT or tuple(info["version"]) != version
            or info["platform"] != ("Windows" if WINDOWS else "Linux")):
        raise ValueError("Wrong product, platform or version.")
    files = info["files"]
    if (any(n.casefold() in {MANIFEST, "runtime/update-policy.json", "runtime/update-state.json",
                            "runtime/transaction.json", "runtime/launcher-update.lock"} for n in files)
            or not all(name in files for name in entrypoints())):
        raise ValueError("Incomplete client package.")
    for name, digest in files.items():
        checked(root, name)
        if not re.fullmatch(r"[a-f0-9]{64}", digest):
            raise ValueError("Invalid file manifest.")
    files[MANIFEST] = sha(manifest)
    return files


def changes(root, old, new, *, preflight=False):
    plan = []
    for name in sorted(old.keys() | new.keys(), key=lambda k: (k == MANIFEST,k)):
        dst = checked(root, name)
        # Equal manifest entries alone do not verify the installed bytes.
        # Hash these once, after the launcher has released its files.
        if old.get(name) == new.get(name) and dst.is_file():
            if not preflight and sha(dst) != new[name]:
                raise ValueError("Local file changed. Back it up before updating.\n"+name)
            continue
        present = dst.exists()
        if present and (not dst.is_file() or name not in old or sha(dst) != old[name]):
            if name not in new:  # A modified old file belongs to the user.
                continue
            raise ValueError("Local file changed. Back it up before updating.\n"+name)
        if present or name in new:
            plan.append((name, present))
    return plan


def version_tuple(value):
    if (not isinstance(value, (tuple, list)) or not 2 <= len(value) <= 4 or
            any(type(x) is not int or not 0 <= x < 1000000 for x in value)):
        raise ValueError("Invalid update version.")
    return tuple(value) + (0,) * (4-len(value))


def signed_index(data, version, asset):
    """Verify the owner-approved release before downloading or extracting the archive."""
    info = json.loads(data)
    verify_manifest(info)
    now = int(time.time())
    issued, expires = info["issued"], info["expires"]
    if (info.get("type") != "client-release-v2" or info.get("repo") != REPO or
            info.get("project") != PROJECT or info.get("platform") != ("Windows" if WINDOWS else "Linux") or
            tuple(info["version"]) != version or version_tuple(version) <= version_tuple(VERSION) or
            type(issued) is not int or type(expires) is not int or
            not issued <= now < expires <= issued + 90 * 86400 or
            not re.fullmatch(r"[0-9a-f]{64}", info["sha256"]) or
            asset["name"] != info["name"] or asset["size"] != info["size"] or
            asset.get("digest") != "sha256:" + info["sha256"] or
            not re.fullmatch(r"[0-9a-f]{64}", info["manifest"])):
        raise ValueError("Expired, inconsistent or unsupported update metadata.")
    return info


def check_policy(root, info, signed_bytes):
    """Require fresh owner approval of the exact signed release record, independently of the leaf."""
    platform = "Windows" if WINDOWS else "Linux"
    with tempfile.TemporaryFile() as stream:
        request("/policy/"+platform+".json",stream,65536,binary=True)
        stream.seek(0)
        raw = stream.read(65537)
    if len(raw) > 65536:
        raise ValueError("Oversized update policy.")
    status = json.loads(raw)
    verify_ed25519(status, PUBLIC_KEY)
    now = int(time.time())
    epoch, issued, expires = status["sequence"], status["issued"], status["expires"]
    revoked = status["revoked"]
    if (status.get("type") != "release-policy-v1" or status["repo"] != REPO or
            status["project"] != PROJECT or status["platform"] != platform or
            type(epoch) is not int or epoch <= 0 or type(issued) is not int or
            type(expires) is not int or not issued <= now < expires <= issued + 30*86400 or
            not isinstance(revoked, list) or len(set(revoked)) != len(revoked) or
            any(not re.fullmatch("[a-f0-9]{64}", k) for k in revoked)):
        raise ValueError("Invalid or stale owner policy.")
    mark = checked(root, "runtime/update-policy.json")
    if mark.exists():
        if mark.stat().st_size > 65536:
            raise ValueError("Invalid approval record.")
        previous = json.loads(mark.read_bytes())
        verify_ed25519(previous, PUBLIC_KEY)
        if (any(status[k] != previous[k] for k in ("type","repo","project","platform")) or
                previous["sequence"] > epoch or previous["issued"] > issued or
                not set(previous["revoked"]).issubset(revoked) or
                previous["sequence"] == epoch and previous != status):
            raise ValueError("Rollback of owner policy.")
    # Remember new revocations even when this candidate must be rejected.
    atomic_write(mark, raw)
    leaf = info.get("delegation", {}).get("key")
    if (not leaf or leaf in revoked or leaf != status["key"] or
            status["version"] != info["version"] or
            status["release"] != hashlib.sha256(signed_bytes).hexdigest()):
        raise ValueError("No current owner approval for this signing key and package.")
    return expires


def authorize(root, version, asset, private):
    if version_tuple(version) <= version_tuple(VERSION):
        raise ValueError("Refusing to install an older release.")
    release = asset.get("_release")
    if not release:
        raise ValueError("Missing signed release metadata.")
    with tempfile.TemporaryFile() as stream:
        request("/assets/" + str(int(release["id"])), stream, SUMS_LIMIT, binary=True, private=private)
        stream.seek(0)
        checksums = stream.read(SUMS_LIMIT + 1)
    if (release["name"] != SUMS or len(checksums) != release["size"] or
            release.get("digest") != "sha256:" + hashlib.sha256(checksums).hexdigest()):
        raise ValueError("Checksum file does not match release.")
    data = release_record(checksums, asset["name"])
    info = signed_index(data, version, asset)
    info["policy_expires"] = check_policy(root, info, data)
    mark = checked(root, "runtime/update-state.json")
    if mark.is_file():
        if mark.stat().st_size > 32768:
            raise ValueError("Invalid update state.")
        last = json.loads(mark.read_bytes())
        verify_manifest(last)
        if (last["project"] != PROJECT or last["platform"] != info["platform"] or
                last["repo"] != REPO or last["type"] != info["type"] or
                version_tuple(last["version"]) > version_tuple(version) or
                (version_tuple(last["version"]) == version_tuple(version) and
                 (last["sha256"] != info["sha256"] or last["issued"] > info["issued"]))):
            raise ValueError("Stale or conflicting release.")
    atomic_write(mark, data)
    return info


def atomic_write(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        tmp = Path(stream.name)
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    try:
        os.replace(tmp, path)
        sync_dir(path.parent)
    finally:
        tmp.unlink(missing_ok=True)


def sync_dir(path):
    if not WINDOWS and os.name != "nt":
        fd = os.open(path, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def recover(root):
    """Roll back a terminated transaction. Never act on arbitrary journal paths."""
    marker = checked(root, "runtime/transaction.json")
    if not marker.is_file():
        return
    if marker.stat().st_size > 1024:
        raise ValueError("Invalid update recovery record.")
    leaf = json.loads(marker.read_bytes())["directory"]
    if not re.fullmatch(r"\.client-update-[a-z0-9_]{8}", leaf):
        raise ValueError("Invalid update recovery directory.")
    work = root / leaf
    if work.is_symlink() or work.resolve().parent != root.resolve() or work.resolve() != work.absolute():
        raise ValueError("Unexpected recovery directory.")
    old, new = [], []
    for label, values in (("original", old), ("incoming", new)):
        path = checked(work, label)
        if path.stat().st_size > 8*1024**2:
            raise ValueError("Invalid recovery manifest.")
        info = json.loads(path.read_bytes())
        verify_manifest(info)
        if (info["project"] != PROJECT or info["platform"] != ("Windows" if WINDOWS else "Linux") or
                MANIFEST in info["files"]):
            raise ValueError("Incorrect recovery manifest.")
        values.extend((version_tuple(info["version"]), {**info["files"], MANIFEST: sha(path)}))
    if not old[0] < new[0] or version_tuple(VERSION) not in (old[0], new[0]):
        raise ValueError("Unexpected recovery versions.")
    # A backup is created before an atomic replacement. An absent backup
    # therefore means the old file is already present, or never existed.
    prior, incoming = old[1], new[1]
    for name in sorted(prior.keys() | incoming.keys(), key=lambda n: (n == MANIFEST, n)):
        dst = checked(root, name)
        saved = checked(work, "backup/" + name)
        if saved.is_file():
            if name not in prior or sha(saved) != prior[name]:
                raise ValueError("Damaged rollback copy.")
            if dst.is_file() and sha(dst) == prior[name]:
                continue
            if dst.exists() and (not dst.is_file() or sha(dst) != incoming.get(name)):
                raise ValueError("File changed during recovery.\n"+name)
            os.replace(saved, dst)
            sync_dir(dst.parent)
        elif name not in prior and dst.is_file() and sha(dst) == incoming[name]:
            dst.unlink()
            sync_dir(dst.parent)
    marker.unlink()
    sync_dir(marker.parent)


def transact(root, work, plan, new, restart):
    stage, backup = work/"stage", work/"backup"
    marker = checked(root, "runtime/transaction.json")
    if marker.exists():
        raise ValueError("Previous update requires recovery.")
    atomic_write(work/"original", checked(root, MANIFEST).read_bytes())
    atomic_write(work/"incoming", checked(stage, MANIFEST).read_bytes())
    backup.mkdir()
    atomic_write(marker, json.dumps({"directory": work.name}).encode())
    try:
        for name, present in plan:
            dst = checked(root, name)
            if present:
                saved = checked(backup, name)
                saved.parent.mkdir(parents=True, exist_ok=True)
                try:
                    os.link(dst, saved)
                except OSError:
                    tmp = work/"copy"
                    shutil.copy2(dst, tmp)
                    os.replace(tmp, saved)
                sync_dir(saved.parent)
            elif dst.exists():
                raise ValueError("Installation changed during the update.")
            if name in new:
                src = checked(stage, name)
                if sha(src) != new[name]:
                    raise ValueError("Staged file changed.")
                dst.parent.mkdir(parents=True, exist_ok=True)
                os.replace(src, dst)
            else:
                dst.unlink()
            sync_dir(dst.parent)
        # The launcher must see a committed installation on startup.
        marker.unlink()
        sync_dir(marker.parent)
        try:
            restart()
        except BaseException:
            atomic_write(marker, json.dumps({"directory": work.name}).encode())
            raise
    except BaseException:
        recover(root)
        raise


def finish_layout(root):
    """Complete only a signed transition, also after an interrupted restart."""
    marker = checked(root, "docs/client-files.json")
    if not marker.exists():
        return
    if marker.stat().st_size > 8 * 1024**2:
        raise ValueError("Oversized transition manifest.")
    info = json.loads(marker.read_bytes())
    verify_manifest(info)
    if (info.get("project") != PROJECT or tuple(info.get("version", ())) != VERSION or
            info.get("platform") != ("Windows" if WINDOWS else "Linux")):
        raise ValueError("Incorrect transition package.")
    current = read_manifest(root, VERSION)
    bridge = info["files"]
    if bridge.get(MANIFEST) != current[MANIFEST]:
        raise ValueError("Update manifests disagree.")
    aliases = {"runtime/update_client.py": "update_client.py" if OVA else "tools/update_client.py"}
    if OVA:
        aliases.update({"openvamparena/ova10.pk3": "openvamparena/openvamparena.pk3",
                        "openvamparena/ova11.pk3": "openvamparena/pak_ova_gamecode.pk3"})
    # The old updater's embedded interpreter is still running during the handoff.
    retired = set(bridge) - set(current) - set(aliases.values())
    if any(not (OVA and WINDOWS and n.startswith("tools/ova/python/") and
                bridge[n] == current.get("runtime/python/" + n[len("tools/ova/python/"):]))
           for n in retired):
        raise ValueError("Unexpected transition files.")
    moves = []
    for name, digest in current.items():
        dst = checked(root, name)
        src = checked(root, aliases.get(name, name))
        if bridge.get(aliases.get(name, name)) != digest:
            raise ValueError("Incomplete transition package.")
        if dst.is_file():
            if sha(dst) != digest:
                raise ValueError("Changed local file. Keep a copy before retrying.\n" + name)
        elif src != dst and src.is_file() and sha(src) == digest and not dst.exists():
            moves.append((src, dst))
        else:
            raise ValueError("Missing or damaged file.\n" + name)
    # Never replace user files. Both sets of names are covered by signed manifests.
    for src, dst in moves:
        if dst.exists():
            raise ValueError("Installation changed during the update.")
        os.rename(src, dst)
    dirs = set()
    for name in sorted(retired | set(aliases.values())):
        path = checked(root, name)
        if path.is_file() and sha(path) == bridge[name]:
            for attempt in range(50):
                try:
                    path.unlink()
                    break
                except PermissionError:
                    if attempt == 49:
                        raise
                    time.sleep(0.1)
        parent = path.parent
        while parent != root:
            dirs.add(parent)
            parent = parent.parent
    marker.unlink()
    # Empty directories only. Preserve custom scripts, profiles and maps.
    for path in sorted(dirs | {marker.parent}, key=lambda p: -len(p.parts)):
        with contextlib.suppress(OSError):
            path.rmdir()


def close_launcher(pid):
    if not pid:
        return
    if WINDOWS:
        kernel = ctypes.WinDLL("kernel32",use_last_error=True)
        kernel.OpenEventW.restype = kernel.OpenProcess.restype = ctypes.c_void_p
        proc = kernel.OpenProcess(0x100000,False,pid)
        if not proc:
            if ctypes.get_last_error()==87:
                return
            raise OSError("Cannot wait for the launcher.")
        event = kernel.OpenEventW(2,False,ctypes.c_wchar_p(f"Local\\{PROJECT}.Update.{pid}"))
        try:
            if not event or not kernel.SetEvent(ctypes.c_void_p(event)):
                raise ValueError("Please exit the game and try the update again.")
            if kernel.WaitForSingleObject(ctypes.c_void_p(proc),300000) != 0:
                raise ValueError("Launcher still in use. No files were changed.")
        finally:
            if event:
                kernel.CloseHandle(ctypes.c_void_p(event))
            kernel.CloseHandle(ctypes.c_void_p(proc))
    else:
        if Path(f"/proc/{pid}").exists():
            message("Update verified. Exit the launcher and any running game to finish.")
        for _ in range(1500):
            if not Path(f"/proc/{pid}").exists():
                return
            time.sleep(.2)
        raise ValueError("Launcher still in use. No files were changed.")


@contextlib.contextmanager
def single_update(root):
    # Kernel releases the lock on exit, even after an interrupted download.
    path = checked(root,"runtime/launcher-update.lock")
    with path.open("a+b") as lock:
        try:
            if WINDOWS:
                import msvcrt
                lock.seek(0)
                msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError:
            yield False
            return
        yield True


def restart_launcher(root, portable):
    cmd = [str(root/entrypoints()[0])]
    if OVA and portable:
        cmd.append("--portable")
    subprocess.Popen(cmd, cwd=root, stdin=subprocess.DEVNULL, close_fds=True)


def install(root, asset, version, private, args):
    authorization = authorize(root, version, asset, private)
    size = asset["size"]
    if shutil.disk_usage(root).free < size * 2 + 96 * 1024**2:
        raise ValueError("Insufficient space for a safe update.")
    work = Path(tempfile.mkdtemp(prefix=".client-update-",dir=root))
    backup = work/"backup"
    stage = work/"stage"
    preserve = False
    try:
        archive = work/"release"
        download(asset, archive, private)
        progress.update(79,"Unpacking and verifying files...", "Entpacke und prüfe Dateien...")
        new = extract(archive, stage, version)
        if new[MANIFEST] != authorization["manifest"] or time.time() >= min(authorization["expires"],authorization["policy_expires"]):
            raise ValueError("Unexpected or expired release.")
        old = read_manifest(root, VERSION)
        changes(root,old,new,preflight=True)
        progress.update(91,"Restarting launcher...", "Launcher wird neu gestartet...")
        close_launcher(args.launcher_pid)
        progress.update(94,"Installing update...", "Installiere Update...")
        plan = changes(root,old,new)
        try:
            transact(root,work,plan,new,lambda:restart_launcher(root,args.portable))
        except BaseException:
            # Never remove the only backup if restoring a locked file failed.
            if checked(root, "runtime/transaction.json").exists():
                preserve=True
                raise ValueError("Restore interrupted. Previous files are in\n"+str(work/"backup"))
            raise
    finally:
        if not preserve and work.parent == root and work.name.startswith(".client-update-"):
            shutil.rmtree(work,ignore_errors=True)


def probe_ticket(args):
    if getattr(args, "cancellable", False) and args.launcher_pid:
        return ROOT / "runtime" / f"check-{args.launcher_pid}.pending"
    return None


def probe(args, ticket, timeout=12):
    # Only read the public feed in this thread. Never interrupt installation,
    # transaction recovery or signature verification.
    done = threading.Event()
    result = []
    def fetch():
        try:
            result.append(lookup(args.startup))
        except Exception as exc:
            result.append(exc)
        finally:
            done.set()
    if ticket and not ticket.is_dir():
        return None
    threading.Thread(target=fetch, daemon=True).start()
    deadline = time.monotonic() + timeout
    while not done.wait(0.10):
        if ticket and not ticket.is_dir():
            return None
        if time.monotonic() >= deadline:
            raise TimeoutError("Update check timed out.")
    if ticket and not ticket.is_dir():
        return None
    if isinstance(result[0], Exception):
        raise result[0]
    return result[0]


def check(args):
    if not (ROOT / MANIFEST).exists() and (ROOT / "runtime/local-test.build").is_file():
        if not args.startup:
            message("Local test build. Updates require a signed release.")
        return
    ticket = probe_ticket(args)
    with contextlib.nullcontext() if args.startup else progress:
        found = probe(args, ticket)
    if not found:
        return
    version, asset, private = found
    if not asset or version+(0,)*(4-len(version)) <= VERSION+(0,)*(4-len(VERSION)):
        if not args.startup:
            message("This client is up to date." if asset else "No stable client release is available.")
        return
    if not re.fullmatch(r"sha256:[0-9a-f]{64}",asset.get("digest") or ""):
        raise ValueError("No published SHA-256 checksum.")
    if WINDOWS and args.launcher_pid:
        # Suppress stale startup prompts after a quick launcher exit.
        kernel=ctypes.WinDLL("kernel32")
        kernel.OpenEventW.restype=ctypes.c_void_p
        handle=kernel.OpenEventW(2,False,ctypes.c_wchar_p(f"Local\\{PROJECT}.Update.{args.launcher_pid}"))
        if not handle:
            return
        kernel.CloseHandle(ctypes.c_void_p(handle))
    text = (update_label("New version")+"   "+PROJECT+" v"+'.'.join(map(str,version))+
            f" ({asset['size']/1048576:.1f} MiB).\n\n"+
            update_label("Download, verify and install it now? The launcher will restart. Your profiles and local game data will be kept.")+
            "\n\n"+update_label("Choose No to update later using Update client."))
    # Claim the prompt before showing it. Play can cancel a background
    # lookup, but must not run underneath a modal prompt or installation.
    if ticket:
        try:
            ticket.rmdir()
        except FileNotFoundError:
            return
    if message(text,ask=True):
        args.startup = False  # After consent, always report failures.
        with progress:
            install(ROOT,asset,version,private,args)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--launcher-pid",type=int,default=0)
    parser.add_argument("--startup",action="store_true")
    parser.add_argument("--cancellable",action="store_true",help=argparse.SUPPRESS)
    parser.add_argument("--portable",action="store_true")
    global UPDATE_LANG
    parser.add_argument("--de",action="store_true")
    parser.add_argument("--lang",choices=("en","de","fr","it","es"),default="en")
    parser.add_argument("--finish-layout", action="store_true", help=argparse.SUPPRESS)
    args=parser.parse_args()
    UPDATE_LANG = "de" if args.de else args.lang
    if args.launcher_pid<0:
        parser.error("Invalid launcher process")
    recovering = False
    try:
        with single_update(ROOT) as acquired:
            if acquired:
                recovering = True
                recover(ROOT)
                recovering = False
                finish_layout(ROOT)
                if not args.finish_layout:
                    check(args)
            elif args.finish_layout:
                raise ValueError("Another migration is in progress.")
            elif not args.startup:
                message("An update check is already running.")
    except Exception as exc:
        if recovering or not args.startup:
            message("Update unavailable.\n"+str(exc))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
