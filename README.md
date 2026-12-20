James's ATMega32u4 template
===========================

This is Yet Another Breakout Board for the ATmega32 microcontroller, as used by
the Arduino Micro. As well as serving as a breakout board, it can also function
as a template for other projects built around the same microcontroller. I've
also designed it to familiarise myself with bare-metal programming of this IC
and as a practice exercise for designing and building SMD-based circuits.

![3D render of the board](doc/img/3drender.png)

My design considerations were as follows:

 1. All GPIO pins are exposed as-is and none of them drive onboard LEDs
    (or anything else onboard for that matter). This fixes an annoyance that I
    have with the Arduino Micro, which drives LEDs from pins PB0, PC7 and PD5
    and doesn't even expose PD5 at all.
 2. GPIO pins are grouped together on the pin headers in a coherent order.
    The lower header exposes pins PB0-PB7 and PD0-PD7; the upper header exposes
    pins PC6 and PC7, PE2 and PE6, and PF0-1 and 4-7.
 3. The board has a USB-C connector rather than the Micro-USB connector used by
    the Arduino Micro.
 4. The ICSP programming headers are exposed as a [Tag-Connect TC-2030-NL][1]
    footprint rather than a set of header pins or an IDC connector. This allows
    for a much more compact programming setup.
 5. It should be possible to hand-solder the board. There are one or two
    components that might be a little bit challenging here -- notably the
    crystal and the seriously tiny TPS2116DRL power multiplexer, and some care
    and attention should be paid to the order in which you add the components,
    but I've avoided the QFN version of the microcontroller in favour of the
    larger and more forgiving QFP44 package.

Sourcing and Building
---------------------
The [Bill of Materials](breakout/bom.csv) includes columns for manufacturer part
number and source. For common discrete components (resistors, capacitors, LEDs)
the source contains URLs to component kits that I've built to stock my library.

The build script [build.ps1](build.ps1) runs the ERC and DRC checks and prepares
a set of Gerber files. It requires KiCad 10.0 or later to be installed. The
generated Gerber files are built to [JLCPCB's specifications][2]; I have not
tried them with other PCB manufacturers such as PCBway or EuroCircuits so YMMV.

The board is 4.95cm x 2.95cm in size and designed to fit into miniature project
cases such as [this one][3]. It can also be used on breadboard-based projects
but due to its size two breadboards side by side will be needed.

[1]: https://www.tag-connect.com/product/tc2030-idc-nl
[2]: https://jlcpcb.com/help/article/how-to-generate-gerber-and-drill-files-in-kicad-9
[3]: https://www.amazon.co.uk/Waterproof-Electrical-Distribution-Electronics-Compatible/dp/B0H6HT5PBX/524-5959379-9787819