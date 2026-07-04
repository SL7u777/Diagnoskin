"""Carga del dataset HAM10000: indexa imágenes recursivamente bajo
`raw_dir` por nombre de archivo, sin asumir el nombre de la subcarpeta."""

from pathlib import Path

import pandas as pd
from sklearn.model_selection import train_test_split

CLASSES = ["mel", "nv", "bcc", "bkl", "akiec", "df", "vasc"]
IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png")


def _index_images(raw_dir):
    raw_dir = Path(raw_dir)
    index = {}
    for path in raw_dir.rglob("*"):
        if path.suffix.lower() in IMAGE_EXTENSIONS:
            index[path.stem] = path
    return index


def load_metadata(raw_dir):
    raw_dir = Path(raw_dir)
    csv_candidates = list(raw_dir.rglob("*metadata*.csv"))
    if not csv_candidates:
        raise FileNotFoundError(
            f"No se encontró un archivo *metadata*.csv bajo {raw_dir}"
        )
    return pd.read_csv(csv_candidates[0])


def build_dataset(raw_dir):
    metadata = load_metadata(raw_dir)
    image_index = _index_images(raw_dir)

    image_paths, labels = [], []
    for _, row in metadata.iterrows():
        image_id = row["image_id"]
        label = row["dx"]
        path = image_index.get(image_id)
        if path is not None and label in CLASSES:
            image_paths.append(path)
            labels.append(label)

    if not image_paths:
        raise RuntimeError(
            f"metadata.csv encontrado pero ninguna imagen coincide bajo {raw_dir}. "
            "Verifica que las imágenes estén descomprimidas ahí."
        )
    return image_paths, labels


def split_dataset(image_paths, labels, test_size=0.2, random_state=42):
    return train_test_split(
        image_paths,
        labels,
        test_size=test_size,
        random_state=random_state,
        stratify=labels,
    )
