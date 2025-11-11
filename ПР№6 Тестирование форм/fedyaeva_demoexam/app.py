import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import psycopg2
from psycopg2.extras import RealDictCursor
from PIL import Image, ImageTk
import os
import shutil

DB_CONFIG = {
    'host': '10.115.0.67',
    'port': 5432,
    'dbname': 'FedyaevaO',
    'user': 'user_07',
    'password': 'password7'
}
#чтобы войти под админа Логин: admin пароль: 123
def get_conn():
    return psycopg2.connect(cursor_factory=RealDictCursor, **DB_CONFIG)

def fetch_products():
    q = """
    SELECT p.id, p.name, p.description, p.price, p.sale, p.photo,
           COALESCE(m.name, '—') AS manufacturer,
           COALESCE(w.quantity, 0) AS quantity
    FROM product p
    LEFT JOIN manufacturer m ON p.manufacturerid = m.id
    LEFT JOIN warehouse w ON w.productid = p.id
    ORDER BY p.id;
    """
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(q)
            return cur.fetchall()


def add_product_db(name, desc, manid, price, sale, qty, photo):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO product (name, description, manufacturerid, price, sale, photo)
                VALUES (%s, %s, %s, %s, %s, %s) RETURNING id;
            """, (name, desc, manid, price, sale, photo))
            pid = cur.fetchone()['id']

            # Проверяем, есть ли запись
            cur.execute("SELECT 1 FROM warehouse WHERE productid = %s", (pid,))
            if cur.fetchone():
                cur.execute("UPDATE warehouse SET quantity = %s WHERE productid = %s", (qty, pid))
            else:
                cur.execute("INSERT INTO warehouse (productid, quantity) VALUES (%s, %s)", (pid, qty))
            conn.commit()
            return pid

def update_product_db(pid, name, desc, manid, price, sale, qty, photo):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                UPDATE product SET name=%s, description=%s, manufacturerid=%s, price=%s, sale=%s, photo=%s
                WHERE id=%s;
            """, (name, desc, manid, price, sale, photo, pid))

            cur.execute("SELECT 1 FROM warehouse WHERE productid = %s", (pid,))
            if cur.fetchone():
                cur.execute("UPDATE warehouse SET quantity = %s WHERE productid = %s", (qty, pid))
            else:
                cur.execute("INSERT INTO warehouse (productid, quantity) VALUES (%s, %s)", (pid, qty))
            conn.commit()
def delete_product_db(pid):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM warehouse WHERE productid=%s;", (pid,))
            cur.execute("DELETE FROM product WHERE id=%s;", (pid,))
            conn.commit()


def save_order_db(userid, items):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO orders (userid, statusid)
                VALUES (%s, (SELECT id FROM status WHERE name='new')) RETURNING id;
            """, (userid,))
            oid = cur.fetchone()['id']
            for pid, qty in items.items():
                cur.execute("INSERT INTO order_items (orderid, productid, quantity) VALUES (%s, %s, %s);",
                            (oid, pid, qty))
            conn.commit()
            return oid

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("ООО «Руль» — Автозапчасти")
        self.geometry("1350x800")
        self.user = None
        self.order = {}
        self.create_auth_view()

    def create_auth_view(self):
        for w in self.winfo_children(): w.destroy()
        f = ttk.Frame(self, padding=40);
        f.pack(expand=True)
        ttk.Label(f, text="ООО «Руль»", font=("Arial", 24, "bold")).pack(pady=25)

        ttk.Label(f, text="Email:").pack(anchor='w', padx=120)
        self.ent_email = ttk.Entry(f, width=40, font=("Arial", 11));
        self.ent_email.pack(pady=6)
        ttk.Label(f, text="Пароль:").pack(anchor='w', padx=120)
        self.ent_pass = ttk.Entry(f, width=40, show="*", font=("Arial", 11));
        self.ent_pass.pack(pady=6)

        btns = ttk.Frame(f);
        btns.pack(pady=25)
        ttk.Button(btns, text="Войти", command=self.login).pack(side='left', padx=12)
        ttk.Button(btns, text="Регистрация", command=self.show_register).pack(side='left', padx=12)
        ttk.Button(btns, text="Гость", command=self.guest_mode).pack(side='left', padx=12)

    def login(self):
        email = self.ent_email.get().strip()
        pwd = self.ent_pass.get().strip()
        if not email or not pwd:
            return messagebox.showwarning("Ошибка", "Введите email и пароль")
        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT u.id, u.fio, r.name AS role 
                    FROM users u 
                    JOIN role r ON r.id = u.roleid 
                    WHERE u.email=%s AND u.password=%s
                """, (email, pwd))
                user = cur.fetchone()
        if not user:
            return messagebox.showerror("Ошибка", "Неверный логин или пароль")
        self.user = user
        self.order = {}
        self.show_catalog()

    def show_register(self):
        for w in self.winfo_children(): w.destroy()
        f = ttk.Frame(self, padding=30);
        f.pack(expand=True)
        ttk.Label(f, text="Регистрация", font=("Arial", 18)).pack(pady=15)
        fields = ["ФИО", "Телефон", "Email", "Пароль"]
        self.reg = {}
        for field in fields:
            ttk.Label(f, text=field + ":").pack(anchor='w', padx=100)
            e = ttk.Entry(f, width=40)
            if field == "Пароль": e.config(show="*")
            e.pack(pady=4)
            self.reg[field] = e
        btns = ttk.Frame(f);
        btns.pack(pady=20)
        ttk.Button(btns, text="Создать", command=self.register).pack(side='left', padx=10)
        ttk.Button(btns, text="Назад", command=self.create_auth_view).pack(side='left', padx=10)

    def register(self):
        fio = self.reg['ФИО'].get().strip()
        email = self.reg['Email'].get().strip()
        pwd = self.reg['Пароль'].get().strip()
        if not (fio and email and pwd):
            return messagebox.showerror("Ошибка", "Заполните ФИО, Email, Пароль")
        try:
            with get_conn() as conn:
                with conn.cursor() as cur:
                    cur.execute("""
                        INSERT INTO users (fio, phone, email, password, roleid)
                        VALUES (%s, %s, %s, %s, (SELECT id FROM role WHERE name='user'))
                    """, (fio, self.reg['Телефон'].get().strip(), email, pwd))
                    conn.commit()
            messagebox.showinfo("Готово", "Аккаунт создан!")
            self.create_auth_view()
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))

    def guest_mode(self):
        self.user = {'id': None, 'fio': 'Гость', 'role': 'guest'}
        self.order = {}
        self.show_catalog()

    def load_img(self, filename, size=(150, 150)):
        if not filename: return None
        path = os.path.join("photo", filename)
        if not os.path.exists(path): return None
        try:
            img = Image.open(path).resize(size, Image.Resampling.LANCZOS)
            return ImageTk.PhotoImage(img)
        except Exception as e:
            print("Ошибка загрузки фото:", e)
            return None

    def show_catalog(self):
        for w in self.winfo_children(): w.destroy()


        top = ttk.Frame(self, padding=12);
        top.pack(fill='x')
        ttk.Label(top, text=f"Каталог — {self.user['fio']} ({self.user['role']})", font=("Arial", 14)).pack(side='left')
        ttk.Button(top, text="Выйти", command=self.create_auth_view).pack(side='right', padx=6)


        if self.user['role'] == 'админ':
            add_btn = ttk.Button(top, text="Добавить товар", command=self.add_product_dialog, style="Success.TButton")
            add_btn.pack(side='right', padx=8)
            # Стиль
            s = ttk.Style()
            s.configure("Success.TButton", foreground="green", font=("Arial", 10, "bold"))


        container = ttk.Frame(self);
        container.pack(fill='both', expand=True, padx=15, pady=10)
        canvas = tk.Canvas(container, highlightthickness=0)
        sb = ttk.Scrollbar(container, orient="vertical", command=canvas.yview)
        inner = ttk.Frame(canvas)
        canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        products = fetch_products()
        for prod in products:
            frame = ttk.Frame(inner, relief='ridge', padding=14);
            frame.pack(fill='x', pady=8)


            img = self.load_img(prod['photo'])
            if img:
                lbl = ttk.Label(frame, image=img);
                lbl.image = img;
                lbl.pack(side='left', padx=12)


            info = ttk.Frame(frame);
            info.pack(side='left', fill='both', expand=True)
            ttk.Label(info, text=prod['name'], font=("Arial", 14, "bold")).pack(anchor='w')
            ttk.Label(info, text=f"Производитель: {prod['manufacturer']}").pack(anchor='w')
            ttk.Label(info, text=f"Цена: {prod['price']:.2f}₽ | Скидка: {prod['sale'] or 0}%").pack(anchor='w')
            desc = (prod['description'] or "")[:180] + ("..." if len(prod['description'] or "") > 180 else "")
            ttk.Label(info, text=f"Описание: {desc}").pack(anchor='w')
            ttk.Label(info, text=f"Остаток: {prod['quantity']} шт.", foreground="blue").pack(anchor='w')


            btns = ttk.Frame(frame);
            btns.pack(side='right', padx=12)
            if self.user['role'] in ('user', 'guest', 'админ'):
                ttk.Button(btns, text="+", width=4, command=lambda p=prod: self.add_to_cart(p)).pack(pady=3)

            if self.user['role'] == 'админ':
                ttk.Button(btns, text="Редактировать", command=lambda p=prod: self.edit_product_dialog(p)).pack(pady=2)
                ttk.Button(btns, text="Удалить", style="Danger.TButton",
                           command=lambda pid=prod['id']: self.delete_product(pid)).pack(pady=2)

        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))

        bottom = ttk.Frame(self);
        bottom.pack(fill='x', padx=15, pady=10)
        ttk.Button(bottom, text="Обновить", command=self.show_catalog).pack(side='left')
        self.cart_btn = ttk.Button(bottom, text="Корзина (0)", command=self.open_cart)
        self.update_cart_btn()

        s = ttk.Style()
        s.configure("Danger.TButton", foreground="red")

    def add_to_cart(self, prod):
        pid = prod['id']
        if pid not in self.order:
            self.order[pid] = 0
        if self.order[pid] >= prod['quantity']:
            messagebox.showwarning("Нет", f"Осталось {prod['quantity']} шт.")
            return
        self.order[pid] += 1
        self.update_cart_btn()
        messagebox.showinfo("Добавлено", f"{prod['name']} — {self.order[pid]} шт.")

    def update_cart_btn(self):
        total = sum(self.order.values())
        if total > 0:
            self.cart_btn.config(text=f"Корзина ({total})")
            self.cart_btn.pack(side='right', padx=10)
        else:
            self.cart_btn.pack_forget()

    def open_cart(self):
        if not self.order:
            return messagebox.showinfo("Корзина", "Пуста")
        CartDialog(self, self.order.copy(), self.user['id']).show()

    def add_product_dialog(self):
        if self.user['role'] != 'админ':
            return
        ProductDialog(self, None).show()

    def edit_product_dialog(self, prod):
        if self.user['role'] != 'админ':
            return
        ProductDialog(self, prod).show()

    def delete_product(self, pid):
        if self.user['role'] != 'админ':
            return
        if messagebox.askyesno("Удалить", "Удалить товар?"):
            delete_product_db(pid)
            messagebox.showinfo("Удалено", "Товар удалён")
            self.show_catalog()

class ProductDialog(tk.Toplevel):
    def __init__(self, parent, product):
        super().__init__(parent)
        self.parent = parent
        self.product = product
        self.result = None
        self.title("Добавить товар" if not product else "Редактировать товар")
        self.geometry("650x620")
        self.grab_set()
        self.build()

    def build(self):
        f = ttk.Frame(self, padding=25);
        f.pack(fill='both', expand=True)
        labels = [
            "Название", "Описание", "ID производителя (пусто = без)",
            "Цена", "Скидка (%)", "Остаток"
        ]
        self.entries = []
        for lbl in labels:
            ttk.Label(f, text=lbl + ":", font=("Arial", 10)).pack(anchor='w', pady=(10, 2))
            e = ttk.Entry(f, width=70, font=("Arial", 10))
            e.pack(pady=2)
            self.entries.append(e)


        ttk.Label(f, text="Фото:", font=("Arial", 10)).pack(anchor='w', pady=(15, 2))
        self.photo_var = tk.StringVar(value="Не выбрано")
        ttk.Label(f, textvariable=self.photo_var, foreground="gray").pack(anchor='w')
        ttk.Button(f, text="Выбрать фото", command=self.pick_photo).pack(pady=5)


        if self.product:
            self.entries[0].insert(0, self.product['name'])
            self.entries[1].insert(0, self.product.get('description') or '')
            with get_conn() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT manufacturerid, photo FROM product WHERE id=%s", (self.product['id'],))
                    row = cur.fetchone()
                    if row['manufacturerid']:
                        self.entries[2].insert(0, str(row['manufacturerid']))
                    if row['photo']:
                        self.photo_var.set(row['photo'])
            self.entries[3].insert(0, str(self.product['price']))
            self.entries[4].insert(0, str(self.product['sale'] or ''))
            self.entries[5].insert(0, str(self.product['quantity']))

        btns = ttk.Frame(f);
        btns.pack(pady=25)
        ttk.Button(btns, text="Сохранить", command=self.save).pack(side='left', padx=12)
        ttk.Button(btns, text="Отмена", command=self.destroy).pack(side='left', padx=12)

    def pick_photo(self):
        path = filedialog.askopenfilename(
            title="Выбрать фото",
            filetypes=[("Изображения", "*.png *.jpg *.jpeg *.bmp")]
        )
        if path:
            name = os.path.basename(path)
            os.makedirs("photo", exist_ok=True)
            shutil.copy(path, f"photo/{name}")
            self.photo_var.set(name)

    def save(self):
        try:
            name = self.entries[0].get().strip()
            desc = self.entries[1].get().strip()
            man_text = self.entries[2].get().strip()
            manid = int(man_text) if man_text else None
            price = float(self.entries[3].get().strip())
            sale_text = self.entries[4].get().strip()
            sale = float(sale_text) if sale_text else None
            qty = int(self.entries[5].get().strip())
            photo = self.photo_var.get() if self.photo_var.get() != "Не выбрано" else None

            if not name or price < 0 or qty < 0:
                raise ValueError("Проверьте поля")

            self.result = (name, desc, manid, price, sale, qty, photo)
            self.destroy()
        except Exception as e:
            messagebox.showerror("Ошибка", f"Неверные данные: {e}")

    def show(self):
        self.wait_window(self)
        if self.result:
            if self.product:
                update_product_db(self.product['id'], *self.result)
                messagebox.showinfo("Готово", "Товар обновлён")
            else:
                add_product_db(*self.result)
                messagebox.showinfo("Готово", "Товар добавлен")
            self.parent.show_catalog()


class CartDialog(tk.Toplevel):
    def __init__(self, parent, order, userid):
        super().__init__(parent)
        self.parent = parent
        self.order = order
        self.userid = userid
        self.title("Корзина")
        self.geometry("700x600")
        self.grab_set()
        self.build()

    def build(self):
        f = ttk.Frame(self, padding=15);
        f.pack(fill='both', expand=True)
        ttk.Label(f, text="Корзина", font=("Arial", 16)).pack(pady=10)

        canvas = tk.Canvas(f)
        sb = ttk.Scrollbar(f, orient="vertical", command=canvas.yview)
        inner = ttk.Frame(canvas)
        canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        total = 0
        for pid, qty in self.order.items():
            with get_conn() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT name, price FROM product WHERE id=%s", (pid,))
                    p = cur.fetchone()
            if p:
                price = p['price'] * qty
                total += price
                row = ttk.Frame(inner, padding=8);
                row.pack(fill='x', pady=2)
                ttk.Label(row, text=f"{p['name']} × {qty} = {price:.2f}₽").pack(side='left')
                ttk.Button(row, text="−", command=lambda p=pid: self.change(p, -1)).pack(side='right', padx=2)
                ttk.Button(row, text="+", command=lambda p=pid: self.change(p, 1)).pack(side='right')

        ttk.Label(f, text=f"Итого: {total:.2f}₽", font=("Arial", 13, "bold")).pack(pady=12)
        btns = ttk.Frame(f);
        btns.pack(pady=10)
        ttk.Button(btns, text="Оформить", command=self.checkout).pack(side='left', padx=10)
        ttk.Button(btns, text="Закрыть", command=self.destroy).pack(side='left', padx=10)

        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))

    def change(self, pid, delta):
        self.order[pid] += delta
        if self.order[pid] <= 0:
            self.order.pop(pid)
        self.destroy()
        CartDialog(self.parent, self.order, self.userid).show()

    def checkout(self):
        if not self.order: return
        try:
            oid = save_order_db(self.userid, self.order)
            messagebox.showinfo("Заказ", f"Заказ #{oid} оформлен!")
            self.order.clear()
            self.destroy()
            self.parent.show_catalog()
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))


if __name__ == "__main__":
    os.makedirs("photo", exist_ok=True)
    app = App()
    app.mainloop()