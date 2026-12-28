"""Puts the mouse back on its own profiles if G502 Hub dies while a computer profile is on.

Started by hostmode.Guard as a small process of its own. In host mode the side buttons only work
through the app, so without this a crash would leave them dead until the mouse is replugged. It holds
the mouse open and waits on a pipe: one byte means "all is well, go away", and the pipe closing
without one means the app is gone. Then it sends the reports it was given, and nothing else.

    python3 -I -S hostguard.py FD REPORT_HEX...
"""

import os
import signal
import sys
import time


def main():
    fd, reports = int(sys.argv[1]), [bytes.fromhex(a) for a in sys.argv[2:]]
    # Logging out or closing the terminal ends the app and this together: stay long enough to clean up
    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, signal.SIG_IGN)
    if os.read(0, 1):
        return
    for _ in range(2):  # the mouse may still be busy with the app's last request
        for report in reports:
            try:
                os.write(fd, report)
            except OSError:
                return  # unplugged: that puts it back too
            time.sleep(0.03)


if __name__ == "__main__":
    main()
