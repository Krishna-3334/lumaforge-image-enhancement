# LumaForge — Image Enhancement

Local web app for advanced image enhancement: denoising, CLAHE contrast, dehaze, vibrance, gamma, and unsharp sharpening.

## Requirements

- Python 3.10+

## Run locally

```bash
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
./run.sh
# or: uvicorn app.main:app --host 127.0.0.1 --port 8765
```

Open [http://127.0.0.1:8765](http://127.0.0.1:8765).

## API

- `GET /api/presets` — JSON preset definitions
- `POST /api/enhance` — multipart form: `file`, `preset`, optional tuning fields, `format` (`jpeg` | `png`)

## License

MIT
