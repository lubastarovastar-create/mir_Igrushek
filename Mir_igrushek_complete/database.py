# -*- coding: utf-8 -*-
"""Доступ к SQLite. Основная схема и транзакции реализованы в Store (products.py)."""
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().with_name("mir_igrushek.db")

def get_connection():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys=ON")
    return connection
