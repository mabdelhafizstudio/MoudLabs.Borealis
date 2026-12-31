"""Desktop audit of automatic fullscreen requests in the packaged page. No vehicle I/O."""

import os
import sys
import time
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_QUICK_BACKEND"] = "software"
from PySide6.QtCore import QUrl, qVersion
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest

app = QGuiApplication([])
source = Path(__file__).resolve().parents[2] / "build/pkg/qml/main.qml"
print("Qt", qVersion(), source)


def probe(name, steps, expected):
    view = QQuickView()
    view.setSource(QUrl.fromLocalFile(str(source)))
    view.show()
    root = view.rootObject()
    if root is None:
        raise RuntimeError(view.errors())
    events = []
    start = time.monotonic()

    def observe():
        events.append(
            {
                "ms": round((time.monotonic() - start) * 1000),
                "layout": root.property("layoutState"),
                "lent": root.property("lent"),
                "car": root.property("car"),
            }
        )

    root.fullScreenAsked.connect(observe)

    def tell(**props):
        for key, value in props.items():
            if not root.setProperty(key, value):
                raise RuntimeError(key)

    def layout(state):
        x, y, w, h, free = (
            (8, 320, 748, 576, 499) if state == 3 else (10, 56, 748, 856, 56)
        )
        tell(safeX=x, safeY=y, safeWidth=w, safeHeight=h, freeY=free, layoutState=state)

    tell(car=2, size=2, dimChip=1, live=2)
    for step in steps:
        if isinstance(step, int):
            QTest.qWait(step)
        elif isinstance(step, str):
            layout(int(step))
        else:
            tell(**step)
    QTest.qWait(620)
    good = len(events) == expected and all(
        e["lent"] != 1 and e["car"] == 2 for e in events
    )
    print(
        "PASS" if good else "FAIL",
        name,
        "expected",
        expected,
        "actual",
        events,
        flush=True,
    )
    view.close()
    view.deleteLater()
    QTest.qWait(20)
    return good


loan = {"lent": 1}
cycle = ["4", loan, 160, "3", 120, {"lent": 2}]
results = [
    probe("single interruption", cycle, 1),
    probe("closed while pending", cycle + [100, "2"], 0),
    probe("second interruption before return", cycle + [100, loan], 0),
    probe("initial opening during interruption", ["2", {"live": 0}, "3", 100, loan], 0),
    probe(
        "disconnect before return", cycle + [100, {"car": 1, "live": 0, "lent": 0}], 0
    ),
    probe("user Home after completed return", cycle + [650, "4", 500, "3"], 1),
]
print(f"{sum(results)}/{len(results)} page checks passed")
sys.exit(0 if all(results) else 1)
