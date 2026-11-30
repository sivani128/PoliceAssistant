"""Kaldi-compatible log Mel filterbank features in numpy (no torch/torchaudio).

Matches the WeSpeaker ONNX recipe: 80 bins, 25 ms window, 10 ms shift, Hamming window, dither 0,
pre-emphasis 0.97, DC removal, snip_edges, waveform scaled to int16 range, then per-utterance CMN.
"""
from __future__ import annotations

import numpy as np

SAMPLE_RATE = 16000
FRAME_LEN = 400        # 25 ms
FRAME_SHIFT = 160      # 10 ms
NFFT = 512
NUM_BINS = 80
LOW_FREQ, HIGH_FREQ = 20.0, SAMPLE_RATE / 2
_EPS = np.finfo(np.float32).eps


def _mel(f):
    return 1127.0 * np.log(1.0 + np.asarray(f) / 700.0)


def _mel_banks() -> np.ndarray:
    n_fft_bins = NFFT // 2                       # Kaldi ignores the Nyquist bin
    fft_bin_width = SAMPLE_RATE / NFFT
    mel_low, mel_high = _mel(LOW_FREQ), _mel(HIGH_FREQ)
    delta = (mel_high - mel_low) / (NUM_BINS + 1)
    bin_mels = _mel(np.arange(n_fft_bins) * fft_bin_width)
    banks = np.zeros((NUM_BINS, n_fft_bins), dtype=np.float32)
    for b in range(NUM_BINS):
        left, center, right = mel_low + b * delta, mel_low + (b + 1) * delta, mel_low + (b + 2) * delta
        up = (bin_mels - left) / (center - left)
        down = (right - bin_mels) / (right - center)
        banks[b] = np.maximum(0.0, np.minimum(up, down))
    return banks


_BANKS = _mel_banks()
_WINDOW = (0.54 - 0.46 * np.cos(2 * np.pi * np.arange(FRAME_LEN) / (FRAME_LEN - 1))).astype(np.float32)


def fbank(samples: np.ndarray) -> np.ndarray:
    """samples: float32 mono 16 kHz in [-1, 1]. Returns (frames, 80) CMN-normalised log-Mel features."""
    x = np.asarray(samples, dtype=np.float32) * 32768.0
    if len(x) < FRAME_LEN:
        return np.zeros((0, NUM_BINS), dtype=np.float32)
    n = 1 + (len(x) - FRAME_LEN) // FRAME_SHIFT
    idx = np.arange(FRAME_LEN)[None, :] + FRAME_SHIFT * np.arange(n)[:, None]
    frames = x[idx]
    frames = frames - frames.mean(axis=1, keepdims=True)                     # remove DC
    frames = np.concatenate([frames[:, :1] * (1 - 0.97), frames[:, 1:] - 0.97 * frames[:, :-1]], axis=1)
    frames = frames * _WINDOW
    power = np.abs(np.fft.rfft(frames, n=NFFT, axis=1)) ** 2               # (n, 257)
    feats = np.log(np.maximum(power[:, : NFFT // 2] @ _BANKS.T, _EPS))
    return (feats - feats.mean(axis=0, keepdims=True)).astype(np.float32)
