// AuraGrid edge node. Core 1 senses and controls the room; core 0 handles Wi-Fi, so a slow
// network never makes the door miss a person.
#include <Arduino.h>
#include <ArduinoJson.h>
#include <WebSocketsClient.h>
#include <WiFi.h>
#include <Wire.h>
#include "config.h"
#include "control.h"
#include "secrets.h"
#if DOOR_TOF
#include <VL53L0X.h>
VL53L0X tofA, tofB;
uint16_t lineA = 1200, lineB = 1200;      // closer than this means someone is there
bool tofOk = false;
#endif
#if CLIMATE_AHT20
#include <Adafruit_AHTX0.h>
Adafruit_AHTX0 aht;
#else
#include <DHT.h>
DHT dht(PIN_DHT, DHT11);
#endif
#if HAS_INA219
#include <Adafruit_INA219.h>
Adafruit_INA219 ina;
#endif

enum { CH_FAN = 0, CH_LED = 2, CH_SERVO = 4 };       // separate LEDC timers
struct Reading { int n = 0; bool pir = false; float t = NAN, rh = NAN, co2 = NAN, fan = 0, led = 0, damper = 0, fanW = NAN; uint32_t at = 0; };

DoorCounter door;
RoomControl room;
Inputs in;
Reading live;
float rh = NAN, fanW = NAN, ledNow = 0;
bool climateOk = false, inaOk = false;
float mqR0 = 0;                                       // MQ-135 clean-air resistance, learned after warm-up
portMUX_TYPE mux = portMUX_INITIALIZER_UNLOCKED;
Limits inbox;
bool inboxNew = false;
WebSocketsClient ws;

// ---------- outputs ----------
void setFan(float pct) {
  static float last = 0;
  static uint32_t kick = 0;
  if (pct > 0 && last == 0) kick = millis() + 400;    // short full-power start
  last = pct;
  float duty = pct <= 0 ? 0 : millis() < kick ? 100 : FAN_MIN_DUTY + (100 - FAN_MIN_DUTY) * (clampf(pct, 30, 100) - 30) / 70;
  ledcWrite(CH_FAN, (uint32_t)(duty * 1023 / 100));
}
void setLed(float pct) {                              // eye response is not linear, so square it
  float k = pct / 100;
  ledcWrite(CH_LED, (uint32_t)(k * k * 4095));
}
void setDamper(float deg) {
  float us = 500 + 2000 * clampf(deg, 0, 180) / 180;
  ledcWrite(CH_SERVO, (uint32_t)(us / 20000 * 65535));
}

// ---------- sensors ----------
#if DOOR_TOF
bool startTof() {
  pinMode(PIN_XSHUT_A, OUTPUT); pinMode(PIN_XSHUT_B, OUTPUT);
  digitalWrite(PIN_XSHUT_A, LOW); digitalWrite(PIN_XSHUT_B, LOW);
  delay(20);
  pinMode(PIN_XSHUT_A, INPUT); delay(10);             // released, the board pulls it up to its own 2.8 V
  tofA.setTimeout(60);
  if (!tofA.init()) return false;
  tofA.setAddress(ADDR_TOF_A);
  pinMode(PIN_XSHUT_B, INPUT); delay(10);
  tofB.setTimeout(60);
  if (!tofB.init()) return false;
  tofB.setAddress(ADDR_TOF_B);
  for (VL53L0X* s : {&tofA, &tofB}) { s->setMeasurementTimingBudget(20000); s->startContinuous(); }
  uint32_t a = 0, b = 0;                              // learn the empty doorway
  for (int i = 0; i < 20; i++) { a += min<uint16_t>(tofA.readRangeContinuousMillimeters(), 1700); b += min<uint16_t>(tofB.readRangeContinuousMillimeters(), 1700); }
  lineA = a / 20 * 7 / 10; lineB = b / 20 * 7 / 10;
  Serial.printf("Door ready. Trigger lines: A %u mm, B %u mm\n", lineA, lineB);
  return true;
}
#endif

void readDoor(bool& a, bool& b) {
#if DOOR_TOF
  if (!tofOk) { a = b = false; return; }
  uint16_t da = tofA.readRangeContinuousMillimeters(), db = tofB.readRangeContinuousMillimeters();
  a = da > 20 && da < lineA;                          // 65535 on timeout is "nothing there"
  b = db > 20 && db < lineB;
#else
  a = digitalRead(PIN_IR_A) == LOW;                   // modules pull low on detection
  b = digitalRead(PIN_IR_B) == LOW;
#endif
}

void readClimate() {
#if CLIMATE_AHT20
  sensors_event_t h, t;
  if (climateOk && aht.getEvent(&h, &t)) { in.temp = t.temperature + TEMP_OFFSET_C; rh = h.relative_humidity; }
  else in.temp = rh = NAN;
#else
  float t = dht.readTemperature();
  in.temp = isnan(t) ? NAN : t + TEMP_OFFSET_C;
  rh = dht.readHumidity();
#endif
}

void readAir() {
#if AIR_MHZ19C
  static const uint8_t ask[9] = {0xFF, 1, 0x86, 0, 0, 0, 0, 0, 0x79};
  uint8_t r[9];
  if (Serial2.available() >= 9 && Serial2.readBytes(r, 9) == 9 && r[0] == 0xFF && r[1] == 0x86) {
    uint8_t c = 0;
    for (int i = 1; i < 8; i++) c += r[i];
    if ((uint8_t)(0xFF - c + 1) == r[8]) in.co2 = r[2] * 256 + r[3];
  }
  while (Serial2.available()) Serial2.read();
  Serial2.write(ask, 9);
#else
  uint32_t mv = 0;
  for (int i = 0; i < 16; i++) mv += analogReadMilliVolts(PIN_MQ135);
  float v = mv / 16000.0f * 1.5f;                     // 10k over 20k divider brings 5 V down to 3.3 V
  if (v < .05f) { in.co2 = NAN; return; }             // not wired
  float rs = (5 - v) / v;                             // relative to the load resistor
  if (mqR0 == 0 && millis() > 180000) mqR0 = rs * powf(420 / 116.6f, 1 / 2.769f);   // assume fresh air after 3 min warm-up
  in.co2 = mqR0 > 0 ? clampf(116.6f * powf(rs / mqR0, -2.769f), 400, 5000) : NAN;
#endif
}

// ---------- network, core 0 ----------
void onWs(WStype_t type, uint8_t* data, size_t len) {
  if (type != WStype_TEXT) return;
  JsonDocument d;
  if (deserializeJson(d, data, len) || strcmp(d["type"] | "", "limits")) return;
  Limits l;                                           // clamp everything: the server advises, the node decides
  l.debounce_s = clampf(d["debounce_s"] | 10.0f, 2, 60);
  l.led_occupied = clampf(d["led_occupied"] | 85.0f, 40, 100);
  l.led_vacant = clampf(d["led_vacant"] | 10.0f, 0, 40);
  l.co2_target = clampf(d["co2_target"] | 1000.0f, 700, 1500);
  l.cap = clampf(d["cap"] | 10.0f, 1, 200);
  l.fan_scale = clampf(d["fan_scale"] | 1.0f, .5f, 1);
  l.led_cut = clampf(d["led_cut"] | 0.0f, 0, 30);
  l.expires = millis() + (uint32_t)(clampf(d["ttl_s"] | 0.0f, 0, 60) * 1000);
  portENTER_CRITICAL(&mux); inbox = l; inboxNew = true; portEXIT_CRITICAL(&mux);
}

void sendReading(const Reading& r, bool late) {
  JsonDocument d;
  auto num = [&](const char* k, float v) { if (!isnan(v)) d[k] = roundf(v * 10) / 10; };
  d["headcount"] = r.n; d["pir"] = r.pir;
  num("temp_c", r.t); num("rh_pct", r.rh); num("co2_ppm", r.co2);
  d["co2_kind"] = AIR_MHZ19C ? "ndir" : "estimate";
  num("fan_pct", r.fan); num("led_pct", r.led); num("damper_deg", r.damper); num("fan_w", r.fanW);
  d["rssi"] = WiFi.RSSI();
  if (late) d["late_s"] = (millis() - r.at) / 1000;
  char out[320];
  size_t n = serializeJson(d, out, sizeof out);
  ws.sendTXT(out, n);
}

void netTask(void*) {
  static Reading saved[120];                          // 10 minutes at one every 5 s
  int head = 0, held = 0;
  uint32_t sent = 0, kept = 0, tried = 0;
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  static String path = String("/ws/node?key=") + NODE_KEY;
#if SERVER_TLS
  ws.beginSSL(SERVER_HOST, SERVER_PORT, path.c_str());
#else
  ws.begin(SERVER_HOST, SERVER_PORT, path.c_str());
#endif
  ws.onEvent(onWs);
  ws.setReconnectInterval(4000);
  ws.enableHeartbeat(20000, 5000, 2);
  for (;;) {
    uint32_t now = millis();
    if (WiFi.status() == WL_CONNECTED) ws.loop();
    else if (now - tried > 15000) { tried = now; WiFi.reconnect(); }
    Reading r;
    portENTER_CRITICAL(&mux); r = live; portEXIT_CRITICAL(&mux);
    if (ws.isConnected()) {
      if (now - sent >= 1000) {
        sent = now;
        sendReading(r, false);
        for (int i = 0; i < 4 && held; i++, held--) sendReading(saved[(head - held + 120) % 120], true);
      }
    } else if (now - kept >= 5000) {
      kept = now;
      saved[head] = r; head = (head + 1) % 120; if (held < 120) held++;
    }
    vTaskDelay(pdMS_TO_TICKS(5));
  }
}

// ---------- bench tools ----------
void fanSweep() {                                     // type b: the numbers for the cube-law slide
  Serial.println("\nduty_pct,fan_watts   (duty is not speed: measure rpm too)");
  for (int p : {40, 50, 60, 70, 80, 90, 100}) {
    ledcWrite(CH_FAN, p * 1023 / 100);
    delay(3000);
    float w = 0;
#if HAS_INA219
    if (inaOk) for (int i = 0; i < 50; i++) { w += ina.getPower_mW() / 50000.0f; delay(10); }
#endif
    Serial.printf("%d,%.3f\n", p, w);
  }
}

void selfTest() {
  Serial.println("\n--- Self-test ---");
  readClimate(); readAir();
  Serial.printf("Climate   %s  %.1f C  %.0f %%RH\n", isnan(in.temp) ? "FAIL" : "ok", in.temp, rh);
  Serial.printf("Air       %s  %.0f\n", isnan(in.co2) ? "warming up or not wired" : "ok", in.co2);
#if DOOR_TOF
  Serial.printf("Door      %s\n", tofOk ? "ok" : "FAIL, check XSHUT and I2C wiring");
#endif
  Serial.printf("Fan power %s\n", inaOk ? "ok" : "not found");
  Serial.println("Watch: fan, light, then damper");
  ledcWrite(CH_FAN, 1023); delay(1500); ledcWrite(CH_FAN, 0);
  for (int p = 0; p <= 100; p += 5) { setLed(p); delay(40); }
  setLed(0);
  for (int a : {0, 90, 0}) { setDamper(a); delay(700); }
  Serial.println("--- Done ---\n");
}

void setup() {
  Serial.begin(115200);
  Wire.begin(PIN_SDA, PIN_SCL, 400000);
  pinMode(PIN_PIR, INPUT); pinMode(PIN_BOOT, INPUT_PULLUP);
  ledcSetup(CH_FAN, 20000, 10); ledcAttachPin(PIN_FAN, CH_FAN);
  ledcSetup(CH_LED, 1000, 12); ledcAttachPin(PIN_LED, CH_LED);
  ledcSetup(CH_SERVO, 50, 16); ledcAttachPin(PIN_SERVO, CH_SERVO);
  setFan(0); setLed(10); setDamper(10);
#if DOOR_TOF
  tofOk = startTof();
  if (!tofOk) Serial.println("Door sensors not found. Counting is off.");
#else
  pinMode(PIN_IR_A, INPUT_PULLUP); pinMode(PIN_IR_B, INPUT_PULLUP);
#endif
#if CLIMATE_AHT20
  climateOk = aht.begin();
#else
  dht.begin();
#endif
#if HAS_INA219
  inaOk = ina.begin();
#endif
#if AIR_MHZ19C
  Serial2.begin(9600, SERIAL_8N1, PIN_MHZ_RX, PIN_MHZ_TX);
#endif
  room.ghost_ms = GHOST_CLEAR_MS;
  if (digitalRead(PIN_BOOT) == LOW) selfTest();
  xTaskCreatePinnedToCore(netTask, "net", 12288, nullptr, 1, nullptr, 0);
  Serial.println("Ready. Keys: t self-test, b fan sweep, + and - headcount, 0 reset, m relearn MQ-135");
}

void loop() {
  static uint32_t slow = 0;
  static Outputs o;
  static float damper = 10;
  uint32_t now = millis();
  bool a, b;
  readDoor(a, b);
  int step = door.update(a, b, now);
  while (Serial.available()) {
    switch (Serial.read()) {
      case 't': selfTest(); break;
      case 'b': fanSweep(); break;
      case '+': step = 1; break;
      case '-': step = -1; break;
      case '0': room.set(0, now); break;
      case 'm': mqR0 = 0; break;
    }
  }
  portENTER_CRITICAL(&mux);
  if (inboxNew) { room.lim = inbox; inboxNew = false; }
  portEXIT_CRITICAL(&mux);
  in.pir = digitalRead(PIN_PIR);
  if (now - slow >= 2000) {
    slow = now;
    readClimate(); readAir();
#if HAS_INA219
    fanW = inaOk ? ina.getPower_mW() / 1000.0f : NAN;
#endif
  }
  int before = room.count();
  o = room.update(step, in, now);
  if (room.count() != before) Serial.printf("Headcount %d -> %d\n", before, room.count());
  ledNow += clampf(o.led - ledNow, -2, 2);            // fade, no visible step
  damper += clampf(o.damper - damper, -1.5f, 1.5f);
  setFan(o.fan); setLed(ledNow); setDamper(damper);

  Reading r;
  r.n = room.count(); r.pir = in.pir; r.t = in.temp; r.rh = rh; r.co2 = in.co2;
  r.fan = o.fan; r.led = ledNow; r.damper = damper; r.fanW = fanW; r.at = now;
  portENTER_CRITICAL(&mux); live = r; portEXIT_CRITICAL(&mux);
  delay(5);
}
