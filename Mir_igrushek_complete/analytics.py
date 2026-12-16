# -*- coding: utf-8 -*-
"""Ресурсы аналитики Приложения 4 сохранены отдельно от оперативных заказов."""
from pathlib import Path
import csv

ANALYTICS_DIR = Path(__file__).resolve().parent / "resources" / "analytics"

def read_analytics(filename):
    path = ANALYTICS_DIR / filename
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))
