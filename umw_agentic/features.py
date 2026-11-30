"""
DWT feature extraction for UMW sensor signals.

This module ports the feature-extraction logic from umw_real_pipeline_v4.py
verbatim. The math, downsample rate, wavelet family, and statistic set are
identical to v4 — this is the same pipeline, packaged for reuse.

The 624-dimensional output matches the paper (Meng et al. 2023) exactly:
4 sensors × 13 wavelet levels × 12 statistics = 624 features per cycle.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pywt


# ============================================================
# CONSTANTS — these MUST match v4 exactly
# ============================================================

SAMPLING_RATE = 200_000
WAVELET = 'db4'
DWT_LEVELS = 13
DOWNSAMPLE_RATE = 101
CHANNEL_NAMES = ['Power', 'LVDT', 'AE', 'Microphone', 'Reference']
USE_CHANNELS = [0, 1, 2, 3]  # exclude Reference channel
STAT_NAMES = ['entropy', 'zero_cross', 'mean_cross',
              'pct5', 'pct25', 'pct75', 'pct95',
              'median', 'mean', 'std', 'var', 'rms']
N_FEATURES = len(USE_CHANNELS) * DWT_LEVELS * len(STAT_NAMES)  # 624


# ============================================================
# SIGNAL LOADING
# ============================================================

def load_signal(data_dir: str | Path, cycle_id: int | str) -> np.ndarray | None:
    """
    Load a single welding cycle's signal from <data_dir>/<cycle_id>.csv.

    Returns a (5, n_samples) array of raw voltages, or None if the file is
    missing or malformed. Channels are ordered as CHANNEL_NAMES.
    """
    fp = Path(data_dir) / f"{cycle_id}.csv"
    if not fp.exists():
        return None
    try:
        df = pd.read_csv(fp, header=None)
        sig = df.iloc[:, 1:6].values.T  # columns 1-5 are the 5 sensor channels
        return np.nan_to_num(sig, nan=0.0).astype(np.float32)
    except Exception:
        return None


def load_parameters(data_dir: str | Path) -> pd.DataFrame:
    """Load Parameter.xlsx (or .csv) from the dataset directory."""
    data_dir = Path(data_dir)
    p = data_dir / "Parameter.xlsx"
    if not p.exists():
        p = data_dir / "Parameter.csv"
    if not p.exists():
        raise FileNotFoundError(f"Parameter.xlsx/csv not found in {data_dir}")
    return pd.read_excel(p) if p.suffix == '.xlsx' else pd.read_csv(p)


# ============================================================
# FEATURE EXTRACTION — ported verbatim from v4 lines 100-135
# ============================================================

def compute_12_stats(c: np.ndarray) -> np.ndarray:
    """
    Compute 12 statistical features from a wavelet coefficient array.

    Statistics, in order: entropy, zero-crossing rate, mean-crossing rate,
    5th/25th/75th/95th percentiles, median, mean, std, variance, RMS.

    Returns a (12,) array. Returns zeros for empty or all-zero inputs.
    """
    if len(c) == 0 or np.all(c == 0):
        return np.zeros(12)

    c = np.asarray(c, dtype=np.float64)
    s = np.zeros(12)

    # Entropy via probability distribution from |c|
    ab = np.abs(c) + 1e-12
    p = ab / np.sum(ab)
    s[0] = -np.sum(p * np.log2(p))

    # Zero-crossing and mean-crossing rates
    if len(c) > 1:
        sg = np.sign(c)
        s[1] = np.sum(np.abs(np.diff(sg)) > 0) / (len(c) - 1)
        sc = np.sign(c - np.mean(c))
        s[2] = np.sum(np.abs(np.diff(sc)) > 0) / (len(c) - 1)

    # Percentiles, median, mean, std, var, RMS
    s[3] = np.percentile(c, 5)
    s[4] = np.percentile(c, 25)
    s[5] = np.percentile(c, 75)
    s[6] = np.percentile(c, 95)
    s[7] = np.median(c)
    s[8] = np.mean(c)
    s[9] = np.std(c)
    s[10] = np.var(c)
    s[11] = np.sqrt(np.mean(c ** 2))

    return s


def extract_dwt_features(sig1ch: np.ndarray,
                          wavelet: str = WAVELET,
                          max_level: int = DWT_LEVELS,
                          ds_rate: int = DOWNSAMPLE_RATE) -> np.ndarray:
    """
    Run discrete wavelet transform on one sensor channel and compute statistics.

    Returns a (max_level * 12,) feature array. If fewer than max_level levels
    are decomposable from the signal length, the remaining slots are zero-padded.
    """
    if ds_rate > 1:
        sig1ch = sig1ch[::ds_rate]

    actual_level = min(max_level, pywt.dwt_max_level(len(sig1ch), wavelet))
    coeffs = pywt.wavedec(sig1ch, wavelet, level=actual_level)

    feats = []
    for level_coeffs in coeffs:
        feats.extend(compute_12_stats(level_coeffs))

    target_len = max_level * 12
    if len(feats) < target_len:
        feats.extend([0.0] * (target_len - len(feats)))

    return np.array(feats[:target_len])


def extract_all_features(signal: np.ndarray,
                          ch_idx: list[int] = USE_CHANNELS,
                          wavelet: str = WAVELET,
                          max_level: int = DWT_LEVELS,
                          ds_rate: int = DOWNSAMPLE_RATE) -> np.ndarray:
    """
    Extract the full 624-dim feature vector from a multi-channel signal.

    Args:
        signal: (n_channels, n_samples) array. Typically (5, ~200_000).
        ch_idx: which channel indices to use. Default [0, 1, 2, 3] (skip Reference).

    Returns:
        (624,) feature vector. Per-channel ordering is contiguous:
        [Power_L0_s0, ..., Power_L12_s11, LVDT_L0_s0, ..., Microphone_L12_s11].
    """
    parts = []
    for ci in ch_idx:
        parts.append(extract_dwt_features(signal[ci], wavelet, max_level, ds_rate))
    return np.concatenate(parts)


def feature_names(ch_idx: list[int] = USE_CHANNELS,
                   max_level: int = DWT_LEVELS) -> list[str]:
    """
    Return human-readable names for every feature in the 624-dim vector.

    Names are like "Power_L0_entropy", "LVDT_L7_pct95", "Microphone_L12_rms".
    Useful for feature-importance reports and explainability.
    """
    return [
        f"{CHANNEL_NAMES[c]}_L{l}_{s}"
        for c in ch_idx
        for l in range(max_level)
        for s in STAT_NAMES
    ]
