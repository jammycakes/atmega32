# Design notes

ATmega32u4 data sheet is here:
https://ww1.microchip.com/downloads/en/DeviceDoc/Atmel-7766-8-bit-AVR-ATmega16U4-32U4_Datasheet.pdf
## Organising the symbol

Exposed all the pins on the footprint. The default KiCad symbol hides some of the power pins, which can be problematic because they all need to be connected to their appropriate power supplies and given their own decoupling capacitors in order to balance load across the IC.
## Power connections
 * Pin 14 and 34 are VCC. They go straight to the main power rail.
  * Decoupling capacitors 100nF each.
  * Pins 15, 23, 35 and 43 are all GND.
  * UVCC connection depends on whether the device is powered from the USB port or its own separate power supply, and at what voltage. See section 21.3 of the datasheet for instructions.
  * UCAP to GND via a 1uF capapcitor.
    * Also directly to VCC for 3V self powered applications only.
  * Expose VCC and UVCC on separate header pins.
## A/D Connector
  * Pins AVCC and AVCC1 are for the A/D converter. If the ADC is used, they need to be connected to VCC via a low-pass filter consisting of a 10uH inductor and a 100nF capacitor.
    * ChatGPT claimed that they are not the same: AVCC1 (pin 4) services inputs ADC0-ADC7 (PF0-PF7) while AVCC (pin 24) services inputs ADC8-ADC13 (PD4,6,7; PB4,5,6). This is not clear from the datasheet however; it is probably sufficient to give the two pins a shared inductor but their own decoupling capacitor.
    * Both pins named AVCC accordingly.
    * There is no disadvantage to adding a low-pass filter to AVCC whether we are using A/D conversion or not.
  * AREF is an external reference voltage for the ADC. Expose as a header pin.
## USB connection
  * VBUS to USB VBUS.
    * For USB-powered applications, connect directly to UVCC.
    * For self-powered applications, connect to USB only.
  * UGND to USB UVSS and to device GND.
  * D+ to USB UDP/D+ via a 22R resistor.
  * D- to USB UDM/D- via a 22R resistor.
  * UID is not exposed on the ATmega32U4 so ignore it on the datasheet.
## Crystal oscillator
8MHz or 16MHz crystal. 16MHz needs a +5V power supply
## Recommended components
* Pimoroni 0603 Resistor and Capacitor book
  * https://shop.pimoroni.com/products/smt-smd-0805-resistor-and-capacitor-book?variant=27663754823
  * Standardise on size 0603.
  * Refill from Digikey or Mouser as needed.
  * Note: specify **C0G** or **X7R** capacitor ratings.
* AVCC inductor should be rated at least 100mA, preferably 200 mA or more.
  * DC resistance below 2R. Voltage drop needs to be < 0.3V.
  * Value should be 10uH.
* Crystal oscillator should be Abracon ABM3B, 8 or 16MHz-10-1-U-T.
  * DigiKey listings:
    * 8MHz: https://www.digikey.co.uk/en/products/detail/abracon-llc/ABM3B-8-000MHZ-10-1-U-T/1873167
    * 16MHz: https://www.digikey.co.uk/en/products/detail/abracon-llc/ABM3B-16-000MHZ-10-1-U-T/687817
  * Note these have pads underneath the device, so reflow soldering will probably be needed.
* Load capacitors need to be 2x15pF C0G.
  * This needs to be computed from the crystal oscillator's datasheet and the geometry of the traces. Keep the crystal and the load capacitors as close to each other as possible. 
## Programming connector
Use a Tag-Connect TC2030 (bag o'nails) footprint.
* Available from Tag-Connect here -> https://www.tag-connect.com/product/tc2030-idc-nl
* Use the footprint for the version with legs unless space is at a premium.