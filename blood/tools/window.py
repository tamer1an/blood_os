"""Use the window that blood/tools/try opened: window.py shot NAME | type TEXT | line TEXT | key CODE [CODE...]

`line` presses Enter after the text, and `shot` writes target/NAME.png. Only this computer can reach the window.
"""
import json
import socket
import sys
from pathlib import Path

from vm import Machine


class Window(Machine):
    def __init__(self):
        self.dir = Path(__file__).resolve().parents[2] / "target"
        self.socket = socket.socket(socket.AF_UNIX)
        self.socket.connect(str(self.dir / "try.sock"))
        self.stream = self.socket.makefile("rw")
        json.loads(self.stream.readline())
        self.call("qmp_capabilities")

    def __exit__(self, *_):
        self.socket.close()


def main() -> None:
    if len(sys.argv) < 3 or sys.argv[1] not in ("shot", "type", "line", "key"):
        sys.exit(__doc__)
    action, *values = sys.argv[1:]
    with Window() as window:
        if action == "shot":
            print(window.shot(values[0]))
        elif action == "key":
            window.key(*values)
        else:
            window.type(" ".join(values))
            if action == "line":
                window.key("ret")


if __name__ == "__main__":
    main()
