# SPDX-License-Identifier: GPL-2.0-or-later
"""Run matched OVERQUAKE Windows visual checks and short measurements."""
import argparse
import csv
import ctypes
from ctypes import wintypes
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import statistics
import subprocess
import time



class ProcessEntry(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("usage", wintypes.DWORD),
                ("pid", wintypes.DWORD), ("heap", ctypes.c_size_t),
                ("module", wintypes.DWORD), ("threads", wintypes.DWORD),
                ("parent", wintypes.DWORD), ("priority", ctypes.c_long),
                ("flags", wintypes.DWORD), ("exe", wintypes.WCHAR * 260)]


def competing_processes(own_pid):
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(ProcessEntry)]
    kernel.Process32NextW.argtypes = kernel.Process32FirstW.argtypes
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    snapshot = kernel.CreateToolhelp32Snapshot(2, 0)
    if snapshot == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    entry = ProcessEntry()
    entry.size = ctypes.sizeof(entry)
    matches = []
    try:
        has_process = kernel.Process32FirstW(snapshot, ctypes.byref(entry))
        while has_process:
            name = entry.exe.lower()
            if entry.pid != own_pid and re.search(r"quake|vamp|overboom|^cl[.]exe$|^link[.]exe$|^ninja[.]exe$", name):
                matches.append((entry.pid, name))
            has_process = kernel.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        kernel.CloseHandle(snapshot)
    return matches


def percentiles(values):
    values = sorted(values)
    if not values:
        return None
    return {label: round(values[(len(values) * rank + 999) // 1000 - 1], 4)
            for label, rank in (("p50", 500), ("p95", 950), ("p99", 990), ("p99_9", 999))}


def internal(path):
    if not path.exists():
        return None
    with path.open(newline="", encoding="ascii") as handle:
        rows = sorted(csv.DictReader(handle), key=lambda row: int(row["start_us"]))
    if len(rows) < 2:
        return None
    starts = [int(row["start_us"]) for row in rows]
    span = (starts[-1] - starts[0]) / 1e6
    intervals = [(b - a) / 1000 for a, b in zip(starts, starts[1:])]
    slowest = sorted(intervals, reverse=True)[: (len(intervals) + 99) // 100]
    slowest_mean = statistics.mean(slowest)
    gpu = [int(row["gpu_ns"]) / 1e6 for row in rows if int(row["gpu_ns"]) > 0]
    return dict(samples=len(rows), span_seconds=span, render_frames_per_second=(len(rows) - 1) / span,
                frame_ms=percentiles(intervals),
                render_one_percent_low_fps=1000.0 / slowest_mean if slowest_mean > 0 else None,
                cpu_record_ms=percentiles([int(row["cpu_record_us"]) / 1000 for row in rows]),
                gpu_recorded_work_ms=percentiles(gpu), gpu_samples=len(gpu),
                present_call_ms=percentiles([int(row["present_call_us"]) / 1000
                                             for row in rows if row["presented"] == "1"]),
                median_draws=statistics.median(int(row["draws"]) for row in rows))


def run(name, executable, fbo, hdr, bloom, args, output):
    profile = output / name
    game = profile / "baseqz"
    (game / "demos").mkdir(parents=True)
    shutil.copyfile(args.demo, game / "demos" / "reference.dm_91")
    log = game / "qconsole.log"
    own_trace = name.startswith(("oq-002", "oq-003"))
    if args.material_profile and name.startswith("oq-003"):
        shutil.copytree(args.material_profile / "baseqz/oqmat", game / "oqmat")
    settings = dict(fs_basepath=str(executable.parent), fs_homepath=str(profile), fs_steampath=str(args.retail),
                    fs_skipWorkshop=1, net_enabled=0, logfile=2, developer=1, cl_checkUpdates=0, com_ignoreCrash=1,
                    cl_renderer="vulkan", r_mode=23, r_windowedMode=23,
                    r_fullscreen=0, r_noborder=1, r_fbo=fbo, r_hdr=hdr, r_bloom=bloom,
                    r_dlightMode=2, r_swapInterval=0, com_maxfps=0, com_maxfpsUnfocused=0)
    if name.startswith("oq-003"):
        settings["r_oqMaterials"] = int(name == "oq-003-material")
        settings["r_oqDirectRaw"] = int(name == "oq-003-raw")
    cmd = [str(executable)]
    for key, value in settings.items():
        cmd.extend(("+set", key, str(value)))
    cmd += ["+demo", "reference", "+waitms", "500", "+cl_freezeDemo", "1",
            "+seekdemo", str(args.start), "+waitms", "700", "+cl_demoPos",
            "+screenshotPNG", name, "+waitms", "300"]
    for seconds in args.extra_shot:
        cmd += ["+seekdemo", str(seconds), "+waitms", "450", "+cl_demoPos",
                "+screenshotPNG", f"{name}-{seconds}", "+waitms", "300"]
    if args.dynamic:
        cmd += ["+seekdemo", str(args.start), "+waitms", "450", "+cl_freezeDemo", "0"]
    cmd += ["+echo", "OQ_VISUAL_READY"]
    if args.measure:
        cmd += ["+waitms", "5000"]
        if args.engine_timing:
            cmd += ["+frametimes", "8192"]
        if own_trace:
            cmd += ["+oq_vkTrace", "start"]
        cmd += ["+waitms", "20000"]
        if own_trace:
            cmd += ["+oq_vkTrace", "stop"]
        cmd += ["+cl_demoPos", "+waitms", "1200"]
    else:
        if own_trace:
            cmd += ["+oq_vkTrace", "start", "+waitms", "750", "+oq_vkTrace", "stop"]
    cmd += ["+echo", "OQ_DONE", "+quit"]
    result = {"name": name}
    if args.measure and (other := competing_processes(0)):
        return {"name": name, "overlap_before_launch": other}
    with subprocess.Popen(cmd, cwd=executable.parent,
                          env={**os.environ, "QUAKEZERO_LAUNCHER": "1", "QUAKEZERO_JOIN": ""}) as client:
        present = None
        try:
            deadline = time.monotonic() + 12
            while client.poll() is None and time.monotonic() < deadline:
                if log.exists() and "OQ_VISUAL_READY" in log.read_text(encoding="utf-8", errors="replace"):
                    if args.measure and args.presentmon:
                        with (profile / "presentmon.log").open("w") as pm_log:
                            present = subprocess.Popen([
                                str(args.presentmon), "--process_id", str(client.pid),
                                "--session_name", f"OverQuake-{client.pid}", "--delay", "5",
                                "--timed", "20", "--terminate_after_timed", "--no_console_stats",
                                "--output_file", str(profile / "presentmon.csv"),
                            ], stdout=pm_log, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
                    break
                time.sleep(0.05)

            if args.measure:
                deadline = time.monotonic() + 33
                while client.poll() is None and time.monotonic() < deadline:
                    other = competing_processes(client.pid)
                    if other:
                        result["overlap"] = other
                        client.terminate()
                        break
                    time.sleep(0.5)
                result["exit"] = client.wait(timeout=2)
            else:
                result["exit"] = client.wait(timeout=12)
            if present:
                result["presentmon_exit"] = present.wait(timeout=5)
        except subprocess.TimeoutExpired:
            result["timeout"] = True
            if client.poll() is None:
                client.kill()
            if present and present.poll() is None:
                present.kill()
    content = log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""
    image = game / "screenshots" / f"{name}.png"
    resolution = None
    if image.is_file():
        header = image.read_bytes()[:24]
        if header.startswith(b"\x89PNG\r\n\x1a\n"):
            resolution = [int.from_bytes(header[16:20], "big"), int.from_bytes(header[20:24], "big")]
    result.update(resolution=resolution, screenshot=str(image) if resolution else None,
                  positions=re.findall(r'cl_demoPos" is:"(\d+)', content),
                  vulkan="VK_RENDERER:" in content, fp16="VK_FORMAT_R16G16B16A16_SFLOAT" in content,
                  cache_seed=re.findall(r"OQ pipeline cache: (\d+) seed bytes", content),
                  material_images=re.findall(r"OQ material loaded: (.*)", content),
                  done="OQ_DONE" in content, trace=internal(game / "oq-vulkan-trace.csv"),
                  log=str(log))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("demo", type=Path)
    parser.add_argument("retail", type=Path)
    parser.add_argument("--presentmon", type=Path)
    parser.add_argument("--measure", action="store_true")
    parser.add_argument("--case", action="append")
    parser.add_argument("--dynamic", action="store_true")
    parser.add_argument("--engine-timing", action="store_true")
    parser.add_argument("--extra-shot", action="append", default=[], type=int)
    parser.add_argument("--start", default=78, type=int, help="Replay position in seconds before warmup")
    parser.add_argument("--material-profile", type=Path)
    parser.add_argument("--oq003", action="store_true")
    parser.add_argument("--test-root", type=Path, default=Path(__file__).resolve().parents[2] / "tests/oq-002")
    args = parser.parse_args()
    root = args.test_root.resolve(strict=True)
    exe = "quakezero.x86_64.exe"
    variants = [
        ("quakezero", root / "quakezero-reference" / "quakezero-vulkan.x86_64.exe", 1, 0, 0),
        ("oq-001", root.parent / "oq-001-baseline" / "engines/quakezero" / exe, 1, 0, 0),
        ("oq-002-sdr", root / "engine" / exe, 1, 0, 0),
        ("oq-002-direct", root / "engine" / exe, 0, 0, 0),
        ("oq-002-hdr", root / "engine" / exe, 1, 2, 1),
    ]
    if args.oq003:
        variants = [
            ("oq-002-sdr", root.parent / "oq-002-baseline" / "engines/quakezero" / exe, 1, 0, 0),
            ("oq-003-sdr", root / "engine" / exe, 1, 0, 0),
            ("oq-003-corrected", root / "engine" / exe, 0, 0, 0),
            ("oq-003-raw", root / "engine" / exe, 0, 0, 0),
            ("oq-003-constant", root / "engine" / exe, 1, 2, 0),
            ("oq-003-material", root / "engine" / exe, 1, 2, 0),
        ]
    output = root / ("measure-" if args.measure else "smoke-") / str(time.time_ns())
    output.mkdir(parents=True)
    results = []
    for variant in variants:
        if args.case and variant[0] not in args.case:
            continue
        result = run(*variant, args, output)
        results.append(result)
        print(json.dumps(result), flush=True)
    evidence = {"dynamic": args.dynamic, "demo_sha256": hashlib.sha256(args.demo.read_bytes()).hexdigest(), "cases": results}
    (output / "results.json").write_text(json.dumps(evidence, indent=2), encoding="utf-8")
    print(output / "results.json", flush=True)


if __name__ == "__main__":
    main()
