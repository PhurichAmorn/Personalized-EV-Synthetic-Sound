// C++ version of the browser sound path for building-block sounds, live and offline:
// desktop/public/audio/granular-processor.mjs (players and stage filter), the nodes of desktop/src/labEngine.ts that block sounds
// use (player gains, 12 ms delay, low-pass, drive gain, reverb, master) and rigTargets() in desktop/src/drivingSoundMapping.ts
// (vehicle state -> sound targets every 50 ms). Keep the numbers in step with those files; tests/test_stem_player.py compares them.
// Effects block sounds never use (chorus, vibrato, tremolo, rasp, body EQ) are not ported: the app falls back to Web Audio.
#include "output.h"
#include <pybind11/numpy.h>
#include <pybind11/pybind11.h>
#include <pybind11/stl.h>
#include <algorithm>
#include <array>
#include <cmath>
#include <complex>
#include <cstdint>
#include <functional>
#include <limits>
#include <memory>
#include <mutex>
#include <optional>
#include <stdexcept>
#include <vector>

namespace py = pybind11;
namespace {
constexpr double kPi = 3.14159265358979323846;
constexpr double kNone = std::numeric_limits<double>::quiet_NaN();  // a value the vehicle did not send
constexpr int kBlock = 512;  // rendered at a time (reverb partition); adds 10.7 ms latency live
using Floats = py::array_t<float, py::array::c_style | py::array::forcecast>;
using Doubles = py::array_t<double, py::array::c_style | py::array::forcecast>;
struct Loop { const float* left; const float* right; long size; };
struct Stereo { double left = 0, right = 0; };

long js_round(double x) { return static_cast<long>(std::floor(x + .5)); }

double aligned_offset(const Loop& loop, double fs, double scan, double reference, double rate) {
    const long size = loop.size;
    auto wrap = [size](long i) { return ((i % size) + size) % size; };
    const long center = js_round(scan * fs), expected = js_round(reference * fs);
    const long step = std::max(1L, js_round(fs / 6000)), radius = js_round(.012 * fs);
    float target[64];
    double energy = 0;
    for (int i = 0; i < 64; i++) {
        target[i] = loop.left[wrap(expected + js_round(i * step * rate))];
        energy += static_cast<double>(target[i]) * target[i];
    }
    if (energy < 1e-10) return wrap(center) / fs;
    long best = center;
    double best_score = -INFINITY;
    for (long delta = -radius; delta <= radius; delta += step) {
        double dot = 0, power = 0;
        for (int i = 0; i < 64; i++) {
            const double value = loop.left[wrap(center + delta + js_round(i * step * rate))];
            dot += target[i] * value;
            power += value * value;
        }
        const double score = dot / std::sqrt(std::max(energy * power, 1e-20)) - .0001 * std::abs(delta) / radius;
        if (score > best_score) { best_score = score; best = center + delta; }
    }
    return wrap(best) / fs;
}

struct Granular {
    struct Grain { double position; int age; };
    Loop loop;
    double fs, scan = 0;
    int length, hop;
    long age = 0;
    std::vector<float> window;
    std::vector<Grain> grains;

    Granular(Loop l, double rate) : loop(l), fs(rate), length(js_round(.16 * rate)), hop(js_round(length / 4.)), window(length) {
        for (int i = 0; i < length; i++) window[i] = static_cast<float>((1 - std::cos(2 * kPi * i / length)) / 4);
        grains.reserve(8);
    }
    Stereo sample(double rate) {
        const long size = loop.size;
        if (age % hop == 0) {
            const double offset = grains.empty() ? 0 : aligned_offset(loop, fs, scan / fs, grains.back().position / fs, rate);
            grains.push_back({offset * fs, 0});
        }
        Stereo out;
        for (auto& grain : grains) {
            const long index = static_cast<long>(std::floor(grain.position));
            const double fraction = grain.position - index;
            out.left += (loop.left[index % size] * (1 - fraction) + loop.left[(index + 1) % size] * fraction) * window[grain.age];
            out.right += (loop.right[index % size] * (1 - fraction) + loop.right[(index + 1) % size] * fraction) * window[grain.age];
            grain.position = std::fmod(grain.position + rate, static_cast<double>(size));
            grain.age++;
        }
        if (!grains.empty() && grains.front().age >= length) grains.erase(grains.begin());
        scan += 1;
        age++;
        return out;
    }
};

struct Biquad {
    double b0 = 1, b1 = 0, b2 = 0, a1 = 0, a2 = 0;
    std::array<std::array<double, 4>, 2> state{};
    void set(double nb0, double nb1, double nb2, double a0, double na1, double na2) {
        b0 = nb0 / a0; b1 = nb1 / a0; b2 = nb2 / a0; a1 = na1 / a0; a2 = na2 / a0;
    }
    void peak(double hz, double gain_db, double q, double fs) {
        const double gain = std::pow(10, gain_db / 40), w = 2 * kPi * hz / fs, alpha = std::sin(w) / (2 * q), c = std::cos(w);
        set(1 + alpha * gain, -2 * c, 1 - alpha * gain, 1 + alpha / gain, -2 * c, 1 - alpha / gain);
    }
    void lowpass(double hz, double q, double fs) {
        const double w = 2 * kPi * hz / fs, alpha = std::sin(w) / (2 * q), c = std::cos(w);
        set((1 - c) / 2, 1 - c, (1 - c) / 2, 1 + alpha, -2 * c, 1 - alpha);
    }
    void highpass(double hz, double q, double fs) {
        const double w = 2 * kPi * hz / fs, alpha = std::sin(w) / (2 * q), c = std::cos(w);
        set((1 + c) / 2, -(1 + c), (1 + c) / 2, 1 + alpha, -2 * c, 1 - alpha);
    }
    double process(double x, int channel) {
        auto& s = state[channel];
        const double y = b0 * x + b1 * s[0] + b2 * s[1] - a1 * s[2] - a2 * s[3];
        s[1] = s[0]; s[0] = x; s[3] = s[2]; s[2] = y;
        return y;
    }
};

// The fixed stage after a 'stack' voice's player: one low peak and a low-pass, both following the playback rate.
struct Stage {
    double hz, gain_db, q, cutoff, fs, last_rate = 1;
    Biquad peak, low;
    Stage(const std::array<double, 4>& v, double rate) : hz(v[0]), gain_db(v[1]), q(v[2]), cutoff(v[3]), fs(rate) {
        peak.peak(hz, gain_db, q, fs);
        low.lowpass(cutoff, .707, fs);
    }
    Stereo process(Stereo in, double rate) {
        if (std::abs(rate / last_rate - 1) > .005) {
            last_rate = rate;
            low.lowpass(std::min(fs * .45, cutoff * rate), .707, fs);
            peak.peak(std::min(fs * .45, hz * rate), gain_db, q, fs);
        }
        return {low.process(peak.process(in.left, 0), 0), low.process(peak.process(in.right, 1), 1)};
    }
};

// One player: Rising is one granular voice; Evolving crossfades two voices an octave apart.
struct Source {
    Loop loop;
    double fs;
    bool evolving = false;
    int fade = 0;
    std::vector<Granular> voices, previous;
    std::optional<Stage> stage;

    Source(Loop l, double rate) : loop(l), fs(rate), voices{Granular(l, rate)} {}
    Stereo mix_voices(std::vector<Granular>& set, double rate, double position) {
        if (set.size() == 1) return set[0].sample(rate);
        Stereo out;
        for (int i = 0; i < 2; i++) {
            const double u = std::fmod(std::fmod(position + i, 2.) + 2., 2.);
            const double s = std::sin(kPi / 2 * u), gain = s * s;
            const Stereo value = set[i].sample(rate * std::pow(2., u - 1));
            out.left += value.left * gain;
            out.right += value.right * gain;
        }
        return out;
    }
    Stereo sample(double rate, bool evolve, double position) {
        if (evolve != evolving) {
            evolving = evolve;
            previous = std::move(voices);
            voices.assign(evolve ? 2 : 1, Granular(loop, fs));
            fade = 0;
        }
        Stereo out = mix_voices(voices, rate, position);
        if (!previous.empty()) {
            double x = std::clamp(fade / (.16 * fs), 0., 1.);
            const double mix = x * x * (3 - 2 * x);
            const Stereo old = mix_voices(previous, rate, position);
            out.left = old.left * (1 - mix) + out.left * mix;
            out.right = old.right * (1 - mix) + out.right * mix;
            if (++fade >= .16 * fs) previous.clear();
        }
        return stage ? stage->process(out, rate) : out;
    }
};

// Same as AudioParam.setTargetAtTime.
struct Smooth {
    double value = 0, target = 0, step = 1;
    void to(double next, double seconds, double fs) { target = next; step = 1 - std::exp(-1 / (seconds * fs)); }
    double advance() { return value += (target - value) * step; }
};

struct FFT {
    std::size_t n;
    std::vector<std::complex<double>> twiddle;
    std::vector<std::size_t> reverse;
    explicit FFT(std::size_t size) : n(size), twiddle(size / 2), reverse(size) {
        for (std::size_t k = 0; k < n / 2; k++) { const double a = -2 * kPi * static_cast<double>(k) / static_cast<double>(n); twiddle[k] = std::complex<double>(std::cos(a), std::sin(a)); }
        for (std::size_t i = 0, j = 0; i < n; i++) {
            reverse[i] = j;
            std::size_t bit = n >> 1;
            for (; j & bit; bit >>= 1) j ^= bit;
            j ^= bit;
        }
    }
    void run(std::vector<std::complex<double>>& x, bool inverse) const {
        for (std::size_t i = 0; i < n; i++) if (i < reverse[i]) std::swap(x[i], x[reverse[i]]);
        for (std::size_t len = 2; len <= n; len <<= 1) {
            const std::size_t stride = n / len;
            for (std::size_t i = 0; i < n; i += len)
                for (std::size_t k = 0; k < len / 2; k++) {
                    const std::complex<double> t = twiddle[k * stride];
                    const std::complex<double> w(t.real(), inverse ? -t.imag() : t.imag());  // conjugate when inverse
                    const auto u = x[i + k], v = x[i + k + len / 2] * w;
                    x[i + k] = u + v;
                    x[i + k + len / 2] = u - v;
                }
        }
        if (inverse) for (auto& value : x) value /= static_cast<double>(n);
    }
};

// roomImpulse() in plainSource.ts, then the loudness normalisation a Web Audio ConvolverNode applies.
std::array<std::vector<double>, 2> room(double fs, double seconds) {
    const long frames = js_round(fs * seconds);
    std::array<std::vector<double>, 2> out;
    std::uint32_t seed = 11;
    double power = 0;
    for (auto& channel : out) {
        channel.resize(frames);
        double smooth = 0;
        for (long i = 0; i < frames; i++) {
            const double t = static_cast<double>(i) / frames;
            seed = seed * 1664525u + 1013904223u;
            const double white = seed / 4294967296. * 2 - 1;
            smooth += (1 - .85 * t) * (white - smooth);
            channel[i] = static_cast<float>(smooth * std::exp(-6.9 * t) * (i < fs * .004 ? i / (fs * .004) : 1));
            power += channel[i] * channel[i];
        }
    }
    power = std::max(std::sqrt(power / (2. * frames)), .000125);
    const double scale = .00125 / power * 44100 / fs;
    for (auto& channel : out) for (auto& value : channel) value *= scale;
    return out;
}

// Uniformly partitioned overlap-save convolution: kBlock in, kBlock out, no latency beyond the block.
struct Convolver {
    static constexpr std::size_t B = kBlock, N = 2 * kBlock, K = kBlock + 1;
    FFT fft{N};
    std::size_t parts, head = 0;
    std::array<std::vector<std::complex<double>>, 2> filter, history;
    std::array<std::vector<double>, 2> last{std::vector<double>(B), std::vector<double>(B)};
    std::vector<std::complex<double>> buffer = std::vector<std::complex<double>>(N);  // one declaration each: MSVC 14.41 lost
    std::vector<std::complex<double>> sum = std::vector<std::complex<double>>(K);  // the second one of a combined pair (C2065)

    explicit Convolver(const std::array<std::vector<double>, 2>& impulse) : parts(std::max<std::size_t>(1, (impulse[0].size() + B - 1) / B)) {
        for (int c = 0; c < 2; c++) {
            filter[c].resize(parts * K);
            history[c].assign(parts * K, {});
            for (std::size_t p = 0; p < parts; p++) {
                std::fill(buffer.begin(), buffer.end(), std::complex<double>());
                for (std::size_t i = 0; i < B && p * B + i < impulse[c].size(); i++) buffer[i] = impulse[c][p * B + i];
                fft.run(buffer, false);
                std::copy(buffer.begin(), buffer.begin() + K, filter[c].begin() + p * K);
            }
        }
    }
    void process(const std::array<std::vector<double>, 2>& in, std::array<std::vector<double>, 2>& out) {
        for (int c = 0; c < 2; c++) {
            for (std::size_t i = 0; i < B; i++) { buffer[i] = last[c][i]; buffer[B + i] = in[c][i]; }
            last[c] = in[c];
            fft.run(buffer, false);
            std::copy(buffer.begin(), buffer.begin() + K, history[c].begin() + head * K);
            std::fill(sum.begin(), sum.end(), std::complex<double>());
            for (std::size_t p = 0; p < parts; p++) {
                const auto* x = &history[c][((head + parts - p) % parts) * K];
                const auto* h = &filter[c][p * K];
                for (std::size_t k = 0; k < K; k++) sum[k] += x[k] * h[k];
            }
            for (std::size_t k = 0; k < K; k++) buffer[k] = sum[k];
            for (std::size_t k = 1; k < B; k++) buffer[N - k] = std::complex<double>(sum[k].real(), -sum[k].imag());  // conjugate (older MSVC lacks a usable std::conj)
            fft.run(buffer, true);
            for (std::size_t i = 0; i < B; i++) out[c][i] = buffer[B + i].real();
        }
        head = (head + 1) % parts;
    }
};

// One sound's playback settings (labEngine Fx fields that block sounds use, plus the motion).
struct Sound {
    bool evolving = false;
    double travel = 1, resonance_db = 0, reverb = 0, size = 0, tone = 6000, follow = 0, peak_hz = 0, root_hz = 0, gain = 1;
    std::optional<std::array<double, 4>> stage;   // peak Hz, peak dB, Q, low-pass Hz
    std::optional<std::array<double, 9>> trend;   // rest x3, full x3, mix x3
};
// DrivingInput in drivingSoundMapping.ts; kNone where the vehicle sent nothing.
struct Input {
    bool running = false, starting = false, stale = false;
    double speed = 0, throttle = 0, brake = kNone, motor_load = kNone, rpm = kNone, max_rpm = kNone, power = kNone, acceleration = kNone, kmh_per_octave = kNone;
};
struct Targets { double rate, stage, gains[3], drive, smoothing, cutoff, drive_gain; };

double unit(double v) { return std::isfinite(v) ? std::clamp(v, 0., 1.) : 0.; }
double ease(double v) { const double x = unit(v); return x * x * (3 - 2 * x); }

// rigTargets() with drivingSoundTargets() inside, for the 'exponential' response LabPlayer uses.
Targets drive_targets(const Input& in, const Sound& s, double previous_drive_gain) {
    const bool rise = !s.evolving;
    const double pedal = unit(in.brake) > 0 ? 0 : unit(in.throttle);
    const bool has_load = std::isfinite(in.motor_load);
    const double load = has_load ? std::clamp(in.motor_load, -1., 1.) : 0;
    const double power = has_load && load < 0 ? 0 : unit(std::isnan(in.power) ? (has_load ? std::max(0., load) : pedal) : in.power);
    const double effort = has_load ? unit(.35 * pedal + .65 * std::max(0., load)) : pedal;
    const double x = unit(effort), propulsion = x == 0 || x == 1 ? x : x * x * x;
    const double speed = std::max(0., std::isfinite(in.speed) ? in.speed : 0);
    const double coast = .004 * ease(speed / 20);
    const double presence = std::max(.65 * effort + .35 * propulsion, coast);
    const double regen = has_load ? std::max(0., -load) : 0;
    const bool has_rpm = std::isfinite(in.rpm) && std::isfinite(in.max_rpm) && in.max_rpm > 0;
    const double speed_register = rise ? std::pow(unit(speed / 120), .75) : unit(speed / 140);
    const double motion = has_rpm ? unit(in.rpm / (.12 * in.max_rpm)) : unit(in.speed / 15);
    const double intent = unit((pedal - .03) / .12);
    const double activity = std::max(motion * motion * (3 - 2 * motion), intent * intent * (3 - 2 * intent));
    const double pitch_register = .9 * speed_register + .1 * power;
    const double high_speed = std::max(0., std::isfinite(in.speed) ? in.speed - 100 : 0);
    const double quiet = !rise && std::isfinite(in.acceleration)
        ? ease(in.speed / 5) * (1 - ease((in.speed - 30) / 40)) * (1 - ease((std::max(pedal, power) - .25) / .4)) * (1 - ease(in.acceleration / .8))
        : 0;
    const double launch = (1 - pitch_register) * (1 - pitch_register);
    const double semitones = -10 - launch + (rise ? 13 : 11) * s.travel * pitch_register + (rise ? 0 : 4 * (1 - std::exp(-high_speed / 80)));
    const double drive_gain = in.running && !in.starting && !in.stale ? activity * (.9 * std::max(presence * (1 - .6 * quiet), coast) + .03 * regen) : 0;
    Targets t{};
    t.rate = std::pow(2., semitones / 12);
    if (s.peak_hz > 0 && s.root_hz > 0) t.rate = std::min(t.rate, s.peak_hz / s.root_hz);
    t.stage = rise ? 0 : speed / (in.kmh_per_octave > 0 ? in.kmh_per_octave : 80);
    const double trend_speed = std::clamp(in.speed / 120, 0., 1.), trend_pedal = std::clamp(propulsion, 0., 1.);
    for (int i = 0; i < 3; i++) {
        if (!s.trend) { t.gains[i] = 1; continue; }
        const auto& r = *s.trend;
        const double u = r[6 + i] * trend_speed + (1 - r[6 + i]) * trend_pedal;
        t.gains[i] = r[i] + (r[3 + i] - r[i]) * u;
    }
    t.drive = std::sqrt(std::clamp(drive_gain, 0., 1.)) * s.gain;
    t.smoothing = drive_gain < previous_drive_gain ? .18 : .8 / 3.676;
    t.cutoff = std::clamp(s.tone * std::pow(2., s.follow * (2 * propulsion - 1)), 200., 20000.);
    t.drive_gain = drive_gain;
    return t;
}

// The start-up welcome choir, rendered once at the output rate (port of desktop/src/legacy/welcomeSound.ts, the Web Audio original):
// a Dmaj9 chord, 4 detuned and panned singers per note with vibrato, entering low to high over 0.2 s; peak 1.2 kHz, low-pass
// 5.5 kHz, quiet breath noise above 7 kHz, a 0.7 s exponential swell, release by 2.2 s, then dry 0.45 + 2.5 s hall 0.9.
std::vector<float> welcome_choir(double fs, double volume) {
    const double release = 2.2, stop = release + .05;
    const long frames = js_round(5 * fs), padded = (frames + kBlock - 1) / kBlock * kBlock;
    // The voice's periodic wave: harmonics 1/n^1.3, normalised to peak 1 as a Web Audio PeriodicWave is.
    constexpr int kTable = 8192;
    std::vector<double> wave(kTable + 1);
    double peak = 0;
    for (int i = 0; i < kTable; i++) {
        for (int n = 1; n <= 12; n++) wave[i] += std::sin(2 * kPi * n * i / kTable) / std::pow(n, 1.3);
        peak = std::max(peak, std::abs(wave[i]));
    }
    for (auto& v : wave) v /= peak;
    wave[kTable] = wave[0];
    const double chord[][2] = {{146.8, .55}, {220, .3}, {293.7, .5}, {370, .3}, {440, .4}, {587.3, 1}, {740, .65}, {880, .55}, {1109, .3}, {1174.7, .45}, {1318.5, .25}};
    const double singers[][2] = {{-30, -.9}, {-12, -.35}, {10, .35}, {28, .9}};  // detune cents, pan
    const int notes = sizeof(chord) / sizeof(chord[0]);
    std::array<std::vector<double>, 2> bus{std::vector<double>(padded), std::vector<double>(padded)};
    const long end = js_round(stop * fs);
    for (int k = 0; k < notes; k++) {
        const double hz = chord[k][0], level = chord[k][1] / 4, enter = .2 * k / (notes - 1);
        for (const auto& singer : singers) {
            const double cents = singer[0] + (k % 3 - 1) * 3, ratio = std::pow(2, cents / 1200);
            const double vib_hz = 4.8 + (singer[0] + 30) / 60, vib_depth = hz * .003;
            const double x = (singer[1] + 1) / 2, left = std::cos(x * kPi / 2), right = std::sin(x * kPi / 2);  // equal-power pan
            double phase = 0;
            for (long n = js_round(enter * fs); n < end; n++) {
                const double t = n / fs - enter;
                const double gain = level * std::min(1., t / .25);
                const double position = phase * kTable;
                const int i = static_cast<int>(position);
                const double value = (wave[i] + (wave[i + 1] - wave[i]) * (position - i)) * gain;
                bus[0][n] += value * left;
                bus[1][n] += value * right;
                phase += (hz + vib_depth * std::sin(2 * kPi * vib_hz * t)) * ratio / fs;
                phase -= std::floor(phase);
            }
        }
    }
    Biquad presence, soft, air;
    presence.peak(1200, 5, 1, fs);
    soft.lowpass(5500, std::pow(10, .5 / 20), fs);  // Web Audio low- and high-pass Q is in dB
    air.highpass(7000, std::pow(10, 1. / 20), fs);
    std::uint32_t seed = 7;
    for (long n = 0; n < padded; n++) {
        const double t = n / fs;
        double breath = 0;
        if (n < end) { seed = seed * 1664525u + 1013904223u; breath = air.process(seed / 4294967296. * 2 - 1, 0) * .08; }
        // Swell from -60 dB to full by 0.7 s, hold to 1.3 s, exponential release to 0.0001 at 2.2 s.
        const double envelope = t < .7 ? volume * .001 * std::pow(1000., t / .7) : t < 1.3 ? volume
                              : t < release ? volume * std::pow(.0001 / volume, (t - 1.3) / (release - 1.3)) : .0001;
        for (int c = 0; c < 2; c++) bus[c][n] = (soft.process(presence.process(bus[c][n], c), c) + breath) * envelope;
    }
    Convolver hall(room(fs, 2.5));
    std::array<std::vector<double>, 2> in{std::vector<double>(kBlock), std::vector<double>(kBlock)};
    std::array<std::vector<double>, 2> wet = in;
    std::vector<float> out(frames * 2);
    for (long start = 0; start < padded; start += kBlock) {
        for (int c = 0; c < 2; c++) std::copy_n(bus[c].begin() + start, kBlock, in[c].begin());
        hall.process(in, wet);
        for (long i = 0; i < kBlock && start + i < frames; i++)
            for (int c = 0; c < 2; c++) out[(start + i) * 2 + c] = static_cast<float>(in[c][i] * .45 + wet[c][i] * .9);
    }
    return out;
}

// One playing sound: three players -> levels -> 12 ms delay -> low-pass -> drive level -> dry + reverb -> master.
class Rig {
public:
    Rig(const float* stems, long loop_frames, double fs, const Sound& sound, double volume)
        : fs_(fs), sound_(sound), start_(js_round(.03 * fs)), interval_(js_round(.05 * fs)), delay_(js_round(.012 * fs)) {
        // Linear resampling of the 48 kHz loops to the output rate, as sourceAudioBuffers() does.
        const long frames = js_round(loop_frames * fs / 48000.);
        loops_.assign(6, std::vector<float>(frames));
        for (int c = 0; c < 6; c++)
            for (long i = 0; i < frames; i++) {
                const double position = i * 48000. / fs;
                const long index = static_cast<long>(std::floor(position));
                const double fraction = position - index;
                const float* data = stems + c * loop_frames;
                loops_[c][i] = static_cast<float>(data[index % loop_frames] * (1 - fraction) + data[(index + 1) % loop_frames] * fraction);
            }
        players_.reserve(3);
        for (int p = 0; p < 3; p++) {
            players_.emplace_back(Loop{loops_[2 * p].data(), loops_[2 * p + 1].data(), frames}, fs);
            if (sound.stage) players_.back().stage.emplace(*sound.stage, fs);
        }
        if (sound.reverb > 0 && sound.size > 0) reverb_ = std::make_unique<Convolver>(room(fs, sound.size));
        master_.to(volume, .05, fs);
        for (auto& v : bus_) v.resize(kBlock);
        for (auto& v : wet_) v.resize(kBlock);
    }
    void set_volume(double volume) { if (fade_left_ < 0) master_.to(volume, .05, fs_); }
    // A fixed drive (Sound Lab's simulated sweep) instead of the live vehicle state; loop: start again at the end.
    void set_drive(std::vector<Input> rows, bool loop) { script_ = std::move(rows); loop_ = loop; }
    // Pool check (tools/sound_map): drive level and master held at 1, so only the sound's character is measured; the drive level
    // of every 50 ms step is recorded instead, to find the audible part of the drive.
    void hold_level() { check_ = true; master_.value = master_.target = 1; }
    const std::vector<double>& levels() const { return levels_; }
    void fade_out() { master_.to(0, .03, fs_); fade_left_ = js_round(.2 * fs_); }
    bool done() const { return fade_left_ == 0; }

    // Adds kBlock samples to left/right. input(step) gives the vehicle state for each 50 ms step.
    void render(double* left, double* right, const std::function<const Input&(long)>& input) {
        std::array<double, kBlock> level;
        for (int i = 0; i < kBlock; i++, n_++) {
            if (n_ % interval_ == 0) {
                const long k = n_ / interval_, size = static_cast<long>(script_.size());
                step(script_.empty() ? input(k) : script_[loop_ ? k % size : std::min(k, size - 1)], n_ == 0);
            }
            if (n_ % 128 == 0) {  // the browser reads these once per audio block
                block_position_ = position_.value;
                low_.lowpass(std::min(cutoff_.value, fs_ * .49), std::pow(10, sound_.resonance_db / 20), fs_);  // Web Audio low-pass Q is in dB
            }
            const double speed = static_cast<float>(rate_.value);  // pitch is per sample in the browser player
            rate_.advance(); position_.advance(); cutoff_.advance();
            Stereo sum;
            for (int p = 0; p < 3; p++) {
                const double gain = gains_[p].advance();
                if (n_ < start_) continue;
                const Stereo value = players_[p].sample(speed, sound_.evolving, block_position_);
                sum.left += static_cast<float>(value.left) * gain;
                sum.right += static_cast<float>(value.right) * gain;
            }
            std::swap(sum, delay_[delay_index_]);  // labEngine's vibrato delay line: 12 ms even with vibrato off
            delay_index_ = (delay_index_ + 1) % delay_.size();
            const double d = check_ ? (drive_.advance(), 1.) : drive_.advance();
            bus_[0][i] = low_.process(sum.left, 0) * d;
            bus_[1][i] = low_.process(sum.right, 1) * d;
            level[i] = master_.advance();
        }
        if (reverb_) reverb_->process(bus_, wet_);
        for (int i = 0; i < kBlock; i++) {
            const double dry = 1 - sound_.reverb * .5;
            left[i] += (bus_[0][i] * dry + (reverb_ ? wet_[0][i] * sound_.reverb : 0)) * level[i];
            right[i] += (bus_[1][i] * dry + (reverb_ ? wet_[1][i] * sound_.reverb : 0)) * level[i];
        }
        if (fade_left_ > 0) fade_left_ = std::max(0L, fade_left_ - kBlock);
    }

private:
    void step(const Input& in, bool immediate) {
        const Targets t = drive_targets(in, sound_, drive_gain_);
        drive_gain_ = t.drive_gain;
        rate_.to(t.rate, !sound_.evolving && t.rate < rate_.value ? 1 : .35, fs_);  // Rising: pitch falls slower than it climbs
        position_.to(t.stage, .35, fs_);
        for (int p = 0; p < 3; p++) gains_[p].to(t.gains[p], .35, fs_);
        drive_.to(t.drive, t.smoothing, fs_);
        cutoff_.to(t.cutoff, .15, fs_);
        if (immediate) {
            rate_.value = t.rate; position_.value = t.stage; drive_.value = t.drive; cutoff_.value = t.cutoff;
            for (int p = 0; p < 3; p++) gains_[p].value = t.gains[p];
        }
        if (check_) levels_.push_back(drive_.value);
    }
    double fs_;
    Sound sound_;
    long start_, interval_, n_ = 0, fade_left_ = -1;
    std::vector<std::vector<float>> loops_;
    std::vector<Source> players_;
    Smooth rate_, position_, drive_, cutoff_, master_;
    std::array<Smooth, 3> gains_;
    Biquad low_;
    std::vector<Stereo> delay_;
    std::size_t delay_index_ = 0;
    double block_position_ = 0, drive_gain_ = 0;
    std::unique_ptr<Convolver> reverb_;
    std::array<std::vector<double>, 2> bus_, wet_;
    std::vector<Input> script_;  // fixed drive, if any
    bool check_ = false;
    std::vector<double> levels_;
    bool loop_ = false;
};

// Live playback to the default output device. Vehicle state comes from Python (set_input); the drive steps run on the
// audio clock, every 50 ms, with the latest state. A new sound replaces the old one with the same fades as LabPlayer.
class LivePlayer {
public:
    ~LivePlayer() { try { output_.stop(); } catch (...) {} }
    void play(const float* stems, long loop_frames, const Sound& sound, double volume, bool open, std::vector<Input> drive = {}, bool loop = false) {
        std::optional<evsound::OutputDevice> device;
        if (open && !output_.opened()) { device = evsound::Output::default_device(); fs_ = device->sample_rate; }
        if (fs_ < 8000) throw std::runtime_error("Output sample rate must be at least 8000 Hz.");
        auto rig = std::make_unique<Rig>(stems, loop_frames, fs_, sound, volume);
        if (!drive.empty()) rig->set_drive(std::move(drive), loop);
        {
            std::lock_guard<std::mutex> lock(mutex_);
            retire();
            current_ = std::move(rig);
        }
        if (device) output_.start(*device, [this](float* out, unsigned long frames, int channels) { fill(out, frames, channels); });
    }
    // The welcome choir, mixed on top of whatever plays (the car's sound starts under it).
    void welcome(double volume, bool open) {
        std::optional<evsound::OutputDevice> device;
        if (open && !output_.opened()) { device = evsound::Output::default_device(); fs_ = device->sample_rate; }
        std::vector<float> choir = welcome_choir(fs_, volume);
        {
            std::lock_guard<std::mutex> lock(mutex_);
            choir.swap(chime_);  // the old choir is freed here, not on the audio thread
            chime_index_ = 0;
        }
        if (device) output_.start(*device, [this](float* out, unsigned long frames, int channels) { fill(out, frames, channels); });
    }
    void stop() { std::lock_guard<std::mutex> lock(mutex_); retire(); }
    void set_volume(double volume) { std::lock_guard<std::mutex> lock(mutex_); if (current_) current_->set_volume(volume); }
    void set_input(const Input& input) {
        std::vector<std::unique_ptr<Rig>> drop;  // freed here, not on the audio thread
        std::lock_guard<std::mutex> lock(mutex_);
        input_ = input;
        drop.swap(finished_);
    }
    bool playing() { std::lock_guard<std::mutex> lock(mutex_); return !!current_; }
    bool active() const { return output_.opened() && output_.active(); }
    // The output device changed: close the stream (so PortAudio can refresh its devices) and drop the sounds, which were built
    // for the old device's sample rate. play() opens the new default device.
    void close() {
        output_.stop();
        std::lock_guard<std::mutex> lock(mutex_);
        if (current_) finished_.push_back(std::move(current_));
        for (auto& rig : fading_) finished_.push_back(std::move(rig));
        fading_.clear();
        pending_ = kBlock;
    }
    // The last kScope samples played (mono), oldest first: the page's waveform and spectrum graphs.
    std::vector<float> scope() {
        std::lock_guard<std::mutex> lock(mutex_);
        std::vector<float> out(kScope);
        for (std::size_t i = 0; i < kScope; i++) out[i] = scope_[(scope_index_ + i) % kScope];
        return out;
    }
    double sample_rate() const { return fs_; }
    void fill(float* out, unsigned long frames, int channels) {
        std::lock_guard<std::mutex> lock(mutex_);
        for (unsigned long f = 0; f < frames; f++) {
            if (pending_ == kBlock) { render_block(); pending_ = 0; }
            float l = static_cast<float>(left_[pending_]), r = static_cast<float>(right_[pending_]);
            if (chime_index_ < chime_.size()) { l += chime_[chime_index_]; r += chime_[chime_index_ + 1]; chime_index_ += 2; }
            scope_[scope_index_] = .5f * (l + r); scope_index_ = (scope_index_ + 1) % kScope;
            if (channels == 1) out[f] = .5f * (l + r);
            else { out[f * channels] = l; out[f * channels + 1] = r; for (int c = 2; c < channels; c++) out[f * channels + c] = 0; }
            pending_++;
        }
    }
    void use_rate(double fs) { if (!output_.opened()) fs_ = fs; }  // tests: render without a device

private:
    void retire() { if (current_) { current_->fade_out(); fading_.push_back(std::move(current_)); } }
    void render_block() {
        left_.fill(0); right_.fill(0);
        const auto input = [this](long) -> const Input& { return input_; };
        if (current_) current_->render(left_.data(), right_.data(), input);
        for (auto& rig : fading_) rig->render(left_.data(), right_.data(), input);
        for (auto it = fading_.begin(); it != fading_.end();)
            if ((*it)->done()) { finished_.push_back(std::move(*it)); it = fading_.erase(it); } else ++it;
    }
    evsound::Output output_;
    std::mutex mutex_;
    double fs_ = 48000;
    Input input_;
    std::unique_ptr<Rig> current_;
    std::vector<std::unique_ptr<Rig>> fading_, finished_;
    std::array<double, kBlock> left_{}, right_{};
    int pending_ = kBlock;
    std::vector<float> chime_;  // welcome choir, interleaved stereo
    std::size_t chime_index_ = 0;
    static constexpr std::size_t kScope = 4096;
    std::array<float, kScope> scope_{};
    std::size_t scope_index_ = 0;
};

double number(const py::dict& d, const char* key, double fallback) {
    if (!d.contains(key) || d[key].is_none()) return fallback;
    const double v = d[key].cast<double>();
    if (!std::isfinite(v)) throw py::value_error(std::string("Sound setting is not finite: ") + key);
    return v;
}
Sound read_sound(const py::dict& d) {
    Sound s;
    s.evolving = d.contains("evolving") && d["evolving"].cast<bool>();
    s.travel = number(d, "travel", 1); s.resonance_db = number(d, "resonance_db", 0); s.reverb = std::clamp(number(d, "reverb", 0), 0., 1.);
    s.size = std::clamp(number(d, "size", 0), 0., 10.); s.tone = number(d, "tone", 6000); s.follow = number(d, "follow", 0);
    s.peak_hz = number(d, "peak_hz", 0); s.root_hz = number(d, "root_hz", 0); s.gain = number(d, "gain", 1);
    if (d.contains("stage") && !d["stage"].is_none()) s.stage = d["stage"].cast<std::array<double, 4>>();
    if (d.contains("trend") && !d["trend"].is_none()) s.trend = d["trend"].cast<std::array<double, 9>>();
    return s;
}
// One drive step as a row: running, starting, speed, throttle, brake, motor load, rpm, max rpm, power, acceleration, km/h per octave.
Input read_input(const double* r) {
    Input in;
    in.running = r[0] > .5; in.starting = r[1] > .5;
    in.speed = r[2]; in.throttle = r[3]; in.brake = r[4]; in.motor_load = r[5]; in.rpm = r[6]; in.max_rpm = r[7];
    in.power = r[8]; in.acceleration = r[9]; in.kmh_per_octave = r[10];
    return in;
}
const float* stem_data(const Floats& stems) {
    if (stems.ndim() != 3 || stems.shape(0) != 3 || stems.shape(1) != 2 || stems.shape(2) < 2) throw py::value_error("Expected stems (3, 2, frames).");
    return stems.data();
}

// The whole 22 s drive rendered offline through the same Rig the live player uses. check: level held at 1 (pool check), and the
// drive level per 50 ms step is returned too.
py::object render_drive(Floats stems, Doubles inputs, double fs, double seconds, py::dict settings, double volume, bool check) {
    const float* data = stem_data(stems);
    if (inputs.ndim() != 2 || inputs.shape(0) < 1 || inputs.shape(1) != 11) throw py::value_error("Expected inputs (steps, 11).");
    if (!(fs >= 8000 && fs <= 192000 && seconds > 0 && seconds <= 60)) throw py::value_error("Render settings out of range.");
    const Sound sound = read_sound(settings);
    std::vector<Input> rows;
    for (py::ssize_t i = 0; i < inputs.shape(0); i++) rows.push_back(read_input(inputs.data() + i * 11));
    const long frames = js_round(fs * seconds);
    py::array_t<float> result({static_cast<py::ssize_t>(frames), static_cast<py::ssize_t>(2)});
    float* out = result.mutable_data();
    std::vector<double> levels;
    {
        py::gil_scoped_release release;
        Rig rig(data, static_cast<long>(stems.shape(2)), fs, sound, volume);
        if (check) rig.hold_level();
        const auto input = [&rows](long step) -> const Input& { return rows[std::min<std::size_t>(step, rows.size() - 1)]; };
        std::array<double, kBlock> left, right;
        for (long n = 0; n < frames; n += kBlock) {
            left.fill(0); right.fill(0);
            rig.render(left.data(), right.data(), input);
            for (long i = 0; i < kBlock && n + i < frames; i++) { out[(n + i) * 2] = static_cast<float>(left[i]); out[(n + i) * 2 + 1] = static_cast<float>(right[i]); }
        }
        levels = rig.levels();
    }
    if (check) return py::make_tuple(result, py::array_t<double>(levels.size(), levels.data()));
    return std::move(result);
}

// One player alone, given its rate and Evolving position per sample: used to check it against the JavaScript player.
py::array_t<float> player(Floats stereo, double fs, Doubles rates, Doubles positions, bool evolving, py::object stage_config) {
    if (stereo.ndim() != 2 || stereo.shape(0) != 2 || stereo.shape(1) < 2 || rates.ndim() != 1 || positions.size() != rates.size()) throw py::value_error("Expected a (2, frames) loop and matching rate and position arrays.");
    Source source({stereo.data(), stereo.data() + stereo.shape(1), static_cast<long>(stereo.shape(1))}, fs);
    if (!stage_config.is_none()) source.stage.emplace(stage_config.cast<std::array<double, 4>>(), fs);
    const py::ssize_t frames = rates.size();
    py::array_t<float> result({frames, static_cast<py::ssize_t>(2)});
    float* out = result.mutable_data();
    for (py::ssize_t n = 0; n < frames; n++) {
        const Stereo value = source.sample(rates.data()[n], evolving, positions.data()[n]);
        out[n * 2] = static_cast<float>(value.left);
        out[n * 2 + 1] = static_cast<float>(value.right);
    }
    return result;
}
double optional(py::object v) { return v.is_none() ? kNone : v.cast<double>(); }
}  // namespace

void bind_stem_player(py::module_& m) {
    m.def("render_drive", &render_drive, py::arg("stems"), py::arg("inputs"), py::arg("sample_rate"), py::arg("seconds"), py::arg("settings"), py::arg("volume"), py::arg("check") = false);
    m.def("stem_player", &player);
    m.def("welcome_choir", [](double fs, double volume) {
        if (!(fs >= 8000 && fs <= 192000)) throw py::value_error("Sample rate out of range.");
        const auto out = welcome_choir(fs, std::clamp(volume, 0., 1.));
        return py::array_t<float>({static_cast<py::ssize_t>(out.size() / 2), static_cast<py::ssize_t>(2)}, out.data());
    });
    m.def("drive_targets", [](std::vector<double> row, py::dict settings, double previous, bool stale) {
        if (row.size() != 11) throw py::value_error("Expected 11 input values.");
        Input in = read_input(row.data());
        in.stale = stale;
        const Targets t = drive_targets(in, read_sound(settings), previous);
        return std::vector<double>{t.rate, t.stage, t.gains[0], t.gains[1], t.gains[2], t.drive, t.smoothing, t.cutoff, t.drive_gain};
    });
    py::class_<LivePlayer>(m, "LivePlayer")
        .def(py::init<>())
        .def("play", [](LivePlayer& p, Floats stems, py::dict settings, double volume, bool open, py::object drive, bool loop) {
            const float* data = stem_data(stems);
            const Sound sound = read_sound(settings);
            std::vector<Input> rows;
            if (!drive.is_none()) {
                const Doubles d = drive.cast<Doubles>();
                if (d.ndim() != 2 || d.shape(1) != 11) throw py::value_error("Expected drive (steps, 11).");
                for (py::ssize_t i = 0; i < d.shape(0); i++) rows.push_back(read_input(d.data() + i * 11));
            }
            py::gil_scoped_release release;
            p.play(data, static_cast<long>(stems.shape(2)), sound, std::clamp(volume, 0., 1.), open, std::move(rows), loop);
        }, py::arg("stems"), py::arg("settings"), py::arg("volume"), py::arg("open") = true, py::arg("drive") = py::none(), py::arg("loop") = false)
        .def("welcome", [](LivePlayer& p, double volume, bool open) { p.welcome(std::clamp(volume, 0., 1.), open); },
             py::arg("volume"), py::arg("open") = true, py::call_guard<py::gil_scoped_release>())
        .def("stop", &LivePlayer::stop)
        .def("set_volume", [](LivePlayer& p, double v) { p.set_volume(std::clamp(v, 0., 1.)); })
        .def("set_input", [](LivePlayer& p, bool running, bool starting, double speed, double throttle, py::object brake, py::object motor_load,
                             py::object rpm, py::object max_rpm, py::object power, py::object acceleration, py::object kmh_per_octave) {
            Input in;
            in.running = running; in.starting = starting; in.speed = speed; in.throttle = throttle; in.brake = optional(brake);
            in.motor_load = optional(motor_load); in.rpm = optional(rpm); in.max_rpm = optional(max_rpm); in.power = optional(power);
            in.acceleration = optional(acceleration); in.kmh_per_octave = optional(kmh_per_octave);
            p.set_input(in);
        })
        .def_property_readonly("playing", &LivePlayer::playing)
        .def_property_readonly("active", &LivePlayer::active)
        .def("close", &LivePlayer::close, py::call_guard<py::gil_scoped_release>())
        .def("scope", [](LivePlayer& p) { const auto s = p.scope(); return py::array_t<float>(s.size(), s.data()); })
        .def_property_readonly("sample_rate", &LivePlayer::sample_rate)
        // Tests: the samples the audio callback would write, without opening a device.
        .def("_use_rate", &LivePlayer::use_rate)
        .def("_pull", [](LivePlayer& p, py::ssize_t frames) {
            py::array_t<float> out({frames, static_cast<py::ssize_t>(2)});
            p.fill(out.mutable_data(), static_cast<unsigned long>(frames), 2);
            return out;
        });
}
