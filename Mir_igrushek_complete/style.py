# -*- coding: utf-8 -*-
"""Единый стиль интерфейса «Мир игрушек»."""
from pathlib import Path
FONT = "Calibri"
BLACK = "#000000"
WHITE = "#FFFFFF"
PALE = "#D2F6E7"
ACCENT = "#70B2AF"
LOW_STOCK = "#ff8080"
BASE = Path(__file__).resolve().parent
ASSETS = BASE / "resources" / "operational"

def money(value):
    return f"{float(value):.2f} ₽"
