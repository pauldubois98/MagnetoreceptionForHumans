// Human compass: vibrates when the wearer faces north, and differently for south.
// Board: Arduino Uno, or its ATmega328P-PU alone on a PCB (16 MHz crystal),
// or Arduino Nano slowed to 8 MHz so it can run from a 3.7 V battery.
// Sensor: GY-271 with HMC5883L (0x1E) or QMC5883L (0x0D), detected at start-up.
//
// Calibration starts by itself the first time. To redo it, hold the button
// (D2 to GND) for 1 s, or send "calibrate".
//   2 short buzzes = started: turn slowly in ALL directions
//   1 long buzz    = finished and saved (at least 30 s)
// All readings should lie on a sphere whose radius is Earth's field. Its centre
// is the constant offset from the motor magnet and other nearby parts.
//
// Commands, one per line, over USB or Bluetooth (HC-05 on D8/D9), 9600 baud:
//   help | show | defaults | calibrate | stream on|off
//   north <ms> <strength %> <count>      buzz when facing north (strength 0 = off)
//   south <ms> <strength %> <count>      buzz when facing south
//   curve north|south <32 hex digits>    strength over the length of the buzz: 16 values,
//                                        00 to 64 (100 %). Setting a strength removes it
//   curve north|south off                back to a constant strength
//   buzz north|south                     try a saved buzz now
//   try <ms> <strength %> <count> [32 hex digits]   try a buzz without saving it
//   orient <front> <up>                  sensor axes, for example: orient +z +x
//   detect <10 numbers>                  when to buzz, see "Hills" below: north width,
//                                        north height, south width, south height, speed,
//                                        smoothing, turn away, pause, tilt, early
//   axes <front x y z> <up x y z>        the same for a leaning box, in thousandths
//   orient north, then orient south      learn it: send each while facing that way
//   update                               wait 8 s for a new program (see ../bootloader)
// Without a command for 2 minutes over Bluetooth, D9 is switched off to save the battery,
// and the stream stops. Any command switches it on again; an empty line is enough.
// Settings are saved in EEPROM as soon as they change.
#include <Arduino.h>
#include <AltSoftSerial.h>
#include <EEPROM.h>
#include <Wire.h>
#include <avr/wdt.h>
#include <avr/power.h>

const uint8_t MOTOR = 3, BUTTON = 2;
const uint8_t HMC = 0x1E, QMC = 0x0D;

// Field values are in counts, 3000 per gauss, for both sensors
const float LEVEL = 0.44;                    // horizontal part of the field, in France
const uint8_t LINE = 64;                     // longest command
const unsigned GAP_MS = 150;                 // between the pulses of one buzz
const unsigned SAMPLE_MS = 25;
const uint8_t N = 10;                        // readings averaged
const unsigned long CAL_MS = 30000;
const float CAL_MIN_SPREAD = 0.003;          // 0.037 = whole sphere, 0 = flat circle
const float CAL_MAX_ERROR = 0.10;            // average misfit, relative to the radius
const float MIN_FIELD = 0.2, MAX_FIELD = 0.7; // gauss: Earth's field, with margin
const float MOVED = 0.04;                    // gauss: ignore repeats when held still
const unsigned long SAVE_MS = 600000;        // refinements: save at most every 10 min
const int SAVE_CHANGE = 60;

struct Cal { uint16_t magic; float centre[3], radius; uint16_t sum; }; // gauss
const uint16_t MAGIC = 0xC0A6;
Cal cal;
float savedCentre[3];

struct Pattern { uint16_t ms; uint8_t strength, count; };
struct Settings
{
  uint16_t magic;
  Pattern north, south;
  float front[3], side[3]; // wearer's directions, as unit vectors in sensor axes
  uint16_t sum;
};
const Settings DEFAULTS = {0xB0A1, {800, 100, 1}, {300, 60, 1}, {1, 0, 0}, {0, 1, 0}, 0};
const int SETTINGS_ADDR = 64;
Settings set;

// Optional strength curves, kept apart so that older settings stay valid
const uint8_t POINTS = 16;
struct Curves
{
  uint16_t magic;
  bool on[2];                // north, south
  uint8_t level[2][POINTS];  // percent
  uint16_t sum;
} curves;
// The buzz being tried: never saved
Pattern trial;
bool trialCurve;
uint8_t trialLevel[POINTS];
const uint16_t CURVES_MAGIC = 0xC5E1;
const int CURVES_ADDR = 128;

// Hills. An arrow follows the wearer's azimuth as if pulled by a spring. North and
// south are hills in its way: it buzzes when it goes over the top, then slides down
// the other side, so that it takes a real turn back to climb again.
struct Detect
{
  uint16_t magic;
  int16_t width[2];   // north, south: degrees from the top to the foot
  int16_t height[2];  // steepest push of the hill, as degrees of pull needed to beat it
  int16_t speed;      // how fast the arrow follows, per second
  int16_t smoothing;  // readings averaged, one every 25 ms
  int16_t away;       // degrees to turn away before the same buzz again, 0 = no such rule
  int16_t pause;      // ms without a new buzz after one
  int16_t tilt;       // degrees: arrow frozen if the box is tilted more, 0 = never
  uint16_t sum;
};
const Detect DETECT_DEFAULTS = {0xDE7E, {20, 20}, {10, 10}, 25, 2, 45, 300, 35, 0};
const int DETECT_ADDR = 176;
Detect detect;
// Degrees of help over the hill, to make up for the climb and the delays: without it the
// buzz always comes past north. Only when arriving from flat ground: going back needs the
// whole climb, or the buzz could go on and off. Saved apart, so older settings still load.
const uint8_t EARLY = 5, EARLY_MAX = 20;
const int EARLY_ADDR = 200; // the value, then its complement
uint8_t early = EARLY;
bool arriving = false;      // the arrow has been on flat ground since the last top
float arrow = 0;            // degrees, -180 to 180
bool haveArrow = false;
unsigned long buzzEnd = 0;

AltSoftSerial bt; // receives on D8, sends on D9
bool streamUsb = true, streamBt = false;

// D9 is high between bytes: that wastes 1.3 mA in the divider, and leaks into the
// Bluetooth module when its switch is off. So the pin is let go when nobody is talking.
const uint8_t BT_TX = 9;    // fixed by AltSoftSerial
const unsigned long BT_IDLE_MS = 120000;
bool btAwake = true;
unsigned long btHeard = 0;  // last command character

void btWake()
{
  btHeard = millis();
  if (btAwake) return;
  digitalWrite(BT_TX, HIGH);
  pinMode(BT_TX, OUTPUT);
  btAwake = true;
}

void btSleep()
{
  bt.flushOutput();
  pinMode(BT_TX, INPUT);
  digitalWrite(BT_TX, LOW); // no pull-up either
  btAwake = streamBt = false;
}

// Replies go to both USB and Bluetooth
struct Both : Print
{
  size_t write(uint8_t b) { Serial.write(b); if (btAwake) bt.write(b); return 1; }
} out;

const Pattern *playing = 0;
uint8_t pulsesLeft = 0;
bool pulseOn = false;
unsigned long pulseStart;
float now3[3], learnt[2][3]; // current field; fields seen facing north and south
bool haveNow = false, haveLearnt[2] = {false, false};

// Sums for the least-squares sphere fit, in gauss. s = x*x + y*y + z*z
struct Fit { float p[3], pp[3][3], ps[3], s, ss; unsigned n; } fit;
float lastUsed[3];

uint8_t chip = 0;
int hist[N][3], raw[3], lastRaw[3];
uint8_t pos = 0, filled = 0, same = 0;
bool calibrating = false;
unsigned long calStart, lastSample, lastSave, lastNote, buttonSince;
int8_t lastFaced = 0; // 1 north, -1 south: no new buzz until the wearer turns away from it

enum Result { OK, NO_ANSWER, TOO_STRONG };

bool reg(uint8_t r, uint8_t v)
{
  Wire.beginTransmission(chip);
  Wire.write(r);
  Wire.write(v);
  return Wire.endTransmission() == 0;
}

bool present(uint8_t a)
{
  Wire.beginTransmission(a);
  return Wire.endTransmission() == 0;
}

void startSensor()
{
  chip = present(HMC) ? HMC : present(QMC) ? QMC : 0;
  if (chip == HMC)
  {
    reg(0, 0x18); // 75 Hz
    reg(1, 0x20); // 1.3 gauss range
    reg(2, 0x00); // continuous
  }
  else if (chip == QMC)
  {
    reg(0x0B, 0x01);
    reg(0x09, 0x1D); // continuous, 200 Hz, 8 gauss range
  }
  filled = pos = same = 0;
  delay(20);
}

Result readRaw()
{
  if (!chip) return NO_ANSWER;
  Wire.beginTransmission(chip);
  Wire.write(chip == HMC ? 3 : 0);
  if (Wire.endTransmission() || Wire.requestFrom(chip, (uint8_t)6) != 6) return NO_ANSWER;
  for (uint8_t i = 0; i < 3; i++)
  {
    uint8_t a = Wire.read(), b = Wire.read();
    if (chip == HMC)
    {
      int v = (int16_t)((a << 8) | b);
      if (v == -4096) return TOO_STRONG;
      raw[i == 0 ? 0 : 3 - i] = (long)v * 11 / 4; // chip order is X, Z, Y
    }
    else
    {
      int v = (int16_t)((b << 8) | a);
      if (v > 32000 || v < -32000) return TOO_STRONG;
      raw[i] = v;
    }
  }
  return OK;
}

int centre(uint8_t i) { return lround(cal.centre[i] * 3000); }

uint16_t checksum(const void *data, uint8_t size)
{
  uint16_t sum = MAGIC;
  const uint8_t *b = (const uint8_t *)data;
  while (size--) sum = sum * 31 + *b++;
  return sum;
}
uint16_t calSum() { return checksum(cal.centre, 4 * sizeof(float)); }
uint16_t settingsSum() { return checksum(&set.north, 2 * sizeof(Pattern) + 6 * sizeof(float)); }

void saveSettings()
{
  set.sum = settingsSum();
  EEPROM.put(SETTINGS_ADDR, set);
}

void loadSettings()
{
  EEPROM.get(SETTINGS_ADDR, set);
  if (set.magic != DEFAULTS.magic || set.sum != settingsSum()) set = DEFAULTS;
}

uint16_t curvesSum() { return checksum(curves.on, sizeof curves.on + sizeof curves.level); }

void saveCurves()
{
  curves.magic = CURVES_MAGIC;
  curves.sum = curvesSum();
  EEPROM.put(CURVES_ADDR, curves);
}

void loadCurves()
{
  EEPROM.get(CURVES_ADDR, curves);
  if (curves.magic != CURVES_MAGIC || curves.sum != curvesSum()) memset(&curves, 0, sizeof curves);
}

uint16_t detectSum() { return checksum((const uint8_t *)&detect + 2, 9 * sizeof(int16_t)); }

void saveDetect()
{
  detect.sum = detectSum();
  EEPROM.put(DETECT_ADDR, detect);
  EEPROM.update(EARLY_ADDR, early);
  EEPROM.update(EARLY_ADDR + 1, ~early);
}

void loadDetect()
{
  EEPROM.get(DETECT_ADDR, detect);
  if (detect.magic != DETECT_DEFAULTS.magic || detect.sum != detectSum()) detect = DETECT_DEFAULTS;
  early = EEPROM.read(EARLY_ADDR);
  if (early > EARLY_MAX || EEPROM.read(EARLY_ADDR + 1) != (uint8_t)~early) early = EARLY;
}

void saveCal()
{
  cal.magic = MAGIC;
  cal.sum = calSum();
  EEPROM.put(0, cal); // only writes the bytes that changed
  for (uint8_t i = 0; i < 3; i++) savedCentre[i] = cal.centre[i];
  lastSave = millis();
}

bool loadCal()
{
  EEPROM.get(0, cal);
  if (cal.magic != MAGIC || cal.sum != calSum()) return false;
  for (uint8_t i = 0; i < 3; i++) savedCentre[i] = cal.centre[i];
  return true;
}

void motor(uint8_t percent) { analogWrite(MOTOR, percent * 255 / 100); }

void stopBuzz()
{
  motor(0);
  playing = 0;
}

// The strength curve of a buzz, or 0 if its strength is constant
const uint8_t *curveOf(const Pattern &p)
{
  if (&p == &trial) return trialCurve ? trialLevel : 0;
  uint8_t south = &p == &set.south;
  return curves.on[south] ? curves.level[south] : 0;
}

// Strength at t ms after the start of a pulse, on the straight lines between the points
uint8_t strengthAt(const Pattern &p, unsigned long t)
{
  const uint8_t *level = curveOf(p);
  if (!level) return p.strength;
  unsigned long x = min(t, (unsigned long)p.ms) * (POINTS - 1) * 256 / p.ms;
  uint8_t i = x / 256, part = x % 256;
  if (i >= POINTS - 1) return level[POINTS - 1];
  int from = level[i], to = level[i + 1];
  return from + (to - from) * part / 256;
}

void startBuzz(const Pattern &p)
{
  if (!p.ms || !p.count || (!p.strength && !curveOf(p))) return;
  playing = &p;
  pulsesLeft = p.count;
  pulseOn = true;
  pulseStart = millis();
  motor(strengthAt(p, 0));
}

void updateBuzz()
{
  if (!playing) return;
  unsigned long t = millis() - pulseStart;
  if (pulseOn && t >= playing->ms)
  {
    motor(0);
    pulseOn = false;
    pulseStart = millis();
    if (--pulsesLeft) return;
    stopBuzz();
    buzzEnd = millis();
    filled = pos = 0; // start the average again without motor noise
  }
  else if (pulseOn) motor(strengthAt(*playing, t));
  else if (t >= GAP_MS)
  {
    pulseOn = true;
    pulseStart = millis();
    motor(strengthAt(*playing, 0));
  }
}

void pulse(unsigned ms)
{
  digitalWrite(MOTOR, HIGH);
  delay(ms);
  digitalWrite(MOTOR, LOW);
  delay(200);
}

void startCalibration()
{
  stopBuzz();
  pulse(150);
  pulse(150);
  calibrating = true;
  haveArrow = false;
  memset(&fit, 0, sizeof fit);
  filled = pos = 0;
  haveNow = haveLearnt[0] = haveLearnt[1] = false;
  calStart = lastNote = millis();
  out.println(F("# calibrating: turn slowly in all directions"));
}

// True if p (gauss) is far enough from the last reading used
bool moved(const float *p)
{
  float d = 0;
  for (uint8_t i = 0; i < 3; i++) d += (p[i] - lastUsed[i]) * (p[i] - lastUsed[i]);
  if (d < MOVED * MOVED) return false;
  for (uint8_t i = 0; i < 3; i++) lastUsed[i] = p[i];
  return true;
}

void addToFit(const float *p)
{
  float s = p[0] * p[0] + p[1] * p[1] + p[2] * p[2];
  for (uint8_t i = 0; i < 3; i++)
  {
    fit.p[i] += p[i];
    fit.ps[i] += p[i] * s;
    for (uint8_t j = 0; j < 3; j++) fit.pp[i][j] += p[i] * p[j];
  }
  fit.s += s;
  fit.ss += s * s;
  fit.n++;
}

// Solve s = 2 c.p + k by least squares, on data centred on its mean.
// spread: how much of the sphere was covered. error: misfit / radius.
bool solveFit(float *c, float &radius, float &spread, float &error)
{
  spread = error = 0;
  if (fit.n < 30) return false;
  float n = fit.n, m[3][3], b[3], ms = fit.s / n;
  for (uint8_t i = 0; i < 3; i++)
  {
    b[i] = fit.ps[i] / n - fit.p[i] / n * ms;
    for (uint8_t j = 0; j < 3; j++) m[i][j] = fit.pp[i][j] / n - fit.p[i] / n * (fit.p[j] / n);
  }
  float k[3][3]; // cofactors of the symmetric matrix m
  for (uint8_t i = 0; i < 3; i++)
    for (uint8_t j = 0; j < 3; j++)
    {
      uint8_t i1 = (i + 1) % 3, i2 = (i + 2) % 3, j1 = (j + 1) % 3, j2 = (j + 2) % 3;
      k[i][j] = m[i1][j1] * m[i2][j2] - m[i1][j2] * m[i2][j1];
    }
  float det = m[0][0] * k[0][0] + m[0][1] * k[0][1] + m[0][2] * k[0][2];
  if (det < 1e-7) return false;
  float r2 = ms, sse = fit.ss / n - ms * ms;
  for (uint8_t i = 0; i < 3; i++)
  {
    float x = (k[i][0] * b[0] + k[i][1] * b[1] + k[i][2] * b[2]) / det; // 2 * centre
    c[i] = x / 2;
    sse -= x * b[i];
    r2 += c[i] * c[i] - x * fit.p[i] / n;
  }
  if (r2 <= 0) return false;
  radius = sqrt(r2);
  spread = det / (r2 * r2 * r2);
  error = sqrt(max(sse, 0.0f)) / (2 * r2);
  return true;
}

void calibrationStep(const float *p)
{
  if (moved(p) && fit.n < 6000) addToFit(p);
  unsigned long now = millis();
  if (now - lastNote < 2000) return;
  lastNote = now;

  float c[3], radius = 0, spread, error;
  bool solved = solveFit(c, radius, spread, error);
  bool covered = solved && spread >= CAL_MIN_SPREAD;
  bool clean = error <= CAL_MAX_ERROR && radius >= MIN_FIELD && radius <= MAX_FIELD;
  if (covered && clean && now - calStart >= CAL_MS)
  {
    for (uint8_t i = 0; i < 3; i++) cal.centre[i] = c[i];
    cal.radius = radius;
    saveCal();
    calibrating = false;
    pulse(1000);
    filled = pos = 0;
    out.print(F("# calibrated, offset"));
    for (uint8_t i = 0; i < 3; i++) { out.print(' '); out.print(centre(i)); }
    out.print(F(", field ")); out.print(radius);
    out.print(F(" gauss, error ")); out.print((int)(error * 100 + 0.5)); out.println('%');
    return;
  }
  if (covered && !clean && now - calStart >= 2 * CAL_MS)
  {
    out.println(F("# readings do not agree: move away from metal, keep motor and sensor fixed"));
    memset(&fit, 0, sizeof fit);
    calStart = now;
    return;
  }
  out.print(F("# calibrating "));
  out.print((now - calStart) / 1000);
  out.print(F(" s, coverage "));
  out.print(solved ? (int)min(100.0f, 100 * spread / CAL_MIN_SPREAD) : 0);
  out.println(covered ? F("%, keep turning") : F("%, turn in more directions"));
}

// Slowly follow small changes while worn, such as a new battery. Skipped when
// the total field is far from what calibration measured: magnet or steel nearby.
void refine(const float *p)
{
  float d[3], f = 0;
  for (uint8_t i = 0; i < 3; i++) { d[i] = p[i] - cal.centre[i]; f += d[i] * d[i]; }
  f = sqrt(f);
  float e = f - cal.radius;
  if (f < 0.05 || fabs(e) > 0.2 * cal.radius || !moved(p)) return;
  bool changed = false;
  for (uint8_t i = 0; i < 3; i++)
  {
    cal.centre[i] += 0.01 * e * d[i] / f;
    if (fabs(cal.centre[i] - savedCentre[i]) * 3000 > SAVE_CHANGE) changed = true;
  }
  if (changed && millis() - lastSave > SAVE_MS) saveCal();
}

float wrap(float a) { return a > 180 ? a - 360 : a <= -180 ? a + 360 : a; }

// Degrees from the top of the nearest hill. south tells which one it is.
float fromTop(float a, bool &south)
{
  south = fabs(a) > 90;
  return south ? wrap(a - 180) : a;
}

void buzzFor(bool south, float f, float full)
{
  int8_t faced = south ? -1 : 1;
  if (fabs(f) < 0.1 * full || (f < 0) != south) return; // the box is rolling, not turning
  if (detect.away && faced == lastFaced) return;
  if (millis() - buzzEnd < (unsigned long)detect.pause) return;
  lastFaced = faced;
  if (streamUsb) Serial.println(south ? F("BUZZ south") : F("BUZZ north"));
  if (streamBt) bt.println(south ? F("BUZZ south") : F("BUZZ north"));
  startBuzz(south ? set.south : set.north);
}

// Moves the arrow, and buzzes when it passes a top. Not called while the motor runs.
// Rolling the box while it points north changes the azimuth, but not the forward part of
// the field: so after a north buzz, wait until that part has dropped (turned away).
void vibration(const int *c)
{
  float f = 0, sd = 0, all = 0, full = cal.radius * 3000;
  for (uint8_t i = 0; i < 3; i++)
  {
    f += c[i] * set.front[i];
    sd += c[i] * set.side[i];
    all += (float)c[i] * c[i];
  }
  if (lastFaced * f < LEVEL * cos(radians(detect.away)) * full) lastFaced = 0;
  // Upright, the field is 26 degrees away from vertical here
  float level = sqrt(f * f + sd * sd);
  if (detect.tilt && fabs(degrees(asin(min(level / sqrt(all + 1), 1.0))) - 26) > detect.tilt) return;
  float azimuth = degrees(atan2(-sd, f));
  bool south;
  if (!haveArrow)
  {
    haveArrow = true;
    arriving = false;
    arrow = azimuth;
    float d = fromTop(arrow, south), half = detect.width[south] / 2.0;
    if (fabs(d) < half) arrow = wrap(arrow - d + (d < 0 ? -half : half));
  }
  for (uint8_t i = 0; i < 4; i++) // small steps, for a steady motion
  {
    float d = fromTop(arrow, south), w = detect.width[south];
    float push = 0;
    if (fabs(d) >= w) arriving = true;
    else push = detect.height[south] * sin(PI * d / w) + (!arriving ? 0 : d < 0 ? early : -early);
    float step = (wrap(azimuth - arrow) + push) * detect.speed * (SAMPLE_MS / 4000.0);
    if ((d < 0 && d + step >= 0) || (d > 0 && d + step <= 0))
    {
      if (fabs(d) < 90)
      {
        arrow = wrap(arrow - d + (d < 0 ? w / 2 : -w / 2)); // over the top and down
        arriving = false;
        buzzFor(south, f, full);
        return;
      }
    }
    arrow = wrap(arrow + step);
  }
}

void printPattern(const __FlashStringHelper *name, const Pattern &p)
{
  out.print(name);
  out.print(p.ms); out.print(F(" ms "));
  out.print(p.strength); out.print(F("% x")); out.print(p.count);
}

void show()
{
  printPattern(F("# north "), set.north);
  printPattern(F(", south "), set.south);
  out.print(F(", front"));
  for (uint8_t i = 0; i < 3; i++) { out.print(' '); out.print(set.front[i]); }
  out.print(F(", side"));
  for (uint8_t i = 0; i < 3; i++) { out.print(' '); out.print(set.side[i]); }
  out.println();
  out.print(F("# curves"));
  for (uint8_t s = 0; s < 2; s++)
  {
    out.print(s ? F(" south ") : F(" north "));
    if (!curves.on[s]) { out.print(F("off")); continue; }
    for (uint8_t i = 0; i < POINTS; i++)
    {
      if (curves.level[s][i] < 16) out.print('0');
      out.print(curves.level[s][i], HEX);
    }
  }
  out.println();
  out.print(F("# detect"));
  const int16_t v[10] = {detect.width[0], detect.height[0], detect.width[1], detect.height[1], detect.speed,
                        detect.smoothing, detect.away, detect.pause, detect.tilt, early};
  for (uint8_t i = 0; i < 10; i++) { out.print(' '); out.print(v[i]); }
  out.println();
}

void cross(const float *a, const float *b, float *o)
{
  for (uint8_t i = 0; i < 3; i++)
    o[i] = a[(i + 1) % 3] * b[(i + 2) % 3] - a[(i + 2) % 3] * b[(i + 1) % 3];
}

float length(const float *a) { return sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2]); }

bool setOrientation(const float *front, const float *vertical)
{
  float side[3];
  cross(front, vertical, side);
  float lf = length(front), ls = length(side);
  if (lf < 0.15 || ls < 0.02) return false;
  for (uint8_t i = 0; i < 3; i++) { set.front[i] = front[i] / lf; set.side[i] = side[i] / ls; }
  lastFaced = 0;
  haveArrow = false;
  saveSettings();
  return true;
}

bool parseAxis(const char *a, float *v)
{
  float sign = 1;
  if (*a == '+' || *a == '-') sign = *a++ == '-' ? -1 : 1;
  if (*a < 'x' || *a > 'z' || a[1]) return false;
  v[0] = v[1] = v[2] = 0;
  v[*a - 'x'] = sign;
  return true;
}

void learnOrientation(bool south)
{
  if (calibrating || !haveNow) { out.println(F("# not ready: calibrate first, then wait a second")); return; }
  for (uint8_t i = 0; i < 3; i++) learnt[south][i] = now3[i];
  haveLearnt[south] = true;
  if (!haveLearnt[!south])
  {
    out.println(south ? F("# south stored, now face north and send: orient north")
                      : F("# north stored, now face south and send: orient south"));
    return;
  }
  // Turning round reverses the horizontal part of the field, not the vertical one
  float front[3], vertical[3];
  for (uint8_t i = 0; i < 3; i++)
  {
    front[i] = learnt[0][i] - learnt[1][i];
    vertical[i] = learnt[0][i] + learnt[1][i];
  }
  haveLearnt[0] = haveLearnt[1] = false;
  if (setOrientation(front, vertical)) { out.println(F("# orientation saved")); show(); }
  else out.println(F("# north and south look the same: try again"));
}

void setPattern(Pattern &p)
{
  char *a = strtok(0, " "), *b = strtok(0, " "), *c = strtok(0, " ");
  if (!a) { out.println(F("# use: north <ms> <strength %> <count>")); return; }
  stopBuzz();
  p.ms = constrain(atoi(a), 0, 3000);
  if (b)
  {
    p.strength = constrain(atoi(b), 0, 100);
    curves.on[&p == &set.south] = false;
    saveCurves();
  }
  if (c) p.count = constrain(atoi(c), 1, 5);
  saveSettings();
  show();
}

bool *streamOfSender; // "stream" only changes the connection that sent it

void setDetect()
{
  static const int16_t low[10] PROGMEM = {10, 5, 10, 5, 1, 1, 0, 0, 0, 0}, high[10] PROGMEM = {80, 80, 80, 80, 25, N, 90, 10000, 60, EARLY_MAX};
  int16_t v[10];
  uint8_t n = 0;
  for (char *a; n < 10 && (a = strtok(0, " ")); n++) v[n] = constrain(atoi(a), (int)pgm_read_word(&low[n]), (int)pgm_read_word(&high[n]));
  if (n < 10) { out.println(F("# use: detect <north width> <north height> <south width> <south height> <speed> <smoothing> <turn away> <pause> <tilt> <early>")); return; }
  for (uint8_t i = 0; i < 2; i++)
  {
    detect.width[i] = v[2 * i];
    // a flatter hill would not hold the arrow back: it could tremble on the top
    detect.height[i] = max(v[2 * i + 1], (int16_t)ceil(v[2 * i] * 0.4));
  }
  detect.speed = v[4];
  detect.smoothing = v[5];
  detect.away = v[6];
  detect.pause = v[7];
  detect.tilt = v[8];
  early = v[9];
  haveArrow = false;
  lastFaced = 0;
  saveDetect();
  show();
}

int8_t hexDigit(char c) { return c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : -1; }

// Reads 16 values of two hex digits, 0 to 100 each
bool readLevels(const char *b, uint8_t *level)
{
  if (strlen(b) != 2 * POINTS) return false;
  for (uint8_t i = 0; i < POINTS; i++)
  {
    int8_t h = hexDigit(b[2 * i]), l = hexDigit(b[2 * i + 1]);
    if (h < 0 || l < 0 || h * 16 + l > 100) return false;
    level[i] = h * 16 + l;
  }
  return true;
}

void setCurve()
{
  char *a = strtok(0, " "), *b = strtok(0, " ");
  uint8_t level[POINTS];
  bool ok = a && b && (!strcmp(a, "north") || !strcmp(a, "south")), off = ok && !strcmp(b, "off");
  if (ok && !off) ok = readLevels(b, level);
  if (!ok) { out.println(F("# use: curve north|south <32 hex digits, 00 to 64 each>, or off")); return; }
  stopBuzz();
  uint8_t s = *a == 's';
  if (!off) memcpy(curves.level[s], level, POINTS);
  curves.on[s] = !off;
  saveCurves();
  show();
}

void tryBuzz()
{
  char *a = strtok(0, " "), *b = strtok(0, " "), *c = strtok(0, " "), *d = strtok(0, " ");
  uint8_t level[POINTS];
  if (!c || (d && !readLevels(d, level))) { out.println(F("# use: try <ms> <strength %> <count> [32 hex digits, 00 to 64 each]")); return; }
  if (calibrating) { out.println(F("# finish calibrating first")); return; }
  stopBuzz();
  trial.ms = constrain(atoi(a), 0, 3000);
  trial.strength = constrain(atoi(b), 0, 100);
  trial.count = constrain(atoi(c), 1, 5);
  trialCurve = d;
  if (d) memcpy(trialLevel, level, POINTS);
  startBuzz(trial);
  out.println(F("# ok"));
}

// Restarts into our own bootloader, which then waits for a new program. The original
// Nano bootloader would restart forever, so check that ours is there (it begins with cli).
void update()
{
  if (pgm_read_word(0x7800) != 0x94F8) { out.println(F("# this board can only be updated over USB")); return; }
  stopBuzz();
  out.println(F("# ready for update"));
  Serial.flush();
  bt.flushOutput();
  wdt_enable(WDTO_15MS);
  for (;;) {}
}

void command(char *line)
{
  for (char *q = line; *q; q++) *q = tolower(*q);
  char *w = strtok(line, " ");
  if (!w) return;
  if (!strcmp(w, "north")) setPattern(set.north);
  else if (!strcmp(w, "south")) setPattern(set.south);
  else if (!strcmp(w, "curve")) setCurve();
  else if (!strcmp(w, "show")) show();
  else if (!strcmp(w, "calibrate")) startCalibration();
  else if (!strcmp(w, "defaults")) { stopBuzz(); set = DEFAULTS; lastFaced = 0; saveSettings(); curves.on[0] = curves.on[1] = false; saveCurves(); detect = DETECT_DEFAULTS; early = EARLY; haveArrow = false; saveDetect(); show(); }
  else if (!strcmp(w, "buzz"))
  {
    char *a = strtok(0, " ");
    if (calibrating) out.println(F("# finish calibrating first"));
    else { stopBuzz(); startBuzz(a && *a == 's' ? set.south : set.north); out.println(F("# ok")); }
  }
  else if (!strcmp(w, "try")) tryBuzz();
  else if (!strcmp(w, "stream"))
  {
    char *a = strtok(0, " ");
    *streamOfSender = a && !strcmp(a, "on");
    out.println(F("# ok"));
  }
  else if (!strcmp(w, "orient"))
  {
    char *a = strtok(0, " "), *b = strtok(0, " ");
    float f[3], u[3];
    if (a && !strcmp(a, "north")) learnOrientation(false);
    else if (a && !strcmp(a, "south")) learnOrientation(true);
    else if (a && b && parseAxis(a, f) && parseAxis(b, u) && setOrientation(f, u)) show();
    else out.println(F("# use: orient north, orient south, or orient <front> <up> like +z +x"));
  }
  else if (!strcmp(w, "detect")) setDetect();
  else if (!strcmp(w, "axes"))
  {
    float v[6];
    uint8_t n = 0;
    for (char *a; n < 6 && (a = strtok(0, " ")); n++) v[n] = atoi(a) / 1000.0;
    if (n == 6 && setOrientation(v, v + 3)) show();
    else out.println(F("# use: axes <front x y z> <up x y z>, in thousandths"));
  }
  else if (!strcmp(w, "update")) update();
  else out.println(F("# commands: north/south <ms> <%> <count>, curve, detect, buzz north|south, try, orient, calibrate, stream on|off, show, defaults, update"));
}

void readCommands(Stream &port, char *line, uint8_t &n, bool &stream)
{
  while (port.available())
  {
    char ch = port.read();
    // Not text: noise, for example from switching the Bluetooth module on or off
    if (ch != '\r' && ch != '\n' && (ch < ' ' || ch > '~')) continue;
    if (&stream == &streamBt) btWake();
    if (ch == '\r' || ch == '\n')
    {
      line[n] = 0;
      n = 0;
      streamOfSender = &stream;
      command(line);
    }
    else if (n < LINE - 1) line[n++] = ch;
  }
}

void checkButton()
{
  if (digitalRead(BUTTON) == HIGH) buttonSince = millis();
  else if (millis() - buttonSince > 1000)
  {
    startCalibration();
    while (digitalRead(BUTTON) == LOW) delay(10);
    buttonSince = millis();
  }
}

void setup()
{
#if F_CPU == 8000000L
  clock_prescale_set(clock_div_2); // 16 MHz crystal / 2: safe at battery voltage
#endif
  pinMode(MOTOR, OUTPUT);
  digitalWrite(MOTOR, LOW);
  pinMode(BUTTON, INPUT_PULLUP);
  Serial.begin(9600);
  bt.begin(9600);
  loadSettings();
  loadCurves();
  loadDetect();
  Wire.begin();
  Wire.setWireTimeout(3000, true);
  startSensor();
  out.println(chip == HMC ? F("# sensor HMC5883L") : chip == QMC ? F("# sensor QMC5883L") : F("# no sensor found"));
  if (loadCal()) out.println(F("# calibration loaded"));
  else startCalibration();
}

void printReading(Print &o, const int *c)
{
  o.print(F("X: ")); o.print(c[0]);
  o.print(F(" Y: ")); o.print(c[1]);
  o.print(F(" Z: ")); o.print(c[2]);
  if (haveArrow && !calibrating) { o.print(F(" A: ")); o.print((int)lround(arrow)); }
  o.println();
}

void loop()
{
  static char lineUsb[LINE], lineBt[LINE];
  static uint8_t nUsb = 0, nBt = 0;
  readCommands(Serial, lineUsb, nUsb, streamUsb);
  readCommands(bt, lineBt, nBt, streamBt);
  if (btAwake && millis() - btHeard > BT_IDLE_MS) btSleep();
  checkButton();
  updateBuzz();
  if (millis() - lastSample < SAMPLE_MS) return;
  lastSample = millis();

  Result r = readRaw();
  if (r != OK)
  {
    stopBuzz();
    haveNow = false;
    filled = pos = 0;
    out.println(r == TOO_STRONG ? F("# field too strong: magnet too close") : F("sensor error"));
    delay(100);
    if (r == NO_ANSWER) startSensor();
    return;
  }

  // Real readings always jitter: identical ones mean the sensor went to standby
  same = (raw[0] == lastRaw[0] && raw[1] == lastRaw[1] && raw[2] == lastRaw[2]) ? same + 1 : 0;
  for (uint8_t i = 0; i < 3; i++) { lastRaw[i] = raw[i]; hist[pos][i] = raw[i]; }
  if (same >= 60) { out.println(F("REINIT")); startSensor(); return; }
  pos = (pos + 1) % N;
  if (filled < N) filled++;
  uint8_t used = calibrating ? N : detect.smoothing;
  if (filled < used) return;

  int c[3];
  float p[3];
  for (uint8_t i = 0; i < 3; i++)
  {
    long s = 0;
    for (uint8_t j = 1; j <= used; j++) s += hist[(pos + N - j) % N][i];
    int v = s / used;
    p[i] = v / 3000.0;
    c[i] = calibrating ? v : v - centre(i);
  }

  if (calibrating) calibrationStep(p);
  else
  {
    if (!playing)
    {
      for (uint8_t i = 0; i < 3; i++) now3[i] = c[i] / 3000.0;
      haveNow = true;
      refine(p);
      vibration(c);
    }
  }

  static bool skip = false; // print every other reading: 9600 baud is slow
  if ((skip = !skip)) return;
  if (streamUsb) printReading(Serial, c);
  if (streamBt) printReading(bt, c);
}
