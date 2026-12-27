"""Automatic consonant and vowel-boundary protection for 44.1 kHz RVC stems."""
import sys
from pathlib import Path

import numpy as np
from scipy.interpolate import interp1d
from scipy.ndimage import gaussian_filter1d, maximum_filter1d, minimum_filter1d
from scipy.signal import istft, stft

RATE = 44100
HOP = RATE // 100  # one RMVPE frame
BANDS = (0, 280, 470, 700, 960, 1550, 2650, 4600, 7600, 12000, 22051)


def _protect(src, converted, pitch):
    opts = dict(fs=RATE, nperseg=3 * HOP, noverlap=2 * HOP)
    freq, times, source = stft(src, **opts)
    _, _, voice = stft(converted, **opts)
    grid = np.arange(len(pitch)) * .01
    unvoiced = np.interp(times, grid, (pitch == 0).astype(float))
    quiet = minimum_filter1d(unvoiced, 3)
    near = maximum_filter1d(1 - unvoiced, 51)
    # Restore consonants only near singing, leaving long background gaps alone.
    mask = np.clip(gaussian_filter1d(quiet, 1.1) * gaussian_filter1d(near, 2), 0, 1)
    zone = gaussian_filter1d(maximum_filter1d(quiet, 39, origin=12), 4)

    # Match spectral balance near vowel transitions without layering both vowels.
    centers, gain = [], []
    for low, high in zip(BANDS, BANDS[1:]):
        band = (freq >= low) & (freq < high)

        def power(z):
            return gaussian_filter1d(np.sum(np.abs(z[band])**2, axis=0), 1.35) + 1e-8

        delta = 10 * np.log10(power(source) / power(voice))
        change = np.sign(delta) * np.maximum(0, np.abs(delta) - 1.5)
        limited = np.clip(change, -4, 3) if low == 0 else np.clip(change, -18, 6)
        gain.append(gaussian_filter1d(limited, 1.05) * zone)
        centers.append((high + low) / 2)
    curve = interp1d(centers, gain, axis=0, bounds_error=False, fill_value=(gain[0], gain[-1]))(freq)
    fundamental = np.interp(times, grid, pitch)
    weight = np.clip((np.abs(freq[:, None] - fundamental) - 35) / 75, 0, 1)
    curve = curve * weight + np.clip(curve, -3, 3) * (1 - weight)
    breath = np.clip((freq - 4100) / 2200, 0, 1)[:, None] * zone * .75
    share = mask + (1 - mask) * breath
    wet = voice * 10**(curve / 20) * (1 - share) + source * share
    return istft(wet, **opts)[1][:len(src)].astype("float32")


def protect(src, converted, pitch):
    if (src.ndim != 1 or src.shape != converted.shape or pitch.ndim != 1
            or len(src) < 3 * HOP or not len(pitch) or abs(len(pitch) * HOP - len(src)) > 2 * HOP
            or not all(np.isfinite(x).all() for x in (src, converted, pitch))):
        raise ValueError("보컬과 음높이 분석 결과를 확인해 주세요.")
    # Bound STFT memory. One second of context covers all filters on either side.
    result = np.empty(len(src), dtype="float32")
    for start in range(0, len(src), 20 * RATE):
        end = min(start + 20 * RATE, len(src))
        left, right = max(0, start - RATE), min(len(src), end + RATE)
        part = _protect(src[left:right], converted[left:right], pitch[left // HOP:(right + HOP - 1) // HOP])
        result[start:end] = part[start - left:end - left]
    return result


def corrected_lead(vocal, lead, pitch):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "runtime/karaoke-tools"))
    import pyloudnorm

    meter = pyloudnorm.Meter(RATE)
    target = meter.integrated_loudness(vocal)

    def match(mono):
        level = meter.integrated_loudness(np.repeat(mono[:, None], 2, axis=1))
        if not np.isfinite([level, target]).all():
            raise ValueError("보컬 음량을 측정할 수 없어요.")
        return mono * 10**((target - level) / 20)

    return match(protect(vocal.mean(1), match(lead), pitch))
