# SPDX-License-Identifier: GPL-2.0-or-later
"""Translate legacy game settings into an isolated OVERQUAKE profile."""

import hashlib
import re
from pathlib import Path, PurePosixPath, PureWindowsPath

PRESET_FPS = (0, 30, 60, 120, 125, 144, 165, 200, 240, 250, 360, 500, 1000)
FPS_CVAR = "com_maxfps"
SETTERS = {"set", "seta", "sets", "setu"}
REPLACED = {
    "com_maxfps", "com_maxfpsunfocused", "com_maxfpsminimized",
    "com_busywait", "com_preciseframetiming", "cl_cmdperframe",
    "r_swapinterval", "r_vsync", "r_swapintervalvk", "r_vkvsync",
    "r_vkpresentmode", "r_fpslimit", "r_maxfps", "vid_vsync", "v_sync",
    "r_renderfps", "cl_avidemo", "timedemo", "timescale", "fixedtime",
    "r_smp", "r_maxqueuedframes",
}
RESERVED = {
    "cl_allowdownload", "cl_followredirect", "cl_curllib", "cl_guid",
    "cl_guidserveruniq", "cl_password", "cl_renderer", "r_renderer",
    "com_homepath", "com_basegame", "com_protocol", "com_gamename",
    "com_hunkmegs", "com_zonemegs", "cg_allowclientoverride",
}
# Only settings that have the same meaning on this client cross the import boundary.
RANGES = {
    "sensitivity": (.001,1000), "m_pitch": (-1,1), "m_yaw": (-1,1),
    "m_forward": (-10,10), "m_side": (-10,10), "cl_mouseaccel": (0,1000),
    "cl_mouseaccelpower": (1,10), "cl_mouseacceloffset": (-50000,50000),
    "cl_mousesenscap": (0,50000), "cg_fov": (10,130), "cg_zoomfov": (10,130),
    "cg_zoomsensitivity": (.001,100),
    "cg_crosshairdotalpha": (0,1), "cg_crosshairinneralpha": (0,1),
    "cg_crosshairoutlinealpha": (0,1),
    "s_volume": (0,1), "s_musicvolume": (0,1), "s_announcervolume": (0,1),
    "cg_gunx": (-10,10), "cg_guny": (-10,20), "cg_gunz": (-8,0),
}
DISCRETE = {name:(0,1) for name in ("m_filter","cl_run","cl_freelook",
                                    "cg_autoswitch","cg_zoomtoggle")}
DISCRETE.update(cg_viewsize=(30,100),cg_drawgun=(0,3),cg_drawcrosshair=(0,29),
                cg_hitbeep=(0,10),cg_killbeep=(0,10))
# Preserve player comfort and feedback. Settings affecting a renderer preset or
# the connection are accepted only as standalone assignments, never in binds.
RANGES.update(cg_kickscale=(0,1), cg_bob=(0,1), cg_truelightning=(0,1),
              cg_lowammowarningpercentile=(.01,1),
              cg_drawteamoverlayopacity=(0,1), cg_drawteamoverlaysize=(.12,.22),
              cg_drawteamoverlayx=(-640,640), cg_drawteamoverlayy=(-480,480),
              cg_drawcrosshairteamhealthsize=(.10,.26))
DISCRETE.update({key:(0,1) for key in (
    "cg_drawfps","cg_fallkick","cg_lightningimpact","cg_drawattacker","cg_drawrewards",
    "cg_selfonteamoverlay","cg_simpleitems","cg_itemtimers","cg_leveltimerdirection",
    "cg_scoreplums")})
DISCRETE.update(cg_crosshairpattern=(0,1),cg_crosshairt=(0,1),cg_crosshairdot=(0,1),
                cg_crosshairscale=(1,4),cg_crosshairgap=(0,32),cg_crosshairlength=(0,32),
                cg_crosshairdotsize=(1,12),cg_crosshairthickness=(1,12),cg_crosshairoutlinethickness=(1,4),
                cg_crosshairoutline=(0,1),cg_lagometer=(0,2),cg_drawteamoverlay=(0,2),cg_drawammowarning=(0,2),
                cg_lowammowarningsound=(0,2),cg_lowammoweaponbarwarning=(0,2),
                cg_useitemwarning=(0,2),cg_useitemmessage=(0,2),cg_drawitempickups=(0,7),
                cg_simpleitemsbob=(0,2),cg_lightningstyle=(1,14),cg_lightningimpactcap=(0,768),
                cg_screendamagealpha=(0,255),cg_screendamagealpha_team=(0,255),
                cg_drawrewardsrowsize=(1,9),cg_speedometer=(0,4),
                cg_drawcrosshairteamhealth=(0,2),cl_packetdup=(0,5),cl_timenudge=(-20,0),
                rate=(1000,100000),r_picmip=(0,16))
DIRECT_ONLY = {"rate","cl_packetdup","cl_timenudge","r_picmip"}
RGBA_VALUES = {"cg_crosshairrgb","cg_crosshairoutlinergb","cg_screendamage","cg_screendamage_team","cg_screendamage_self"}
MODELS = {"model","headmodel","cg_forceenemymodel",
          "cg_forceteammodel","cg_forceenemyskin","cg_forceteamskin"}
COLORS = {"color1","color2",
          "cg_enemyweaponcolor","cg_teamweaponcolor"}
REMAP = {"cg_crosshairalpha":"cg_crosshairinneralpha","cg_lowammowarning":"cg_drawammowarning","cg_bobgun":"cg_bob",
         "cg_killsound":"cg_killbeep","cg_zoomtogglemode":"cg_zoomtoggle",
         "cg_drawlagometer":"cg_lagometer","cl_packetduplication":"cl_packetdup",
         "fov":"cg_fov","cg_zoommodesensitivity":"cg_zoomsensitivity",
         "cg_enemymodel":"cg_forceenemymodel","cg_teammodel":"cg_forceteammodel"}
ACTIONS = set(("+attack +back +forward +left +right +moveleft +moveright +moveup +movedown "
               "+speed +strafe +lookdown +lookup +mlook +zoom +scores +acc +gesture "
               "messagemode messagemode2 messagemode3 messagemode4 weapnext weapprev "
               "centerview toggleconsole togglemenu ready readyup kill dropflag +use").split())
ACTIONS.update("+button"+str(i) for i in range(16))
SETTING = re.compile(r"[a-zA-Z_][a-zA-Z_0-9.]*\Z")
QUAKE_TOKEN = re.compile(r'"([^"]*)"|([^\s"]+)')
MAX_CFG_BYTES = 1 << 20
MAX_TOTAL_BYTES = 8 << 20
MAX_COMMAND_BYTES = 1023


def fps_cap(value):
    if type(value) is int:
        result = value
    elif isinstance(value, str) and re.fullmatch(r"[0-9]{1,7}", value):
        result = int(value)
    else:
        raise ValueError("Invalid configuration value, file or size limit.")
    if result == 0 or 30 <= result <= 1000000:
        return result
    raise ValueError("Invalid configuration value, file or size limit.")


def cfg_commands(content):
    """Split Quake commands with quote-aware semicolons and comments."""
    start = 0
    line = 1
    quoted = False
    current = []
    i = 0
    while i < len(content):
        character = content[i]
        if not current:
            start = line
        if character == '"':
            quoted = not quoted
        if not quoted and content.startswith("//", i):
            end = content.find("\n", i)
            i = len(content) if end < 0 else end
            continue
        if not quoted and content.startswith("/*", i):
            end = content.find("*/", i + 2)
            if end < 0:
                return
            line += content.count("\n", i, end + 2)
            current.append(" ")
            i = end + 2
            continue
        if character in "\r\n" or (character == ";" and not quoted):
            if quoted:
                current.clear()
                quoted = False
            command = "".join(current).strip()
            if command:
                yield start, command
            current.clear()
            if character == "\n":
                line += 1
        else:
            current.append(character)
        i += 1
    if quoted:
        return
    command = "".join(current).strip()
    if command:
        yield start, command


def tokens(command):
    return [quoted if quoted is not None else word
            for match in QUAKE_TOKEN.finditer(command)
            for quoted, word in (match.groups(),)]


def cfg_quote(value):
    if any(c in value for c in ('"', '\n', '\r', '\x00')):
        raise ValueError("Invalid configuration value, file or size limit.")
    return '"' + value + '"'


def setting_command(name, value):
    return f"seta {name} {cfg_quote(value)}"


def protected(key):
    return key.startswith(("r_", "ch_", "cg_hud", "cg_oqhud", "ui_", "oq_hud", "oq_graphics", "ova_")) or key in {
        "cg_muzzleflash", "cg_wallsparks", "cg_marks", "cg_impactmarktime", "cg_draw2d", "cg_shadows",
        "gfxprofile", "oq_launcherquality", "loadhud", "cvar_restart", "resetall",
    }


def compatible(key, value):
    if not value or any(c in value for c in '";\\\r\n\x00') or any(ord(c)<32 for c in value):
        return False
    if key in RGBA_VALUES:
        return bool(re.fullmatch(r"0[xX][a-fA-F0-9]{8}", value) or
                    (re.fullmatch(r"-?[0-9]{1,10}", value) and -2147483648 <= int(value) <= 4294967295))
    if key in DISCRETE or key in RANGES:
        if not re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)", value, re.ASCII) or len(value)>32:
            return False
        low, high = DISCRETE.get(key) or RANGES[key]
        return low <= float(value) <= high and (key not in DISCRETE or float(value).is_integer())
    if key in MODELS:
        return bool(re.fullmatch(r"\*?[\w-]+(?:/[\w*-]+)?",value,re.ASCII)) and len(value)<64
    if key in COLORS:
        return bool(re.fullmatch(r"[a-zA-Z0-9# .,+-]{1,63}", value))
    if key in ("name", "clan"):
        return len(value.encode()) < 32 and not any(c in value for c in "\x7f%")
    return False


def safe_actions(action, scripts, depth=0, budget=None):
    """Resolve local aliases as data. Never leave deferred code in a binding."""
    if depth > 6 or len(action)>MAX_COMMAND_BYTES:
        return ""
    if budget is None:
        budget = [64]
    accepted = []
    for _, command in cfg_commands(action):
        budget[0] -= 1
        if budget[0] < 0:
            return ""
        words = tokens(command)
        if not words:
            continue
        verb, *args = words
        verb = verb.lower()
        if verb=='wait' and (not args or (len(args)==1 and re.fullmatch('[0-9]{1,2}',args[0]))):
            accepted.append('wait'+(' '+args[0] if args else ''))
        elif verb=='weapon' and args==['toggle']:
            accepted.append('weapon toggle')
        elif verb.startswith('-') and '+'+verb[1:] in ACTIONS and not args:
            accepted.append(verb)
        elif verb in ACTIONS and not args:
            accepted.append(verb)
        elif verb == "weapon" and len(args)==1 and re.fullmatch(r"(?:[1-9]|1[0-4])",args[0]):
            accepted.append("weapon "+args[0])
        elif verb in ("say", "say_team") and re.fullmatch(r"[\w .!?#^,+:-]{1,180}", " ".join(args)):
            accepted.append(verb+" "+" ".join(args))
        elif (verb == "vstr" and len(args)==1) or (not args and verb in scripts):
            name = args[0].lower() if args else verb
            resolved = safe_actions(scripts.get(name,""),scripts,depth+1,budget)
            if resolved:
                accepted.append(resolved)
        else:
            if verb in SETTERS and len(args)==2:
                verb, args = args[0].lower(), args[1:]
            if verb not in DIRECT_ONLY and (verb in RANGES or verb in DISCRETE) and len(args)==1 and compatible(verb,args[0]):
                accepted.append(verb+" "+args[0])
    return "; ".join(accepted) if budget[0]>=0 else ""


# Numeric, bounded data only. Never execute graphics commands on every launch.
GRAPHICS = {
    "r_gamma": (0.5, 3),
    "r_mapgreyscale": (0, 1),
    "r_overbrightbits": (0, 3),
    "r_mapoverbrightbits": (0, 3),
    "r_contrast": (0.1, 2),
    "r_lodbias": (-3, 3),
    "r_neatweapons": (0, 1),
    "r_enablepostprocess": (0, 1),
    "r_enablecolorcorrect": (0, 1),
    "r_enablebloom": (0, 1),
    "r_bloomsceneintensity": (0, 2),
    "r_bloombrightthreshold": (0, 2),
    "r_flares": (0, 1),
    "r_vkdepthoffield": (0, 1),
    "r_depthoffieldstrength": (0, 100),
    "r_doffocusdistance": (0, 4095),
    "r_doftransitiondistance": (0, 4095),
    "r_vkssao": (0, 1),
    "r_vkscreenspacereflections": (0, 1),
    "r_screenspacereflectionstrength": (0, 100),
    "r_ssaostrength": (0, 100),
    "r_cinemastrength": (0, 100),
    "r_colorgrade": (0, 4),
    "r_oqscene": (0, 1),
    "r_oqmaterials": (0, 1),
}

class LegacyImport:
    def __init__(self, sources, controls_only=False):
        self.controls_only=controls_only
        self.aliases=set()
        self.sources = [Path(source).resolve(strict=True) for source in sources]
        self.lines = ["// OVERQUAKE legacy import"]
        self.events = []
        self.files = {}
        self.active = set()
        self.total_bytes = 0
        self.scripts = {}
        self.bindings = []
        self.read_count = 0
        self.picmip = -1
        self.graphics = {}

    def run(self):
        if not self.sources or any(p.suffix.lower() != ".cfg" for p in self.sources):
            raise ValueError("Invalid configuration value, file or size limit.")
        for source in self.sources:
            self.read(source, source.parent)
        if self.controls_only:
            self.picmip=-1
            self.graphics.clear()
        for key, raw in self.bindings:
            name=raw.lower()
            # A plus binding must dispatch both real callbacks. Only accept
            # validated actions, without executing the original script.
            if name.startswith('+') and name in self.aliases:
                release='-'+name[1:]
                press=safe_actions(self.scripts[name],self.scripts)
                up=safe_actions(self.scripts.get(release,''),self.scripts)
                if not press or not up or len(press)>240 or len(up)>240 or name in ACTIONS:continue
                self.append(f'alias {name} {cfg_quote(press)}')
                self.append(f'alias {release} {cfg_quote(up)}')
                action=name
            else:
                action = safe_actions(raw,self.scripts)
            if action and len(action.encode()) <= 900:
                self.append(f"bind {cfg_quote(key)} {cfg_quote(action)}")
            else:
                self.events.append(dict(action="bind-skipped",key=key))
        if len(self.lines) == 1 and self.picmip < 0 and not self.graphics:
            raise ValueError("No compatible settings or bindings in this CFG.")
        # Consume profile exceptions once before renderer initialization. A
        # subsequent explicit preset selection supersedes this import.
        import secrets
        self.lines[0] = f"// OQCFG2 {secrets.token_hex(8)} {self.picmip}"
        self.lines[1:1] = [f"// OQG {name} {v}" for name, v in self.graphics.items()]
        self.events.append(dict(action="startup", com_maxfps="preserved", r_picmip=self.picmip))
        return "\n".join(self.lines) + "\n", {
            "files": self.files, "events": self.events,
        }

    def read(self, path, root):
        self.read_count += 1
        if self.read_count > 128:
            raise ValueError("Too many nested configuration files.")
        if path in self.active:
            self.events.append(dict(action="cycle-skipped",file=str(path)))
            return
        if len(self.active) >= 32:
            raise ValueError("Invalid configuration value, file or size limit.")
        with path.open("rb") as handle:
            data = handle.read(MAX_CFG_BYTES + 1)
        self.total_bytes += len(data)
        if len(data) > MAX_CFG_BYTES or self.total_bytes > MAX_TOTAL_BYTES:
            raise ValueError("Invalid configuration value, file or size limit.")
        self.files[str(path)] = hashlib.sha256(data).hexdigest()
        self.active.add(path)
        try:
            try:
                content = data.decode("utf-16" if data.startswith((b"\xff\xfe",b"\xfe\xff")) else "utf-8-sig")
            except UnicodeDecodeError:
                content = data.decode("cp1252",errors="replace")
            if "\x00" in content:
                raise ValueError("Invalid configuration value, file or size limit.")
            for number, command in cfg_commands(content):
                if len(command.encode()) <= MAX_COMMAND_BYTES:
                    self.translate(path, root, number, command)
        except ValueError as error:
            raise ValueError(f"{path}: {error}") from error
        finally:
            self.active.remove(path)

    def translate(self, path, root, line, command):
        words = tokens(command)
        if not words:
            return
        verb, *args = words
        verb = verb.lower()
        event = {"file": str(path), "line": line, "command": verb}
        if verb in {"exec", "execq", "execifexists"}:
            self.include(path, root, args, event)
            return
        if verb == "bind" and len(args)>=2:
            key = args[0]
            if (re.fullmatch(r"[a-zA-Z0-9_+,.!@$^&*()\[\]<>/=?~-]{1,20}",key)
                    and key.lower() not in {"escape","console","~","0x1b"}):
                self.bindings.append((key," ".join(args[1:])))
            return
        if verb == "alias" and len(args)>=2 and re.fullmatch(r"[+-]?[A-Za-z_][a-zA-Z_0-9.]{0,29}",args[0]):
            self.aliases.add(args[0].lower())
            self.scripts[args[0].lower()] = " ".join(args[1:])
            return
        if verb in SETTERS and len(args) >= 2:
            name, *values = args
        elif args and SETTING.fullmatch(verb):
            name, values = verb, args
        else:
            self.events.append(dict(event, action="command-skipped"))
            return
        key = name.lower()
        value = " ".join(values)
        if self.controls_only and key=='cg_crosshairsize' and re.fullmatch(r'\d{1,3}(?:\.\d+)?',value):
            name=key='cg_crosshairscale'
            value=str(max(1,min(4,round(float(value)/24))))
        if key == "r_picmip" and compatible(key,value):
            self.picmip = int(float(value))
        elif key == FPS_CVAR and re.fullmatch(r"[0-9]{1,7}x?",value,re.ASCII):
            self.events.append(dict(event, action="preserve-local-fps", cvar=name))
            if len(self.lines)==1:
                self.append("// Local frame limit preserved")
        elif key in REPLACED:
            self.events.append(dict(event, action="legacy-fps-or-timing", cvar=name,
                                    value=value, legacy_250x=(key == FPS_CVAR and value.lower() == "250x")))
        elif key in GRAPHICS and re.fullmatch(r"-?(?:[0-9]{1,5}(?:\.[0-9]{0,6})?|\.[0-9]{1,6})", value):
            low, high = GRAPHICS[key]
            integer = key in {"r_colorgrade","r_picmip","r_lodbias","r_overbrightbits","r_mapoverbrightbits",
                              "r_neatweapons","r_enablepostprocess","r_enablecolorcorrect","r_enablebloom",
                              "r_flares","r_oqscene","r_oqmaterials"} or key.startswith(("r_vk","r_dof")) or key.endswith("strength")
            if low <= float(value) <= high and (not integer or float(value).is_integer()):
                self.graphics[key] = str(int(float(value))) if integer else value
                self.events.append(dict(event, action="custom-graphics", cvar=name))
        elif protected(key):
            self.events.append(dict(event, action="protected-graphics-or-hud", cvar=name))
        elif compatible(REMAP.get(key,key),value):
            dest = REMAP.get(key,key)
            if dest in RGBA_VALUES:
                value = f"0x{int(value,16 if value.lower().startswith('0x') else 10) & 0xffffffff:08X}"
            elif dest in DISCRETE:
                value = str(int(float(value)))
            self.append(setting_command(REMAP.get(key,name),value))
        elif (verb in SETTERS and SETTING.fullmatch(key) and key not in RESERVED
              and not key.startswith(("fs_","in_","cl_","com_","s_","cg_","m_","sv_"))):
            self.scripts[key] = value
        else:
            self.events.append(dict(event, action="setting-skipped", cvar=name))

    def append(self, command):
        if len(command.encode("utf-8")) > MAX_COMMAND_BYTES:
            raise ValueError("Invalid configuration value, file or size limit.")
        self.lines.append(command)

    def include(self, path, root, args, event):
        if len(args) != 1:
            self.events.append(dict(event, action="invalid-exec"))
            return
        requested = args[0]
        relative = PurePosixPath(requested.replace("\\", "/"))
        if not requested or ":" in requested or not relative.parts or relative.is_absolute() or PureWindowsPath(requested).drive or ".." in relative.parts:
            self.events.append(dict(event, action="exec-outside-root", target=requested))
            return
        if not relative.suffix:
            relative = relative.with_suffix(".cfg")
        if relative.suffix.lower() != ".cfg":
            self.events.append(dict(event, action="exec-unsupported-type", target=requested))
            return
        for parent in dict.fromkeys((root, path.parent)):
            candidate = (parent / relative).resolve()
            if not candidate.is_relative_to(root) or candidate.suffix.lower() != ".cfg":
                self.events.append(dict(event, action="exec-outside-root", target=requested))
                continue
            if candidate.is_file():
                self.read(candidate, root)
                return
        self.events.append(dict(event, action="exec-missing", target=requested))


if __name__ == "__main__":
    import argparse
    import json

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", nargs="+", type=Path)
    parser.add_argument("--destination", type=Path, help="Write oq-import.cfg in an explicit profile")
    parser.add_argument('--controls-only',action='store_true',help='Preserve every graphics slot')
    args = parser.parse_args()
    try:
        content, evidence = LegacyImport(args.source,controls_only=args.controls_only).run()
        script_dir = Path(__file__).resolve().parent
        root = script_dir if (script_dir / "OVERQUAKE.exe").is_file() else (script_dir.parent if script_dir.name in ("runtime", "tools") else script_dir.parent.parent)
        destination = root / "profiles" / "quakezero" / "baseqz" / "oq-import.cfg"
        if args.destination:
            destination = args.destination.absolute()
            if destination.name != "oq-import.cfg" or destination in [p.absolute() for p in args.source]:
                raise ValueError("Invalid profile target.")
        destination.parent.mkdir(parents=True, exist_ok=True)
        import tempfile
        with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as handle:
            staged = Path(handle.name)
            handle.write(content.encode("utf-8"))
        try:
            if destination.exists() or destination.is_symlink():
                if not args.destination or destination.is_symlink() or not destination.is_file():
                    raise FileExistsError("Back up the previous import first.")
                import shutil
                with tempfile.NamedTemporaryFile(prefix="oq-import-",suffix=".cfg.bak",dir=destination.parent,delete=False) as backup:
                    with destination.open("rb") as source:
                        shutil.copyfileobj(source, backup)
            staged.replace(destination)
        finally:
            staged.unlink(missing_ok=True)
        print(json.dumps(evidence, ensure_ascii=True, indent=2))
    except (ValueError, OSError) as error:
        parser.exit(1, f"{error}\n")