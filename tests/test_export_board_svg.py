import importlib.util
import shutil
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "export-board-svg.py"
SPEC = importlib.util.spec_from_file_location("export_board_svg", SCRIPT)
export = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(export)
NS = {"svg": export.SVG_NS}


class ExportBoardSvgTests(unittest.TestCase):
    def test_rotated_back_header_has_front_pad_centers(self):
        board = export.parse_sexpr(
            (ROOT / "breakout" / "breakout.kicad_pcb").read_text(encoding="utf-8")
        )
        footprints = export.footprint_data(board, "F")
        header = next(item for item in footprints if item["reference"] == "J3")
        self.assertFalse(header["on_side"])
        self.assertEqual(len(header["pad_centers"]), 17)
        self.assertAlmostEqual(header["pad_centers"][1][0], 130.72)
        self.assertAlmostEqual(header["pad_centers"][1][1], 117.7)

    def test_header_mask_openings_are_grouped_on_both_sides(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project = Path(temp_dir)
            (project / "scripts").mkdir()
            (project / "breakout").mkdir()
            shutil.copyfile(
                ROOT / "breakout" / "breakout.kicad_pcb",
                project / "breakout" / "breakout.kicad_pcb",
            )
            with patch.object(export, "__file__", str(project / "scripts" / SCRIPT.name)):
                for side, prefix in (("front", "f"), ("back", "b")):
                    with self.subTest(side=side):
                        root = ET.parse(export.export_board_side(side)).getroot()
                        self.assertIsNotNone(
                            root.find(".//svg:mask[@id='exposed-copper-mask']", NS)
                        )
                        stylesheet = root.find("svg:style", NS).text
                        self.assertIn(".footprint.highlight .courtyard", stylesheet)
                        for reference in ("J3", "J4"):
                            group = root.find(f".//svg:g[@id='{reference}']", NS)
                            self.assertIsNotNone(group)
                            openings = group.find(
                                f"svg:g[@class='layer layer-{prefix}-mask']", NS
                            )
                            self.assertIsNotNone(openings)
                            self.assertEqual(
                                openings.get("mask"), "url(#exposed-copper-mask)"
                            )
                            circles = openings.findall(".//svg:circle", NS)
                            rings = [
                                circle for circle in circles
                                if abs(float(circle.get("r")) - 0.85) < 0.001
                            ]
                            holes = [
                                circle for circle in circles
                                if abs(float(circle.get("r")) - 0.5) < 0.001
                            ]
                            square_pads = openings.findall(".//svg:path", NS)
                            self.assertEqual(len(rings), 16)
                            self.assertEqual(len(holes), 17)
                            self.assertEqual(len(square_pads), 1)


if __name__ == "__main__":
    unittest.main()
