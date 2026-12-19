"""Runs the whole test suite. Needs Python 3.8+ and a Blender install.

    python tests/run_tests.py                 # finds Blender on PATH or in the usual places
    BLENDER=/path/to/blender python tests/run_tests.py
    python tests/run_tests.py --keep DIR      # keep sample files and reports in DIR

1. unit tests for every check (tests/test_checks.py, inside Blender)
2. end-to-end: build two sample .blend files, run the command line on them and
   look at exit codes, reports, the exported FBX and the contact sheet
"""
import glob
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCRIPT = os.path.join(ROOT, "asset_check.py")


def find_blender():
    env = os.environ.get("BLENDER")
    if env:
        return env
    on_path = shutil.which("blender")
    if on_path:
        return on_path
    patterns = [
        os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Blender Foundation", "Blender *", "blender.exe"),
        "/Applications/Blender.app/Contents/MacOS/Blender",
        "/usr/bin/blender", "/snap/bin/blender", "/opt/blender*/blender",
    ]
    for pattern in patterns:
        hits = sorted(glob.glob(pattern))
        if hits:
            return hits[-1]
    sys.exit("Blender not found. Put it on PATH or set the BLENDER environment variable.")


def blender(exe, args, blend=None):
    cmd = [exe, "-b", "--factory-startup"] + ([blend] if blend else []) + args
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return proc.returncode, proc.stdout.decode("utf-8", "replace")


def sha(path):
    with open(path, "rb") as fp:
        return hashlib.sha256(fp.read()).hexdigest()


class Checker:
    def __init__(self):
        self.failed = 0

    def check(self, label, condition, detail=""):
        print("  %s  %s" % ("ok  " if condition else "FAIL", label))
        if not condition:
            self.failed += 1
            if detail:
                print("        " + str(detail).replace("\n", "\n        "))


def main():
    keep = None
    if "--keep" in sys.argv:
        keep = os.path.abspath(sys.argv[sys.argv.index("--keep") + 1])
        os.makedirs(keep, exist_ok=True)
    exe = find_blender()
    t = Checker()
    code, out = blender(exe, ["--version"])
    print("Blender:", out.splitlines()[0] if out else "?")

    print("unit tests")
    code, out = blender(exe, ["--python-exit-code", "1", "--python", os.path.join(HERE, "test_checks.py")])
    summary = [l for l in out.splitlines() if l.startswith("Ran ")]
    t.check("test_checks.py (%s)" % (summary[0] if summary else "no summary"), code == 0, out[-3000:])

    print("end to end")
    work = keep or tempfile.mkdtemp(prefix="asset_check_test_")
    try:
        code, out = blender(exe, ["--python-exit-code", "1", "--python", os.path.join(HERE, "samples.py"), "--", work])
        clean = os.path.join(work, "mallet_clean.blend")
        broken = os.path.join(work, "mallet_broken.blend")
        t.check("sample files are built", code == 0 and os.path.isfile(clean) and os.path.isfile(broken), out[-2000:])

        # clean asset: passes, FBX and contact sheet are written, .blend untouched
        before = sha(clean)
        j = os.path.join(work, "clean.json")
        fbx = os.path.join(work, "clean.fbx")
        png = os.path.join(work, "clean_sheet.png")
        code, out = blender(exe, ["--python", SCRIPT, "--", "--preset", "vrchat_prop_pc", "--report", j,
                                  "--export-fbx", fbx, "--contact-sheet", png], clean)
        t.check("clean asset: exit code 0", code == 0, out[-2000:])
        data = json.load(open(j, encoding="utf-8")) if os.path.isfile(j) else {}
        t.check("clean asset: report says pass, no fail/warn",
                data.get("pass") is True and data.get("counts", {}).get("fail") == 0
                and data.get("counts", {}).get("warn") == 0, data.get("counts"))
        t.check("clean asset: FBX written", os.path.isfile(fbx) and os.path.getsize(fbx) > 1000)
        t.check("clean asset: contact sheet written", os.path.isfile(png) and os.path.getsize(png) > 1000)
        md = os.path.join(work, "clean.md")
        t.check("clean asset: Markdown report links the sheet",
                os.path.isfile(md) and "clean_sheet.png" in open(md, encoding="utf-8").read())
        t.check("clean asset: .blend file is unchanged", sha(clean) == before)
        t.check("clean asset: no .blend1 backup appeared", not os.path.exists(clean + "1"))

        # broken asset: fails, nothing is exported
        before = sha(broken)
        j = os.path.join(work, "broken.json")
        fbx = os.path.join(work, "broken.fbx")
        png = os.path.join(work, "broken_sheet.png")
        code, out = blender(exe, ["--python", SCRIPT, "--", "--preset", "vrchat_prop_pc", "--report", j,
                                  "--export-fbx", fbx, "--contact-sheet", png], broken)
        t.check("broken asset: exit code 1", code == 1, out[-2000:])
        data = json.load(open(j, encoding="utf-8")) if os.path.isfile(j) else {}
        failed = {r["check"] for r in data.get("results", []) if r["status"] == "FAIL"}
        warned = {r["check"] for r in data.get("results", []) if r["status"] == "WARN"}
        expect_fail = {"unapplied_scale", "unapplied_rotation", "loose_verts", "flipped_normals",
                       "material_count", "texture_size"}
        t.check("broken asset: expected checks fail", expect_fail <= failed, sorted(failed))
        t.check("broken asset: hole and n-gons are warnings", {"non_manifold", "ngons"} <= warned, sorted(warned))
        t.check("broken asset: FBX is not written", not os.path.exists(fbx))
        t.check("broken asset: report still written, with contact sheet",
                os.path.isfile(os.path.join(work, "broken.md")) and os.path.isfile(png))
        t.check("broken asset: .blend file is unchanged", sha(broken) == before)
        text = json.dumps(data)
        t.check("reports contain no absolute paths", work not in text and work.replace("\\", "/") not in text
                and work.replace("\\", "\\\\") not in text)

        # custom rules file, --strict, bad rules
        rules = os.path.join(work, "rules.json")
        with open(rules, "w", encoding="utf-8") as fp:
            json.dump({"name": "tight", "checks": {"tri_count": {"max": 50},
                                                   "origin": {"mode": "inside_bounds"},
                                                   "ground_contact": {"level": "off"}}}, fp)
        j = os.path.join(work, "tight.json")
        code, out = blender(exe, ["--python", SCRIPT, "--", "--rules", rules, "--report", j, "--no-md"], clean)
        data = json.load(open(j, encoding="utf-8")) if os.path.isfile(j) else {}
        failed = {r["check"] for r in data.get("results", []) if r["status"] == "FAIL"}
        t.check("custom rules: tri budget of 50 fails the clean asset", code == 1 and failed == {"tri_count"}, out[-1500:])
        t.check("custom rules: --no-md writes no Markdown", not os.path.exists(os.path.join(work, "tight.md")))

        with open(rules, "w", encoding="utf-8") as fp:
            json.dump({"checks": {"tri_count": {"max": 100, "warn_above": 10},
                                  "origin": {"mode": "inside_bounds"},
                                  "ground_contact": {"level": "off"}}}, fp)
        code, _ = blender(exe, ["--python", SCRIPT, "--", "--rules", rules], clean)
        t.check("warning only: exit code 0", code == 0)
        code, _ = blender(exe, ["--python", SCRIPT, "--", "--rules", rules, "--strict"], clean)
        t.check("warning only with --strict: exit code 1", code == 1)

        with open(rules, "w", encoding="utf-8") as fp:
            json.dump({"checks": {"tri_cuont": {"max": 1}}}, fp)
        code, out = blender(exe, ["--python", SCRIPT, "--", "--rules", rules], clean)
        t.check("misspelled check name: exit code 2", code == 2 and "unknown check" in out, out[-800:])
        code, out = blender(exe, ["--python", SCRIPT, "--", "--preset", "nope"], clean)
        t.check("unknown preset: exit code 2", code == 2, out[-800:])
    finally:
        if not keep:
            shutil.rmtree(work, ignore_errors=True)

    print("\n%s" % ("ALL OK" if not t.failed else "%d FAILED" % t.failed))
    return 1 if t.failed else 0


if __name__ == "__main__":
    sys.exit(main())
