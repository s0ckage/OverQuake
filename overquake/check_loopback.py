# SPDX-License-Identifier: GPL-2.0-or-later
"""Check the unmodified protocol and Pure path over a private Windows loopback socket."""
import argparse
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import tempfile
import time


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("engine", type=Path)
    p.add_argument("retail", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--browser", action="store_true")
    a = p.parse_args()
    output = Path(tempfile.mkdtemp(prefix="compat-", dir=a.output))
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    executable = a.engine.resolve(strict=True)
    environment = {**os.environ, "QUAKEZERO_LAUNCHER": "1", "QUAKEZERO_JOIN": ""}

    def command(profile, settings, tail):
        args = [str(executable)]
        for key, value in dict(fs_basepath=executable.parent, fs_homepath=output / profile,
                               fs_steampath=a.retail, fs_skipWorkshop=1, logfile=2,
                               cl_checkUpdates=0, com_ignoreCrash=1, net_enabled=1, **settings).items():
            args += ["+set", key, str(value)]
        return args + tail

    def read(profile):
        log = output / profile / "baseqz/qconsole.log"
        return log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""

    server_args = command("server", {"dedicated": 1, "net_ip": "127.0.0.1", "net_port": port,
                                      "net_strict": 1, "sv_pure": 1, "developer": 1,
                                      "sv_hostname": "OVERQUAKE isolated validation"},
                          ["+map", "campgrounds", "ffa"])
    checks = {"udp_loopback_port": port}
    with (output / "server-stdout.log").open("w") as stdout:
        server = subprocess.Popen(server_args, cwd=executable.parent, env=environment,
                                  stdout=stdout, stderr=subprocess.STDOUT,
                                  creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            deadline = time.monotonic() + 12
            while server.poll() is None and time.monotonic() < deadline:
                if "AAS initialized." in read("server"):
                    break
                time.sleep(0.1)
            checks["server_initialized"] = "AAS initialized." in read("server")
            if checks["server_initialized"]:
                targets = ["+connect", f"127.0.0.1:{port}", "+waitms", "4500",
                           "+protocol", "+sv_pure", "+oq_usercmdStats", "+echo", "OQ_NET_DONE", "+quit"]
                checks["client_exit"] = subprocess.run(command("client", {
                    "cl_renderer": "vulkan", "r_fullscreen": 0, "r_windowedMode": 12, "developer": 1,
                }, targets), cwd=executable.parent, env=environment, timeout=20).returncode
        except subprocess.TimeoutExpired:
            checks["client_timeout"] = True
        finally:
            if server.poll() is None:
                server.terminate()
                server.wait(timeout=5)
    client_log = read("client")
    server_log = read("server")
    checks.update(client_initialized="CL_InitCGame:" in client_log,
                  steam_client_backend="Connected to Steam servers" in client_log,
                  protocol_91=bool(re.search(r'protocol" is:"91', client_log, re.I)),
                  pure_1=bool(re.search(r'sv_pure" is:"1', client_log, re.I)),
                  usercmd=re.findall(r"OQ usercmd: ([^\n]+)", client_log),
                  pure_error="pure mode failure:" in server_log.lower(),
                  client_enter_world="ClientEnterWorld" in server_log)
    if a.browser:
        targets = ["+globalservers", "0", "91", "+waitms", "4500", "+echo", "OQ_BROWSER_DONE", "+quit"]
        try:
            checks["browser_exit"] = subprocess.run(command("browser", {
                "cl_renderer": "vulkan", "r_fullscreen": 0, "r_windowedMode": 12, "developer": 1,
            }, targets), cwd=executable.parent, env=environment, timeout=18).returncode
        except subprocess.TimeoutExpired:
            checks["browser_timeout"] = True
        browser = read("browser")
        checks["browser_evidence"] = [line for line in browser.splitlines()
                                      if re.search(r"servers listed|servers parsed|server list|master server|Connected to Steam", line, re.I)]
    (output / "results.json").write_text(json.dumps(checks, indent=2), encoding="utf-8")
    print(output / "results.json")
    print(json.dumps(checks, indent=2))


if __name__ == "__main__":
    main()
