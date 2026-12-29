#pragma once
// ---- Which parts are fitted? Pick one in each group. ----
#define DOOR_TOF 1        // 1 = two VL53L0X (recommended), 0 = two infrared obstacle modules
#define CLIMATE_AHT20 1   // 1 = AHT20 (or AHT20+BMP280 board), 0 = DHT11
#define AIR_MHZ19C 0      // 1 = MH-Z19C true CO2, 0 = MQ-135 air-quality estimate
#define HAS_INA219 1      // 1 = fan power is measured, 0 = not fitted

// ---- Pins (ESP32 DevKit V1, 30 pin) ----
#define PIN_SDA 21
#define PIN_SCL 22
#define PIN_XSHUT_A 25    // outer sensor, the one people reach first when entering
#define PIN_XSHUT_B 26    // inner sensor
#define PIN_IR_A 32
#define PIN_IR_B 33
#define PIN_PIR 27
#define PIN_DHT 4
#define PIN_MQ135 34      // ADC1: ADC2 pins stop working when Wi-Fi is on
#define PIN_MHZ_RX 16     // ESP32 receives here, wire to sensor TX
#define PIN_MHZ_TX 17
#define PIN_FAN 18
#define PIN_LED 19
#define PIN_SERVO 13
#define PIN_BOOT 0        // hold at power-up for the self-test

// ---- Behaviour ----
#define ADDR_TOF_A 0x30   // default 0x29 is reassigned at every boot
#define ADDR_TOF_B 0x31
#define GHOST_CLEAR_MS (15UL * 60UL * 1000UL)   // use 60UL * 1000UL while filming
#define FAN_MIN_DUTY 30   // percent, below this most 12 V fans stall
#define TEMP_OFFSET_C 0.0f  // set after comparing with a room thermometer
