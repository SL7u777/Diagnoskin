"""Métricas de evaluación: sensibilidad, especificidad, exactitud por clase
y matriz de confusión 7x7 — mismo protocolo del paper de referencia
(Huarote-Zegarra, DYNA 2024)."""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.metrics import confusion_matrix

from src.dataset import CLASSES


def compute_metrics(y_true, y_pred, classes=CLASSES):
    """Sensibilidad (recall), especificidad y exactitud por clase, en
    esquema one-vs-rest, más la exactitud global."""
    cm = confusion_matrix(y_true, y_pred, labels=classes)
    total = cm.sum()

    per_class = {}
    for i, cls in enumerate(classes):
        tp = cm[i, i]
        fn = cm[i, :].sum() - tp
        fp = cm[:, i].sum() - tp
        tn = total - tp - fn - fp

        sensibilidad = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        especificidad = tn / (tn + fp) if (tn + fp) > 0 else 0.0
        exactitud_clase = (tp + tn) / total if total > 0 else 0.0

        per_class[cls] = {
            "sensibilidad": round(float(sensibilidad), 4),
            "especificidad": round(float(especificidad), 4),
            "exactitud": round(float(exactitud_clase), 4),
        }

    exactitud_global = np.trace(cm) / total if total > 0 else 0.0
    return per_class, cm, round(float(exactitud_global), 4)


def save_confusion_matrix_plot(cm, classes, output_path):
    fig, ax = plt.subplots(figsize=(7, 6))
    im = ax.imshow(cm, cmap="Blues")
    ax.set_xticks(range(len(classes)))
    ax.set_yticks(range(len(classes)))
    ax.set_xticklabels(classes)
    ax.set_yticklabels(classes)
    ax.set_xlabel("Predicha")
    ax.set_ylabel("Real")
    ax.set_title("Matriz de confusión — HAM10000 (7 clases)")

    for i in range(len(classes)):
        for j in range(len(classes)):
            ax.text(j, i, cm[i, j], ha="center", va="center", color="black")

    fig.colorbar(im, ax=ax)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)
