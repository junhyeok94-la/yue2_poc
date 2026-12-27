"""Lead isolation and time-local backing vocal detection in the conversion worker."""
from pathlib import Path
import sys
import types

import numpy as np
from scipy.ndimage import maximum_filter1d, uniform_filter1d
import torch
import yaml

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "runtime/karaoke-tools"
WEIGHTS = ROOT / "models/voice/karaoke"


def route(vocal, solo):
    """Estimate overlapping parts on a 100 ms grid. Return the track to convert and a report."""
    if vocal.shape != solo.shape or vocal.ndim != 2 or vocal.shape[1] != 2:
        raise ValueError("주 보컬과 원곡 보컬의 길이 또는 채널이 달라요.")
    hop = 4410
    count = len(vocal) // hop
    back = vocal - solo
    a = solo[:count * hop].reshape(count, 2 * hop)
    b = back[:count * hop].reshape(count, 2 * hop)
    level = np.sqrt(np.mean(a*a, axis=1))
    residual = np.sqrt(np.mean(b*b, axis=1))
    reference = max(.001, float(np.percentile(level, 95)))
    correlation = np.abs(np.mean(a*b, axis=1)) / (level * residual + 1e-9)
    # Exclude faint tails and correlated copies of the same vocal. A short gap
    # inside a sustained phrase shouldn't switch routing on every syllable.
    overlap = ((level > .05 * reference) & (residual > .10 * reference)
               & (residual > .22 * level) & (correlation < .60))
    sustained = uniform_filter1d(overlap.astype(float), 5, mode="constant") >= .79
    report = dict(detected=bool(sustained.any()), overlapSeconds=round(float(sustained.sum()) / 10, 1))
    if not report["detected"]:
        return vocal, report
    # Include releases on either side, then crossfade instead of cutting the stem.
    mask = maximum_filter1d(sustained.astype("float32"), 9)
    mask = uniform_filter1d(mask, 3, mode="nearest")
    # Interpolate in blocks to avoid allocating multiple full-song float64 arrays.
    lead = vocal.copy()
    centers = (np.arange(count) + .5) * hop
    for start in range(0, len(vocal), 441000):
        end = min(len(vocal), start + 441000)
        weight = np.interp(np.arange(start, end), centers, mask).astype("float32")
        lead[start:end] -= back[start:end] * weight[:, None]
    return lead, report


def load_model():
    # The local installation contains only the architecture and its dependencies.
    # Skip the audio-separator CLI initializers which import unrelated backends.
    sys.path.insert(0, str(TOOLS))
    for name in ("audio_separator", "audio_separator.separator", "audio_separator.separator.uvr_lib_v5"):
        module = types.ModuleType(name)
        module.__path__ = [str(TOOLS / name.replace(".", "/"))]
        sys.modules.setdefault(name, module)
    from audio_separator.separator.uvr_lib_v5.roformer.mel_band_roformer import MelBandRoformer

    config = yaml.safe_load((WEIGHTS / "model.yaml").read_text("utf8").replace("!!python/tuple", ""))
    params = config["model"]
    key = "multi_stft_resolutions_window_sizes"
    params[key] = tuple(params[key])
    model = MelBandRoformer(**params)
    model.load_state_dict(torch.load(WEIGHTS / "model.ckpt", weights_only=True, map_location="cpu"))
    return model.cuda().eval(), config["audio"]["chunk_size"]


@torch.inference_mode()
def isolate(vocal):
    torch.set_num_threads(4)
    model, size = load_model()
    step = size // 4
    pad = size - step
    padded = np.pad(vocal, ((pad, pad + step), (0, 0)), mode="reflect")
    total = np.zeros_like(padded)
    window = np.hanning(size).astype("float32")[:, None]
    weight = np.zeros((len(padded), 1), dtype="float32")
    for pos in range(0, len(padded) - size + 1, step):
        block = torch.from_numpy(padded[pos:pos + size].T.copy())[None].cuda()
        with torch.autocast("cuda", dtype=torch.float16):
            pred = model(block)
        total[pos:pos + size] += pred.reshape(2, -1).float().cpu().numpy().T * window
        weight[pos:pos + size] += window
    lead = total[pad:pad + len(vocal)] / np.maximum(weight[pad:pad + len(vocal)], 1e-6)
    if not np.isfinite(lead).all() or lead.std() <= 1e-5:
        raise ValueError("주 보컬을 분리할 수 없어요.")
    return lead
