# -*- coding: utf-8 -*-
"""Операции с заказами; графические окна находятся в products.App."""
from database import get_connection

def list_orders(login=None):
    sql = """SELECT o.id,o.order_no,o.order_date,
             u.surname||' '||u.first_name||' '||u.patronymic AS client,
             COALESCE(SUM(i.quantity*i.unit_price),0) AS total
             FROM orders o JOIN users u ON u.login=o.user_login
             LEFT JOIN order_items i ON i.order_id=o.id"""
    params = ()
    if login:
        sql += " WHERE o.user_login=?"
        params = (login,)
    sql += " GROUP BY o.id ORDER BY o.order_no DESC"
    with get_connection() as connection:
        return connection.execute(sql, params).fetchall()
