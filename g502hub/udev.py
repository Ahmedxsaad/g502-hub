"""The permission rule (udev/70-g502-hub.rules), made from the models in device.py.

    python3 -m g502hub.udev > udev/70-g502-hub.rules

gui/system.py installs this text, and tests/test_system.py checks that the file in the
repository is exactly it, so a new Model's ids are covered once the file is regenerated.
"""

import textwrap

from .device import ALL_MODELS, VID

LINE = 'KERNEL=="hidraw*", SUBSYSTEM=="hidraw", {match}, TAG+="uaccess"'


def _usb(pid):
    return LINE.format(match=f'ATTRS{{idVendor}}=="{VID:04x}", ATTRS{{idProduct}}=="{pid:04x}"')


def _node(pid):
    return LINE.format(match=f'KERNELS=="0003:{VID:04X}:{pid:04X}.*"')


def _unique(pids):
    return list(dict.fromkeys(pids))


def rule():
    names = [m.name for m in ALL_MODELS]
    who = ", ".join(names[:-1]) + " and " + names[-1] if len(names) > 1 else names[0]
    head = textwrap.wrap(f"Give the logged-in user access to the HID++ channel of the Logitech {who}, so "
                         "g502-hub can configure the mouse without root. Made from g502hub/device.py by "
                         "`python3 -m g502hub.udev`.", 96)
    lines = [f"# {line}" for line in head]
    lines += ["# Mice on their cable"]
    lines += [_usb(pid) for pid in _unique(p for m in ALL_MODELS for p in m.cable)]
    nodes = _unique(p for m in ALL_MODELS for p in m.nodes)
    if nodes:
        lines += ["# Wireless mice through any receiver (their own, a POWERPLAY mousepad's...): the kernel",
                  "# gives each one a node of its own, under a HID device named after the mouse's id."]
        lines += [_node(pid) for pid in nodes]
    receivers = _unique(p for m in ALL_MODELS for p in m.receivers)
    if receivers:
        lines += ["# Their receivers, for kernels that give the mouse no node of its own."]
        lines += [_usb(pid) for pid in receivers]
    lines += ["# Let it create the virtual keyboard that plays macros run by the app",
              "# (the same rule Steam ships for its controllers).",
              'KERNEL=="uinput", SUBSYSTEM=="misc", TAG+="uaccess", OPTIONS+="static_node=uinput"']
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    print(rule(), end="")
