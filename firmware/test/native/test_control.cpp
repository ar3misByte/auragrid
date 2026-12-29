// g++ -std=c++17 -I../../include test_control.cpp -o /tmp/t && /tmp/t
#include <cassert>
#include <cstdio>
#include "control.h"

static uint32_t t = 1000;
static int walk(DoorCounter& d, const char* seq) {      // each letter is 50 ms: a, b, 2 = both, . = none
  int sum = 0;
  for (const char* p = seq; *p; ++p, t += 50) sum += d.update(*p == 'a' || *p == '2', *p == 'b' || *p == '2', t);
  return sum;
}

int main() {
  DoorCounter d;
  assert(walk(d, "aa22bb....") == 1);
  assert(walk(d, "bb22aa....") == -1);
  assert(walk(d, "aa..bb....") == 1);                   // fast hand, never both
  assert(walk(d, "aa22aa....") == 0);                   // looked in and turned back
  assert(walk(d, "aaaa....................") == 0);     // brushed one beam
  assert(walk(d, "22....") == 0);
  assert(walk(d, "aa22bb..aa22bb....") == 2);           // two people in a row

  RoomControl r;
  Inputs in; in.temp = 26; in.co2 = 600;
  Outputs o = r.update(1, in, 10000);
  assert(o.led == 85 && o.fan == 0);                    // light at once, fan waits
  o = r.update(0, in, 19900); assert(o.fan == 0);
  o = r.update(0, in, 20000); assert(o.fan >= 30);
  o = r.update(-1, in, 30000); assert(o.led == 85 && o.fan >= 30);
  o = r.update(0, in, 40000); assert(o.led == 10 && o.fan == 0);

  o = r.update(1, in, 50000); o = r.update(-1, in, 53000);   // three-second visit
  for (uint32_t k = 53000; k < 80000; k += 100) { o = r.update(0, in, k); assert(o.fan == 0); }

  r.set(5, 100000); in.co2 = 1300;
  o = r.update(0, in, 111000); assert(o.damper == 90);
  float before = o.fan;
  r.lim.fan_scale = .8f; r.lim.led_cut = 15; r.lim.expires = 120000;
  o = r.update(0, in, 112000); assert(o.fan < before && o.led == 70 && o.damper == 90);  // air is never cut
  o = r.update(0, in, 120001); assert(o.fan == before && o.led == 85);                    // expires on its own

  in.pir = true; r.update(0, in, 200000); in.pir = false;
  r.update(0, in, 200000 + r.ghost_ms - 1000); assert(r.count() == 5);
  r.update(0, in, 200000 + r.ghost_ms + 1000); assert(r.count() == 0);
  r.update(-1, in, 2000000); assert(r.count() == 0);          // never below zero
  in.temp = NAN; in.co2 = NAN; r.set(2, 3000000);
  o = r.update(0, in, 3020000); assert(o.fan >= 30 && o.fan <= 100 && o.damper >= 10);   // failed sensors still give safe values
  puts("control logic: all checks passed");
}
