"""Advanced image enhancement API and static UI."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles

from app.enhancements import (
    EnhancementParams,
    decode_image_bytes,
    encode_jpeg,
    encode_png,
    enhance_pipeline,
)

app = FastAPI(title="Image Enhancement", version="1.0.0")

PRESETS: dict[str, dict] = {
    "natural": {
        "denoise_strength": 8,
        "sharpen_amount": 0.7,
        "clahe_clip": 2.0,
        "clahe_grid": 8,
        "vibrance": 0.2,
        "gamma": 1.02,
        "dehaze_strength": 0.2,
        "bilateral_sigma_color": 65,
        "bilateral_sigma_space": 65,
        "unsharp_radius": 1.2,
    },
    "balanced": {
        "denoise_strength": 10,
        "sharpen_amount": 1.2,
        "clahe_clip": 2.5,
        "clahe_grid": 8,
        "vibrance": 0.35,
        "gamma": 1.0,
        "dehaze_strength": 0.35,
        "bilateral_sigma_color": 75,
        "bilateral_sigma_space": 75,
        "unsharp_radius": 1.5,
    },
    "punchy": {
        "denoise_strength": 12,
        "sharpen_amount": 1.8,
        "clahe_clip": 3.2,
        "clahe_grid": 8,
        "vibrance": 0.55,
        "gamma": 0.98,
        "dehaze_strength": 0.5,
        "bilateral_sigma_color": 80,
        "bilateral_sigma_space": 80,
        "unsharp_radius": 1.8,
    },
    "low_light": {
        "denoise_strength": 14,
        "sharpen_amount": 0.9,
        "clahe_clip": 3.5,
        "clahe_grid": 6,
        "vibrance": 0.25,
        "gamma": 0.85,
        "dehaze_strength": 0.15,
        "bilateral_sigma_color": 85,
        "bilateral_sigma_space": 85,
        "unsharp_radius": 1.0,
    },
    "hdr_soft": {
        "denoise_strength": 10,
        "sharpen_amount": 1.0,
        "clahe_clip": 4.0,
        "clahe_grid": 10,
        "vibrance": 0.4,
        "gamma": 1.05,
        "dehaze_strength": 0.45,
        "bilateral_sigma_color": 70,
        "bilateral_sigma_space": 70,
        "unsharp_radius": 1.4,
    },
}


@app.get("/api/presets")
async def api_presets():
    return PRESETS

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

MAX_BYTES = 25 * 1024 * 1024
MAX_EDGE = 8192


def _decode_upload(data: bytes) -> tuple:
    bgr = decode_image_bytes(data)
    h, w = bgr.shape[:2]
    if h > MAX_EDGE or w > MAX_EDGE:
        raise HTTPException(400, f"Image too large (max side {MAX_EDGE}px)")
    return bgr, w, h


@app.post("/api/enhance")
async def api_enhance(
    file: Annotated[UploadFile, File(description="Image file")],
    preset: Annotated[str, Form()] = "balanced",
    format: Annotated[str, Form()] = "jpeg",
    jpeg_quality: Annotated[int, Form()] = 92,
    denoise_strength: Annotated[float | None, Form()] = None,
    sharpen_amount: Annotated[float | None, Form()] = None,
    clahe_clip: Annotated[float | None, Form()] = None,
    clahe_grid: Annotated[int | None, Form()] = None,
    vibrance: Annotated[float | None, Form()] = None,
    gamma: Annotated[float | None, Form()] = None,
    dehaze_strength: Annotated[float | None, Form()] = None,
    bilateral_sigma_color: Annotated[float | None, Form()] = None,
    bilateral_sigma_space: Annotated[float | None, Form()] = None,
    unsharp_radius: Annotated[float | None, Form()] = None,
):
    raw = await file.read()
    if len(raw) > MAX_BYTES:
        raise HTTPException(400, "File too large (max 25MB)")
    try:
        bgr, _, _ = _decode_upload(raw)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e

    presets = PRESETS.get(preset.lower(), PRESETS["balanced"])
    params = EnhancementParams(**presets)
    overrides = {
        k: v
        for k, v in {
            "denoise_strength": denoise_strength,
            "sharpen_amount": sharpen_amount,
            "clahe_clip": clahe_clip,
            "clahe_grid": clahe_grid,
            "vibrance": vibrance,
            "gamma": gamma,
            "dehaze_strength": dehaze_strength,
            "bilateral_sigma_color": bilateral_sigma_color,
            "bilateral_sigma_space": bilateral_sigma_space,
            "unsharp_radius": unsharp_radius,
        }.items()
        if v is not None
    }
    for key, val in overrides.items():
        setattr(params, key, val)

    try:
        out = enhance_pipeline(bgr, params)
    except Exception as e:
        raise HTTPException(500, f"Enhancement failed: {e}") from e

    fmt = (format or "jpeg").lower()
    if fmt == "png":
        body = encode_png(out)
        media = "image/png"
    else:
        body = encode_jpeg(out, jpeg_quality)
        media = "image/jpeg"
    return Response(content=body, media_type=media)


@app.post("/api/enhance-json")
async def api_enhance_json(file: UploadFile, body_json: str = Form("{}")):
    import json

    raw = await file.read()
    if len(raw) > MAX_BYTES:
        raise HTTPException(400, "File too large (max 25MB)")
    try:
        bgr, _, _ = _decode_upload(raw)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    try:
        d = json.loads(body_json or "{}")
    except json.JSONDecodeError:
        d = {}
    preset = d.get("preset", "balanced")
    presets = PRESETS.get(str(preset).lower(), PRESETS["balanced"])
    base = {**presets}
    user = {
        k: v
        for k, v in d.items()
        if k not in ("preset", "format", "jpeg_quality") and k in EnhancementParams.__dataclass_fields__
    }
    base.update(user)
    params = EnhancementParams(
        **{k: base[k] for k in EnhancementParams.__dataclass_fields__}
    )

    try:
        out = enhance_pipeline(bgr, params)
    except Exception as e:
        raise HTTPException(500, f"Enhancement failed: {e}") from e

    fmt = str(d.get("format", "jpeg")).lower()
    q = int(d.get("jpeg_quality", 92))
    if fmt == "png":
        blob = encode_png(out)
        media = "image/png"
    else:
        blob = encode_jpeg(out, q)
        media = "image/jpeg"
    return Response(content=blob, media_type=media)


_ROOT = Path(__file__).resolve().parent.parent
_STATIC = _ROOT / "static"
app.mount("/", StaticFiles(directory=str(_STATIC), html=True), name="static")
