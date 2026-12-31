"""Extra lifecycle checks using only the Core ARM simulator. See docs/stability.md."""

import os
import shutil
import sys
import tempfile
from pathlib import Path

app = Path(__file__).resolve().parents[2]
source = app / "carplay-core/tests/test_unit.py"
pkg = app / "build/pkg"
modes = {
    "ack": "busy",
    "shutdown": "lateend",
    "ownership": "rival",
    "handles": "gone",
    "slowcopy": "stopcopy",
}
if len(sys.argv) != 2 or sys.argv[1] not in modes:
    sys.exit("Choose one of: " + ", ".join(modes))
mode = sys.argv[1]
s = source.read_text()


def edit(before, after, expected=1):
    global s
    if s.count(before) != expected:
        sys.exit("Emulator changed, missing: " + before[:50])
    s = s.replace(before, after)


if mode == "slowcopy":
    edit("now + 400, None, Held.done", "now + 800, None, Held.done")
elif mode == "ack":
    # The receiver posts the result before it drops its mutex. Delay its
    # final step past 1000 ms. Simulate the OS rejecting an unowned release.
    edit("now + 2, c.answered", "now + 1200, c.answered", expected=2)
    edit(
        'elif n == "ReleaseMutex": held.remove(files[arg(0)]); r = 1',
        """elif n == "ReleaseMutex":
        if files[arg(0)] not in held:
            invalid_releases.append(now)
            r = 0
        else:
            held.remove(files[arg(0)])
            r = 1""",
    )
    edit(
        "globals()[STORY]()",
        """
invalid_releases = []
connected()
press(2, 1)
advance(10800)
check("no attempt to release an unowned mutex", not invalid_releases, invalid_releases)
check("receiver no longer waiting for completion", not Car.waits, (Car.waits, props["live"]))
""",
    )
elif mode == "shutdown":
    # Hold the menu mutex during normal app shutdown while the queue reads free.
    edit(
        "globals()[STORY]()",
        """
connected()
live()
advance(1000)
Car.locked = True
end_it()
advance(6000)
clean = "exit 0" in the_log()
owner = Car.get(Car.SCREEN + 0x1C)
print("exit_0, owner, decoder_freed:", clean, owner, Decoder.freed)
check("no clean exit while phone still owns screen", not clean or owner == 0)
check("no clean exit before decoder release", not clean or Decoder.freed > 0)
""",
    )
elif mode == "ownership":
    # Existing rival test, except the ownership mutex fails to open.
    edit(
        'elif n == "CreateMutexW": r = handle',
        """elif n == "CreateMutexW" and arg(2) and wstr(arg(2)) == "CarPlayCoreOwner":
        r = 0
        last_error = 8
    elif n == "CreateMutexW": r = handle""",
    )
else:
    edit(
        "globals()[STORY]()",
        """
def handle_counts():
    return tuple(sum(value == name for value in files.values()) for name in (
        'DiPO.exe', 'UI_FUNCDB_SHAREDINFO_MEMORY', 'UI_FUNCDB_QUEUE_FUNCTION_07',
        'mutex UI_FUNCDB_QUEUE_SYNC_FUNCTION_07', 'event UI_FUNCDB_SERVER_FUNCWAIT_07', 'event EVHANDLER_EVNAME_7'))
connected()
live()
counts = [handle_counts()]
for i in range(3):
    Car.lives = False
    running.remove("DiPO.exe")
    advance(3000)
    check("receiver disappearance detected", now_is("car", "live") == (0, 0), props)
    Car.lives = True
    running.insert(2, "DiPO.exe")
    Car.stop()
    Car.begin()
    Car.connect()
    check("receiver reconnected", until(lambda: props["car"] == 2, 5000), props)
    press(2, 1)
    check("live after restart", until(lambda: props["live"] == 2, 6000), props)
    counts.append(handle_counts())
print("handle counts by generation:", counts)
check("handle counts stable after repeated receiver restart", counts[-1] == counts[0], counts)
""",
    )

with tempfile.TemporaryDirectory(prefix="borealis-lifecycle-") as temp:
    testpkg = Path(temp, "pkg")
    shutil.copytree(pkg, testpkg)
    os.environ["APP_PKG"] = str(testpkg)
    sys.argv = [str(source), modes[mode]]
    exec(  # noqa: S102 - only the checked-in simulator and fixed scenarios
        compile(s, str(source), "exec"),
        {"__file__": str(source), "__name__": "__main__"},
    )
