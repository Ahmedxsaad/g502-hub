"""Per-slot Lua script storage (serialized inside ~/.config/g502-hub/settings.json).

Unlike onboard macros, Logitech mice have no Lua VM in firmware: Lua scripts
always run locally in G502 Hub and follow the active onboard profile slot (1..5).
"""

from dataclasses import dataclass
from pathlib import Path
import xml.etree.ElementTree as ET

SLOTS = (1, 2, 3, 4, 5)


class ScriptImportError(ValueError):
    """Raised when an imported .lua or .xml file cannot be parsed or has no script."""


def _local_tag(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def extract_lgs_xml(text: str) -> str:
    """Extract and unescape the <script> section from a Logitech LGS/G HUB XML profile."""
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise ScriptImportError(f"invalid XML: {exc}") from None

    for elem in root.iter():
        if _local_tag(elem.tag) == "script":
            code = (elem.text or "").replace("\r\n", "\n").replace("\r", "\n")
            if code.strip():
                return code
    raise ScriptImportError("no <script> section found in XML")


def import_file(path) -> str:
    """Read a Lua script from a .lua file or a Logitech LGS .xml profile."""
    p = Path(path)
    raw = p.read_bytes()
    for enc in ("utf-8-sig", "utf-16", "gb18030", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ScriptImportError("could not decode file text")

    stripped = text.lstrip()
    if p.suffix.lower() == ".xml" or stripped.startswith(("<?xml", "<profiles", "<profile")):
        return extract_lgs_xml(text)
    return text.replace("\r\n", "\n").replace("\r", "\n")


@dataclass
class ProfileScript:
    enabled: bool = False
    source: str = ""

    def to_dict(self):
        return {"enabled": bool(self.enabled), "source": str(self.source)}

    @classmethod
    def from_dict(cls, raw):
        if not isinstance(raw, dict):
            return cls()
        return cls(
            enabled=bool(raw.get("enabled", False)),
            source=str(raw.get("source", "")) if raw.get("source") is not None else "",
        )

    def signature(self):
        """Comparable tuple representing whether and what code should run."""
        return (True, self.source) if (self.enabled and self.source.strip()) else (False, "")


def load(raw) -> dict[int, ProfileScript]:
    """Load slot (1..5) -> ProfileScript mapping from saved settings."""
    out = {slot: ProfileScript() for slot in SLOTS}
    if not isinstance(raw, dict):
        return out
    for slot in SLOTS:
        item = raw.get(str(slot))
        if item is None:
            item = raw.get(slot)
        if item is not None:
            out[slot] = ProfileScript.from_dict(item)
    return out


def dump(scripts: dict[int, ProfileScript]) -> dict[str, dict]:
    """Serialize slot -> ProfileScript mapping to JSON-safe dict."""
    return {
        str(slot): scripts[slot].to_dict()
        for slot in SLOTS
        if slot in scripts and (scripts[slot].enabled or scripts[slot].source)
    }
