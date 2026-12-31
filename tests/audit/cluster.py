"""Extra cluster checks using only the Core ARM simulator. See docs/stability.md."""

import os
import shutil
import sys
import tempfile
from pathlib import Path

checks = {
    "stale": """
before = Dim.screen(Dim.shown())
last_frame = Dim.led[-1][0]
advance(15000)
report('quiet connection')
print('Time since last simulated frame in ms', now - last_frame,
      'unchanged', before == Dim.screen(Dim.shown()))
check('center CarPlay still live', props['live'] == 2)
check('simulated cluster link left open with no new frames', Dim.alive and Dim.given == 20)
check('stop claiming live navigation and yield the layer during long silence',
      props['dim'] != 5 and not Dim.on_ours())
""",
    "shutdown": """
end_it()
report('clean exit')
check('the app returned success', 'exit 0' in the_log())
check('factory layer restored', Dim.untouched())
check('no false crash marker after clean shutdown', not marked('soft-try'))
""",
    "ownership": """
prior = [Dim.screen(a) for a in Dim.CAR]
# Emulate the factory hiding its previously visible map.
w32(Dim.DU + 0x11024, 0)
advance(300)
report('after factory hide')
check('the factory layer stays hidden', u32(Dim.DU + 0x11024) == 0)
press(4, 0)
advance(600)
report('after map disabled')
after = [Dim.screen(a) for a in Dim.CAR]
print('Original map buffers zeroed', [not any(buf) for buf in after])
check('preserve original map contents', after == prior)
check('preserve the factory visibility choice on exit', u32(Dim.DU + 0x11024) == 0)
""",
    "retries": """
for i in range(5):
    advance(2400)
    Dim.alive = False
    Dim.sent.clear()
    Car.unplug()
    advance(1000)
    Dim.server()
    advance(200)
    Dim.connect(pictures=20)
    # Emulate the display request arriving a little before the phone session.
    advance(220)
    Car.connect()
    advance(1200)
    press(2, 1)
    advance(1000)
    report('reconnect ' + str(i+1))
    if props['dim'] == -1:
        break
    check('successful short session', props['dim'] == 5 and Dim.on_ours())
check('short successful connections must not erase map preference',
      props['dim'] != -1 and marked('dim-60'))
""",
}

setup = r"""
def marked(name):
    return os.path.exists(real(HOME + 'data\\' + name))

def report(step):
    print(step, 'ms', now, 'sent', Dim.given, 'conn', Dim.alive,
          'dim', props.get('dim'), 'center', props.get('live'),
          'ours', Dim.on_ours(), 'visibility', hex(u32(Dim.DU + 0x11024)),
          'soft-try', marked('soft-try'), 'dim-60', marked('dim-60'))

map_on(60, pictures=20)
advance(1200)
live()
check('initial map appears', until(lambda: props['dim'] == 5 and Dim.on_ours(), 3000), props)
advance(500)
report('initial')
if fails or Dim.given != 20:
    sys.exit('Failed to establish initial map')
"""

if len(sys.argv) != 2 or sys.argv[1] not in checks:
    sys.exit("Choose " + ", ".join(checks))
probe = sys.argv[1]
app = Path(__file__).resolve().parents[2]
source = app / "carplay-core/tests/test_unit.py"
pkg = app / "build/pkg"
script = source.read_text()
entry = "globals()[STORY]()"
if script.count(entry) != 1:
    sys.exit("Unsupported emulator version")
# Override just the story dispatch in memory. The app and tests stay on disk unchanged.
script = (
    script.split(entry)[0] + setup + checks[probe] + "\nsys.exit(1 if fails else 0)\n"
)
with tempfile.TemporaryDirectory(prefix="borealis-dim-audit-") as folder:
    tmp_pkg = Path(folder, "pkg")
    shutil.copytree(pkg, tmp_pkg)
    os.environ["APP_PKG"] = str(tmp_pkg)
    sys.argv = [str(source), "map"]
    exec(  # noqa: S102 - only the checked-in simulator and fixed scenarios
        compile(script, str(source), "exec"),
        {"__file__": str(source), "__name__": "__main__"},
    )
