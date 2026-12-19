#!/usr/bin/env python3
"""Export an interactive SVG view of one side of the breakout board."""

import argparse
import copy
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path


SVG_NS = "http://www.w3.org/2000/svg"
NUMBER_PATTERN = re.compile(r"[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?")
TOKEN_PATTERN = re.compile(r'\s*(;[^\n]*|"(?:\\.|[^"\\])*"|[()]|[^\s()]+)', re.S)

ET.register_namespace("", SVG_NS)
ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")


def tokenize_sexpr(contents):
    for match in TOKEN_PATTERN.finditer(contents):
        token = match.group(1)
        if token.startswith(";"):
            continue
        if token.startswith('"'):
            yield json.loads(token)
        else:
            yield token


def parse_sexpr(contents):
    tokens = iter(tokenize_sexpr(contents))

    def parse_list():
        result = []
        for token in tokens:
            if token == ")":
                return result
            if token == "(":
                result.append(parse_list())
            else:
                result.append(token)
        raise ValueError("Unexpected end of PCB s-expression.")

    try:
        opening = next(tokens)
    except StopIteration as error:
        raise ValueError("PCB s-expression is empty.") from error
    if opening != "(":
        raise ValueError("PCB s-expression must start with an opening parenthesis.")
    parsed = parse_list()
    try:
        next(tokens)
    except StopIteration:
        return parsed
    raise ValueError("Unexpected data after PCB s-expression.")


def children_named(node, name):
    return [
        child for child in node
        if isinstance(child, list) and child and child[0] == name
    ]


def first_child(node, name):
    return next(iter(children_named(node, name)), None)


def number(value):
    return float(value)


def board_bounds(board):
    for rectangle in children_named(board, "gr_rect"):
        layer = first_child(rectangle, "layer")
        start = first_child(rectangle, "start")
        end = first_child(rectangle, "end")
        if layer and len(layer) > 1 and layer[1] == "Edge.Cuts" and start and end:
            return (
                min(number(start[1]), number(end[1])),
                min(number(start[2]), number(end[2])),
                max(number(start[1]), number(end[1])),
                max(number(start[2]), number(end[2])),
            )
    raise ValueError("Could not determine board bounds from an Edge.Cuts rectangle.")


def footprint_data(board, side):
    footprints = []
    for footprint in children_named(board, "footprint"):
        layer = first_child(footprint, "layer")
        if not layer or len(layer) < 2:
            continue
        on_side = layer[1] == f"{side}.Cu"
        pads = []
        for pad in children_named(footprint, "pad"):
            layers = first_child(pad, "layers")
            if layers and ("*.Mask" in layers or f"{side}.Mask" in layers):
                pads.append(pad)
        if not on_side and not pads:
            continue

        reference = next(
            (
                prop[2]
                for prop in children_named(footprint, "property")
                if len(prop) > 2 and prop[1] == "Reference"
            ),
            None,
        )
        position = first_child(footprint, "at")
        if not reference or not position or len(position) < 3:
            continue

        origin_x = number(position[1])
        origin_y = number(position[2])
        rotation = math.radians(number(position[3]) if len(position) > 3 else 0)
        cos_rotation = math.cos(rotation)
        sin_rotation = math.sin(rotation)
        pad_bounds = []

        pad_centers = []
        for pad in pads:
            pad_at = first_child(pad, "at")
            size = first_child(pad, "size")
            if not pad_at or not size or len(pad_at) < 3 or len(size) < 3:
                continue
            local_x = number(pad_at[1])
            local_y = number(pad_at[2])
            x = origin_x + local_x * cos_rotation + local_y * sin_rotation
            y = origin_y - local_x * sin_rotation + local_y * cos_rotation
            pad_centers.append((x, y))
            pad_rotation = math.radians(
                number(pad_at[3]) if len(pad_at) > 3 else 0
            ) + rotation
            half_width = number(size[1]) / 2
            half_height = number(size[2]) / 2
            extent_x = (
                abs(math.cos(pad_rotation)) * half_width
                + abs(math.sin(pad_rotation)) * half_height
            )
            extent_y = (
                abs(math.sin(pad_rotation)) * half_width
                + abs(math.cos(pad_rotation)) * half_height
            )
            pad_bounds.append(
                (x - extent_x, y - extent_y, x + extent_x, y + extent_y)
            )

        if pad_bounds:
            bounds = (
                min(box[0] for box in pad_bounds) - 2.5,
                min(box[1] for box in pad_bounds) - 2.5,
                max(box[2] for box in pad_bounds) + 2.5,
                max(box[3] for box in pad_bounds) + 2.5,
            )
        else:
            bounds = (
                origin_x - 2.5,
                origin_y - 2.5,
                origin_x + 2.5,
                origin_y + 2.5,
            )

        footprints.append(
            {
                "reference": reference,
                "x": origin_x,
                "y": origin_y,
                "bounds": bounds,
                "pad_centers": pad_centers,
                "on_side": on_side,
            }
        )
    return footprints


def svg_element_center(element):
    tag = element.tag.rsplit("}", 1)[-1]
    if tag == "circle":
        return float(element.get("cx", 0)), float(element.get("cy", 0))
    if tag == "ellipse":
        return float(element.get("cx", 0)), float(element.get("cy", 0))
    if tag == "rect":
        return (
            float(element.get("x", 0)) + float(element.get("width", 0)) / 2,
            float(element.get("y", 0)) + float(element.get("height", 0)) / 2,
        )
    if tag == "line":
        return (
            (float(element.get("x1", 0)) + float(element.get("x2", 0))) / 2,
            (float(element.get("y1", 0)) + float(element.get("y2", 0))) / 2,
        )
    if tag in ("path", "polyline", "polygon"):
        coordinates = [
            float(value)
            for value in NUMBER_PATTERN.findall(
                element.get("d", element.get("points", ""))
            )
        ]
        if len(coordinates) >= 2:
            xs = coordinates[0::2]
            ys = coordinates[1::2]
            return (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    return None


def footprint_for_element(element, footprints, bounds_transform, layer):
    center = svg_element_center(element)
    if center is None:
        return None
    x, y = center
    best = None
    best_distance = float("inf")
    for footprint in footprints:
        if not footprint["on_side"] and not layer.endswith(".Mask"):
            continue
        if layer.endswith((".Paste", ".Mask")):
            candidates = [
                bounds_transform((pad_x, pad_y, pad_x, pad_y))
                for pad_x, pad_y in footprint["pad_centers"]
            ]
            if not candidates:
                continue
            distance = min(math.hypot(x - pad_x, y - pad_y) for pad_x, pad_y, _, _ in candidates)
            if distance > 0.75:
                continue
        else:
            left, top, right, bottom = bounds_transform(footprint["bounds"])
            dx = max(left - x, 0, x - right)
            dy = max(top - y, 0, y - bottom)
            distance = math.hypot(dx, dy)
            if distance > 4.0:
                continue
            distance += math.hypot(
                x - bounds_transform(
                    (footprint["x"], footprint["y"], footprint["x"], footprint["y"])
                )[0],
                y - bounds_transform(
                    (footprint["x"], footprint["y"], footprint["x"], footprint["y"])
                )[1],
            ) * 0.0001
        if distance < best_distance:
            best = footprint
            best_distance = distance
    return best


def style_class(style, style_classes, css_rules, layer):
    if not style:
        return None
    if layer.endswith(".Cu"):
        layer_colour = "var(--copper-colour)"
    elif layer.endswith(".Paste"):
        layer_colour = "var(--paste-colour)"
    elif layer.endswith(".Mask"):
        layer_colour = "var(--exposed-copper-colour)"
    elif layer.endswith(".Silkscreen"):
        layer_colour = "var(--silkscreen-colour)"
    elif layer == "Edge.Cuts":
        layer_colour = "var(--edge-colour)"
    else:
        layer_colour = None

    def replace_colour(match):
        colour = match.group(0)
        if colour.lower() in ("#000000", "#ffffff"):
            return "var(--hole-colour)"
        return layer_colour or colour

    if layer_colour:
        style = re.sub(r"#[0-9a-fA-F]{6}\b", replace_colour, style)
    class_name = style_classes.get(style)
    if class_name:
        return class_name
    class_name = f"kicad-style-{len(style_classes)}"
    style_classes[style] = class_name
    declarations = "; ".join(
        declaration.strip()
        for declaration in style.split(";")
        if declaration.strip()
    )
    css_rules.append(f".{class_name} {{ {declarations}; }}")
    return class_name


def copy_element_with_css(
    source, target, style_classes, css_rules, layer, extra_class=None
):
    copied = ET.SubElement(target, source.tag)
    classes = []
    source_class = source.get("class")
    if source_class:
        classes.extend(source_class.split())
    if extra_class:
        classes.append(extra_class)
    original_style = source.get("style")
    generated_class = style_class(original_style, style_classes, css_rules, layer)
    if generated_class:
        classes.append(generated_class)
    for key, value in source.attrib.items():
        if key not in ("style", "class"):
            copied.set(key, value)
    if classes:
        copied.set("class", " ".join(dict.fromkeys(classes)))
    copied.text = source.text
    copied.tail = source.tail
    for child in source:
        copy_element_with_css(child, copied, style_classes, css_rules, layer)
    return copied


def copy_layer_contents(
    source_root,
    destination,
    layer,
    footprints,
    footprint_groups,
    bounds_transform,
    style_classes,
    css_rules,
):
    layer_group = ET.SubElement(
        destination,
        f"{{{SVG_NS}}}g",
        {"class": f"layer layer-{layer.lower().replace('.', '-')}"},
    )
    if layer.endswith(".Mask"):
        layer_group.set("mask", "url(#exposed-copper-mask)")

    def visit(source, ancestors):
        tag = source.tag.rsplit("}", 1)[-1]
        if tag in ("path", "circle", "ellipse", "rect", "line", "polyline", "polygon"):
            parent_footprint = footprint_for_element(
                source, footprints, bounds_transform, layer
            )
            if parent_footprint:
                target_group = footprint_groups[parent_footprint["reference"]]
                layer_target = next(
                    (
                        group
                        for group in target_group
                        if group.get("class", "").startswith("layer ")
                        and group.get("class", "").endswith(
                            layer.lower().replace(".", "-")
                        )
                    ),
                    None,
                )
                if layer_target is None:
                    layer_target = ET.SubElement(
                        target_group,
                        f"{{{SVG_NS}}}g",
                        {"class": f"layer layer-{layer.lower().replace('.', '-')}"},
                    )
                    if layer.endswith(".Mask"):
                        layer_target.set("mask", "url(#exposed-copper-mask)")
                target = layer_target
            else:
                target = layer_group

            for attributes in ancestors:
                wrapper = ET.SubElement(target, f"{{{SVG_NS}}}g")
                classes = attributes.get("class", "").split()
                generated_class = style_class(
                    attributes.get("style"), style_classes, css_rules, layer
                )
                if generated_class:
                    classes.append(generated_class)
                for key, value in attributes.items():
                    if key not in ("style", "class"):
                        wrapper.set(key, value)
                if classes:
                    wrapper.set("class", " ".join(dict.fromkeys(classes)))
                target = wrapper

            extra_class = "courtyard" if layer.endswith(".Courtyard") else None
            copy_element_with_css(
                source, target, style_classes, css_rules, layer, extra_class
            )
            return

        next_ancestors = ancestors
        if tag == "g":
            next_ancestors = ancestors + [source.attrib]
        for child in source:
            visit(child, next_ancestors)

    for child in source_root:
        if child.tag.rsplit("}", 1)[-1] == "g":
            visit(child, [])


def css_stylesheet(css_rules):
    rules = [
        "svg { --board-colour: #0a2351; --copper-colour: #183966; --exposed-copper-colour: #c3c6c8; --paste-colour: #c3c6c8; --silkscreen-colour: #f0eee3; --edge-colour: #1c3150; --hole-colour: #06152e; }",
        ".board-surface { fill: var(--board-colour); stroke: none; }",
        ".mask-copper { filter: brightness(0) invert(1); }",
        ".layer-f-mask *, .layer-b-mask * { fill-opacity: 1 !important; stroke-opacity: 1 !important; }",
        ".footprint.highlight { filter: drop-shadow(0 0 0.45mm rgba(255, 0, 0, 0.9)); }",
        ".courtyard { display: none; }",
        ".footprint.highlight .courtyard { display: inline; fill: rgba(255, 0, 0, 0.22) !important; fill-opacity: 1 !important; stroke: red !important; stroke-opacity: 1 !important; stroke-width: 0.15 !important; }",
    ]
    return "\n".join(rules + css_rules)


def add_board_surface(root, edge_root):
    outline = None
    for group in edge_root.findall(f"{{{SVG_NS}}}g"):
        for path in group.findall(f"{{{SVG_NS}}}path"):
            if path.get("d", "").rstrip().upper().endswith("Z"):
                if outline is not None:
                    raise ValueError("Multiple closed board outlines found in Edge.Cuts SVG.")
                outline = (group, path)
    if outline is None:
        raise ValueError("No closed board outline found in Edge.Cuts SVG.")
    group, path = outline
    surface = ET.SubElement(root, f"{{{SVG_NS}}}g")
    if group.get("transform"):
        surface.set("transform", group.get("transform"))
    ET.SubElement(
        surface,
        f"{{{SVG_NS}}}path",
        {"class": "board-surface", "d": path.get("d")},
    )


def locate_kicad_cli():
    command = shutil.which("kicad-cli")
    if command:
        return command

    roots = [os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")]
    candidates = []
    for root in filter(None, roots):
        install_root = Path(root) / "KiCad"
        if not install_root.is_dir():
            continue
        for version in install_root.iterdir():
            executable = version / "bin" / "kicad-cli.exe"
            try:
                sort_key = tuple(int(part) for part in version.name.split("."))
            except ValueError:
                continue
            if executable.is_file():
                candidates.append((sort_key, executable))
    if candidates:
        return str(max(candidates, key=lambda candidate: candidate[0])[1])
    raise FileNotFoundError("KiCad command line tool 'kicad-cli' was not found.")


def export_layer(kicad_cli, board_path, output_path, layer, mirror):
    command = [
        kicad_cli,
        "pcb",
        "export",
        "svg",
        "--output",
        str(output_path),
        "--layers",
        layer,
        "--mode-single",
        "--page-size-mode",
        "2",
        "--exclude-drawing-sheet",
        "--check-zones",
    ]
    if mirror:
        command.append("--mirror")
    command.append(str(board_path))
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode:
        detail = result.stderr.strip() or result.stdout.strip()
        raise RuntimeError(
            f"KiCad SVG export for {layer} failed with exit code "
            f"{result.returncode}: {detail}"
        )
    if not output_path.is_file():
        raise RuntimeError(f"KiCad did not create an SVG for layer {layer}.")


def bounds_transform_factory(board_bounds_value, viewbox, mirror):
    min_x, min_y, max_x, max_y = board_bounds_value
    view_x, view_y, view_width, view_height = viewbox
    offset_x = (view_width - (max_x - min_x)) / 2
    offset_y = (view_height - (max_y - min_y)) / 2

    def transform(bounds):
        left, top, right, bottom = bounds
        left -= min_x
        right -= min_x
        top -= min_y
        bottom -= min_y
        if mirror:
            left, right = view_width - right, view_width - left
        return (
            view_x + left + offset_x,
            view_y + top + offset_y,
            view_x + right + offset_x,
            view_y + bottom + offset_y,
        )

    return transform


def parse_viewbox(root):
    values = root.get("viewBox", "").split()
    if len(values) != 4:
        raise ValueError("KiCad SVG has no usable viewBox.")
    return tuple(float(value) for value in values)


def export_board_side(side):
    project_directory = Path(__file__).resolve().parent.parent
    board_path = project_directory / "breakout" / "breakout.kicad_pcb"
    output_directory = project_directory / "output"
    output_path = output_directory / f"board-{side}.svg"
    if not board_path.is_file():
        raise FileNotFoundError(f"PCB file not found: {board_path}")

    kicad_cli = locate_kicad_cli()
    board = parse_sexpr(board_path.read_text(encoding="utf-8"))
    bounds = board_bounds(board)
    footprints = footprint_data(board, side[0].upper())
    layers = [
        f"{side[0].upper()}.Cu",
        f"{side[0].upper()}.Mask",
        f"{side[0].upper()}.Paste",
        f"{side[0].upper()}.Courtyard",
        f"{side[0].upper()}.Silkscreen",
        "Edge.Cuts",
    ]
    output_directory.mkdir(parents=True, exist_ok=True)
    mirror = side == "back"
    style_classes = {}
    css_rules = []

    with tempfile.TemporaryDirectory(prefix="board-svg-") as temporary_directory:
        temporary_path = Path(temporary_directory)
        layer_roots = {}
        for index, layer in enumerate(layers):
            layer_path = temporary_path / f"layer-{index}.svg"
            export_layer(kicad_cli, board_path, layer_path, layer, mirror)
            layer_roots[layer] = ET.parse(layer_path).getroot()

        reference_root = layer_roots[layers[0]]
        root_attributes = {
            key: value
            for key, value in reference_root.attrib.items()
            if key != "viewBox"
        }
        root_attributes["viewBox"] = reference_root.get("viewBox")
        root = ET.Element(f"{{{SVG_NS}}}svg", root_attributes)
        viewbox = parse_viewbox(reference_root)
        bounds_transform = bounds_transform_factory(bounds, viewbox, mirror)
        title = ET.SubElement(root, f"{{{SVG_NS}}}title")
        title.text = f"Breakout board ({side})"
        description = ET.SubElement(root, f"{{{SVG_NS}}}desc")
        description.text = "Add the highlight class to a footprint group to highlight it."

        add_board_surface(root, layer_roots["Edge.Cuts"])
        copper = ET.SubElement(
            root,
            f"{{{SVG_NS}}}g",
            {"class": "copper"},
        )
        footprint_groups = {
            footprint["reference"]: ET.SubElement(
                root,
                f"{{{SVG_NS}}}g",
                {"id": footprint["reference"], "class": "footprint"},
            )
            for footprint in footprints
        }
        copy_layer_contents(
            layer_roots[layers[0]],
            copper,
            layers[0],
            [],
            footprint_groups,
            bounds_transform,
            style_classes,
            css_rules,
        )
        definitions = ET.SubElement(root, f"{{{SVG_NS}}}defs")
        copper_mask = ET.SubElement(
            definitions,
            f"{{{SVG_NS}}}mask",
            {
                "id": "exposed-copper-mask",
                "maskUnits": "userSpaceOnUse",
                "x": str(viewbox[0]),
                "y": str(viewbox[1]),
                "width": str(viewbox[2]),
                "height": str(viewbox[3]),
            },
        )
        mask_copy = copy.deepcopy(copper)
        mask_copy.set("class", "mask-copper")
        copper_mask.append(mask_copy)
        for layer in layers[1:-1]:
            copy_layer_contents(
                layer_roots[layer],
                root,
                layer,
                footprints,
                footprint_groups,
                bounds_transform,
                style_classes,
                css_rules,
            )
        copy_layer_contents(
            layer_roots[layers[-1]],
            root,
            layers[-1],
            [],
            footprint_groups,
            bounds_transform,
            style_classes,
            css_rules,
        )

        style = ET.Element(f"{{{SVG_NS}}}style", {"type": "text/css"})
        style.text = css_stylesheet(css_rules)
        root.insert(0, style)
        ET.ElementTree(root).write(
            output_path, encoding="utf-8", xml_declaration=True
        )

    return output_path


def main():
    parser = argparse.ArgumentParser(
        description="Export an interactive SVG of the front or back of the PCB."
    )
    parser.add_argument("side", choices=("front", "back"))
    arguments = parser.parse_args()
    try:
        output_path = export_board_side(arguments.side)
    except (FileNotFoundError, OSError, RuntimeError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    print(output_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
