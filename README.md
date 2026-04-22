# findlib

**Perceptual image hashing library and REST API**

`findlib` provides a Python library and a containerised HTTP API for computing
and comparing perceptual hashes of images. The underlying algorithm is FINd,
an in-house perceptual hash developed by Find Images Now (FIN) and optimised with a NumPy-vectorised implementation. The API wraps the library in a
lightweight FastAPI server so it can be deployed as a standalone microservice.

- **Optimised FINd implementation.** Integral-image box filter and vectorised
  DCT for efficient image hashing.
- **REST API.** A single `/compare` endpoint accepts two images and returns
  both FINd hashes and their Hamming distance.
- **Containerised deployment.** A single `docker build` / `docker run` pair
  deploys the service on port 8945.
- **Tests.** Correctness tests verify the optimised hasher matches the
  baseline bit-for-bit on a fixed fixture image.

## Repository layout

```
findlib_repo/
├── findlib/         Library: the FINd algorithm (optimised and baseline)
├── api/             FastAPI application wrapping the library
├── tests/           Unit tests for the hasher and the API
├── Dockerfile       Container recipe for the API
├── requirements.txt Python dependencies
└── pyproject.toml   Project metadata (installable via pip)
```

## Quick start

### Option 1: Run the API in Docker (recommended)

```bash
docker build -t findlib-api .
docker run --rm -p 8945:8945 findlib-api
```

The API is now listening on `http://127.0.0.1:8945`. From another terminal:

```bash
curl -X POST "http://127.0.0.1:8945/compare" \
    -F "image1=@path/to/first.jpg" \
    -F "image2=@path/to/second.jpg"
```

Expected response:

```json
{
  "image1_hash": "393b246d65a694dc5386279b8e7394f04c9da697877b18a31995ab9893235b65",
  "image2_hash": "18ab6c6f4cae949c591e27998c3394f8588da4d7a74b18a332d6a3d89363db65",
  "distance": 40
}
```

### Option 2: Run locally without Docker

```bash
python -m venv venv
source venv/bin/activate        
pip install -r requirements.txt
uvicorn api.main:app --host 0.0.0.0 --port 8945
```

### Option 3: Use as a Python library

```python
from findlib import FINDHasher

hasher = FINDHasher()
h1 = hasher.fromFile("first.jpg")
h2 = hasher.fromFile("second.jpg")
print(f"Hamming distance: {h1 - h2}")
```

## API reference

### `GET /`

Returns a small JSON document with service name, version, and a list of
available endpoints. Useful as a health check.

### `POST /compare`

Accepts two images as `multipart/form-data` uploads under the field names
`image1` and `image2`. Returns a JSON object with three fields:

| Field         | Type   | Description                                         |
|---------------|--------|-----------------------------------------------------|
| `image1_hash` | string | Hex-encoded 256-bit FINd hash of the first image.   |
| `image2_hash` | string | Hex-encoded 256-bit FINd hash of the second image.  |
| `distance`    | int    | Hamming distance between the two hashes (0 to 256). |

Any format supported by Pillow (JPEG, PNG, WebP, BMP, GIF, etc.) is accepted.
A malformed or non-image upload returns HTTP 400 with a descriptive message.

## Testing

Run the full test suite with:

```bash
pip install -r requirements.txt
pytest tests/
```

The suite covers:

- The optimised hasher produces a well-formed 256-bit hash.
- Hashing an image twice produces the same hash.
- The optimised hasher agrees bit-for-bit with the baseline (correctness proof).
- The `/compare` endpoint returns the expected JSON shape and distance 0 for
  identical uploads.
- The `/compare` endpoint returns HTTP 400 for non-image payloads.

## Development notes

### Why FINd is implemented with two classes

`findlib/baseline.py` holds FIN's original reference implementation; the
optimised version of the algorithm is `findlib/hasher.py`. The
test `test_optimised_matches_baseline` compares the two side by side on a
fixed setting and thus enables modifications of the optimised variant
without touching the reference code.

### Scaling the service

For higher throughput, spin up multiple uvicorn workers:

```bash
uvicorn api.main:app --host 0.0.0.0 --port 8945 --workers 4
```

Each worker is a separate OS process with its own `FINDHasher` instance.
Because hashing is CPU-bound and independent per image, throughput scales
roughly linearly with worker count up to the number of physical cores.
