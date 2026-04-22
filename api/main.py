"""FastAPI application exposing the FINd hasher over HTTP.

The service exposes a single endpoint, ``/compare``, which accepts two
uploaded images and returns their FINd hashes together with the Hamming
distance between them.

Example usage once the server is running on port 8945:

    curl -X POST "http://127.0.0.1:8945/compare" \\
        -F "image1=@path/to/first.jpg" \\
        -F "image2=@path/to/second.jpg"

    {
      "image1_hash": "393b246d65a694dc...",
      "image2_hash": "18ab6c6f4cae949c...",
      "distance": 40
    }

The server is started via ``uvicorn api.main:app --host 0.0.0.0 --port 8945``.
"""

from __future__ import annotations

import io

from fastapi import FastAPI, File, HTTPException, UploadFile
from PIL import Image, UnidentifiedImageError

from findlib import FINDHasher

# A single hasher instance is reused across requests. ``FINDHasher`` is
# stateless after construction (the precomputed DCT matrix is read-only),
# so sharing it between requests is safe and avoids per-request setup cost.
app = FastAPI(
    title="FINd Image Hashing API",
    version="0.1.0",
    description=(
        "Perceptual image hashing service using the optimised FINd "
        "algorithm. Submit two images to /compare to receive their "
        "hashes and Hamming distance."
    ),
)

_hasher = FINDHasher()


@app.get("/")
def root() -> dict:
    """Lightweight health-check / discovery endpoint."""
    return {
        "service": "FINd Image Hashing API",
        "version": "0.1.0",
        "endpoints": ["/compare"],
    }


@app.post("/compare")
async def compare(
    image1: UploadFile = File(..., description="First image to hash."),
    image2: UploadFile = File(..., description="Second image to hash."),
) -> dict:
    """Hash two uploaded images with FINd and return the Hamming distance.

    Parameters
    ----------
    image1, image2
        Multipart file uploads. Any format supported by PIL is accepted
        (JPEG, PNG, WebP, etc.).

    Returns
    -------
    dict
        ``{"image1_hash": str, "image2_hash": str, "distance": int}``
        where each hash is a 64-character hex string (256 bits) and
        ``distance`` is the Hamming distance between the two hashes.

    Raises
    ------
    HTTPException
        400 if either upload cannot be decoded as an image.
    """
    hash1 = await _hash_upload(image1, field_name="image1")
    hash2 = await _hash_upload(image2, field_name="image2")

    # imagehash.ImageHash defines subtraction as Hamming distance.
    distance = hash1 - hash2

    return {
        "image1_hash": str(hash1),
        "image2_hash": str(hash2),
        "distance": int(distance),
    }


async def _hash_upload(upload: UploadFile, field_name: str):
    """Read an UploadFile, decode it as an image, and hash it with FINd."""
    try:
        raw = await upload.read()
        img = Image.open(io.BytesIO(raw))
    except (UnidentifiedImageError, OSError) as exc:
        raise HTTPException(
            status_code=400,
            detail=f"Could not decode '{field_name}' as an image: {exc}",
        ) from exc
    return _hasher.fromImage(img)