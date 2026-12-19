James's ATMega32u4 template
===========================

My goal is to design my own breakout board based on the ATmega32u4
microcontroller used by the Arduino Micro. As well as serving as a breakout
board, it should also function as a template for other projects and a way for me
to familiarise myself with bare-metal programming of this IC.

I have a number of tiny boxes that can accommodate PCBs 4.95cm x 2.95cm in size.
They could probably accommodate 5.0cm x 3.0cm but in the absence of a proper
set of Vernier callipers to get an exact measurement, and to allow for tolerance
in the manufacturing process. JLCPCB specifies a dimension tolerance of ±0.1mm
but other manufacturers may vary. So I'll do 4.9cm x 2.9cm just to be safe.

Run `.\sync-version.ps1` to synchronize `VERSION` with the project, schematic,
and PCB title-block revisions. Use `-Bump major`, `-Bump minor`, or
`-Bump release` to increment the version first. The build checks that all
revisions agree before exporting manufacturing files.

Synchronization requires KiCad's command-line tools and resaves the PCB using
KiCad to regenerate cached text polygons, including text containing revision
variables. Install the fonts used by the board before syncing; KiCad may
substitute missing fonts when regenerating text.

Run `.\build.ps1` to generate the BOM, board SVGs, manufacturing files and
`output\viewer.html`. The build requires Python and KiCad's command-line tools.
The viewer is self-contained and can be opened directly from disk. Hover over a
BOM row or focus its controls to highlight components on the board images;
sourced and placed progress is saved in browser local storage.

To rebuild just the viewer after generating the BOM and board SVGs, run
`python .\scripts\create-viewer.py`. The viewer embeds PT Sans from Google
Fonts under the SIL Open Font License; the license is included in the viewer
and in `scripts\viewer\OFL.txt`.
