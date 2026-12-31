"""Check native window requests using the packaged ARM app and fake system UI."""

import os
import sys
import tempfile
from pathlib import Path

app = Path(__file__).resolve().parents[2]
core = app / "carplay-core"
harness = core / "tests" / "test_unit.py"
pkg = app / "build" / "pkg"
if not (pkg / "ManifestFile.ini").is_file():
    raise RuntimeError("Build the app first")
os.environ["APP_PKG"] = str(pkg)
sys.argv = [str(harness), "show"]


def probe(mode):
    test = harness.read_text()
    test = test[: test.index('print("----", CASE)')]

    def replace(before, after):
        nonlocal test
        if test.count(before) != 1:
            raise RuntimeError("Emulator changed: " + before)
        test = test.replace(before, after)

    replace('UNIT = os.path.join(os.path.dirname(PKG), "test", CASE)', "UNIT = TEMP")
    replace(
        '    elif n == "LoadLibraryW": r = handle(wstr(arg(0)))',
        """    elif n == "LoadLibraryW" and mode=="no_hmi" and wstr(arg(0))=="IVIExtension.dll": r=0; fault.append("missing IVIExtension")
    elif n.startswith("?connect@") and mode=="no_did" and cstr(arg(2))[1:]=="notifyDidSetWidgetState()": w32(arg(0),0); r=arg(0); fault.append("widget change signal failed")
    elif n.startswith("?rootObject") and mode=="no_root": r=0; fault.append("root missing")
    elif n.startswith(("?requestActivate@","?show@QWindow","?requestFullScreenView@")): observed.append((n.split("@")[0],round(now),props.get("layoutState"),props.get("lent"))); r=0
    elif n == "LoadLibraryW": r = handle(wstr(arg(0)))""",
    )
    if mode == "no_frame":
        replace(
            'if updates: updates = 0; emit("afterRendering()"); emit("frameSwapped()")',
            'if updates: updates = 0; emit("afterRendering()")',
        )
    test += """
start()
if mode=="active_loan":
    place(4); Car.connect(); advance(1300); live(); advance(500); Car.menu(0); advance(1000); place(3); advance(300)
    assert props["lent"] == 1,props
    emit("fullScreenAsked()")
elif mode=="no_frame":
    place(4); Car.connect(); advance(1300); press(2,1); advance(1200); Car.menu(0); advance(5000)
    assert props["lent"] == 1,props
elif mode!="control":
    assert fault
if fails: raise RuntimeError(fails)
print(mode, "initial state granted=3", "reported layout",props.get("layoutState"),"requests",observed)
if mode == "control": result=props.get("layoutState")==3 and len(observed)>=1
elif mode in ("active_loan","no_frame"): result=not [e for e in observed if e[3]==1]
else: result=not observed
"""
    with tempfile.TemporaryDirectory() as temp:
        namespace = {
            "mode": mode,
            "observed": [],
            "fault": [],
            "TEMP": temp + "/test",
            "__file__": str(harness),
        }
        exec(compile(test, str(harness), "exec"), namespace)  # noqa: S102 - checked-in simulator
        return namespace["result"]


results = {
    mode: probe(mode)
    for mode in ("control", "no_hmi", "no_root", "no_did", "active_loan", "no_frame")
}
print(results)
sys.exit(0 if all(results.values()) else 1)
