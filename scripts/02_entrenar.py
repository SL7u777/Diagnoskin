"""Etapa 1 (secuencial): entrena el clasificador elegido sobre las
features HOG ya extraídas y lo guarda en disco."""

import argparse
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.train import save_model, train_model


def main():
    parser = argparse.ArgumentParser(
        description="Entrena RF/SVM/KNN sobre features HOG de HAM10000."
    )
    parser.add_argument("--modelo", choices=["rf", "svm", "knn"], default="rf")
    parser.add_argument("--processed-dir", default="data/processed")
    parser.add_argument("--models-dir", default="models")
    args = parser.parse_args()

    processed_dir = Path(args.processed_dir)
    features = np.load(processed_dir / "train_features.npy")
    labels = np.load(processed_dir / "train_labels.npy", allow_pickle=True)

    print(f"Entrenando modelo '{args.modelo}' sobre {len(features)} muestras (n_jobs=1)...")
    modelo = train_model(features, labels, args.modelo)

    ruta = save_model(modelo, args.modelo, args.models_dir)
    print(f"Modelo guardado en {ruta}")


if __name__ == "__main__":
    main()
