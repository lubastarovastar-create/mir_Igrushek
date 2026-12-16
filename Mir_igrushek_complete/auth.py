# -*- coding: utf-8 -*-
"""Проверка учётной записи по логину из импортированного списка пользователей."""
from database import get_connection

def authenticate(login):
    with get_connection() as connection:
        row = connection.execute(
            "SELECT login,surname,first_name,patronymic,role FROM users WHERE login=?",
            (login.strip(),)
        ).fetchone()
    return dict(row) if row else None
