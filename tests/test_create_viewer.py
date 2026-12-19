import importlib.util
import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location(
    "create_viewer", ROOT / "scripts" / "create-viewer.py"
)
viewer = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(viewer)

SVG = """<svg xmlns="http://www.w3.org/2000/svg">
<style>svg { fill: blue; } .footprint, .courtyard { stroke: red; }</style>
<defs><mask id="mask"><path /></mask></defs>
<g id="J3" class="footprint" mask="url(#mask)"><path class="courtyard" /></g>
</svg>"""


class CreateViewerTests(unittest.TestCase):
    def test_inline_svg_scopes_styles_and_identifiers(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "board.svg"
            path.write_text(SVG, encoding="utf-8")
            root = ET.fromstring(viewer.inline_svg(path, "front"))
            ns = {"s": "http://www.w3.org/2000/svg"}
            group = root.find(".//s:g", ns)
            self.assertEqual(group.get("id"), "front-J3")
            self.assertEqual(group.get("data-reference"), "J3")
            self.assertEqual(group.get("mask"), "url(#front-mask)")
            self.assertIsNotNone(root.find(".//s:mask[@id='front-mask']", ns))
            css = root.find("s:style", ns).text
            self.assertIn("#front-board svg", css)
            self.assertIn("#front-board .footprint, #front-board .courtyard", css)

    def test_inline_svg_rejects_missing_references(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "board.svg"
            path.write_text(SVG.replace("url(#mask)", "url(#missing)"), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Missing SVG ID"):
                viewer.inline_svg(path, "front")

    def test_build_embeds_bom_and_escapes_script_end(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir)
            data = [{"Reference": "C1", "Value": "</script><script>alert(1)</script>"}]
            (output / "bom.json").write_text(json.dumps(data), encoding="utf-8")
            for side in ("front", "back"):
                (output / f"board-{side}.svg").write_text(SVG, encoding="utf-8")
            with patch.object(viewer, "OUTPUT", output):
                result = viewer.build_viewer().read_text(encoding="utf-8")
            self.assertNotIn("</script><script>alert(1)", result)
            self.assertIn(r"\u003c/script>", result)
            self.assertIn('id="front-J3"', result)
            self.assertIn('id="back-J3"', result)
            self.assertIn("SIL OPEN FONT LICENSE", result)
            self.assertIn("data:font/ttf;base64,", result)


if __name__ == "__main__":
    unittest.main()
