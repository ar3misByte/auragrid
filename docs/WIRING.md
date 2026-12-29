# Wiring

| ESP32 pin | Goes to | Notes |
|---|---|---|
| 21, 22 | SDA, SCL of both VL53L0X, AHT20+BMP280 and INA219 | One shared bus |
| 25, 26 | XSHUT of door sensor A (outer), B (inner) | Leave to the board's own pull-up, never drive high |
| 27 | HC-SR501 OUT | Module on 5 V, output is 3.3 V |
| 34 | MQ-135 AO through a divider | 10 kΩ from AO, 20 kΩ to ground |
| 16, 17 | MH-Z19C TX, RX (optional) | Sensor on 5 V |
| 18 | Fan MOSFET module, PWM | 12 V fan on its output |
| 19 | LED MOSFET module, PWM | 12 V strip on its output |
| 13 | SG90 signal | Power from the buck, not the ESP32 |
| 32, 33 | Infrared modules A, B (only if used) | Power them from 3.3 V |
| 4 | DHT11 (only if used) | |

**Power.** 12 V adapter feeds the fan, the LED strip and the LM2596 buck. Set the buck to 5.0 V with a multimeter *before* connecting anything. The buck feeds the servo, PIR and MQ-135. Put a 470 µF capacitor across the servo supply. All grounds join at one point.

**INA219** goes in the 12 V line to the fan: adapter + to VIN+, VIN- to fan +.

**Diode** across the fan, stripe to 12 V. Use a 1N5819: the 1N4007 is too slow for 20 kHz switching.

**Door sensors** sit 10 to 15 cm apart facing across the opening, A outside and B inside. Keep the opening empty for two seconds at power-up while they learn it.

**In the enclosure**, mount the AHT20 at the intake slots, away from the ESP32 and the MQ-135, which both run warm. Then compare with a room thermometer and set `TEMP_OFFSET_C`.
