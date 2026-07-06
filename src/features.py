"""Extracción de características. Combina:

  - HOG en escala de grises (textura, forma, bordes)
  - Histograma HSV (tono, saturación, valor — captura variedad de colores)
  - Histograma LAB (percepción visual del color, útil en dermatología)
  - Estadísticas globales de color RGB (media, desviación, asimetría)

La idea: HOG solo era ciego al color (imread GRAYSCALE), lo que penaliza
mucho la detección de melanoma — donde el color desigual (criterio "C" del
ABCDE) es una señal clave. Al añadir features cromáticas el clasificador
puede distinguir mejor entre lesiones benignas y malignas.

IMPORTANTE: cambiar este archivo cambia el tamaño del vector de features,
así que hay que RE-GENERAR data/processed/*.npy con 01_preprocesar.py
y RE-ENTRENAR el modelo con 02_entrenar.py.
"""

import cv2
import numpy as np
from skimage.feature import hog

IMG_SIZE = (64, 64)
HOG_ORIENTATIONS = 9
HOG_PIXELS_PER_CELL = (8, 8)
HOG_CELLS_PER_BLOCK = (2, 2)

# Bins para histogramas de color. Total: 8+4+4 (HSV) + 8+4+4 (LAB) = 32
# valores por espacio cromático. Suficiente para capturar la variabilidad
# de color sin hacer explotar el vector de features.
HSV_BINS = (8, 4, 4)
LAB_BINS = (8, 4, 4)


def _skewness(canal):
    """Asimetría estadística (skewness) del canal. Manual para no depender
    de scipy. Positivo: cola hacia colores altos. Negativo: cola hacia bajos."""
    m = float(np.mean(canal))
    s = float(np.std(canal))
    if s < 1e-8:
        return 0.0
    return float(np.mean(((canal - m) / s) ** 3))


def _hist_normalizado(canal, bins, valor_max):
    """Histograma normalizado (suma = 1). Robusto a diferencias de tamaño
    entre imágenes (aunque aquí todas ya vienen a 64x64)."""
    hist, _ = np.histogram(canal, bins=bins, range=(0, valor_max))
    total = hist.sum()
    if total == 0:
        return hist.astype(np.float32)
    return (hist / total).astype(np.float32)


def _features_color(image_bgr):
    """Extrae 3 grupos de features cromáticas de una imagen BGR (formato de
    OpenCV). Devuelve un único vector concatenado."""
    # 1) Estadísticas globales RGB: media, std, skew por canal = 9 valores
    image_rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
    stats = []
    for c in range(3):
        canal = image_rgb[:, :, c].astype(np.float32)
        stats.append(float(np.mean(canal)) / 255.0)
        stats.append(float(np.std(canal)) / 255.0)
        stats.append(_skewness(canal))
    stats_arr = np.array(stats, dtype=np.float32)

    # 2) Histograma HSV — H (0-179 en OpenCV), S y V (0-255)
    image_hsv = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2HSV)
    h_hist = _hist_normalizado(image_hsv[:, :, 0], HSV_BINS[0], 180)
    s_hist = _hist_normalizado(image_hsv[:, :, 1], HSV_BINS[1], 256)
    v_hist = _hist_normalizado(image_hsv[:, :, 2], HSV_BINS[2], 256)
    hsv_arr = np.concatenate([h_hist, s_hist, v_hist])

    # 3) Histograma LAB — L (0-255), A (0-255), B (0-255)
    image_lab = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2LAB)
    l_hist = _hist_normalizado(image_lab[:, :, 0], LAB_BINS[0], 256)
    a_hist = _hist_normalizado(image_lab[:, :, 1], LAB_BINS[1], 256)
    b_hist = _hist_normalizado(image_lab[:, :, 2], LAB_BINS[2], 256)
    lab_arr = np.concatenate([l_hist, a_hist, b_hist])

    return np.concatenate([stats_arr, hsv_arr, lab_arr]).astype(np.float32)


def extract_hog(image_path, size=IMG_SIZE, orientations=HOG_ORIENTATIONS):
    """Extrae vector combinado: HOG (grayscale) + features de color.

    El nombre se mantiene como `extract_hog` por retrocompatibilidad con
    el resto del pipeline (train.py, parallel_infer.py, diagnose.py etc.
    ya importan esta función)."""
    # Leemos en color para las features de color…
    image_color = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
    if image_color is None:
        raise FileNotFoundError(f"No se pudo leer la imagen: {image_path}")
    image_color = cv2.resize(image_color, size)

    # … y en gris para HOG (idéntico al comportamiento original).
    image_gray = cv2.cvtColor(image_color, cv2.COLOR_BGR2GRAY)
    hog_features = hog(
        image_gray,
        orientations=orientations,
        pixels_per_cell=HOG_PIXELS_PER_CELL,
        cells_per_block=HOG_CELLS_PER_BLOCK,
        block_norm="L2-Hys",
    ).astype(np.float32)

    color_features = _features_color(image_color)

    return np.concatenate([hog_features, color_features])


def extract_hog_batch(image_paths):
    return [extract_hog(path) for path in image_paths]