# -*- coding: utf-8 -*-
"""Проверка файлов исходных данных. Первичная загрузка выполняется Store при запуске."""
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OPERATIONAL = ROOT / "resources" / "operational"
ANALYTICS = ROOT / "resources" / "analytics"

def read_csv(path):
    with Path(path).open("r", encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))

def check_resources():
    required = ["Products_import.csv", "Stock_Items_import.csv",
                "Variants_import.csv", "Users_import.csv", "Orders_import.csv"]
    missing = [name for name in required if not (OPERATIONAL / name).exists()]
    if missing:
        raise FileNotFoundError("Не найдены ресурсы: " + ", ".join(missing))
    return {name: len(read_csv(OPERATIONAL / name)) for name in required}

if __name__ == "__main__":
    for filename, count in check_resources().items():
        print(f"{filename}: {count} строк")
