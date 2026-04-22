"""findlib: FINd image hashing library.

This package provides a perceptual image hashing algorithm (FINd) with a
NumPy-optimised implementation. The public entry point is the ``FINDHasher``
class, which exposes two convenience methods:

    hasher = FINDHasher()
    h = hasher.fromFile("path/to/image.jpg")   # hash from a file path
    h = hasher.fromImage(pil_image)             # hash from a PIL.Image

Hashes are 256-bit ``imagehash.ImageHash`` objects; two hashes can be compared
with Python's ``-`` operator to yield the Hamming distance between them.
"""

from findlib.hasher import FINDHasher

__all__ = ["FINDHasher"]
__version__ = "0.1.0"