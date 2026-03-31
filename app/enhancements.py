"""Image enhancement pipelines using OpenCV and NumPy."""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np


@dataclass
class EnhancementParams:
    denoise_strength: float = 10.0  # 0–30, higher = more smoothing
    sharpen_amount: float = 1.2  # 0–3
    clahe_clip: float = 2.5  # 1–8
    clahe_grid: int = 8  # tile grid size
    vibrance: float = 0.35  # 0–1.5 color boost
    gamma: float = 1.0  # 0.5–2.2
    dehaze_strength: float = 0.6  # 0–1, dark-channel prior mix
    bilateral_sigma_color: float = 75.0
    bilateral_sigma_space: float = 75.0
    unsharp_radius: float = 1.5  # Gaussian sigma for mask


def _to_bgr_uint8(arr: np.ndarray) -> np.ndarray:
    if arr.dtype != np.uint8:
        arr = np.clip(arr, 0, 255).astype(np.uint8)
    if len(arr.shape) == 2:
        arr = cv2.cvtColor(arr, cv2.COLOR_GRAY2BGR)
    elif arr.shape[2] == 4:
        arr = cv2.cvtColor(arr, cv2.COLOR_BGRA2BGR)
    return arr


def decode_image_bytes(data: bytes) -> np.ndarray:
    buf = np.frombuffer(data, dtype=np.uint8)
    img = cv2.imdecode(buf, cv2.IMREAD_UNCHANGED)
    if img is None:
        raise ValueError("Could not decode image")
    return _to_bgr_uint8(img)


def encode_jpeg(bgr: np.ndarray, quality: int = 92) -> bytes:
    ok, buf = cv2.imencode(
        ".jpg",
        bgr,
        [int(cv2.IMWRITE_JPEG_QUALITY), max(1, min(100, quality))],
    )
    if not ok:
        raise RuntimeError("JPEG encode failed")
    return buf.tobytes()


def encode_png(bgr: np.ndarray) -> bytes:
    ok, buf = cv2.imencode(".png", bgr)
    if not ok:
        raise RuntimeError("PNG encode failed")
    return buf.tobytes()


def apply_gamma(bgr: np.ndarray, gamma: float) -> np.ndarray:
    if abs(gamma - 1.0) < 0.02:
        return bgr
    inv = 1.0 / max(gamma, 0.05)
    table = (np.linspace(0, 1, 256) ** inv * 255).astype(np.uint8)
    return cv2.LUT(bgr, table)


def apply_clahe_lab(bgr: np.ndarray, clip: float, grid: int) -> np.ndarray:
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
    l, a, b = cv2.split(lab)
    clip = float(np.clip(clip, 1.0, 8.0))
    grid = max(2, int(grid))
    clahe = cv2.createCLAHE(clipLimit=clip, tileGridSize=(grid, grid))
    l2 = clahe.apply(l)
    lab2 = cv2.merge([l2, a, b])
    return cv2.cvtColor(lab2, cv2.COLOR_LAB2BGR)


def apply_vibrance_bgr(bgr: np.ndarray, amount: float) -> np.ndarray:
    if amount <= 0.001:
        return bgr
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV).astype(np.float32)
    h, s, v = cv2.split(hsv)
    # Boost saturation more where it's low (vibrance-like)
    sat_mask = (255.0 - s) / 255.0
    boost = amount * (0.5 + 0.5 * sat_mask)
    s = np.clip(s * (1.0 + boost), 0, 255)
    hsv2 = cv2.merge([h, s, v])
    return cv2.cvtColor(hsv2.astype(np.uint8), cv2.COLOR_HSV2BGR)


def unsharp_mask(bgr: np.ndarray, amount: float, sigma: float) -> np.ndarray:
    if amount <= 0.01:
        return bgr
    sigma = max(0.1, float(sigma))
    blur = cv2.GaussianBlur(bgr, (0, 0), sigma)
    sharp = cv2.addWeighted(bgr, 1.0 + amount, blur, -amount, 0)
    return np.clip(sharp, 0, 255).astype(np.uint8)


def bilateral_denoise(bgr: np.ndarray, sc: float, ss: float) -> np.ndarray:
    sc = float(np.clip(sc, 1, 150))
    ss = float(np.clip(ss, 1, 150))
    return cv2.bilateralFilter(bgr, d=0, sigmaColor=sc, sigmaSpace=ss)


def fast_nlmeans(bgr: np.ndarray, strength: float) -> np.ndarray:
    """Approximate strength mapping to OpenCV h parameter."""
    h = max(1.0, min(30.0, strength))
    if h < 2:
        return bgr
    return cv2.fastNlMeansDenoisingColored(bgr, None, h, h, 7, 21)


def dehaze(bgr: np.ndarray, strength: float) -> np.ndarray:
    """Single-image haze reduction via dark-channel prior + edge-aware transmission."""
    st = float(np.clip(strength, 0.0, 1.0))
    if st < 0.02:
        return bgr
    img = bgr.astype(np.float64) / 255.0
    dc = np.min(img, axis=2)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (15, 15))
    dark = cv2.erode(dc, kernel)
    atmospheric = float(np.percentile(dark, 99.5))
    atmospheric = max(atmospheric, 0.2)
    transmission = 1.0 - 0.9 * dark / atmospheric
    t = np.clip(transmission, 0.2, 1.0).astype(np.float32)
    t8 = (t * 255).astype(np.uint8)
    t_sm = cv2.bilateralFilter(t8, d=0, sigmaColor=50, sigmaSpace=12).astype(np.float32) / 255.0
    t_sm = np.expand_dims(np.clip(t_sm, 0.2, 1.0), axis=2)
    out = (img - atmospheric) / t_sm + atmospheric
    out = np.clip(out, 0, 1)
    out = (1 - st) * img + st * out
    return (np.clip(out, 0, 1) * 255).astype(np.uint8)


def enhance_pipeline(bgr: np.ndarray, p: EnhancementParams) -> np.ndarray:
    x = bgr.copy()

    if p.denoise_strength >= 3:
        x = fast_nlmeans(x, p.denoise_strength)

    x = bilateral_denoise(x, p.bilateral_sigma_color, p.bilateral_sigma_space)

    x = apply_clahe_lab(x, p.clahe_clip, p.clahe_grid)

    x = dehaze(x, p.dehaze_strength)

    x = apply_vibrance_bgr(x, p.vibrance)

    x = apply_gamma(x, p.gamma)

    x = unsharp_mask(x, p.sharpen_amount, p.unsharp_radius)

    return x
