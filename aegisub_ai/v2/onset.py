"""Independent boundary evidence from frozen Small and local spectral changes."""
import torch
from torch import nn

from .network import Block, NV, NC
from ..lyrics.encoder import DIM, REVISION

ONSET_VERSION = "small11-flux-1-" + REVISION
WIDTH = DIM + 3 * 80


def combine_features(base, hidden):
    if base.shape != (len(hidden), 592) or hidden.shape[1:] != (DIM,):
        raise ValueError("Incompatible timing and acoustic features")
    mel = base[:, -80:].float()
    features = [hidden.float(), mel]
    for lag in (1, 3):
        delta = torch.zeros_like(mel)
        delta[lag:] = mel[lag:] - mel[:-lag]
        features.append(delta)
    return torch.cat(features, dim=1)


class Detector(nn.Module):
    def __init__(self, width=96):
        super().__init__()
        self.register_buffer("mean", torch.zeros(WIDTH))
        self.register_buffer("scale", torch.ones(WIDTH))
        self.layers = nn.Sequential(
            nn.Dropout1d(0.14), nn.Conv1d(WIDTH, width, 1),
            *(Block(width, d) for d in [1, 2, 4, 8, 16, 1]),
            nn.BatchNorm1d(width), nn.GELU(), nn.Conv1d(width, NV+NC+3, 1))

    def forward(self, x):
        x = ((x-self.mean)/self.scale).clamp(-5, 5)
        return self.layers(x.transpose(1, 2)).transpose(1, 2)


def load_detector(path):
    meta = torch.load(path, map_location="cpu", weights_only=True)
    if meta["version"] != ONSET_VERSION:
        raise ValueError("Incompatible onset detector")
    model = Detector()
    model.load_state_dict(meta["state"])
    return model.eval(), meta


@torch.inference_mode()
def evidence(model, base, hidden):
    x = combine_features(torch.as_tensor(base), hidden.cpu())
    edges = model(x[None])[0, :, -2:]
    if not torch.isfinite(edges).all():
        raise ValueError("Invalid boundary estimates")
    return edges.numpy()


def fuse(scores, edges, mix):
    """Average independent boundary probabilities without changing review thresholds."""
    import numpy as np

    if not 0 <= mix <= 1 or edges.shape != scores[:, -2:].shape:
        raise ValueError("Invalid boundary fusion")
    if mix == 0:
        return scores
    result = scores.copy()
    def probability(z):
        return 1 / (1 + np.exp(-np.clip(z, -15., 15.)))
    prob = (1-mix)*probability(scores[:, -2:]) + mix*probability(edges)
    result[:, -2:] = np.log(prob) - np.log1p(-prob)
    return result


def refined_timing(result, scores, tag, prior, duration_sha, base, hidden, path):
    """Run the optional detector after the lyric decisions have been frozen."""
    import pickle

    from ..checkpoints import sha256
    from .duration import retime, Prior

    try:
        detector, meta = load_detector(path)
        if meta["duration_sha256"] != duration_sha:
            raise ValueError("Incompatible duration model")
        mix, scale, weight = meta["config"]
        if not (0 < mix <= 1 and 1 <= scale <= 2 and 0 < weight <= 8):
            raise ValueError("Invalid onset configuration")
        combined = fuse(scores, evidence(detector, base, hidden), mix)
        selected = Prior(prior, weight)
        updated = retime(result, combined, selected, tag, onset_scale=scale)
        updated["onset_model"] = dict(status="applied", sha256=sha256(path),
                                      mix=mix, scale=scale, duration_weight=weight)
        return updated
    except (OSError, ValueError, RuntimeError, KeyError, EOFError, TypeError, IndexError,
            AttributeError, pickle.UnpicklingError) as exc:
        updated = retime(result, scores, Prior(prior, prior["weight"]), tag)
        updated["onset_model"] = dict(status="fallback", reason=type(exc).__name__)
        return updated
