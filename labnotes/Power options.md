There are two considerations here:
1. Are we powered by USB or an external source?
2. Are the GPIO ports operating at 5V or 3V3?

VCC and AVCC are always routed together. AVCC through L/C filters.
UCAP always has a 1uF capacitor to ground.

USB power pins are:

* UVCC: Input supply voltage to the USB Pads internal regulator
* UCAP: Output supply voltage from the USB Pads internal regulator



For USB power:

* **UVCC** to VBUS.
* VCC/AVCC to VBUS, either direct or through a 3V3 regulator.

For self power at 5V:

* UVCC to VCC/AVCC only

For self power at 3V3:

* UVCC left unconencted
* UCAP to VCC/AVCC
