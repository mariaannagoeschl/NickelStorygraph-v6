import argparse
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

NATIVE_TYPES = [
    "TouchLabel",
    "N3ButtonLabel",
    "TouchCheckBox",
    "NickelTouchMenu",
    "MenuTextItem",
    "KeyboardReceiver",
    "TouchLineEdit",
    "SettingContainer",
    "TouchTextEdit",
    "PowerTimer",
    "MainNavButton",
]

ENTRY = re.compile(r'\.(sym|name)\s*=\s*"(_Z[^"]+)"')


@dataclass
class Result:
    kind: str
    mangled: str
    demangled: str
    found: bool
    candidates: list = field(default_factory=list)


def extract_symbols(source):
    return [("hook" if k == "sym" else "dlsym", m) for k, m in ENTRY.findall(source)]


def metatype_symbol(name):
    return f"_ZN9QtPrivate25QMetaTypeInterfaceWrapperI{len(name)}{name}E8metaTypeE"


def native_type_symbols():
    return [("size", metatype_symbol(n)) for n in NATIVE_TYPES]


def qualified_name(demangled):
    head = demangled.split("(", 1)[0]
    return head.strip()


def check(symbols, exported, demangled):
    by_name = {}
    for sym in exported:
        by_name.setdefault(qualified_name(demangled.get(sym, sym)), []).append(sym)
    results = []
    for kind, mangled in symbols:
        pretty = demangled.get(mangled, mangled)
        if mangled in exported:
            results.append(Result(kind, mangled, pretty, True))
        else:
            candidates = sorted(by_name.get(qualified_name(pretty), [])) if kind != "size" else []
            results.append(Result(kind, mangled, pretty, False, candidates))
    return results


def run(cmd, **kw):
    return subprocess.run(cmd, check=True, **kw)


def fetch_libnickel(url, sha256, cache):
    target = cache / sha256 / "libnickel.so.1.0.0"
    if target.exists():
        return target
    work = cache / sha256
    work.mkdir(parents=True, exist_ok=True)
    firmware = work / "firmware.zip"
    run(["curl", "--fail", "--location", "--retry", "3", "--output", str(firmware), url])
    run(["sha256sum", "--check"], input=f"{sha256}  {firmware}\n".encode())
    update = work / "update.tar"
    with open(update, "wb") as f:
        run(["unzip", "-p", str(firmware), "update.tar"], stdout=f)
    rootfs = work / "rootfs.img"
    tar = subprocess.Popen(["tar", "-xOf", str(update), "rootfs.img"], stdout=subprocess.PIPE)
    run(["zstd", "-dq", "-f", "-o", str(rootfs)], stdin=tar.stdout)
    tar.wait()
    run(["debugfs", "-R", f"dump /usr/local/Kobo/libnickel.so.1.0.0 {target}", str(rootfs)])
    for leftover in (firmware, update, rootfs):
        leftover.unlink()
    if not target.exists():
        raise SystemExit("libnickel.so.1.0.0 not found in rootfs.img")
    return target


def exported_symbols(library):
    out = run(["nm", "-D", "--defined-only", str(library)], capture_output=True, text=True).stdout
    return {line.split()[-1] for line in out.splitlines() if line.strip()}


def demangle(symbols):
    ordered = sorted(symbols)
    out = run(["c++filt"], input="\n".join(ordered), capture_output=True, text=True).stdout.splitlines()
    return dict(zip(ordered, out))


def report(results, url, sha256, note):
    lines = [
        "# libnickel symbol check",
        "",
        f"Firmware: `{url}`",
        f"SHA-256: `{sha256}`",
        "",
    ]
    if note:
        lines += [note, ""]
    missing = [r for r in results if not r.found]
    lines += [f"{len(results) - len(missing)} of {len(results)} symbols found, {len(missing)} missing.", ""]
    lines += ["| Kind | Found | Demangled | Mangled | Candidates |", "|---|---|---|---|---|"]
    for r in results:
        cands = "<br>".join(f"`{c}`" for c in r.candidates)
        lines.append(f"| {r.kind} | {'yes' if r.found else 'NO'} | `{r.demangled}` | `{r.mangled}` | {cands} |")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("url")
    parser.add_argument("sha256")
    parser.add_argument("--source", default="hook/src/nickelstorygraph.cc")
    parser.add_argument("--cache", default="tools/symcheck/cache")
    parser.add_argument("--output", required=True)
    parser.add_argument("--note", default="")
    args = parser.parse_args()

    library = fetch_libnickel(args.url, args.sha256, Path(args.cache))
    exported = exported_symbols(library)
    symbols = extract_symbols(Path(args.source).read_text(encoding="utf-8")) + native_type_symbols()
    demangled = demangle(exported | {m for _, m in symbols})
    Path(args.output).write_text(report(check(symbols, exported, demangled), args.url, args.sha256, args.note), encoding="utf-8")


if __name__ == "__main__":
    main()
