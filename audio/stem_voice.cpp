// C++ version of the loop builder for building-block sounds: desktop/src/stackVoice.ts stackStems() with the textures block sounds
// use (0 plain, 3 glass, 9 electric, 10 plain synth, 11 blocks), and the generators behind them (plainSource.ts createPlainVoices,
// sourceDesigner.ts createSourceStems for 'evolution' and 'blocks', sourceRecipe.ts renderRecipe). Keep the numbers in step with
// those files; tests/test_stem_player.py compares the loops. Float32 accumulation is kept where the TypeScript uses Float32Array.
#include <pybind11/numpy.h>
#include <pybind11/pybind11.h>
#include <pybind11/stl.h>
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <map>
#include <optional>
#include <stdexcept>
#include <string>
#include <vector>

namespace py = pybind11;
namespace {
constexpr double kPi = 3.14159265358979323846;
constexpr int FS = 48000, FRAMES = FS * 5;
using Channel = std::vector<float>;
using Stereo = std::array<Channel, 2>;
using Stems = std::array<Stereo, 3>;

double js_round(double x) { return std::floor(x + .5); }
double grid(double hz) { return js_round(hz * 5) / 5; }
Stereo silent() { return {Channel(FRAMES), Channel(FRAMES)}; }
Stems silent3() { return {silent(), silent(), silent()}; }

// plainSource.ts PlainParams (fields block sounds set; the rest keep EXTRAS_OFF values).
struct Plain {
    double rootHz = 175, brightness = .5, hollow = 0, bell = 0, air = 0, softTop = 1800, chord = 0;
    double vowel = 0, vowelShape = .5, fundamental = 1, whine = 0, whineRatio = 8.75, bellModes = 0, detune = 0, chordType = 0,
           lowDetune = 0, lowCut = 0, width = 0;
};
struct Partial { double hz, amp, phase; int voice; };

std::vector<Partial> plain_partials(const Plain& p, double ceiling) {
    const double slope = 2.5 - 2.2 * p.brightness, fade = .45 * (1 - p.brightness), stretch = .004 * p.bell;
    static const double vowels[3][3] = {{300, 870, 2240}, {710, 1020, 2600}, {270, 2290, 3010}};
    const double shape = p.vowelShape * 2;
    const double* from = shape <= 1 ? vowels[0] : vowels[1];
    const double* to = shape <= 1 ? vowels[1] : vowels[2];
    const double mix = shape <= 1 ? shape : shape - 1;
    double f[3];
    for (int i = 0; i < 3; i++) f[i] = from[i] + (to[i] - from[i]) * mix;
    auto gauss = [](double hz, double center, double width) { return std::exp(-.5 * std::pow((hz - center) / width, 2)); };
    auto vowel = [&](double hz) { return 1 - p.vowel + p.vowel * (.3 + 2.2 * gauss(hz, f[0], 110) + 1.4 * gauss(hz, f[1], 140) + .35 * gauss(hz, f[2], 220)); };
    const double low = std::max(0., std::min(1., (p.rootHz - 130) / 30)), chord = p.chord;
    auto semi = [](double n) { return std::pow(2., n / 12); };
    std::vector<std::array<double, 3>> notes;
    if (p.chordType < .5) notes = {{0, 1, 1}, {1, .75, .8 * chord * low}, {2, 1.5, .5 * chord}};
    else if (p.chordType >= 6.5) notes = {{0, 1, 1}, {1, semi(7), .55 * chord}, {2, 2, .5 * chord}, {1, 2 * semi(7), .4 * chord}, {2, 4, .3 * chord}};
    else if (p.chordType >= 5.5) notes = {{0, 1, 1}, {2, 2 * semi(7), .5 * chord}, {1, 2 * semi(4), .45 * chord}, {2, 4, .4 * chord}, {1, 2 * semi(11), .35 * chord}};
    else if (p.chordType >= 4.5) notes = {{0, 1, 1}, {1, semi(2), .5 * chord}, {1, semi(5), .35 * chord}, {2, semi(7), .6 * chord}, {2, 2, .45 * chord}};
    else if (p.chordType >= 3.5) notes = {{0, 1, 1}, {1, semi(4), .6 * chord}, {2, semi(7), .5 * chord}, {2, 2, .4 * chord}};
    else if (p.chordType >= 2.5) notes = {{0, 1, 1}, {1, semi(7), .6 * chord}, {2, 2, .45 * chord}};
    else {
        notes = {{0, 1, 1}, {1, semi(3), .6 * chord}, {2, semi(7), .5 * chord}};
        if (p.chordType >= 1.5) notes.push_back({1, semi(10), .4 * chord});
    }
    static const double spread[5][2] = {{-1, .5}, {-.37, .7}, {0, 1}, {.29, .7}, {.83, .5}};
    double clean = 0;
    for (auto& s : spread) clean += s[1] * s[1];
    clean = std::sqrt(clean);
    std::vector<std::array<double, 2>> copies;
    if (p.detune > 0) for (auto& s : spread) copies.push_back({semi(s[0] * .14 * p.detune), s[1]});
    else copies.push_back({1, 1});
    static const double glass_modes[6] = {1, 2.01, 2.73, 4.17, 5.43, 6.79};
    static const double whine_tones[4][2] = {{1, 1}, {.41, .4}, {.68, .45}, {.9, .12}};
    std::vector<Partial> partials;
    for (const auto& note : notes) {
        const int index = static_cast<int>(note[0]);
        const double multiple = note[1], weight = note[2];
        if (!weight) continue;
        std::vector<std::array<double, 2>> voice;
        for (const auto& copy : copies)
            for (int n = 1;; n++) {
                if (p.bellModes >= .5 && n > 6) break;
                const bool lowp = copies.size() > 1 && !p.lowDetune && p.rootHz * multiple * n < 700;
                if (lowp && copy[0] != 1) continue;
                const double gain = lowp ? clean : copy[1];
                const double ratio = p.bellModes >= .5 ? glass_modes[n - 1] : n * std::sqrt(1 + stretch * n * n);
                const double hz = grid(p.rootHz * multiple * ratio * copy[0]);
                if (hz > ceiling) break;
                voice.push_back({hz, gain * weight * std::pow(n, -slope) * std::exp(-fade * (n - 1)) * (n % 2 ? 1 : 1 - .97 * p.hollow) *
                                         (n == 1 ? p.fundamental : 1) * vowel(hz) / (1 + std::pow(hz / p.softTop, 4)) /
                                         (p.lowCut ? 1 + std::pow(p.lowCut / hz, 4) : 1)});
            }
        if (index == 0 && p.whine > 0) {
            double total = 0;
            for (auto& v : voice) total += v[1];
            for (auto& w : whine_tones) {
                const double hz = grid(p.rootHz * p.whineRatio * w[0]);
                if (hz < ceiling) voice.push_back({hz, .9 * p.whine * w[1] * total});
            }
        }
        for (std::size_t n = 0; n < voice.size(); n++)
            partials.push_back({voice[n][0], voice[n][1], kPi * std::pow(n + 1., 2) / voice.size() + multiple, index});
    }
    return partials;
}

double rms(const std::vector<double>& x) {
    double s = 0;
    for (double v : x) s += v * v;
    const double r = std::sqrt(s / x.size());
    return r ? r : 1;
}

// createPlainVoices(): three stereo stems (main note, 4th below, 5th above).
Stems plain_voices(const Plain& params) {
    std::array<std::vector<double>, 3> voices, right;
    for (auto& v : voices) v.assign(FRAMES, 0);
    const bool wide = params.width > 0;
    if (wide) for (auto& v : right) v.assign(FRAMES, 0);
    std::uint32_t seed = 3;
    auto render = [](std::vector<double>& tone, double hz, double amp, double phase) {
        const double step = 2 * kPi * hz / FS, c = std::cos(step), d = std::sin(step);
        double sine = std::sin(phase), cosine = std::cos(phase);
        for (int i = 0; i < FRAMES; i++) { tone[i] += amp * sine; const double next = sine * c + cosine * d; cosine = cosine * c - sine * d; sine = next; }
    };
    for (const auto& partial : plain_partials(params, std::min(9000., FS * .45))) {
        if (partial.amp < 1e-4) continue;
        render(voices[partial.voice], partial.hz, partial.amp, partial.phase);
        if (wide) {
            const double hz = partial.hz;
            double offset = 0;
            if (hz >= 200) { seed = seed * 1664525u + 1013904223u; offset = params.width * kPi * (seed / 2147483648. - 1); }
            render(right[partial.voice], hz < 200 ? hz : hz + std::max(.2, js_round(hz * (std::pow(2., params.width * 8 / 1200) - 1) * 5) / 5), partial.amp, partial.phase + offset);
        }
    }
    if (params.air > 0) throw std::invalid_argument("Plain voice air is not ported (block sounds keep it at 0).");
    std::vector<double> mix(FRAMES);
    double peak = 0;
    for (int i = 0; i < FRAMES; i++) { mix[i] = voices[0][i] + voices[1][i] + voices[2][i]; peak = std::max(peak, std::abs(mix[i])); }
    const double gain = std::min(.13 / rms(mix), .7 / (peak ? peak : 1));
    Stems out;
    for (int k = 0; k < 3; k++) {
        out[k] = silent();
        for (int i = 0; i < FRAMES; i++) {
            out[k][0][i] = static_cast<float>(voices[k][i] * gain);
            out[k][1][i] = wide ? static_cast<float>(right[k][i] * gain) : out[k][0][i];
        }
    }
    return out;
}

// createSourceStems() for the two families block sounds use, with movement and ensemble at 0 (as stackVoice.ts builds them).
struct Shape {
    double rootRatio = 1, slope = 1.2, evenGain = 1, peak1Hz = NAN, peak1Gain = 0, peak2Hz = NAN, peak2Gain = 0, peakWidth = .4, cutoff = 3000,
           inharm = 0, fmMix = 0, fmRatio = 2.414, fmIndex = 1, noiseMix = 0, amRate = 0, amDepth = 0, lope = 0, drive = 0;
};
Stems source_stems(const std::string& family, double character, const Shape& shape) {
    const bool evolution = family == "evolution";
    if (!evolution && family != "blocks") throw std::invalid_argument("Only the electric and blocks textures are ported.");
    if (shape.noiseMix > 0 || shape.amDepth > 0 || shape.drive > 0) throw std::invalid_argument("Blocks noise, AM and drive are not ported (block sounds keep them at 0).");
    const double register_ = evolution ? .45 : 1;
    const double root = js_round(174.8 * register_ * shape.rootRatio * 5) / 5;
    static const double orders[9] = {.1, .8, .22, 1, .25, .2, .22, .12, .06};
    auto tone = [&](double frequency, double seed) {
        std::vector<double> result(FRAMES);
        if (evolution) {
            const int harmonics = std::min(48, static_cast<int>(std::floor(FS * .45 / frequency)));
            std::vector<double> amp(harmonics);
            for (int h = 1; h <= harmonics; h++) {
                const double hz = frequency * h, weight = h <= 9 ? orders[h - 1] : .05 * 9 / h;
                amp[h - 1] = weight / (1 + std::pow(hz / (2200 + 600 * character), 4));
            }
            for (int i = 0; i < FRAMES; i++) {
                const double time = static_cast<double>(i) / FS, phase = 2 * kPi * frequency * time + seed;
                double value = 0;
                for (int h = 1; h <= harmonics; h++) value += amp[h - 1] * std::sin(h * phase + h * h * 2.39996);
                result[i] = value;
            }
            return result;
        }
        const double width = shape.peakWidth, cutoff = shape.cutoff;
        auto peak = [&](double hz, double center, double gain) { return std::isnan(center) ? 0 : gain * std::exp(-.5 * std::pow(std::log2(hz / center) / width, 2)); };
        std::vector<double> bhz, bamp;
        for (int h = 1; h <= 48; h++) {
            const double hz = js_round(frequency * h * std::sqrt(1 + shape.inharm * h * h) * 5) / 5;
            if (hz >= std::min(FS * .45, cutoff * 4)) break;
            bhz.push_back(hz);
            bamp.push_back(std::pow(h, -shape.slope) * (h % 2 ? 1 : shape.evenGain) * (1 + peak(hz, shape.peak1Hz, shape.peak1Gain) + peak(hz, shape.peak2Hz, shape.peak2Gain)) / (1 + std::pow(hz / cutoff, 4)));
        }
        double bsum = 0;
        for (double a : bamp) bsum += a;
        if (!bsum) bsum = 1;
        const double half = js_round(frequency / 2 * 5) / 5, modulator = js_round(frequency * shape.fmRatio * 5) / 5;
        for (int i = 0; i < FRAMES; i++) {
            const double time = static_cast<double>(i) / FS, phase = 2 * kPi * frequency * time + seed;
            double value = 0;
            for (std::size_t q = 0; q < bhz.size(); q++) value += bamp[q] * std::sin(2 * kPi * bhz[q] * time + (q + 1) * seed);
            value += shape.lope * bsum * .12 * (std::sin(2 * kPi * half * time + seed * .37) + .6 * std::sin(2 * kPi * half * 3 * time + seed * .9));
            if (shape.fmMix) value += shape.fmMix * bsum * .5 * std::sin(phase + shape.fmIndex * std::sin(2 * kPi * modulator * time + seed));
            result[i] = value;
        }
        return result;
    };
    std::array<std::vector<double>, 3> signals;
    signals[0] = tone(root, .3);
    signals[1].assign(FRAMES, 0);  // pad: weight .065 x ensemble x 2 = 0
    signals[2].assign(FRAMES, 0);
    const double weights[3] = {.095, 0, evolution ? 0 : .002 + .004 * character};
    if (weights[2]) for (int i = 0; i < FRAMES; i++) {
        const double phase = 2 * kPi * root * i / FS;
        signals[2][i] = .7 * std::sin(2 * phase) + .2 * std::sin(3 * phase) + .1 * std::sin(4 * phase);
    }
    Stems layers;
    const double coefficient = 1 - std::exp(-2 * kPi * 1600 / FS);
    static const double delays[2][3] = {{.026, .072, .121}, {.039, .094, .147}}, gains[3] = {.15, .08, .035};
    for (int k = 0; k < 3; k++) {
        layers[k] = silent();
        if (!weights[k]) continue;
        const auto& signal = signals[k];
        double s = 0;
        for (double v : signal) s += v * v;
        const double scale = weights[k] / std::max(std::sqrt(s / FRAMES), 1e-12);
        std::vector<double> filtered(FRAMES);
        double previous = 0;
        for (int i = FRAMES - static_cast<int>(js_round(FS * .1)); i < FRAMES; i++) previous += coefficient * (signal[i] - previous);
        for (int i = 0; i < FRAMES; i++) { previous += coefficient * (signal[i] - previous); filtered[i] = previous; }
        for (int c = 0; c < 2; c++) {
            int offsets[3];
            for (int t = 0; t < 3; t++) offsets[t] = static_cast<int>(js_round(delays[c][t] * FS));
            for (int i = 0; i < FRAMES; i++) {
                double value = .88 * signal[i];
                for (int t = 0; t < 3; t++) value += gains[t] * filtered[(i - offsets[t] + FRAMES) % FRAMES];
                layers[k][c][i] = static_cast<float>(value * scale);
            }
        }
    }
    double energy = 0, peakv = 0;
    for (int c = 0; c < 2; c++)
        for (int i = 0; i < FRAMES; i++) {
            const double sample = static_cast<double>(layers[0][c][i]) + layers[1][c][i] + layers[2][c][i];
            energy += sample * sample; peakv = std::max(peakv, std::abs(sample));
        }
    const double scale = std::min(.13 / std::sqrt(energy / (FRAMES * 2.)), .7 / std::max(peakv, 1e-12));
    for (auto& layer : layers) for (auto& channel : layer) for (auto& v : channel) v = static_cast<float>(v * scale);
    return layers;
}

// renderRecipe() for one 'blocks' foundation layer at gain 1, seed 0.
Stems render_blocks(double character, const Shape& shape) {
    Stems out = source_stems("blocks", character, shape);
    double energy = 0, peak = 0;
    for (int c = 0; c < 2; c++)
        for (int i = 0; i < FRAMES; i++) {
            const double sample = static_cast<double>(out[0][c][i]) + out[1][c][i] + out[2][c][i];
            energy += sample * sample; peak = std::max(peak, std::abs(sample));
        }
    const double scale = std::min(.13 / std::sqrt(energy / (FS * 10.)), .7 / std::max(peak, 1e-10));
    for (auto& stem : out) for (auto& channel : stem) for (auto& v : channel) v = static_cast<float>(v * scale);
    return out;
}

Stereo sum3(const Stems& s) {
    Stereo out = silent();
    for (int c = 0; c < 2; c++) for (int i = 0; i < FRAMES; i++) out[c][i] = static_cast<float>(static_cast<double>(s[0][c][i]) + s[1][c][i] + s[2][c][i]);
    return out;
}

Channel octave_up(const Channel& x, int octaves) {
    if (octaves <= 0) return x;
    const int n = 1 << octaves;
    const double a = 1 - std::exp(-2 * kPi * (FS * .4 / n) / FS);
    Channel y(x.size());
    double s1 = 0, s2 = 0, s3 = 0, s4 = 0;
    for (int pass = 0; pass < 2; pass++)
        for (std::size_t i = 0; i < x.size(); i++) { s1 += a * (x[i] - s1); s2 += a * (s1 - s2); s3 += a * (s2 - s3); s4 += a * (s3 - s4); y[i] = static_cast<float>(s4); }
    Channel out(x.size());
    for (std::size_t i = 0; i < x.size(); i++) out[i] = y[(i * n) % x.size()];
    return out;
}

struct StackParams {
    double rootHz, fall, depth, fifth = 0, shimmer = 0, spread = 0, ensemble = 0;
    int layers, seed = 0;
    std::vector<double> timbres;
    bool trend = false;
    Plain plain;
    bool has_plain = false;
    Shape blocks_shape;
    double blocks_character = .5;
    bool has_blocks = false;
};

template <class Build>
std::optional<Stereo> in_range(double hz, double lo, double hi, Build build) {
    int m = 0;
    while (hz / std::pow(2., m) > hi) m++;
    if (hz / std::pow(2., m) < lo) return std::nullopt;
    Stereo s = build(grid(hz / std::pow(2., m)));
    for (auto& c : s) c = octave_up(c, m);
    return s;
}

std::optional<Stereo> texture(int t, double hz, const StackParams& p) {
    if (t == 9) {
        const double ref = 174.8 * .45;
        return in_range(hz, ref * .4, ref * 2, [&](double base) { Shape s; s.rootRatio = base / ref; return sum3(source_stems("evolution", .5, s)); });
    }
    if (t == 10) {
        if (!p.has_plain) throw std::invalid_argument("Synth texture needs plain settings.");
        return in_range(hz, 40, 350, [&](double base) { Plain q = p.plain; q.air = 0; q.detune = 0; q.rootHz = base; return sum3(plain_voices(q)); });
    }
    if (t == 11) {
        if (!p.has_blocks) return std::nullopt;
        return in_range(hz, 174.8 * .4, 174.8 * 2, [&](double base) { Shape s = p.blocks_shape; s.rootRatio = base / 174.8; return sum3(render_blocks(p.blocks_character, s)); });
    }
    throw std::invalid_argument("Texture " + std::to_string(t) + " is not used by building-block sounds and is not ported.");
}

Stems stack_stems(const StackParams& p) {
    static const std::vector<std::vector<std::array<double, 2>>> timbres = {
        {{1, 1}}, {{1, 1}, {2, .4}, {3, .2}, {4, .1}, {5, .05}}, {{1, 1}, {3, .3}, {5, .12}, {7, .05}}, {{1, 1}, {2.76, .35}, {5.4, .15}}};
    static const int swells[6][5] = {{1, 2, 3, 1, 2}, {2, 1, 3, 2, 1}, {1, 3, 2, 3, 1}, {3, 1, 2, 1, 3}, {2, 3, 1, 2, 3}, {1, 2, 1, 3, 2}};
    Stems stems = silent3();
    const int* swell = swells[p.seed % 6];
    auto add = [&](int stem, double hz, double level, int cycles, double offset) {
        if (hz > FS * .45 || level < 1e-4) return;
        for (int c = 0; c < 2; c++) {
            const double start = std::fmod(offset + c * .5 * p.spread, 1.);
            auto& out = stems[stem][c];
            for (int i = 0; i < FRAMES; i++) {
                const double env = 1 - p.depth / 2 + p.depth / 2 * std::sin(2 * kPi * (static_cast<double>(cycles) * i / FRAMES + offset + c * .25));
                out[i] = static_cast<float>(out[i] + level * env * std::sin(2 * kPi * (hz * i / FS + start)));
            }
        }
    };
    const int layers = std::max(1, std::min(5, p.layers));
    for (int k = 0; k < layers; k++) {
        const int t = static_cast<int>(js_round(k < static_cast<int>(p.timbres.size()) ? p.timbres[k] : 0));
        std::vector<std::array<double, 3>> copies = {{0, 1, 0}};
        if (k > 0 && p.ensemble && t == 10) copies = {{0, 1, 0}, {-p.ensemble, .8, .31}, {p.ensemble, .8, .67}};
        for (const auto& copy : copies) {
            const double f = grid(p.rootHz * std::pow(2., k) * std::pow(2., copy[0] / 1200)), level = std::pow(p.fall, k) * copy[1];
            const int cycles = swell[k];
            const int stem = k == 0 ? 0 : p.trend ? (k == layers - 1 ? 2 : 1) : k < 3 ? 1 : 2;
            const std::optional<Stereo> loop = t >= 4 ? texture(t, f, p) : std::nullopt;
            if (loop) {
                double s = 0;
                for (float v : (*loop)[0]) s += static_cast<double>(v) * v;
                double r = std::sqrt(s / FRAMES);
                if (!r) r = 1;
                const double scale = level / std::sqrt(2.) / r;
                for (int c = 0; c < 2; c++)
                    for (int i = 0; i < FRAMES; i++)
                        stems[stem][c][i] = static_cast<float>(stems[stem][c][i] + (*loop)[c][i] * scale * (1 - p.depth / 2 + p.depth / 2 * std::sin(2 * kPi * (static_cast<double>(cycles) * i / FRAMES + k * .43 + c * .25))));
            } else {
                const auto& partials = timbres[t < 4 ? t : 1];
                for (std::size_t j = 0; j < partials.size(); j++) add(stem, grid(f * partials[j][0]), level * partials[j][1], cycles, std::fmod(k * .43 + j * .17 + copy[2], 1.));
            }
            if (f >= 220 && p.fifth > 0) add(2, grid(f * 1.5), level * p.fifth, swell[(k + 2) % 5], std::fmod(k * .31 + .5, 1.));
            if (k == layers - 1 && p.shimmer > 0)
                for (const auto& [h, a] : timbres[3]) add(2, grid(f * 2 * h), level * p.shimmer * a, swell[(k + 1) % 5], std::fmod(k * .7 + h * .1, 1.));
        }
    }
    double peak = 0;
    for (auto& s : stems) for (auto& c : s) for (float v : c) peak = std::max(peak, static_cast<double>(std::abs(v)));
    const double total = std::max(1e-9, peak * 3);
    for (auto& s : stems) for (auto& c : s) for (auto& v : c) v = static_cast<float>(v / total * 1.2);
    return stems;
}

double get(const py::dict& d, const char* key, double fallback) { return d.contains(key) && !d[key].is_none() ? d[key].cast<double>() : fallback; }

StackParams read_stack(const py::dict& voice) {
    if (!voice.contains("kind") || voice["kind"].cast<std::string>() != "stack") throw py::value_error("Only 'stack' voices (building-block sounds) are built in C++.");
    const py::dict s = voice["stack"].cast<py::dict>();
    StackParams p;
    p.rootHz = s["rootHz"].cast<double>(); p.layers = static_cast<int>(js_round(s["layers"].cast<double>()));
    p.timbres = s["timbres"].cast<std::vector<double>>(); p.fall = s["fall"].cast<double>(); p.depth = s["depth"].cast<double>();
    p.seed = static_cast<int>(js_round(get(s, "seed", 0))); p.fifth = get(s, "fifth", 0); p.shimmer = get(s, "shimmer", 0); p.spread = get(s, "spread", 0);
    p.ensemble = get(s, "ensemble", 0); p.trend = s.contains("trend") && !s["trend"].is_none();
    if (s.contains("plain") && !s["plain"].is_none()) {
        const py::dict q = s["plain"].cast<py::dict>();
        static const std::map<std::string, double Plain::*> fields = {
            {"rootHz", &Plain::rootHz}, {"brightness", &Plain::brightness}, {"hollow", &Plain::hollow}, {"bell", &Plain::bell}, {"air", &Plain::air},
            {"softTop", &Plain::softTop}, {"chord", &Plain::chord}, {"vowel", &Plain::vowel}, {"vowelShape", &Plain::vowelShape},
            {"fundamental", &Plain::fundamental}, {"whine", &Plain::whine}, {"whineRatio", &Plain::whineRatio}, {"bellModes", &Plain::bellModes},
            {"detune", &Plain::detune}, {"chordType", &Plain::chordType}, {"lowDetune", &Plain::lowDetune}, {"lowCut", &Plain::lowCut}, {"width", &Plain::width}};
        for (auto item : q) {
            const auto key = item.first.cast<std::string>();
            const auto field = fields.find(key);
            if (field == fields.end()) throw py::value_error("Unknown plain setting: " + key);
            p.plain.*(field->second) = item.second.cast<double>();
        }
        p.has_plain = true;
    }
    if (s.contains("blocks") && !s["blocks"].is_none()) {
        const py::dict b = s["blocks"].cast<py::dict>(), shape = b["shape"].cast<py::dict>(), controls = b["controls"].cast<py::dict>();
        static const std::map<std::string, double Shape::*> fields = {
            {"rootRatio", &Shape::rootRatio}, {"slope", &Shape::slope}, {"evenGain", &Shape::evenGain}, {"peak1Hz", &Shape::peak1Hz},
            {"peak1Gain", &Shape::peak1Gain}, {"peak2Hz", &Shape::peak2Hz}, {"peak2Gain", &Shape::peak2Gain}, {"peakWidth", &Shape::peakWidth},
            {"cutoff", &Shape::cutoff}, {"inharm", &Shape::inharm}, {"fmMix", &Shape::fmMix}, {"fmRatio", &Shape::fmRatio}, {"fmIndex", &Shape::fmIndex},
            {"noiseMix", &Shape::noiseMix}, {"amRate", &Shape::amRate}, {"amDepth", &Shape::amDepth}, {"lope", &Shape::lope}, {"drive", &Shape::drive}};
        for (auto item : shape) {
            const auto key = item.first.cast<std::string>();
            const auto field = fields.find(key);
            if (field != fields.end()) p.blocks_shape.*(field->second) = item.second.cast<double>();
            else if (key != "noiseCenter" && key != "noiseWidth") throw py::value_error("Unknown blocks setting: " + key);  // noise is off in block sounds
        }
        p.blocks_character = get(controls, "character", .5);
        p.has_blocks = true;
    }
    return p;
}
}  // namespace

// stems (3, 2, 240000) float32 at 48 kHz for a building-block sound's voice ({kind: 'stack', stack: {...}}, as mapVoice.ts).
py::array_t<float> voice_stems(py::dict voice) {
    const StackParams p = read_stack(voice);
    Stems stems;
    {
        py::gil_scoped_release release;
        try { stems = stack_stems(p); } catch (const std::invalid_argument& e) { py::gil_scoped_acquire acquire; throw py::value_error(e.what()); }
    }
    py::array_t<float> out({3, 2, FRAMES});
    float* data = out.mutable_data();
    for (int s = 0; s < 3; s++) for (int c = 0; c < 2; c++) std::copy(stems[s][c].begin(), stems[s][c].end(), data + (s * 2 + c) * FRAMES);
    return out;
}

void bind_stem_voice(py::module_& m) { m.def("voice_stems", &voice_stems, py::arg("voice")); }
