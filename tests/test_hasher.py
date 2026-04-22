"""Unit tests for the FINd hasher and the /compare API endpoint.

These tests verify three things:

  1. The optimised FINd hasher produces a well-formed 256-bit hash.
  2. The optimised hasher produces the *same* hash as the baseline on a
     fixed fixture image (optimisation did not change correctness).
  3. The FastAPI /compare endpoint returns the expected JSON shape and
     a sensible distance (zero when an image is compared to itself).

Run all tests with:

    pytest tests/
"""

from __future__ import annotations

import io
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from findlib import FINDHasher

# A fixture image is needed for every test. We synthesise a small PNG in
# memory so the tests have no external dependencies and run anywhere.
def _make_fixture_image(seed: int = 0) -> Image.Image:
    """Return a fixed 256x256 RGB test image."""
    rng = np.random.default_rng(seed)
    arr = rng.integers(0, 256, size=(256, 256, 3), dtype=np.uint8)
    return Image.fromarray(arr, mode="RGB")


def _image_to_bytes(img: Image.Image, fmt: str = "PNG") -> bytes:
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


# ---------------------------------------------------------------------
# Hasher tests
# ---------------------------------------------------------------------
def test_hash_is_256_bits():
    """The optimised hasher must produce a 256-bit hash."""
    hasher = FINDHasher()
    h = hasher.fromImage(_make_fixture_image())
    assert len(h.hash.flatten()) == 256


def test_same_image_same_hash():
    """Hashing the same image twice must yield identical hashes."""
    hasher = FINDHasher()
    img = _make_fixture_image(seed=42)
    h1 = hasher.fromImage(img)
    h2 = hasher.fromImage(img)
    assert (h1 - h2) == 0


def test_optimised_matches_baseline():
    """The optimised hasher must agree with the baseline on a fixed image.

    This is the key correctness test for the Part 1 optimisation: the
    NumPy-vectorised code must produce the same hash as the original
    Python-list-based code, bit for bit.
    """
    from findlib.baseline import FINDHasher as BaselineFINDHasher

    baseline = BaselineFINDHasher()
    optimised = FINDHasher()
    img = _make_fixture_image(seed=7)

    h_baseline = baseline.fromImage(img)
    h_optimised = optimised.fromImage(img)

    assert (h_baseline - h_optimised) == 0, (
        f"Optimised hash differs from baseline by "
        f"{h_baseline - h_optimised} bits."
    )


# ---------------------------------------------------------------------
# API tests
# ---------------------------------------------------------------------
def test_compare_endpoint_identical_images():
    """Posting the same image twice to /compare must return distance 0."""
    from api.main import app

    client = TestClient(app)
    img_bytes = _image_to_bytes(_make_fixture_image(seed=1))

    response = client.post(
        "/compare",
        files={
            "image1": ("a.png", img_bytes, "image/png"),
            "image2": ("b.png", img_bytes, "image/png"),
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert set(payload.keys()) == {"image1_hash", "image2_hash", "distance"}
    assert payload["distance"] == 0
    assert len(payload["image1_hash"]) == 64  # 256 bits as hex


def test_compare_endpoint_rejects_non_image():
    """Posting non-image bytes must return HTTP 400."""
    from api.main import app

    client = TestClient(app)
    response = client.post(
        "/compare",
        files={
            "image1": ("a.txt", b"not an image", "text/plain"),
            "image2": ("b.txt", b"also not an image", "text/plain"),
        },
    )
    assert response.status_code == 400