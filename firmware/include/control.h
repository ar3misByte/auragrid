#pragma once
// Room logic with no Arduino calls, so it can be tested on a computer (see test/native).
#include <math.h>
#include <stdint.h>

inline float clampf(float v, float lo, float hi) { return v < lo ? lo : v > hi ? hi : v; }

// Direction from two beams. A crossing counts only if both beams were seen and the
// last one to clear is not the first one that was hit, so turning back is ignored.
class DoorCounter {
 public:
  int update(bool a, bool b, uint32_t now) {
    int step = 0;
    if (!active_) {
      if (a != b) { active_ = true; first_ = a ? 'A' : 'B'; seenA_ = a; seenB_ = b; last_ = first_; start_ = now; }
      return 0;                       // both at once has no direction
    }
    seenA_ |= a;
    seenB_ |= b;
    if (a && !b) last_ = 'A';
    if (b && !a) last_ = 'B';
    if (a || b) quiet_ = now;
    else if (seenA_ && seenB_ && last_ != first_) { step = first_ == 'A' ? 1 : -1; active_ = false; }
    else if (now - quiet_ > 700) active_ = false;          // touched one beam and left
    if (now - start_ > 5000 && !(a || b)) active_ = false;
    return step;
  }

 private:
  bool active_ = false, seenA_ = false, seenB_ = false;
  char first_ = 0, last_ = 0;
  uint32_t start_ = 0, quiet_ = 0;
};

struct Limits {                       // sent by the server, all optional
  float debounce_s = 10, led_occupied = 85, led_vacant = 10, co2_target = 1000, cap = 10;
  float fan_scale = 1, led_cut = 0;   // grid event, ignored once it expires
  uint32_t expires = 0;
};
struct Inputs { float temp = NAN, co2 = NAN; bool pir = false; };
struct Outputs { float led = 10, fan = 0, damper = 10; };

class RoomControl {
 public:
  Limits lim;
  uint32_t ghost_ms = 15UL * 60UL * 1000UL;

  int count() const { return n_; }
  int settled() const { return nc_; }
  void set(int n, uint32_t now) { if (n_ > 0 || n > 0) lit_ = now; n_ = n < 0 ? 0 : n; moved_ = now; }

  Outputs update(int step, const Inputs& in, uint32_t now) {
    if (step) set(n_ + step, now);
    if (in.pir) alive_ = now;
    // A long quiet spell clears a stuck count. PIR cannot see someone sitting still, so this is slow.
    if (n_ > 0 && now - moved_ > ghost_ms && now - alive_ > ghost_ms) set(0, now);
    const uint32_t hold = (uint32_t)(lim.debounce_s * 1000);
    if (n_ != nc_ && now - moved_ >= hold) nc_ = n_;
    if (n_ > 0) lit_ = now;
    const bool grid = (int32_t)(lim.expires - now) > 0;
    const bool light = n_ > 0 || (lit_ != 0 && now - lit_ < hold);

    Outputs o;
    o.led = light ? clampf(lim.led_occupied - (grid ? lim.led_cut : 0), lim.led_vacant, 100) : lim.led_vacant;
    const float cap = lim.cap < 1 ? 1 : lim.cap;
    if (nc_ > 0) {
      const float warm = isnan(in.temp) ? 0 : 14 * (in.temp - 25.9f);
      o.fan = clampf(35 + 40 * nc_ / cap + warm, 30, 100) * (grid ? clampf(lim.fan_scale, .5f, 1) : 1);
    }
    // Fresh air: people set the floor, CO2 can only ask for more.
    const float need = 10 + 60 * clampf(nc_ / cap, 0, 1);
    const float air = isnan(in.co2) ? 0 : 90 * clampf((in.co2 - lim.co2_target * .85f) / (lim.co2_target * .3f), 0, 1);
    o.damper = nc_ > 0 ? clampf(need > air ? need : air, 10, 90) : 10;
    return o;
  }

 private:
  int n_ = 0, nc_ = 0;
  uint32_t moved_ = 0, alive_ = 0, lit_ = 0;
};
