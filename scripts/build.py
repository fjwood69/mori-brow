"""Build Chromium for Windows in stages, so that it fits GitHub's 6-hour job limit.

fetch    get depot_tools and the source for one Stable tag
compile  run ninja until it finishes or the stage deadline passes; sets the `finished` output
pack     encrypt the whole work tree for the next stage
unpack   restore it
final    encrypt the finished installer
"""
import argparse
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

WORK = Path("D:/mb")
SRC = WORK / "src"
DEPOT = WORK / "depot_tools"
REPO = Path(__file__).resolve().parent.parent
ARCHIVE = Path(os.environ.get("ARCHIVE_DIR", "D:/mb-archive"))
SEVENZIP = "7z"


def env() -> dict[str, str]:
    e = dict(os.environ)
    e.pop("ARCHIVE_KEY", None)
    e["PATH"] = f"{DEPOT};{e['PATH']}"
    e["DEPOT_TOOLS_WIN_TOOLCHAIN"] = "0"
    e["NINJA_STATUS"] = "[%f/%t] "
    return e


def run(*cmd, cwd=WORK, **kw) -> None:
    print("+", *cmd, flush=True)
    subprocess.run([str(c) for c in cmd], cwd=cwd, env=kw.pop("env", env()), check=True, **kw)


def disk(label: str) -> None:
    for d in ("C:/", "D:/"):
        if Path(d).exists():
            u = shutil.disk_usage(d)
            print(f"disk {label}: {d} {u.free / 2**30:.1f} GB free of {u.total / 2**30:.0f}", flush=True)


def output(name: str, value: str) -> None:
    if f := os.environ.get("GITHUB_OUTPUT"):
        with open(f, "a", encoding="utf-8") as h:
            h.write(f"{name}={value}\n")


def fetch(version: str, cpu: str) -> None:
    WORK.mkdir(parents=True, exist_ok=True)
    for k, v in (("core.longpaths", "true"), ("core.autocrlf", "false"), ("core.symlinks", "false")):
        run("git", "config", "--global", k, v)
    run("git", "clone", "--depth=1", "https://chromium.googlesource.com/chromium/tools/depot_tools.git", DEPOT)
    (WORK / ".gclient").write_text(
        'solutions = [{"name": "src", "url": "https://chromium.googlesource.com/chromium/src.git",\n'
        '  "managed": False, "custom_deps": {}, "custom_vars": {"checkout_pgo_profiles": True}}]\n'
        f'target_os = ["win"]\ntarget_os_only = True\ntarget_cpu = ["x64", "{cpu}"]\n', encoding="utf-8")
    run("git", "clone", "--depth=1", "--branch", version, "https://chromium.googlesource.com/chromium/src.git", SRC)
    run("cmd", "/c", DEPOT / "gclient.bat", "sync", "--no-history", "--shallow", "--jobs=8")
    disk("after fetch")


def compile_(cpu: str, jobs: int, deadline: float) -> None:
    out = SRC / "out" / cpu
    if not (out / "build.ninja").exists():
        out.mkdir(parents=True, exist_ok=True)
        args = (REPO / "gn" / "common.gn").read_text(encoding="utf-8")
        (out / "args.gn").write_text(f'{args}target_cpu = "{cpu}"\n', encoding="utf-8")
        run(SRC / "buildtools/win/gn.exe", "gen", f"out/{cpu}", "--fail-on-unused-args", cwd=SRC)
    cmd = [str(SRC / "third_party/ninja/ninja.exe"), "-j", str(jobs), "-C", f"out/{cpu}", "chrome", "mini_installer"]
    print("+", *cmd, flush=True)
    p = subprocess.Popen(cmd, cwd=SRC, env=env(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
    last = ""

    def relay() -> None:
        # 59,000 status lines would bury an error, so print one a minute and everything else.
        nonlocal last
        shown = 0.0
        for raw in p.stdout:
            line = raw.decode("utf-8", "replace").rstrip()
            if line.startswith("["):
                last = line
                if time.time() - shown < 60:
                    continue
                shown = time.time()
            print(time.strftime("%H:%M:%S"), line, flush=True)

    t = threading.Thread(target=relay, daemon=True)
    t.start()
    timed_out = False
    try:
        p.wait(max(60, deadline - time.time()))
    except subprocess.TimeoutExpired:
        timed_out = True
        print("stage deadline reached; stopping ninja", flush=True)
        p.send_signal(signal.CTRL_BREAK_EVENT)
        try:
            p.wait(180)
        except subprocess.TimeoutExpired:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], check=False)
            p.wait(60)
    t.join(30)
    print("last step:", last, flush=True)
    disk("after compile")
    if not timed_out and p.returncode:
        sys.exit(f"ninja failed with exit code {p.returncode}")
    output("finished", "false" if timed_out else "true")


def key() -> str:
    k = os.environ.get("ARCHIVE_KEY", "")
    if len(k) < 32:
        sys.exit("ARCHIVE_KEY is missing or too short: refusing to handle an unencrypted archive")
    return k


def sevenzip(*args, cwd: Path) -> None:
    # Not run(): the key must never reach the log.
    p = subprocess.run([SEVENZIP, *map(str, args), f"-p{key()}", "-bso0", "-bsp0"], cwd=cwd,
                       stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    if p.returncode == 0:
        return
    if p.returncode == 1 and (skipped := only_broken_shortcuts(p.stderr)):
        print(f"7-Zip skipped {skipped} broken node_modules/.bin shortcuts", flush=True)
        return
    print(p.stderr[-8000:], flush=True)
    sys.exit(f"7-Zip failed with exit code {p.returncode}")


def only_broken_shortcuts(stderr: str) -> int:
    """Count the skipped files if all are npm shortcuts, else return 0.

    Some npm packages arrive with Linux-style links that Windows itself can't open. Any other
    skipped file would leave a hole in the next stage's work tree, so it must fail.
    """
    _, found, summary = stderr.partition("Scan WARNINGS for files and folders:")
    total = re.search(r"Scan WARNINGS: ([0-9]+)", summary)
    if not found or not total or "WARNINGS for files" in summary:
        return 0
    paths = [x.split(" : ")[0].replace(chr(92), "/") for x in summary[:total.start()].splitlines() if " : " in x]
    ok = all("/node_modules/.bin/" in x for x in paths)
    return len(paths) if ok and len(paths) == int(total[1]) else 0


def pack() -> None:
    key()
    shutil.rmtree(ARCHIVE, ignore_errors=True)
    ARCHIVE.mkdir(parents=True)
    t = time.time()
    sevenzip("a", "-t7z", "-mx=1", "-mhe=on", "-ms=256m", "-v2g", "-xr!.git", ARCHIVE / "work.7z", ".", cwd=WORK)
    size = sum(f.stat().st_size for f in ARCHIVE.iterdir()) / 2**30
    print(f"packed {size:.1f} GB in {(time.time() - t) / 60:.0f} min", flush=True)
    disk("after pack")


def unpack() -> None:
    t = time.time()
    WORK.mkdir(parents=True, exist_ok=True)
    sevenzip("x", "-y", f"-o{WORK}", ARCHIVE / "work.7z.001", cwd=ARCHIVE)
    shutil.rmtree(ARCHIVE)
    print(f"unpacked in {(time.time() - t) / 60:.0f} min", flush=True)
    disk("after unpack")


def final(version: str, cpu: str) -> None:
    shutil.rmtree(ARCHIVE, ignore_errors=True)
    ARCHIVE.mkdir(parents=True)
    sevenzip("a", "-t7z", "-mx=1", "-mhe=on", ARCHIVE / f"mori-brow-{version}-{cpu}.7z", "mini_installer.exe",
             cwd=SRC / "out" / cpu)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("step", choices=["fetch", "compile", "pack", "unpack", "final"])
    p.add_argument("--version")
    p.add_argument("--cpu", choices=["x64", "arm64"])
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--deadline", type=float, help="Unix time at which to stop compiling")
    a = p.parse_args()
    disk(f"before {a.step}")
    {"fetch": lambda: fetch(a.version, a.cpu), "compile": lambda: compile_(a.cpu, a.jobs, a.deadline),
     "pack": pack, "unpack": unpack, "final": lambda: final(a.version, a.cpu)}[a.step]()


if __name__ == "__main__":
    main()
