"""NumPy-optimised FINd perceptual image hasher.

This module implements an optimised variant of the FINd algorithm. 
The public API matches the baseline exactly: any code written
against ``BaselineFINDHasher`` will work with this class unchanged.

Key optimisations over the baseline:
  * ``fillFloatLumaFromBufferImage`` — luma computed via a single NumPy
    matrix operation instead of per-pixel Python arithmetic.
  * ``boxFilter``            — replaced with an integral-image formulation,
                                 reducing the inner loop from O(rows * cols
                                 * window^2) to O(rows * cols).
  * ``decimateFloat``        — vectorised index construction.
  * ``dct64To16``            — single ``M @ A @ M.T`` NumPy call instead of
                                 Python loops.
  * ``dctOutput2hash``       — vectorised median comparison and reshape.
"""

from __future__ import annotations

import numpy as np
from PIL import Image

from imagehash import ImageHash

from findlib.baseline import FINDHasher as BaselineFINDHasher
from findlib.matrix import MatrixUtil


class FINDHasher(BaselineFINDHasher):
    """Fully NumPy-based FINd variant.

    This class preserves the public API of the baseline but replaces the
    Python-list-heavy hot path with vectorised NumPy operations. It is the
    production-grade implementation used by the REST API.
    """

    def __init__(self) -> None:
        super().__init__()
        # Cache a NumPy copy of the DCT matrix once, at construction time,
        # so hot-path calls can use ``@`` directly without re-converting.
        self._dct_matrix_np = np.asarray(self.DCT_matrix, dtype=np.float64)

    # ------------------------------------------------------------------
    # Public entry points
    # ------------------------------------------------------------------
    def fromFile(self, filepath: str) -> ImageHash:
        """Compute a 256-bit FINd hash from an image file on disk."""
        with Image.open(filepath) as img:
            return self.fromImage(img)

    def fromImage(self, img: Image.Image) -> ImageHash:
        """Compute a 256-bit FINd hash from an already-loaded PIL image."""
        try:
            img = img.copy()
            img.thumbnail((512, 512))
        except IOError as e:
            raise e

        numCols, numRows = img.size
        buffer1 = np.empty((numRows, numCols), dtype=np.float64)
        buffer2 = np.empty((numRows, numCols), dtype=np.float64)
        buffer64x64 = np.empty((64, 64), dtype=np.float64)
        buffer16x64 = np.empty((16, 64), dtype=np.float64)
        buffer16x16 = np.empty((16, 16), dtype=np.float64)

        self.fillFloatLumaFromBufferImage(img, buffer1)
        return self.findHash256FromFloatLuma(
            buffer1, buffer2, numRows, numCols, buffer64x64, buffer16x64, buffer16x16
        )

    # ------------------------------------------------------------------
    # Overridden hot-path methods
    # ------------------------------------------------------------------
    def fillFloatLumaFromBufferImage(self, img: Image.Image, luma: np.ndarray) -> None:
        """Convert an RGB image to a luma (brightness) array in-place."""
        rgb = np.asarray(img.convert("RGB"), dtype=np.float64)
        luma_arr = (
            rgb[..., 0] * self.LUMA_FROM_R_COEFF
            + rgb[..., 1] * self.LUMA_FROM_G_COEFF
            + rgb[..., 2] * self.LUMA_FROM_B_COEFF
        )
        luma[:, :] = luma_arr

    @classmethod
    def boxFilter(cls, input, output, rows, cols, rowWin, colWin):
        """Vectorised box filter using an integral image (summed-area table).

        Replaces the O(rows * cols * window^2) sliding-window mean with an
        O(rows * cols) computation that works by precomputing cumulative
        sums over both axes, then reading each window's sum as four array
        lookups.
        """
        halfColWin = int((colWin + 2) / 2)
        halfRowWin = int((rowWin + 2) / 2)

        source = np.asarray(input, dtype=np.float64)
        integral = np.pad(source, ((1, 0), (1, 0)), mode="constant").cumsum(axis=0).cumsum(axis=1)

        i = np.arange(rows, dtype=np.int64)
        j = np.arange(cols, dtype=np.int64)

        xmin = np.maximum(0, i - halfRowWin)
        xmax = np.minimum(rows, i + halfRowWin)
        ymin = np.maximum(0, j - halfColWin)
        ymax = np.minimum(cols, j + halfColWin)

        sums = (
            integral[xmax[:, None], ymax[None, :]]
            - integral[xmin[:, None], ymax[None, :]]
            - integral[xmax[:, None], ymin[None, :]]
            + integral[xmin[:, None], ymin[None, :]]
        )

        areas = (xmax - xmin)[:, None] * (ymax - ymin)[None, :]
        result = sums / areas

        if isinstance(output, np.ndarray):
            output[:, :] = result
        else:
            output[:] = result.reshape(-1).tolist()

    @classmethod
    def decimateFloat(cls, in_, inNumRows, inNumCols, out):
        """Downsample a 2D array to 64x64 via nearest-centre sampling."""
        row_idx = (((np.arange(64, dtype=np.float64) + 0.5) * inNumRows) / 64).astype(np.int64)
        col_idx = (((np.arange(64, dtype=np.float64) + 0.5) * inNumCols) / 64).astype(np.int64)
        out[:, :] = np.asarray(in_, dtype=np.float64)[row_idx[:, None], col_idx[None, :]]

    def dct64To16(self, A, T, B) -> None:
        """2D DCT projection from 64x64 to 16x16 via matrix multiplication."""
        A_np = np.asarray(A, dtype=np.float64)
        result = self._dct_matrix_np @ A_np @ self._dct_matrix_np.T

        if isinstance(B, np.ndarray):
            B[:, :] = result
        else:
            for i in range(16):
                for j in range(16):
                    B[i][j] = float(result[i, j])

    def dctOutput2hash(self, dctOutput16x16) -> ImageHash:
        """Threshold the DCT output by its median to produce a 256-bit hash."""
        dct_arr = np.asarray(dctOutput16x16, dtype=np.float64)
        dct_median = MatrixUtil.torben(dct_arr.tolist(), 16, 16)
        bits = (dct_arr > dct_median)[::-1, ::-1].astype(np.uint8)
        return ImageHash(bits.reshape((256,)))

    # ------------------------------------------------------------------
    # Debug helper
    # ------------------------------------------------------------------
    @classmethod
    def prettyHash(cls, hash: ImageHash):
        """Return a 16x16 int array for human inspection of a hash."""
        if len(hash.hash) != 256:
            print("This function only works with 256-bit hashes.")
            return
        return np.array(hash.hash).astype(int).reshape((16, 16))


if __name__ == "__main__":
    import sys

    find = FINDHasher()
    for filename in sys.argv[1:]:
        h = find.fromFile(filename)
        print("{},{}".format(h, filename))
        print(find.prettyHash(h))