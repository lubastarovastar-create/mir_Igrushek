# -*- coding: utf-8 -*-
"""Справочник пользователей."""
from database import get_connection

def list_users():
    with get_connection() as connection:
        return connection.execute(
            "SELECT login,surname,first_name,patronymic,role FROM users ORDER BY surname,first_name"
        ).fetchall()
