# -*- coding: utf-8 -*-
"""Учебное приложение «Мир игрушек» на Tkinter."""
import os, csv, sqlite3, tkinter as tk
from tkinter import simpledialog
from tkinter import ttk, messagebox
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RES = ROOT / "resources" / "operational"
DB = ROOT / "mir_igrushek.db"
BG = "#FFFFFF"
PALE = "#D2F6E7"
ACCENT = "#70B2AF"
DANGER = "#ff8080"
BLACK = "#000000"

def money(v):
    return f"{float(v):,.2f} ₽".replace(",", " ").replace(".", ",")

def read_csv(filename):
    path = RES / filename
    if not path.exists(): return []
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

class Store:
    def __init__(self):
        self.db = sqlite3.connect(DB)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.init_db()
        self.import_data()

    def init_db(self):
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS users(
          login TEXT PRIMARY KEY, surname TEXT, first_name TEXT, patronymic TEXT, role TEXT);
        CREATE TABLE IF NOT EXISTS models(
          id INTEGER PRIMARY KEY, category TEXT, subcategory TEXT, image TEXT,
          name TEXT, producer TEXT, description TEXT, composition TEXT, base_price REAL,
          UNIQUE(name, producer));
        CREATE TABLE IF NOT EXISTS stock(
          id INTEGER PRIMARY KEY, model_id INTEGER REFERENCES models(id),
          variant TEXT, quantity INTEGER NOT NULL CHECK(quantity>=0), price REAL NOT NULL,
          UNIQUE(model_id,variant));
        CREATE TABLE IF NOT EXISTS orders(
          id INTEGER PRIMARY KEY AUTOINCREMENT, order_no INTEGER UNIQUE,
          order_date TEXT NOT NULL, user_login TEXT REFERENCES users(login));
        CREATE TABLE IF NOT EXISTS order_items(
          id INTEGER PRIMARY KEY AUTOINCREMENT, order_id INTEGER REFERENCES orders(id) ON DELETE CASCADE,
          stock_id INTEGER REFERENCES stock(id), quantity INTEGER NOT NULL,
          unit_price REAL NOT NULL);
        """)
        self.db.commit()

    def import_data(self):
        c=self.db.cursor()
        if c.execute("SELECT COUNT(*) FROM models").fetchone()[0] == 0:
            for r in read_csv("Products_import.csv"):
                c.execute("""INSERT OR IGNORE INTO models(category,subcategory,image,name,producer,description,composition,base_price)
                VALUES(?,?,?,?,?,?,?,?)""",(r["Категория"],r["Подкатегория"],r.get("Изображение",""),r["Наименование товара"],r["Производство"],r["Описание"],r["Состав"],float(r["Цена"])))
            for r in read_csv("Stock_Items_import.csv"):
                m=c.execute("SELECT id FROM models WHERE name=? AND producer=?",(r["Наименование товара"],r["Производство"])).fetchone()
                if m:
                    c.execute("INSERT OR IGNORE INTO stock(model_id,variant,quantity,price) VALUES(?,?,?,?)",
                    (m["id"],r["Вариант исполнения"],int(r["Количество доступное для заказа"]),float(r["Цена варианта"])))
        if c.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
            for r in read_csv("Users_import.csv"):
                c.execute("INSERT OR IGNORE INTO users VALUES(?,?,?,?,?)",(r["Логин"],r["Фамилия"],r["Имя"],r["Отчество"],r["Роль"]))
        if c.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 0:
            rows=read_csv("Orders_import.csv")
            groups={}
            for r in rows:
                groups.setdefault(r["Номер заказа"],[]).append(r)
            for no,items in groups.items():
                first=items[0]
                person=first["ФИО"].split()
                user=c.execute("SELECT login FROM users WHERE surname=? AND first_name=? AND patronymic=?",
                    (person[0],person[1],person[2] if len(person)>2 else "")).fetchone()
                if not user: continue
                c.execute("INSERT OR IGNORE INTO orders(order_no,order_date,user_login) VALUES(?,?,?)",(int(no),first["Дата заказа"],user["login"]))
                oid=c.execute("SELECT id FROM orders WHERE order_no=?",(int(no),)).fetchone()["id"]
                for r in items:
                    m=c.execute("SELECT id FROM models WHERE name=? AND producer=?",(r["Наименование товара"],r["Производство"])).fetchone()
                    if not m: continue
                    s=c.execute("SELECT id FROM stock WHERE model_id=? AND variant=?",(m["id"],r["Вариант исполнения"])).fetchone()
                    if s:
                        c.execute("INSERT INTO order_items(order_id,stock_id,quantity,unit_price) VALUES(?,?,?,?)",
                                  (oid,s["id"],int(r["Количество"]),float(r["Цена за единицу"])))
        self.db.commit()

    def user(self, login):
        return self.db.execute("SELECT * FROM users WHERE login=?",(login,)).fetchone()

    def models(self, search="", category="Все категории", sort="По возрастанию"):
        sql="""SELECT m.*, COALESCE(SUM(s.quantity),0) total_stock FROM models m
        LEFT JOIN stock s ON s.model_id=m.id WHERE m.name LIKE ?"""
        args=[f"%{search}%"]
        if category!="Все категории": sql+=" AND m.category=?"; args.append(category)
        sql+=" GROUP BY m.id ORDER BY m.base_price "+("DESC" if sort=="По убыванию" else "ASC")
        return self.db.execute(sql,args).fetchall()

    def variants(self, model_id):
        return self.db.execute("SELECT * FROM stock WHERE model_id=? ORDER BY variant",(model_id,)).fetchall()

    def next_no(self):
        return (self.db.execute("SELECT COALESCE(MAX(order_no),0)+1 FROM orders").fetchone()[0])

    def create_order(self, login, cart, order_date=None):
        # cart: {stock_id: quantity}; все проверки и списание выполняются одной транзакцией
        try:
            self.db.execute("BEGIN IMMEDIATE")
            if not cart: raise ValueError("Корзина пуста.")
            for sid,qty in cart.items():
                row=self.db.execute("SELECT quantity FROM stock WHERE id=?",(sid,)).fetchone()
                if not row or qty<=0 or row["quantity"]<qty:
                    raise ValueError("Недостаточно остатка. Обновите корзину и проверьте наличие.")
            no=self.next_no()
            cur=self.db.execute("INSERT INTO orders(order_no,order_date,user_login) VALUES(?,?,?)",
                                (no,order_date or date.today().isoformat(),login))
            oid=cur.lastrowid
            for sid,qty in cart.items():
                s=self.db.execute("SELECT price FROM stock WHERE id=?",(sid,)).fetchone()
                self.db.execute("INSERT INTO order_items(order_id,stock_id,quantity,unit_price) VALUES(?,?,?,?)",
                                (oid,sid,qty,s["price"]))
                self.db.execute("UPDATE stock SET quantity=quantity-? WHERE id=?",(qty,sid))
            self.db.commit()
            return no
        except Exception:
            self.db.rollback()
            raise

    def delete_order(self, oid):
        try:
            self.db.execute("BEGIN IMMEDIATE")
            rows=self.db.execute("SELECT stock_id,quantity FROM order_items WHERE order_id=?",(oid,)).fetchall()
            for r in rows: self.db.execute("UPDATE stock SET quantity=quantity+? WHERE id=?",(r["quantity"],r["stock_id"]))
            self.db.execute("DELETE FROM orders WHERE id=?",(oid,))
            self.db.commit()
        except: self.db.rollback(); raise

    def delete_item(self, item_id):
        try:
            self.db.execute("BEGIN IMMEDIATE")
            r=self.db.execute("SELECT stock_id,quantity,order_id FROM order_items WHERE id=?",(item_id,)).fetchone()
            if r:
                self.db.execute("UPDATE stock SET quantity=quantity+? WHERE id=?",(r["quantity"],r["stock_id"]))
                self.db.execute("DELETE FROM order_items WHERE id=?",(item_id,))
                left=self.db.execute("SELECT COUNT(*) FROM order_items WHERE order_id=?",(r["order_id"],)).fetchone()[0]
                if left==0: self.db.execute("DELETE FROM orders WHERE id=?",(r["order_id"],))
            self.db.commit()
        except: self.db.rollback(); raise

    def set_order_date(self, oid, value):
        self.db.execute("UPDATE orders SET order_date=? WHERE id=?",(value,oid)); self.db.commit()

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Мир игрушек")
        self.geometry("1180x760")
        self.minsize(980,650)
        self.configure(bg=BG)
        self.option_add("*Font",("Calibri",10))
        self.store=Store()
        self.user=None
        self.cart={}
        self.logo_img=None
        self.protocol("WM_DELETE_WINDOW",self.destroy)
        self.show_login()

    def header(self, parent, title):
        bar=tk.Frame(parent,bg=PALE,padx=14,pady=10); bar.pack(fill="x")
        tk.Label(bar,text=title,bg=PALE,fg=BLACK,font=("Calibri",17,"bold")).pack(side="left")
        if self.user:
            u=self.user
            tk.Label(bar,text=f"{u['first_name']} {u['surname']} · {u['role']}",bg=PALE).pack(side="right")

    def clear(self):
        for w in self.winfo_children(): w.destroy()

    def show_login(self):
        self.clear()
        f=tk.Frame(self,bg=BG); f.pack(expand=True)
        logo=RES/"Мир игрушек.png"
        if logo.exists():
            try:
                self.logo_img=tk.PhotoImage(file=str(logo))
                # ограничиваем только размер отображения, пропорции исходника сохраняются
                factor=max(1,(self.logo_img.width()+260-1)//260)
                img=self.logo_img.subsample(factor,factor)
                tk.Label(f,image=img,bg=BG).pack(pady=12)
            except Exception: pass
        tk.Label(f,text="Вход в систему",font=("Calibri",20,"bold"),bg=BG).pack(pady=8)
        tk.Label(f,text="Введите логин из Users_import.xlsx",bg=BG).pack()
        ent=ttk.Entry(f,width=34,font=("Calibri",12)); ent.pack(pady=8); ent.focus_set()
        def login():
            u=self.store.user(ent.get().strip())
            if not u:
                messagebox.showerror("Ошибка входа","Пользователь с таким логином не найден. Проверьте логин.")
                return
            self.user=u; self.cart={}; self.show_catalog()
        ttk.Button(f,text="Войти",command=login).pack(pady=8)
        ent.bind("<Return>",lambda e:login())
        ttk.Button(f,text="Продолжить как гость",command=lambda:self.guest()).pack()
    def guest(self):
        self.user=None; self.cart={}; self.show_catalog()

    def show_catalog(self):
        self.clear()
        self.header(self,"Каталог игрушек")
        top=tk.Frame(self,bg=BG,padx=12,pady=8); top.pack(fill="x")
        search=tk.StringVar(); category=tk.StringVar(value="Все категории"); sort=tk.StringVar(value="По возрастанию")
        ttk.Label(top,text="Поиск:").pack(side="left")
        se=ttk.Entry(top,textvariable=search,width=25); se.pack(side="left",padx=5)
        ttk.Label(top,text="Категория:").pack(side="left",padx=(10,0))
        cats=["Все категории"]+[r[0] for r in self.store.db.execute("SELECT DISTINCT category FROM models ORDER BY category")]
        cb=ttk.Combobox(top,textvariable=category,values=cats,state="readonly",width=25); cb.pack(side="left",padx=5)
        ttk.Label(top,text="Цена:").pack(side="left",padx=(10,0))
        so=ttk.Combobox(top,textvariable=sort,values=["По возрастанию","По убыванию"],state="readonly",width=18); so.pack(side="left",padx=5)
        if self.user: ttk.Button(top,text=f"Корзина ({sum(self.cart.values())})",command=self.show_cart).pack(side="right",padx=4)
        role=self.user["role"] if self.user else "Гость"
        if role in ("Менеджер","Администратор"):
            ttk.Button(top,text="Заказы",command=self.show_orders).pack(side="right",padx=4)
        if self.user: ttk.Button(top,text="Мои заказы",command=self.show_orders).pack(side="right",padx=4) if role=="Авторизованный пользователь" else None
        ttk.Button(top,text="Выйти" if self.user else "Вход",command=self.logout if self.user else self.show_login).pack(side="right",padx=4)

        body=tk.Frame(self,bg=BG); body.pack(fill="both",expand=True,padx=12,pady=5)
        canvas=tk.Canvas(body,bg=BG,highlightthickness=0)
        sb=ttk.Scrollbar(body,orient="vertical",command=canvas.yview)
        inner=tk.Frame(canvas,bg=BG)
        inner.bind("<Configure>",lambda e:canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0,0),window=inner,anchor="nw")
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side="left",fill="both",expand=True); sb.pack(side="right",fill="y")
        def fill(*_):
            for w in inner.winfo_children(): w.destroy()
            for m in self.store.models(search.get(),category.get(),sort.get()):
                self.model_card(inner,m)
        search.trace_add("write",fill); cb.bind("<<ComboboxSelected>>",fill); so.bind("<<ComboboxSelected>>",fill)
        fill()
        self.footer()

    def model_card(self,parent,m):
        card=tk.Frame(parent,bg=PALE if m["total_stock"]>3 else DANGER,bd=1,relief="solid",padx=10,pady=8)
        card.pack(fill="x",pady=5)
        left=tk.Frame(card,bg=card["bg"]); left.pack(side="left",padx=(0,12))
        filename=m["image"] or "picture.png"; path=RES/"Images"/filename
        if not path.exists(): path=RES/"picture.png"
        try:
            im=tk.PhotoImage(file=str(path))
            factor=max(1,(max(im.width(),im.height())+130-1)//130)
            im=im.subsample(factor,factor)
            lbl=tk.Label(left,image=im,bg=card["bg"]); lbl.image=im; lbl.pack()
        except Exception:
            tk.Label(left,text="Нет изображения",bg=card["bg"],width=18,height=7).pack()
        info=tk.Frame(card,bg=card["bg"]); info.pack(side="left",fill="both",expand=True)
        tk.Label(info,text=m["name"],font=("Calibri",14,"bold"),bg=card["bg"]).pack(anchor="w")
        tk.Label(info,text=f"{m['category']} / {m['subcategory']} · {m['producer']}",bg=card["bg"]).pack(anchor="w")
        tk.Label(info,text=m["description"],bg=card["bg"],wraplength=730,justify="left").pack(anchor="w",pady=2)
        tk.Label(info,text=f"Состав: {m['composition']}",bg=card["bg"],wraplength=730,justify="left").pack(anchor="w")
        tk.Label(info,text=f"Цена от: {money(m['base_price'])}    Остаток всего: {m['total_stock']} шт.",bg=card["bg"],font=("Calibri",10,"bold")).pack(anchor="w",pady=3)
        variants=self.store.variants(m["id"])
        row=tk.Frame(info,bg=card["bg"]); row.pack(anchor="w",pady=3)
        var=tk.StringVar(value=variants[0]["variant"] if variants else "")
        qty=tk.IntVar(value=1)
        vals=[v["variant"] for v in variants]
        combo=ttk.Combobox(row,textvariable=var,values=vals,state="readonly",width=17); combo.pack(side="left")
        detail=tk.Label(row,bg=card["bg"]); detail.pack(side="left",padx=8)
        def update(*_):
            v=next((x for x in variants if x["variant"]==var.get()),None)
            if v: detail.config(text=f"{money(v['price'])} · {v['quantity']} шт." if v["quantity"]>0 else "Недоступно для заказа")
        combo.bind("<<ComboboxSelected>>",update); update()
        if self.user:
            tk.Spinbox(row,from_=1,to=999,textvariable=qty,width=5).pack(side="left",padx=3)
            def add():
                v=next((x for x in variants if x["variant"]==var.get()),None)
                if not v or v["quantity"]<=0:
                    messagebox.showwarning("Недоступно","Выбранный вариант отсутствует на складе."); return
                n=qty.get()
                if n<=0: messagebox.showerror("Ошибка","Количество должно быть положительным целым числом."); return
                if self.cart.get(v["id"],0)+n>v["quantity"]:
                    messagebox.showwarning("Недостаточно остатка",f"Доступно: {v['quantity']} шт."); return
                self.cart[v["id"]]=self.cart.get(v["id"],0)+n
                messagebox.showinfo("Корзина","Позиция добавлена в корзину.")
            ttk.Button(row,text="В корзину",command=add).pack(side="left",padx=4)

    def footer(self):
        tk.Label(self,text="Мир игрушек · Все цены указаны в рублях",bg=BG,fg="#555555").pack(side="bottom",pady=5)

    def logout(self):
        self.user=None; self.cart={}; self.show_login()

    def show_cart(self):
        self.clear(); self.header(self,"Корзина")
        frame=tk.Frame(self,padx=15,pady=12); frame.pack(fill="both",expand=True)
        tree=ttk.Treeview(frame,columns=("name","variant","qty","price","sum"),show="headings")
        for col,title,width in [("name","Товар",240),("variant","Вариант",130),("qty","Количество",100),("price","Цена",130),("sum","Сумма",140)]:
            tree.heading(col,text=title); tree.column(col,width=width)
        tree.pack(fill="both",expand=True)
        def refresh():
            tree.delete(*tree.get_children())
            total=0
            for sid,q in self.cart.items():
                r=self.store.db.execute("SELECT m.name,m.producer,s.variant,s.price,s.quantity FROM stock s JOIN models m ON m.id=s.model_id WHERE s.id=?",(sid,)).fetchone()
                if r:
                    sm=q*r["price"]; total+=sm
                    tree.insert("", "end",iid=str(sid),values=(r["name"]+" · "+r["producer"],r["variant"],q,money(r["price"]),money(sm)))
            total_lbl.config(text=f"Итого: {money(total)}")
        def remove():
            sel=tree.selection()
            if sel: self.cart.pop(int(sel[0]),None); refresh()
        def change():
            sel=tree.selection()
            if not sel: return
            sid=int(sel[0]); val=tk.simpledialog.askinteger("Количество","Новое количество:",minvalue=1)
            if val is not None:
                stock=self.store.db.execute("SELECT quantity FROM stock WHERE id=?",(sid,)).fetchone()
                if val>stock["quantity"]: messagebox.showwarning("Недостаточно остатка",f"Доступно: {stock['quantity']} шт."); return
                self.cart[sid]=val; refresh()
        buttons=tk.Frame(frame); buttons.pack(fill="x",pady=8)
        ttk.Button(buttons,text="Изменить количество",command=change).pack(side="left",padx=3)
        ttk.Button(buttons,text="Удалить позицию",command=remove).pack(side="left",padx=3)
        total_lbl=tk.Label(buttons,text="",font=("Calibri",13,"bold")); total_lbl.pack(side="right")
        refresh()
        bottom=tk.Frame(self,padx=15,pady=10); bottom.pack(fill="x")
        ttk.Button(bottom,text="← Каталог",command=self.show_catalog).pack(side="left")
        def checkout():
            if not self.cart: messagebox.showwarning("Корзина пуста","Добавьте товары перед оформлением."); return
            if not messagebox.askyesno("Подтверждение","Оформить заказ? Остатки будут уменьшены."): return
            try:
                no=self.store.create_order(self.user["login"],self.cart)
                self.cart={}; messagebox.showinfo("Заказ оформлен",f"Заказ №{no} успешно сохранён.")
                self.show_orders() if self.user["role"] in ("Менеджер","Администратор") else self.show_catalog()
            except Exception as e: messagebox.showerror("Ошибка оформления",str(e))
        ttk.Button(bottom,text="Оформить заказ",command=checkout).pack(side="right")

    def show_orders(self):
        self.clear(); self.header(self,"Список заказов")
        top=tk.Frame(self,padx=12,pady=8); top.pack(fill="x")
        ttk.Button(top,text="← Каталог",command=self.show_catalog).pack(side="left")
        tree=ttk.Treeview(self,columns=("no","date","client","total"),show="headings")
        for c,t,w in [("no","Номер",90),("date","Дата",130),("client","Клиент",320),("total","Итого",150)]:
            tree.heading(c,text=t); tree.column(c,width=w)
        tree.pack(fill="both",expand=True,padx=12,pady=8)
        role=self.user["role"]
        if role=="Авторизованный пользователь":
            rows=self.store.db.execute("""SELECT o.id,o.order_no,o.order_date,u.surname||' '||u.first_name||' '||u.patronymic client,
            SUM(i.quantity*i.unit_price) total FROM orders o JOIN users u ON u.login=o.user_login
            JOIN order_items i ON i.order_id=o.id WHERE o.user_login=? GROUP BY o.id ORDER BY o.order_no DESC""",(self.user["login"],)).fetchall()
        else:
            rows=self.store.db.execute("""SELECT o.id,o.order_no,o.order_date,u.surname||' '||u.first_name||' '||u.patronymic client,
            SUM(i.quantity*i.unit_price) total FROM orders o JOIN users u ON u.login=o.user_login
            LEFT JOIN order_items i ON i.order_id=o.id GROUP BY o.id ORDER BY o.order_no DESC""").fetchall()
        for r in rows:
            d=r["order_date"]
            try: d=f"{d[8:10]}.{d[5:7]}.{d[:4]}"
            except: pass
            tree.insert("","end",iid=str(r["id"]),values=(r["order_no"],d,r["client"],money(r["total"] or 0)))
        actions=tk.Frame(self,padx=12,pady=8); actions.pack(fill="x")
        ttk.Button(actions,text="Состав заказа",command=lambda:self.order_detail(tree)).pack(side="left",padx=3)
        if role in ("Менеджер","Администратор"):
            ttk.Button(actions,text="Добавить заказ",command=self.show_new_order).pack(side="left",padx=3)
            ttk.Button(actions,text="Удалить заказ",command=lambda:self.remove_order(tree)).pack(side="left",padx=3)
        if role=="Администратор":
            ttk.Button(actions,text="Изменить дату",command=lambda:self.edit_date(tree)).pack(side="left",padx=3)


    def show_new_order(self):
        win=tk.Toplevel(self); win.title("Добавление заказа"); win.geometry("760x540")
        win.transient(self); win.grab_set()
        clients=self.store.db.execute("""SELECT login,surname||' '||first_name||' '||patronymic fio
            FROM users WHERE role='Авторизованный пользователь' ORDER BY surname,first_name""").fetchall()
        if not clients:
            messagebox.showerror("Нет клиентов","В базе нет авторизованных клиентов.",parent=win); win.destroy(); return
        tk.Label(win,text="Клиент:",font=("Calibri",11,"bold")).pack(anchor="w",padx=12,pady=(12,3))
        client_var=tk.StringVar(value=clients[0]["fio"])
        client_map={r["fio"]:r["login"] for r in clients}
        ttk.Combobox(win,textvariable=client_var,values=list(client_map),state="readonly",width=48).pack(anchor="w",padx=12)
        tk.Label(win,text="Товарная позиция:",font=("Calibri",11,"bold")).pack(anchor="w",padx=12,pady=(12,3))
        stock_rows=self.store.db.execute("""SELECT s.id,m.name,m.producer,s.variant,s.quantity,s.price
            FROM stock s JOIN models m ON m.id=s.model_id ORDER BY m.name,s.variant""").fetchall()
        labels=[f"{r['name']} · {r['producer']} / {r['variant']} — {r['quantity']} шт. — {money(r['price'])}" for r in stock_rows]
        label_to_row={labels[i]:stock_rows[i] for i in range(len(labels))}
        item_var=tk.StringVar(value=labels[0] if labels else "")
        ttk.Combobox(win,textvariable=item_var,values=labels,state="readonly",width=88).pack(anchor="w",padx=12)
        qty_var=tk.StringVar(value="1")
        line=tk.Frame(win); line.pack(anchor="w",padx=12,pady=10)
        tk.Label(line,text="Количество:").pack(side="left")
        ttk.Entry(line,textvariable=qty_var,width=8).pack(side="left",padx=5)
        tree=ttk.Treeview(win,columns=("product","qty","price"),show="headings",height=8)
        for c,t,w in [("product","Позиция",430),("qty","Количество",100),("price","Цена за шт.",130)]:
            tree.heading(c,text=t); tree.column(c,width=w)
        tree.pack(fill="both",expand=True,padx=12,pady=8)
        draft={}
        def add_line():
            row=label_to_row.get(item_var.get())
            if not row: return
            try: q=int(qty_var.get())
            except ValueError:
                messagebox.showerror("Ошибка количества","Введите положительное целое число.",parent=win); return
            if q<=0:
                messagebox.showerror("Ошибка количества","Количество должно быть больше нуля.",parent=win); return
            if q+draft.get(row["id"],0)>row["quantity"]:
                messagebox.showwarning("Недостаточно остатка",f"Доступно: {row['quantity']} шт.",parent=win); return
            draft[row["id"]]=draft.get(row["id"],0)+q
            tree.delete(*tree.get_children())
            for sid,n in draft.items():
                rr=next(x for x in stock_rows if x["id"]==sid)
                tree.insert("","end",iid=str(sid),values=(f"{rr['name']} · {rr['producer']} / {rr['variant']}",n,money(rr["price"])))
        def remove_line():
            for iid in tree.selection(): draft.pop(int(iid),None); tree.delete(iid)
        rowbtn=tk.Frame(win); rowbtn.pack(fill="x",padx=12)
        ttk.Button(rowbtn,text="Добавить позицию",command=add_line).pack(side="left",padx=3)
        ttk.Button(rowbtn,text="Убрать выбранную",command=remove_line).pack(side="left",padx=3)
        def save():
            if not draft:
                messagebox.showwarning("Пустой заказ","Добавьте хотя бы одну позицию.",parent=win); return
            try:
                no=self.store.create_order(client_map[client_var.get()],draft)
                win.destroy(); messagebox.showinfo("Заказ создан",f"Заказ №{no} сохранён.")
                self.show_orders()
            except Exception as e: messagebox.showerror("Ошибка сохранения",str(e),parent=win)
        ttk.Button(win,text="Сохранить заказ",command=save).pack(pady=12)

    def selected_order(self,tree):
        s=tree.selection()
        if not s: messagebox.showwarning("Выбор заказа","Сначала выберите заказ."); return None
        return int(s[0])

    def order_detail(self,tree):
        oid=self.selected_order(tree)
        if oid is None:return
        win=tk.Toplevel(self); win.title("Состав заказа"); win.geometry("850x420")
        tr=ttk.Treeview(win,columns=("name","producer","variant","qty","price","sum"),show="headings")
        for c,t,w in [("name","Модель",170),("producer","Производство",140),("variant","Вариант",100),("qty","Кол-во",70),("price","Цена",120),("sum","Сумма",120)]:
            tr.heading(c,text=t); tr.column(c,width=w)
        tr.pack(fill="both",expand=True,padx=10,pady=10)
        rows=self.store.db.execute("""SELECT i.id,m.name,m.producer,s.variant,i.quantity,i.unit_price
        FROM order_items i JOIN stock s ON s.id=i.stock_id JOIN models m ON m.id=s.model_id WHERE i.order_id=?""",(oid,)).fetchall()
        total=0
        for r in rows:
            sm=r["quantity"]*r["unit_price"]; total+=sm
            tr.insert("","end",iid=str(r["id"]),values=(r["name"],r["producer"],r["variant"],r["quantity"],money(r["unit_price"]),money(sm)))
        tk.Label(win,text=f"Итого: {money(total)}",font=("Calibri",12,"bold")).pack(anchor="e",padx=20)
        if self.user["role"]=="Администратор":
            def del_line():
                sel=tr.selection()
                if not sel:return
                if not messagebox.askyesno("Подтверждение","Удалить выбранную строку? Зарезервированный остаток вернётся на склад.",parent=win):return
                last=len(tr.get_children())==1
                if last and not messagebox.askyesno("Удаление заказа","Это последняя строка. Удалить весь заказ?",parent=win):return
                self.store.delete_item(int(sel[0])); win.destroy(); self.show_orders()
            ttk.Button(win,text="Удалить строку",command=del_line).pack(pady=6)

    def remove_order(self,tree):
        oid=self.selected_order(tree)
        if oid is None:return
        if messagebox.askyesno("Подтверждение удаления","Удалить заказ? Остатки товаров будут восстановлены."):
            try: self.store.delete_order(oid); self.show_orders()
            except Exception as e: messagebox.showerror("Ошибка",str(e))

    def edit_date(self,tree):
        oid=self.selected_order(tree)
        if oid is None:return
        import tkinter.simpledialog as sd
        val=sd.askstring("Изменение даты","Введите дату в формате ГГГГ-ММ-ДД:")
        if val:
            try:
                date.fromisoformat(val); self.store.set_order_date(oid,val); self.show_orders()
            except ValueError: messagebox.showerror("Ошибка даты","Дата должна быть в формате ГГГГ-ММ-ДД.")

if __name__=="__main__":
    # simpledialog module is used by cart quantity editor
    import tkinter.simpledialog
    App().mainloop()
