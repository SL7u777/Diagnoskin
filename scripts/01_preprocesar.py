"""Separa train/test y extrae HOG del set de entrenamiento. El test se
guarda como rutas, no features: su extracción HOG es la tarea CPU-bound
que 03/04/05 comparan secuencial vs. paralela."""

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.dataset import build_dataset, split_dataset
from src.features import extract_hog


def main():
    parser = argparse.ArgumentParser(
        description="Preprocesa HAM10000: split train/test y HOG de entrenamiento."
    )
    parser.add_argument("--raw-dir", default="data/raw")
    parser.add_argument("--processed-dir", default="data/processed")
    parser.add_argument("--test-size", type=float, default=0.2)
    args = parser.parse_args()

    processed_dir = Path(args.processed_dir)
    processed_dir.mkdir(parents=True, exist_ok=True)

    print(f"Cargando dataset desde {args.raw_dir} ...")
    image_paths, labels = build_dataset(args.raw_dir)
    print(f"Imágenes encontradas: {len(image_paths)}")

    train_paths, test_paths, train_labels, test_labels = split_dataset(
        image_paths, labels, test_size=args.test_size
    )
    print(f"Train: {len(train_paths)} | Test: {len(test_paths)}")

    print("Extrayendo HOG del set de entrenamiento (secuencial)...")
    train_features = np.array([extract_hog(p) for p in train_paths])
    np.save(processed_dir / "train_features.npy", train_features)
    np.save(processed_dir / "train_labels.npy", np.array(train_labels))

    test_df = pd.DataFrame(
        {"image_path": [str(p) for p in test_paths], "label": test_labels}
    )
    test_df.to_csv(processed_dir / "test_set.csv", index=False)

    print(f"Listo. Archivos guardados en {processed_dir}/")


if __name__ == "__main__":
    main()
