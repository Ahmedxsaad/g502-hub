#!/usr/bin/env python3
"""Read what an owner of another mouse sent from hidpp_probe.py, and say what supporting it takes.

    tools/new_mouse.py g502-hub-report.md [--buttons g502-hub-buttons.md] [--fixture tests/fixtures/onboard-PID-probe.json]

Paste the text from the GitHub issue into files first (the <details> wrapping and ``` fences
are fine). It prints:

  - which HID++ features G502 Hub relies on the mouse has, and what each missing one means,
  - its USB ids (cable, receiver, the mouse's own node behind the receiver),
  - with --buttons, the Model.positions tuple for g502hub/device.py,
  - a starting Model(...) line.

--fixture writes the onboard directory and active profile from the report as a test fixture,
in the format tests/test_models.py loads. Reads only the text files: never touches a device.
See docs/adding-a-mouse.md for the whole process.
"""

import argparse
import importlib.util
import json
import re
import sys
from pathlib import Path

_spec = importlib.util.spec_from_file_location("hidpp_probe", Path(__file__).with_name("hidpp_probe.py"))
probe = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(probe)

KNOWN_FORMATS = {1, 2, 3, 4, 5, 10}  # onboard profile layouts onboard.Profile reads and writes
KNOWN_SECTOR_SIZES = {255, 256}  # HERO / X, Proteus Spectrum
HERO_BUTTONS = 11                # the slots the app's pictures, names and pages know

# What G502 Hub does with each feature, and what it means when the mouse lacks it
FEATURES = [
    ((0x8100,), "Onboard profiles", "required: everything the app edits lives in the mouse's profiles"),
    ((0x2201, 0x2202), "Adjustable DPI", "needed for the DPI range and live DPI changes"),
    ((0x8060, 0x8061), "Report rate", "without it the report rate buttons do nothing"),
    ((0x8110,), "Mouse Button Spy", "without it: no macros run by the app, no toggles, no --buttons test"),
    ((0x8070,), "RGB effects", "without it the Lighting page and live lighting are hidden (like the G502 X)"),
    ((0x1004,), "Unified Battery", "wireless: the battery pill in the top bar"),
    ((0x0005,), "Device name", "used to find the mouse behind a receiver"),
]

HEX_LINE = re.compile(r"^\s*([0-9a-f]{4})\s{2}((?:[0-9a-f]{2} ?)+)\s*$")
PROFILE_LINE = re.compile(r"^\s*profile in sector 0x([0-9A-Fa-f]{4}):\s*$")
FEATURE_LINE = re.compile(r"^\s*(\d+)\s+0x([0-9A-Fa-f]{4})\s+(\d+)\s+(.*)$")
NODE_LINE = re.compile(r"^\s*(/dev/hidraw\d+)\s+([0-9a-f]{4}):([0-9a-f]{4})\s+(.*?)\s+\((.*)\)\s*$")
ONBOARD_LINE = re.compile(r"Onboard memory: profile format (\d+), (\d+) sectors of (\d+) B, (\d+) profiles "
                          r"\(\+(\d+) in ROM\), (\d+) buttons")


def parse_report(text):
    """{"nodes": [(path, vid, pid, name, driver)], "devices": [{...} per mouse section]}."""
    nodes, devices = [], []
    node_pid, dev, dump = None, None, None
    for raw in text.splitlines():
        line = raw.rstrip()
        m = NODE_LINE.match(line)
        if m and dev is None:
            nodes.append((m[1], int(m[2], 16), int(m[3], 16), m[4], m[5]))
            continue
        if line.startswith("G502 Hub probe report"):
            dev = dump = None  # a second report pasted after the first
            continue
        if line.startswith("== "):
            parts = line.split()
            node_pid = int(parts[2].split(":")[1], 16) if len(parts) > 2 and ":" in parts[2] else None
            dev = dump = None
            continue
        if line.startswith("-- "):
            dev = {"where": line[3:].split(":")[0], "node_pid": node_pid, "features": {}, "details": {},
                   "sectors": {}}
            devices.append(dev)
            dump = None
            continue
        if NODE_LINE.match(line) and dump is None:
            continue  # a node list of a second report pasted in the same issue
        if dev is None:
            continue
        if line.startswith("The same device as"):
            devices.remove(dev)
            dev = None
            continue
        if line.startswith("Name: "):
            dev["name"] = line[6:]
        elif FEATURE_LINE.match(line) and dump is None:
            m = FEATURE_LINE.match(line)
            dev["features"][int(m[2], 16)] = m[4]
        elif (m := ONBOARD_LINE.search(line)):
            dev["onboard"] = dict(zip(("format", "sectors", "sector_size", "profiles", "rom_profiles", "buttons"),
                                      map(int, m.groups())))
        elif line.strip().startswith("description:"):
            dev["description"] = line.split(":", 1)[1].strip()
        elif "active profile in sector" in line:
            dev["active_sector"] = int(line.rsplit(" ", 1)[1], 16)
        elif line.strip() in ("directory:", "active profile:") or PROFILE_LINE.match(line):
            dump = bytearray()
            if (m := PROFILE_LINE.match(line)):  # host mode: the profile the directory lists (#17)
                sector = int(m[1], 16)
            else:
                sector = 0 if line.strip() == "directory:" else dev.get("active_sector", 1)
            dev["sectors"][sector] = dump
        elif dump is not None and HEX_LINE.match(line):
            dump += bytes.fromhex(HEX_LINE.match(line)[2])
        elif ": " in line and not line.startswith(" "):
            dump = None
            label, value = line.split(": ", 1)
            dev["details"][label] = value
        else:
            dump = None
    # An issue often holds two reports (say main and a test branch): keep one of each
    unique = {}
    for d in devices:
        unique.setdefault((d.get("name"), d["where"], d["node_pid"]), d)
    return {"nodes": list(dict.fromkeys(nodes)), "devices": list(unique.values())}


def parse_buttons(text):
    """(mouse name, button count, [(question, [bits])]) from --buttons output."""
    name, count, answers = "?", 0, []
    for line in text.splitlines():
        if (m := re.match(r"\s*Button test: (.*), (\d+) buttons", line)):
            name, count = m[1], int(m[2])
        elif (m := re.match(r"^\s{2}(\S.*?)\s{2,}(?:button ([\d, ]+)|skipped)\s*$", line)):
            bits = [int(b) for b in m[2].split(",")] if m[2] else []
            answers.append((m[1], bits))
    return name, count, answers


def positions_from_buttons(count, answers):
    """(positions tuple with None where unknown, notes): for each of the mouse's button slots, the HERO
    slot of the same button, which picks its name, its badge and its spot on the picture."""
    positions = [None] * count
    notes = []
    extra_bits = []
    for question, bits in answers:
        guide = next((i for i, q in enumerate(probe.BUTTON_GUIDE) if q == question), None)
        if guide is None:
            extra_bits += bits
            continue
        if len(bits) > 1:
            notes.append(f"'{question}' set several bits ({bits}): ask them to run it again")
        for bit in bits[:1]:
            if bit < count:
                positions[bit] = probe.GUIDE_HERO_SLOTS[guide]
    free_slots = [s for s in range(HERO_BUTTONS) if s not in positions]
    free_bits = [b for b in extra_bits if b < count and positions[b] is None]
    if len(free_slots) == 1 and len(free_bits) == 1:
        positions[free_bits[0]] = free_slots[0]
        notes.append(f"button {free_bits[0]} ('another button') guessed as HERO slot {free_slots[0]} "
                     f"(the one left over, G9 behind the wheel on a G502): confirm with the owner")
    elif free_bits:
        notes.append(f"extra buttons {free_bits} have no HERO spot: they need a name, a badge and a place "
                     f"on the picture (gui/labels.py, gui/mouse_view.py, gui/photo.py)")
    unpressed = [b for b in range(count) if positions[b] is None and b not in free_bits]
    if unpressed:
        notes.append(f"buttons {unpressed} were never pressed (wheel scroll? a button they skipped?)")
    return positions, notes


def fixture_from(dev, source):
    return {
        "source": source,
        "description": dev.get("description", ""),
        "sector_size": dev["onboard"]["sector_size"],
        "active_sector": f"0x{dev.get('active_sector', 1):04X}",
        # Which HID++ features it has: tools/screenshots.py --models lights the picture only with 0x8070
        "features": [f"0x{fid:04X}" for fid in sorted(dev["features"])],
        "sectors": {f"0x{n:04X}": bytes(data).hex() for n, data in sorted(dev["sectors"].items())},
    }


def triage(report, buttons=None):
    lines = []
    for dev in report["devices"]:
        lines.append(f"Mouse: {dev.get('name', '?')}  ({dev['where']}, node {dev['node_pid'] or 0:04x})")
        for fids, label, meaning in FEATURES:
            fid = next((f for f in fids if f in dev["features"]), fids[0])
            has = fid in dev["features"]
            lines.append(f"  {'yes' if has else 'NO ':3}  0x{fid:04X} {label:<18} {'' if has else meaning}".rstrip())
        o = dev.get("onboard")
        if o:
            fmt = "known" if o["format"] in KNOWN_FORMATS else "UNKNOWN: onboard.Profile needs this layout first"
            size = "known" if o["sector_size"] in KNOWN_SECTOR_SIZES else "new size: check write_sector and sharing"
            btn = "like the HERO" if o["buttons"] == HERO_BUTTONS else "differs from the HERO's 11: needs UI work"
            lines += [f"  profile format {o['format']} ({fmt})",
                      f"  {o['sectors']} sectors of {o['sector_size']} B ({size}), "
                      f"{o['profiles']} profiles + {o['rom_profiles']} in ROM",
                      f"  {o['buttons']} buttons ({btn})"]
        for label in ("DPI", "Report rate", "Button spy", "Battery", "LED zones"):
            if label in dev["details"]:
                lines.append(f"  {label}: {dev['details'][label]}")
        lines.append("")
    ids = list(dict.fromkeys((pid, name, driver) for _, _, pid, name, driver in report["nodes"]))
    # A node the mouse answered on as "on its cable" is its cable, even when the kernel's
    # hid-logitech-hidpp holds it (the G502 X PLUS and G502 LIGHTSPEED, #19, #22)
    corded = {d["node_pid"] for d in report["devices"] if d["where"] == "on its cable"}

    def kind_of(pid, driver):
        if pid in corded:
            return "cable"
        return {"logitech-djreceiver": "receiver", "logitech-hidpp-device": "node"}.get(driver, "cable")
    if ids:
        lines.append("USB ids (for MODELS / RECEIVERS in g502hub/device.py and the udev rule):")
        for pid, name, driver in ids:
            kind = {"receiver": "receiver: RECEIVERS + an ATTRS line in the rule",
                    "node": "the mouse's own node behind a receiver: MODELS + a KERNELS line",
                    "cable": "a cable (or another device): MODELS + an ATTRS line"}[kind_of(pid, driver)]
            lines.append(f"  046d:{pid:04x}  {name}  ({driver}): {kind}")
        lines.append("")
    if buttons:
        name, count, answers = buttons
        positions, notes = positions_from_buttons(count, answers)
        shown = ", ".join("?" if p is None else str(p) for p in positions)
        lines.append(f"Button map from --buttons ({name}, {count} buttons):")
        lines.append(f"  positions=({shown})")
        lines += [f"  note: {n}" for n in notes]
        lines.append("")
    name = report["devices"][0].get("name", "NAME") if report["devices"] else "NAME"
    cables = [pid for pid, _, d in ids if kind_of(pid, d) == "cable"]
    nodes = [pid for pid, _, d in ids if kind_of(pid, d) == "node"]
    receivers = [pid for pid, _, d in ids if kind_of(pid, d) == "receiver"]
    positions = "..."
    if buttons:
        pos, _ = positions_from_buttons(buttons[1], buttons[2])
        if None not in pos:
            positions = "(" + ", ".join(map(str, pos)) + ")"

    def hexes(pids):
        return "(" + ", ".join(f"0x{p:04X}" for p in pids) + ("," if len(pids) == 1 else "") + ")"
    device_id = f"046d:{cables[0]:04x}" if cables else "046d:????"
    lines.append("Start from (g502hub/device.py, in ALL_MODELS):")
    lines.append(f'  NEW = Model("{name}", "{device_id}",')
    lines.append(f"              positions={positions}, photo=\"...\",")
    lines.append(f"              cable={hexes(cables)}, nodes={hexes(nodes)}, receivers={hexes(receivers)})")
    if not cables:
        lines.append("  No cable in this report: its id names the profile files. Ask for a --report on the cable.")
    if len(nodes) > 1:
        lines.append("  Several devices sit behind the receiver: keep only the mouse's own node in nodes=.")
    lines.append("then python3 -m g502hub.udev > udev/70-g502-hub.rules, and docs/adding-a-mouse.md.")
    return lines


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("report", help="the --report text (g502-hub-report.md)")
    ap.add_argument("--buttons", help="the --buttons text (g502-hub-buttons.md)")
    ap.add_argument("--fixture", help="write the onboard memory from the report here, as a test fixture")
    ap.add_argument("--source", default="", help="where it came from, for the fixture (e.g. 'issue #6')")
    args = ap.parse_args()
    report = parse_report(Path(args.report).read_text())
    if not report["devices"]:
        sys.exit("No device in that report: did the probe reach the mouse? (wireless mice must be awake)")
    buttons = parse_buttons(Path(args.buttons).read_text()) if args.buttons else None
    print("\n".join(triage(report, buttons)))
    if args.fixture:
        dev = next((d for d in report["devices"] if d.get("onboard") and d["sectors"]), None)
        if dev is None:
            sys.exit("The report has no onboard memory dump to make a fixture from.")
        source = f"hidpp_probe.py --report, {dev.get('name', '?')}" + (f" ({args.source})" if args.source else "")
        Path(args.fixture).write_text(json.dumps(fixture_from(dev, source), indent=2) + "\n")
        print(f"\nWrote {args.fixture}")


if __name__ == "__main__":
    main()
