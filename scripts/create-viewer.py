#!/usr/bin/env python3
"""Build a self-contained BOM and board viewer from build outputs."""

import base64
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "scripts" / "viewer"
OUTPUT = ROOT / "output"
SVG = "{http://www.w3.org/2000/svg}"
ET.register_namespace("", "http://www.w3.org/2000/svg")
ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")


def inline_svg(path, side):
    root = ET.parse(path).getroot()
    if root.tag != SVG + "svg":
        raise ValueError(f"{path} is not an SVG document")

    ids = {}
    for element in root.iter():
        old_id = element.get("id")
        if old_id:
            if old_id in ids:
                raise ValueError(f"Duplicate SVG ID {old_id!r} in {path}")
            ids[old_id] = f"{side}-{old_id}"
            if "footprint" in element.get("class", "").split():
                element.set("data-reference", old_id)
            element.set("id", ids[old_id])

    def replace_urls(value):
        def replace(match):
            reference = match.group(1)
            if reference not in ids:
                raise ValueError(f"Missing SVG ID {reference!r} in {path}")
            return f"url(#{ids[reference]})"

        return re.sub(r"url\(\s*#([^\s)]+)\s*\)", replace, value)

    for element in root.iter():
        for name, value in element.attrib.items():
            if name.endswith("}href") or name == "href":
                if value.startswith("#"):
                    reference = value[1:]
                    if reference not in ids:
                        raise ValueError(f"Missing SVG ID {reference!r} in {path}")
                    value = f"#{ids[reference]}"
            element.set(name, replace_urls(value))
        if element.tag == SVG + "style":
            css = replace_urls(element.text or "")
            rules = re.findall(r"([^{}]+)\{([^{}]*)\}", css)
            if not rules or re.sub(r"[^{}]+\{[^{}]*\}", "", css).strip():
                raise ValueError(f"Unsupported SVG stylesheet in {path}")
            element.text = "\n".join(
                ", ".join(f"#{side}-board {selector.strip()}" for selector in selectors.split(","))
                + " {" + declarations + "}"
                for selectors, declarations in rules
            )
    return ET.tostring(root, encoding="unicode")


def build_viewer():
    template = (ASSETS / "viewer.html").read_text(encoding="utf-8")
    bom = json.loads((OUTPUT / "bom.json").read_text(encoding="utf-8-sig"))
    if not isinstance(bom, list):
        raise ValueError("BOM must be a JSON array")

    license_text = (ASSETS / "OFL.txt").read_text(encoding="utf-8")
    if "</script" in license_text.lower():
        raise ValueError("Font license cannot be embedded in a script element")
    values = {
        "FONT_LICENSE": license_text,
        "FONT_REGULAR": base64.b64encode(
            (ASSETS / "PT_Sans-Web-Regular.ttf").read_bytes()
        ).decode("ascii"),
        "FONT_BOLD": base64.b64encode(
            (ASSETS / "PT_Sans-Web-Bold.ttf").read_bytes()
        ).decode("ascii"),
        "BOM": json.dumps(bom, ensure_ascii=True).replace("<", "\\u003c"),
        "FRONT": inline_svg(OUTPUT / "board-front.svg", "front"),
        "BACK": inline_svg(OUTPUT / "board-back.svg", "back"),
    }
    pattern = re.compile(r"@@(FONT_LICENSE|FONT_REGULAR|FONT_BOLD|BOM|FRONT|BACK)@@")
    for name in values:
        if template.count(f"@@{name}@@") != 1:
            raise ValueError(f"Template must contain exactly one @@{name}@@ placeholder")
    result = pattern.sub(lambda match: values[match.group(1)], template)
    target = OUTPUT / "viewer.html"
    target.write_text(result, encoding="utf-8")
    return target


def main():
    try:
        target = build_viewer()
    except (OSError, ValueError, ET.ParseError) as error:
        print(f"Could not build viewer: {error}", file=sys.stderr)
        return 1
    print(target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
