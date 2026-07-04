"""Extracción de características HOG. Se usa 64x64/orientations=9 (no los
28x28 del paper de avance, demasiado pequeño para capturar textura útil)."""

import cv2
import numpy as np
from skimage.feature import hog

IMG_SIZE = (64, 64)
HOG_ORIENTATIONS = 9
HOG_PIXELS_PER_CELL = (8, 8)
HOG_CELLS_PER_BLOCK = (2, 2)


def extract_hog(image_path, size=IMG_SIZE, orientations=HOG_ORIENTATIONS):
    image = cv2.imread(str(image_path), cv2.IMREAD_GRAYSCALE)
    if image is None:
        raise FileNotFoundError(f"No se pudo leer la imagen: {image_path}")
    image = cv2.resize(image, size)
    features = hog(
        image,
        orientations=orientations,
        pixels_per_cell=HOG_PIXELS_PER_CELL,
        cells_per_block=HOG_CELLS_PER_BLOCK,
        block_norm="L2-Hys",
    )
    return features.astype(np.float32)


def extract_hog_batch(image_paths):
    return [extract_hog(path) for path in image_paths]
