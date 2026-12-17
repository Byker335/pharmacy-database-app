import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from datetime import date, timedelta

from models import SessionLocal, Preparat, SeriyaPreparata, Ostatok, Sotrudnik
import services

class PharmacyApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("ИС «Аптечная сеть» — Курсовой проект")
        self.geometry("1120x680")
        self.current_user = None
        self.current_page = 1
        self.page_size = 20

        self.scheduler_thread = threading.Thread(target=self._backup_scheduler, daemon=True)
        self.scheduler_thread.start()

        self.show_login_screen()

    def _backup_scheduler(self):
        while True:
            time.sleep(86400)
            services.create_database_backup("По расписанию (автоматически)")

    def clear_window(self):
        for widget in self.winfo_children():
            widget.destroy()

    def show_login_screen(self):
        self.clear_window()
        self.current_user = None

        frame = ttk.Frame(self, padding=30)
        frame.place(relx=0.5, rely=0.5, anchor="center")

        ttk.Label(frame, text="Вход в систему «Аптечная сеть»", font=("Segoe UI", 14, "bold")).grid(row=0, column=0, columnspan=2, pady=15)

        ttk.Label(frame, text="Логин:").grid(row=1, column=0, sticky="e", padx=5, pady=5)
        self.login_entry = ttk.Entry(frame, width=28)
        self.login_entry.grid(row=1, column=1, pady=5)
        self.login_entry.insert(0, "admin")

        ttk.Label(frame, text="Пароль:").grid(row=2, column=0, sticky="e", padx=5, pady=5)
        self.pass_entry = ttk.Entry(frame, width=28, show="*")
        self.pass_entry.grid(row=2, column=1, pady=5)
        self.pass_entry.insert(0, "admin123")

        ttk.Button(frame, text="Войти", command=self.handle_login, width=20).grid(row=3, column=0, columnspan=2, pady=15)
        ttk.Label(frame, text="Демо-доступ: admin/admin123 | manager1/manager123 | pharma1/pharma123", foreground="gray").grid(row=4, column=0, columnspan=2)

    def handle_login(self):
        user_data, msg = services.authenticate_user(self.login_entry.get().strip(), self.pass_entry.get())
        if not user_data:
            messagebox.showerror("Ошибка входа", msg)
            return
        self.current_user = user_data
        self.show_main_workspace()

    def show_main_workspace(self):
        self.clear_window()
        role = self.current_user["role"]

        top_bar = ttk.Frame(self, padding=10)
        top_bar.pack(fill="x")
        ttk.Label(
            top_bar,
            text=f"Пользователь: {self.current_user['fio']} | Роль: {role.upper()} | Аптека ID: {self.current_user['apteka_id']}",
            font=("Segoe UI", 10, "bold")
        ).pack(side="left")

        ttk.Button(top_bar, text="Выйти", command=self.show_login_screen).pack(side="right", padx=5)
        ttk.Button(top_bar, text="Сменить пароль", command=self.open_change_password_dialog).pack(side="right", padx=5)

        notebook = ttk.Notebook(self)
        notebook.pack(fill="both", expand=True, padx=10, pady=5)

        if role in ("admin", "pharmacist"):
            tab_sales = ttk.Frame(notebook, padding=10)
            notebook.add(tab_sales, text="Касса (Оформление чека)")
            self.build_sales_tab(tab_sales)

        tab_catalog = ttk.Frame(notebook, padding=10)
        notebook.add(tab_catalog, text="Каталог препаратов и Поиск")
        self.build_catalog_tab(tab_catalog)

        if role in ("admin", "manager"):
            tab_supply = ttk.Frame(notebook, padding=10)
            notebook.add(tab_supply, text="Поставки, Импорт и Перемещения")
            self.build_supply_tab(tab_supply)

            tab_reports = ttk.Frame(notebook, padding=10)
            notebook.add(tab_reports, text="Отчёты и Выгрузка")
            self.build_reports_tab(tab_reports)

        if role == "admin":
            tab_admin = ttk.Frame(notebook, padding=10)
            notebook.add(tab_admin, text="Администрирование и Бэкапы")
            self.build_admin_tab(tab_admin)

    def open_change_password_dialog(self):
        win = tk.Toplevel(self)
        win.title("Смена пароля")
        win.geometry("340x180")
        ttk.Label(win, text="Старый пароль:").pack(pady=4)
        e_old = ttk.Entry(win, show="*", width=25)
        e_old.pack()
        ttk.Label(win, text="Новый пароль:").pack(pady=4)
        e_new = ttk.Entry(win, show="*", width=25)
        e_new.pack()

        def submit():
            ok, msg = services.change_user_password(self.current_user["id"], e_old.get(), e_new.get())
            if ok:
                messagebox.showinfo("Успех", msg)
                win.destroy()
            else:
                messagebox.showerror("Ошибка", msg)

        ttk.Button(win, text="Сохранить", command=submit).pack(pady=12)

    def build_sales_tab(self, parent):
        self.cart_items = []

        top = ttk.Frame(parent)
        top.pack(fill="x", pady=5)
        ttk.Label(top, text="Доступные серии в аптеке:").pack(side="left")
        ttk.Button(top, text="Обновить остатки", command=self.refresh_stock_combo).pack(side="left", padx=10)

        form = ttk.Frame(parent)
        form.pack(fill="x", pady=5)
        self.stock_combo = ttk.Combobox(form, width=65, state="readonly")
        self.stock_combo.pack(side="left", padx=5)
        ttk.Label(form, text="Кол-во:").pack(side="left")
        self.sale_qty_entry = ttk.Entry(form, width=6)
        self.sale_qty_entry.insert(0, "1")
        self.sale_qty_entry.pack(side="left", padx=5)
        ttk.Button(form, text="Добавить в чек", command=self.add_to_cart).pack(side="left", padx=5)
        ttk.Button(form, text="Подобрать аналоги (МНН)", command=self.show_analogs_popup).pack(side="left", padx=5)

        rx_frame = ttk.LabelFrame(parent, text="Данные рецепта (обязательно для рецептурных препаратов)", padding=8)
        rx_frame.pack(fill="x", pady=5)
        ttk.Label(rx_frame, text="№ рецепта:").grid(row=0, column=0, padx=4)
        self.rx_num = ttk.Entry(rx_frame, width=18)
        self.rx_num.grid(row=0, column=1, padx=4)
        ttk.Label(rx_frame, text="Врач:").grid(row=0, column=2, padx=4)
        self.rx_doc = ttk.Entry(rx_frame, width=22)
        self.rx_doc.grid(row=0, column=3, padx=4)
        ttk.Label(rx_frame, text="Пациент:").grid(row=0, column=4, padx=4)
        self.rx_pat = ttk.Entry(rx_frame, width=22)
        self.rx_pat.grid(row=0, column=5, padx=4)

        cols = ("seriya_id", "name", "qty", "price", "sum")
        self.cart_tree = ttk.Treeview(parent, columns=cols, show="headings", height=10)
        for c, h in zip(cols, ["ID серии", "Препарат / Серия", "Кол-во", "Цена", "Сумма"]):
            self.cart_tree.heading(c, text=h)
        self.cart_tree.pack(fill="both", expand=True, pady=5)

        bottom = ttk.Frame(parent)
        bottom.pack(fill="x", pady=5)
        ttk.Button(bottom, text="Очистить чек", command=self.clear_cart).pack(side="left")
        ttk.Button(bottom, text="Пробить чек (Транзакция)", command=self.checkout_cart).pack(side="right")

        self.refresh_stock_combo()

    def refresh_stock_combo(self):
        self.stock_map = {}
        with SessionLocal() as db:
            rows = (
                db.query(Ostatok, SeriyaPreparata, Preparat)
                .join(SeriyaPreparata, Ostatok.seriya_id == SeriyaPreparata.id)
                .join(Preparat, SeriyaPreparata.preparat_id == Preparat.id)
                .filter(Ostatok.apteka_id == self.current_user["apteka_id"], Ostatok.quantity > 0)
                .limit(200)
                .all()
            )
            labels = []
            for ost, ser, prep in rows:
                rx_tag = "[РЕЦЕПТ]" if prep.is_prescription else "[Б/Р]"
                lbl = f"ID:{ser.id} | {prep.trade_name} ({ser.series_number}) {rx_tag} | Годен до {ser.expiration_date} | Ост: {ost.quantity} | {ser.sale_price} р."
                labels.append(lbl)
                self.stock_map[lbl] = (ser.id, f"{prep.trade_name} ({ser.series_number})", float(ser.sale_price), prep.id)
            self.stock_combo["values"] = labels
            if labels:
                self.stock_combo.current(0)

    def add_to_cart(self):
        lbl = self.stock_combo.get()
        if not lbl:
            return
        try:
            qty = int(self.sale_qty_entry.get())
            if qty <= 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("Ошибка", "Введите корректное положительное количество.")
            return
        ser_id, name, price, _ = self.stock_map[lbl]
        self.cart_items.append((ser_id, name, qty, price))
        self.cart_tree.insert("", "end", values=(ser_id, name, qty, price, round(qty * price, 2)))

    def clear_cart(self):
        self.cart_items.clear()
        for row in self.cart_tree.get_children():
            self.cart_tree.delete(row)

    def checkout_cart(self):
        items = [(x[0], x[2]) for x in self.cart_items]
        rx_data = None
        if self.rx_num.get().strip():
            rx_data = {
                "number": self.rx_num.get().strip(),
                "issue_date": date.today(),
                "doctor": self.rx_doc.get().strip() or "Дежурный врач",
                "patient": self.rx_pat.get().strip() or "Пациент"
            }
        ok, msg = services.create_sale_chek(self.current_user["apteka_id"], self.current_user["id"], items, rx_data)
        if ok:
            messagebox.showinfo("Чек проведён", msg)
            self.clear_cart()
            self.refresh_stock_combo()
        else:
            messagebox.showerror("Ошибка проведения чека", msg)

    def show_analogs_popup(self):
        lbl = self.stock_combo.get()
        if not lbl:
            return
        prep_id = self.stock_map[lbl][3]
        analogs = services.get_analogs_from_db(prep_id, self.current_user["apteka_id"])
        text_lines = [f"{r[1]} ({r[2]}, {r[3]}) — Серия {r[4]}, Цена: {r[6]} руб., Остаток: {r[7]}" for r in analogs]
        messagebox.showinfo("Аналоги по МНН в наличии", "\n".join(text_lines) if text_lines else "Аналогов в наличии нет.")

    def build_catalog_tab(self, parent):
        bar = ttk.Frame(parent)
        bar.pack(fill="x", pady=5)

        ttk.Label(bar, text="Поиск (морфология РФ):").pack(side="left")
        self.search_entry = ttk.Entry(bar, width=30)
        self.search_entry.pack(side="left", padx=5)

        self.rx_var = tk.StringVar(value="all")
        ttk.Combobox(bar, textvariable=self.rx_var, values=["all", "rx", "otc"], width=10, state="readonly").pack(side="left", padx=5)

        ttk.Button(bar, text="Найти", command=self.reset_and_load_catalog).pack(side="left", padx=5)
        ttk.Button(bar, text="Сравнить GIN vs LIKE (Зад. 9)", command=self.run_fts_benchmark).pack(side="right", padx=5)

        cols = ("id", "name", "mnn", "forma", "maker", "dosage", "rx")
        self.cat_tree = ttk.Treeview(parent, columns=cols, show="headings", height=15)
        for c, h in zip(cols, ["ID", "Торговое название", "МНН", "Форма", "Производитель", "Дозировка", "Рецепт"]):
            self.cat_tree.heading(c, text=h)
        self.cat_tree.pack(fill="both", expand=True, pady=5)

        pag = ttk.Frame(parent)
        pag.pack(fill="x")
        ttk.Button(pag, text="< Назад", command=self.prev_page).pack(side="left")
        self.page_label = ttk.Label(pag, text="Страница 1")
        self.page_label.pack(side="left", padx=10)
        ttk.Button(pag, text="Вперёд >", command=self.next_page).pack(side="left")

        self.load_catalog()

    def reset_and_load_catalog(self):
        self.current_page = 1
        self.load_catalog()

    def load_catalog(self):
        for r in self.cat_tree.get_children():
            self.cat_tree.delete(r)
        items, total = services.get_preparaty_paginated(
            self.search_entry.get(), self.rx_var.get(), self.current_page, self.page_size
        )
        for p in items:
            self.cat_tree.insert("", "end", values=(
                p.id, p.trade_name, p.mnn.name, p.forma.name, p.proizvoditel.name,
                p.dosage, "Да" if p.is_prescription else "Нет"
            ))
        max_page = max(1, (total + self.page_size - 1) // self.page_size)
        self.page_label.config(text=f"Страница {self.current_page} из {max_page} (Всего записей: {total})")

    def prev_page(self):
        if self.current_page > 1:
            self.current_page -= 1
            self.load_catalog()

    def next_page(self):
        self.current_page += 1
        self.load_catalog()

    def run_fts_benchmark(self):
        word = self.search_entry.get().strip() or "таблетки"
        res = services.benchmark_search(word)
        msg = (
            f"Запрос: «{res['query']}»\n\n"
            f"1. Полнотекстовый поиск (tsvector + GIN): найдено {res['fts_count']}, время = {res['fts_ms']} мс\n"
            f"2. Поиск по шаблону (ILIKE): найдено {res['like_count']}, время = {res['like_ms']} мс"
        )
        messagebox.showinfo("Сравнение GIN vs LIKE", msg)

    def build_supply_tab(self, parent):
        imp_box = ttk.LabelFrame(parent, text="Импорт приходной накладной из CSV / XLSX (Вариативное задание 4)", padding=10)
        imp_box.pack(fill="x", pady=10)

        ttk.Label(imp_box, text="Номер документа:").grid(row=0, column=0, padx=5)
        self.imp_doc = ttk.Entry(imp_box, width=20)
        self.imp_doc.insert(0, f"ИМП-{date.today():%Y%m%d}-01")
        self.imp_doc.grid(row=0, column=1, padx=5)

        ttk.Button(imp_box, text="Выбрать файл (.csv / .xlsx) и загрузить", command=self.handle_import).grid(row=0, column=2, padx=10)

        self.imp_log = tk.Text(imp_box, height=8, width=110)
        self.imp_log.grid(row=1, column=0, columnspan=3, pady=8)

        mov_box = ttk.LabelFrame(parent, text="Перемещение товара между аптеками (Процедура sp_move_stock)", padding=10)
        mov_box.pack(fill="x", pady=10)

        ttk.Label(mov_box, text="ID аптеки-отправителя:").grid(row=0, column=0, padx=4)
        self.mov_from = ttk.Entry(mov_box, width=6)
        self.mov_from.insert(0, "1")
        self.mov_from.grid(row=0, column=1, padx=4)

        ttk.Label(mov_box, text="ID аптеки-получателя:").grid(row=0, column=2, padx=4)
        self.mov_to = ttk.Entry(mov_box, width=6)
        self.mov_to.insert(0, "2")
        self.mov_to.grid(row=0, column=3, padx=4)

        ttk.Label(mov_box, text="ID серии:").grid(row=0, column=4, padx=4)
        self.mov_ser = ttk.Entry(mov_box, width=8)
        self.mov_ser.insert(0, "1")
        self.mov_ser.grid(row=0, column=5, padx=4)

        ttk.Label(mov_box, text="Количество:").grid(row=0, column=6, padx=4)
        self.mov_qty = ttk.Entry(mov_box, width=8)
        self.mov_qty.insert(0, "5")
        self.mov_qty.grid(row=0, column=7, padx=4)

        ttk.Button(mov_box, text="Выполнить перемещение", command=self.handle_move).grid(row=0, column=8, padx=10)

    def handle_import(self):
        path = filedialog.askopenfilename(filetypes=[("Таблицы", "*.csv *.xlsx")])
        if not path:
            return
        ok, msg, rejected = services.import_supply_from_file(
            path, postavshchik_id=1, apteka_id=self.current_user["apteka_id"], doc_number=self.imp_doc.get().strip()
        )
        self.imp_log.delete("1.0", tk.END)
        self.imp_log.insert(tk.END, f"Результат: {msg}\n")
        if rejected:
            self.imp_log.insert(tk.END, "Протокол отклонённых записей:\n")
            for line_num, name, reason in rejected:
                self.imp_log.insert(tk.END, f"  Строка {line_num} ({name}): {reason}\n")

    def handle_move(self):
        try:
            f_id = int(self.mov_from.get())
            t_id = int(self.mov_to.get())
            s_id = int(self.mov_ser.get())
            qty = int(self.mov_qty.get())
        except ValueError:
            messagebox.showerror("Ошибка", "Все поля должны быть целыми числами.")
            return
        ok, msg = services.move_stock_procedure(f_id, t_id, s_id, qty)
        if ok:
            messagebox.showinfo("Успех", msg)
        else:
            messagebox.showerror("Ошибка", msg)

    def build_reports_tab(self, parent):
        ctrl = ttk.Frame(parent)
        ctrl.pack(fill="x", pady=5)

        self.rep_choices = {
            "1. Препараты с истекающим сроком годности": "expiring",
            "2. Выручка и валовая прибыль по аптекам за период": "revenue_by_pharmacy",
            "3. Рейтинг наиболее продаваемых препаратов": "top_drugs",
            "4. Отпуск рецептурных препаратов за период": "rx_sales",
            "5. Объём закупок по поставщикам": "supplier_volume"
        }
        self.rep_combo = ttk.Combobox(ctrl, values=list(self.rep_choices.keys()), width=48, state="readonly")
        self.rep_combo.current(0)
        self.rep_combo.pack(side="left", padx=5)

        ttk.Label(ctrl, text="Дата с:").pack(side="left")
        self.rep_d1 = ttk.Entry(ctrl, width=11)
        self.rep_d1.insert(0, str(date.today() - timedelta(days=90)))
        self.rep_d1.pack(side="left", padx=3)

        ttk.Label(ctrl, text="по:").pack(side="left")
        self.rep_d2 = ttk.Entry(ctrl, width=11)
        self.rep_d2.insert(0, str(date.today()))
        self.rep_d2.pack(side="left", padx=3)

        ttk.Label(ctrl, text="Дней/Порог:").pack(side="left")
        self.rep_num = ttk.Entry(ctrl, width=6)
        self.rep_num.insert(0, "60")
        self.rep_num.pack(side="left", padx=3)

        ttk.Button(ctrl, text="Сформировать", command=self.generate_report).pack(side="left", padx=6)
        ttk.Button(ctrl, text="Выгрузить в XLSX + JSON", command=self.export_current_report).pack(side="right", padx=5)

        self.rep_tree = ttk.Treeview(parent, show="headings", height=16)
        self.rep_tree.pack(fill="both", expand=True, pady=5)
        self.last_report = None

    def generate_report(self):
        code = self.rep_choices[self.rep_combo.get()]
        params = {
            "date_from": self.rep_d1.get().strip(),
            "date_to": self.rep_d2.get().strip(),
            "days": self.rep_num.get().strip(),
            "min_qty": self.rep_num.get().strip()
        }
        title, cols, rows = services.run_report(code, params)
        self.last_report = (title, cols, rows, params)

        self.rep_tree.delete(*self.rep_tree.get_children())
        self.rep_tree["columns"] = cols
        for c in cols:
            self.rep_tree.heading(c, text=c)
            self.rep_tree.column(c, width=150)
        for r in rows:
            self.rep_tree.insert("", "end", values=[str(x) for x in r])

    def export_current_report(self):
        if not self.last_report:
            messagebox.showwarning("Внимание", "Сначала сформируйте отчёт.")
            return
        title, cols, rows, params = self.last_report
        xlsx_p, json_p = services.export_report_files(title, cols, rows, params, self.current_user["fio"])
        messagebox.showinfo("Выгрузка завершена", f"Файлы сохранены:\n1) {xlsx_p}\n2) {json_p}")

    def build_admin_tab(self, parent):
        user_box = ttk.LabelFrame(parent, text="Управление сотрудниками", padding=10)
        user_box.pack(fill="both", expand=True, pady=5)

        cols = ("id", "fio", "login", "role", "apteka_id", "blocked")
        self.users_tree = ttk.Treeview(user_box, columns=cols, show="headings", height=8)
        for c, h in zip(cols, ["ID", "ФИО", "Логин", "Роль", "Аптека ID", "Заблокирован"]):
            self.users_tree.heading(c, text=h)
        self.users_tree.pack(fill="x", pady=5)

        btn_row = ttk.Frame(user_box)
        btn_row.pack(fill="x")
        ttk.Button(btn_row, text="Заблокировать / Разблокировать выбранного", command=self.toggle_selected_user).pack(side="left")
        ttk.Button(btn_row, text="Обновить список", command=self.load_users_list).pack(side="left", padx=10)

        bkp_box = ttk.LabelFrame(parent, text="Резервное копирование базы данных (pg_dump + ротация 7 дней)", padding=10)
        bkp_box.pack(fill="x", pady=10)

        ttk.Button(bkp_box, text="Создать резервную копию сейчас", command=self.run_manual_backup).pack(anchor="w")
        self.bkp_status = ttk.Label(bkp_box, text="Журнал операций резервного копирования ведётся в backups/backup.log")
        self.bkp_status.pack(anchor="w", pady=5)

        self.load_users_list()

    def load_users_list(self):
        self.users_tree.delete(*self.users_tree.get_children())
        with SessionLocal() as db:
            for u in db.query(Sotrudnik).order_by(Sotrudnik.id).all():
                self.users_tree.insert("", "end", values=(u.id, u.fio, u.login, u.role, u.apteka_id, "Да" if u.is_blocked else "Нет"))

    def toggle_selected_user(self):
        sel = self.users_tree.selection()
        if not sel:
            return
        uid = self.users_tree.item(sel[0])["values"][0]
        ok, msg = services.toggle_user_block(uid)
        messagebox.showinfo("Статус", msg)
        self.load_users_list()

    def run_manual_backup(self):
        ok, msg = services.create_database_backup(f"Вручную ({self.current_user['login']})")
        self.bkp_status.config(text=msg)
        if ok:
            messagebox.showinfo("Резервное копирование", msg)
        else:
            messagebox.showerror("Ошибка бэкапа", msg)

if __name__ == "__main__":
    app = PharmacyApp()
    app.mainloop()
