# LumaForge — Image Enhancement

**Fix dark, hazy, noisy or flat photos in one click: an OpenCV pipeline that denoises, lifts contrast, removes haze and sharpens, served as a local web app and a REST API.**

## Pipeline

Each image passes through the same ordered stages; presets only change the parameters.

| Stage | Technique |
|---|---|
| 1. Denoise | Non-local means (`fastNlMeansDenoisingColored`) followed by a bilateral filter |
| 2. Local contrast | CLAHE on the L channel in LAB colour space |
| 3. Dehaze | Dark-channel prior with an edge-preserving refined transmission map |
| 4. Colour | Vibrance boost on saturation in HSV |
| 5. Tone | Gamma correction through a lookup table |
| 6. Detail | Unsharp mask |

**Presets:** `natural`, `balanced`, `punchy`, `low_light`, `hdr_soft`. Every parameter can also be overridden per request.

## Run it locally

Needs Python 3.10+.

```bash
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
./run.sh
# or: uvicorn app.main:app --host 127.0.0.1 --port 8765
```

Open [http://127.0.0.1:8765](http://127.0.0.1:8765), drop in a photo and pick a preset.

## API

- `GET /api/presets`: JSON preset definitions
- `POST /api/enhance`: multipart form with `file`, `preset`, optional tuning fields and `format` (`jpeg` | `png`); returns the enhanced image. Uploads are capped at 25 MB.

```bash
curl -F "file=@photo.jpg" -F "preset=low_light" -F "format=jpeg" \
  http://127.0.0.1:8765/api/enhance -o enhanced.jpg
```

## Stack

Python · OpenCV · NumPy · FastAPI · vanilla HTML/CSS/JS front end

## License

MIT
