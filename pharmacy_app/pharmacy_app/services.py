import csv
import json
import os
import subprocess
import time
from datetime import datetime, date, timedelta
import bcrypt
import openpyxl
import paramiko
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import joinedload

import config
from models import (
    SessionLocal, Sotrudnik, Preparat, SeriyaPreparata,
    Chek, PozitsiyaCheka, Retsept, Postavka, StrokaPostavki
)

BACKUP_DIR = os.path.join(os.path.dirname(__file__), "backups")
EXPORT_DIR = os.path.join(os.path.dirname(__file__), "exports")
os.makedirs(BACKUP_DIR, exist_ok=True)
os.makedirs(EXPORT_DIR, exist_ok=True)

def authenticate_user(login: str, password: str):
    with SessionLocal() as db:
        user = db.query(Sotrudnik).filter(Sotrudnik.login == login).first()
        if not user:
            return None, "Пользователь с таким логином не найден."
        if user.is_blocked:
            return None, "Учётная запись заблокирована администратором."
        if not bcrypt.checkpw(password.encode("utf-8"), user.password_hash.encode("utf-8")):
            return None, "Неверный пароль."
        return {
            "id": user.id,
            "fio": user.fio,
            "login": user.login,
            "role": user.role,
            "apteka_id": user.apteka_id,
            "position": user.position
        }, "Успешный вход"

def change_user_password(user_id: int, old_password: str, new_password: str):
    if len(new_password) < 6:
        return False, "Новый пароль должен содержать не менее 6 символов."
    with SessionLocal() as db:
        user = db.query(Sotrudnik).filter(Sotrudnik.id == user_id).first()
        if not bcrypt.checkpw(old_password.encode("utf-8"), user.password_hash.encode("utf-8")):
            return False, "Текущий пароль введён неверно."
        new_hash = bcrypt.hashpw(new_password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
        user.password_hash = new_hash
        db.commit()
        return True, "Пароль успешно изменён."

def toggle_user_block(target_user_id: int):
    with SessionLocal() as db:
        user = db.query(Sotrudnik).filter(Sotrudnik.id == target_user_id).first()
        if not user:
            return False, "Сотрудник не найден."
        user.is_blocked = not user.is_blocked
        db.commit()
        status = "заблокирован" if user.is_blocked else "разблокирован"
        return True, f"Пользователь {user.login} {status}."

def get_preparaty_paginated(search_query: str = "", rx_filter: str = "all", page: int = 1, page_size: int = 20):
    with SessionLocal() as db:
        query = db.query(Preparat).options(
            joinedload(Preparat.mnn),
            joinedload(Preparat.forma),
            joinedload(Preparat.proizvoditel)
        )
        if rx_filter == "rx":
            query = query.filter(Preparat.is_prescription.is_(True))
        elif rx_filter == "otc":
            query = query.filter(Preparat.is_prescription.is_(False))

        if search_query.strip():
            query = query.filter(
                text("preparat.search_vector @@ plainto_tsquery('russian', :q)")
            ).params(q=search_query.strip())

        total = query.count()
        items = query.order_by(Preparat.trade_name.asc()).offset((page - 1) * page_size).limit(page_size).all()
        return items, total

def benchmark_search(search_word: str):
    with SessionLocal() as db:
        t0 = time.perf_counter()
        fts_res = db.execute(
            text("SELECT id, trade_name FROM preparat WHERE search_vector @@ plainto_tsquery('russian', :q)"),
            {"q": search_word}
        ).fetchall()
        fts_time_ms = (time.perf_counter() - t0) * 1000

        t1 = time.perf_counter()
        like_res = db.execute(
            text("SELECT id, trade_name FROM preparat WHERE trade_name ILIKE :pattern"),
            {"pattern": f"%{search_word}%"}
        ).fetchall()
        like_time_ms = (time.perf_counter() - t1) * 1000

        return {
            "query": search_word,
            "fts_count": len(fts_res),
            "fts_ms": round(fts_time_ms, 3),
            "like_count": len(like_res),
            "like_ms": round(like_time_ms, 3)
        }

def create_sale_chek(apteka_id: int, sotrudnik_id: int, items: list, recipe_data: dict = None):
    if not items:
        return False, "Чек не может быть пустым."

    with SessionLocal() as db:
        try:
            retsept_id = None
            if recipe_data and recipe_data.get("number"):
                retsept = Retsept(
                    recipe_number=recipe_data["number"],
                    issue_date=recipe_data["issue_date"],
                    doctor_name=recipe_data["doctor"],
                    patient_name=recipe_data["patient"]
                )
                db.add(retsept)
                db.flush()
                retsept_id = retsept.id

            chek = Chek(apteka_id=apteka_id, sotrudnik_id=sotrudnik_id, retsept_id=retsept_id)
            db.add(chek)
            db.flush()

            for seriya_id, qty in items:
                pos = PozitsiyaCheka(chek_id=chek.id, seriya_id=seriya_id, quantity=qty)
                db.add(pos)

            db.commit()
            db.refresh(chek)
            return True, f"Чек №{chek.id} оформлен. Итоговая сумма: {chek.total_sum} руб."
        except SQLAlchemyError as e:
            db.rollback()
            msg = str(e.orig).split("\n")[0]
            return False, f"Отказ СУБД: {msg}"

def move_stock_procedure(from_apteka_id: int, to_apteka_id: int, seriya_id: int, qty: int):
    with SessionLocal() as db:
        try:
            db.execute(
                text("CALL sp_move_stock(:f_id, :t_id, :s_id, :q)"),
                {"f_id": from_apteka_id, "t_id": to_apteka_id, "s_id": seriya_id, "q": qty}
            )
            db.commit()
            return True, "Перемещение успешно выполнено."
        except SQLAlchemyError as e:
            db.rollback()
            msg = str(e.orig).split("\n")[0]
            return False, f"Ошибка перемещения: {msg}"

def get_analogs_from_db(preparat_id: int, apteka_id: int):
    with SessionLocal() as db:
        rows = db.execute(
            text("SELECT * FROM fn_find_analogs(:p_id, :a_id)"),
            {"p_id": preparat_id, "a_id": apteka_id}
        ).fetchall()
        return rows

def import_supply_from_file(filepath: str, postavshchik_id: int, apteka_id: int, doc_number: str):
    rows = []
    ext = os.path.splitext(filepath)[1].lower()
    if ext == ".csv":
        with open(filepath, "r", encoding="utf-8-sig") as f:
            reader = csv.reader(f, delimiter=";")
            next(reader, None)
            rows = list(reader)
    elif ext == ".xlsx":
        wb = openpyxl.load_workbook(filepath, read_only=True)
        ws = wb.active
        for idx, r in enumerate(ws.iter_rows(values_only=True)):
            if idx == 0:
                continue
            rows.append(list(r))
    else:
        return False, "Поддерживаются только файлы .csv и .xlsx", []

    rejected = []
    valid_items = []

    with SessionLocal() as db:
        for line_num, r in enumerate(rows, start=2):
            if len(r) < 6 or not r[0]:
                rejected.append((line_num, str(r), "Неполная строка данных"))
                continue

            trade_name = str(r[0]).strip()
            series_num = str(r[1]).strip()
            exp_raw = r[2]
            try:
                exp_date = exp_raw.date() if isinstance(exp_raw, datetime) else datetime.strptime(str(exp_raw).strip(), "%Y-%m-%d").date()
                p_price = float(r[3])
                s_price = float(r[4])
                qty = int(r[5])
            except Exception:
                rejected.append((line_num, trade_name, "Ошибка формата даты или числовых полей"))
                continue

            if qty <= 0 or p_price <= 0 or s_price < p_price:
                rejected.append((line_num, trade_name, "Некорректная цена или количество <= 0"))
                continue

            prep = db.query(Preparat).filter(Preparat.trade_name == trade_name).first()
            if not prep:
                rejected.append((line_num, trade_name, "Препарат не найден в справочнике"))
                continue

            valid_items.append((prep.id, series_num, exp_date, p_price, s_price, qty))

        if not valid_items:
            return False, "Ни одна строка не прошла проверку.", rejected

        try:
            postavka = Postavka(
                postavshchik_id=postavshchik_id,
                apteka_id=apteka_id,
                delivery_date=date.today(),
                document_number=doc_number
            )
            db.add(postavka)
            db.flush()

            for prep_id, s_num, exp_d, p_pr, s_pr, qty in valid_items:
                seriya = db.query(SeriyaPreparata).filter_by(preparat_id=prep_id, series_number=s_num).first()
                if not seriya:
                    seriya = SeriyaPreparata(
                        preparat_id=prep_id,
                        series_number=s_num,
                        expiration_date=exp_d,
                        purchase_price=p_pr,
                        sale_price=s_pr
                    )
                    db.add(seriya)
                    db.flush()

                db.add(StrokaPostavki(postavka_id=postavka.id, seriya_id=seriya.id, quantity=qty))

            db.commit()
            return True, f"Импортировано позиций: {len(valid_items)}. Отклонено: {len(rejected)}.", rejected
        except SQLAlchemyError as e:
            db.rollback()
            return False, f"Ошибка транзакции импорта: {e.orig}", rejected

def run_report(report_code: str, params: dict):
    with SessionLocal() as db:
        if report_code == "expiring":
            days = int(params.get("days", 60))
            sql = text(
                "SELECT a.name AS apteka, p.trade_name, sp.series_number, "
                "sp.expiration_date, o.quantity, (sp.expiration_date - CURRENT_DATE) AS days_left "
                "FROM ostatok o "
                "JOIN apteka a ON a.id = o.apteka_id "
                "JOIN seriya_preparata sp ON sp.id = o.seriya_id "
                "JOIN preparat p ON p.id = sp.preparat_id "
                "WHERE o.quantity > 0 AND sp.expiration_date <= CURRENT_DATE + (:days * INTERVAL '1 day') "
                "ORDER BY sp.expiration_date ASC"
            )
            res = db.execute(sql, {"days": days})
            return "Препараты с истекающим сроком годности", list(res.keys()), res.fetchall()

        elif report_code == "revenue_by_pharmacy":
            d_from = params.get("date_from", str(date.today() - timedelta(days=30)))
            d_to = params.get("date_to", str(date.today()))
            sql = text(
                "SELECT a.name AS apteka, COUNT(DISTINCT c.id) AS chek_count, "
                "SUM(pc.quantity) AS units_sold, "
                "SUM(pc.item_sum) AS total_revenue, "
                "SUM(pc.item_sum - pc.quantity * sp.purchase_price) AS gross_profit "
                "FROM chek c "
                "JOIN apteka a ON a.id = c.apteka_id "
                "JOIN pozitsiya_cheka pc ON pc.chek_id = c.id "
                "JOIN seriya_preparata sp ON sp.id = pc.seriya_id "
                "WHERE c.created_at::DATE BETWEEN :d1 AND :d2 "
                "GROUP BY a.id, a.name "
                "HAVING SUM(pc.item_sum) > 0 "
                "ORDER BY total_revenue DESC"
            )
            res = db.execute(sql, {"d1": d_from, "d2": d_to})
            return "Выручка и валовая прибыль по аптекам за период", list(res.keys()), res.fetchall()

        elif report_code == "top_drugs":
            min_qty = int(params.get("min_qty", 5))
            sql = text(
                "SELECT p.trade_name, m.name AS mnn, pr.name AS manufacturer, "
                "SUM(pc.quantity) AS sold_qty, SUM(pc.item_sum) AS revenue "
                "FROM pozitsiya_cheka pc "
                "JOIN seriya_preparata sp ON sp.id = pc.seriya_id "
                "JOIN preparat p ON p.id = sp.preparat_id "
                "JOIN mnn m ON m.id = p.mnn_id "
                "JOIN proizvoditel pr ON pr.id = p.proizvoditel_id "
                "GROUP BY p.id, p.trade_name, m.name, pr.name "
                "HAVING SUM(pc.quantity) >= :min_qty "
                "ORDER BY sold_qty DESC "
                "LIMIT 25"
            )
            res = db.execute(sql, {"min_qty": min_qty})
            return "Рейтинг наиболее продаваемых препаратов", list(res.keys()), res.fetchall()

        elif report_code == "rx_sales":
            d_from = params.get("date_from", str(date.today() - timedelta(days=90)))
            d_to = params.get("date_to", str(date.today()))
            sql = text(
                "SELECT a.name AS apteka, r.recipe_number, r.patient_name, "
                "p.trade_name, pc.quantity, pc.item_sum, c.created_at::DATE AS sale_date "
                "FROM chek c "
                "JOIN apteka a ON a.id = c.apteka_id "
                "JOIN retsept r ON r.id = c.retsept_id "
                "JOIN pozitsiya_cheka pc ON pc.chek_id = c.id "
                "JOIN seriya_preparata sp ON sp.id = pc.seriya_id "
                "JOIN preparat p ON p.id = sp.preparat_id "
                "WHERE p.is_prescription = TRUE AND c.created_at::DATE BETWEEN :d1 AND :d2 "
                "ORDER BY c.created_at DESC"
            )
            res = db.execute(sql, {"d1": d_from, "d2": d_to})
            return "Отчёт по отпуску рецептурных препаратов", list(res.keys()), res.fetchall()

        elif report_code == "supplier_volume":
            sql = text(
                "SELECT ps.name AS supplier, ps.inn, COUNT(DISTINCT pst.id) AS deliveries, "
                "SUM(sp_row.quantity) AS total_items, "
                "SUM(sp_row.quantity * s.purchase_price) AS purchase_sum "
                "FROM postavka pst "
                "JOIN postavshchik ps ON ps.id = pst.postavshchik_id "
                "JOIN stroka_postavki sp_row ON sp_row.postavka_id = pst.id "
                "JOIN seriya_preparata s ON s.id = sp_row.seriya_id "
                "GROUP BY ps.id, ps.name, ps.inn "
                "ORDER BY purchase_sum DESC"
            )
            res = db.execute(sql)
            return "Объём закупок в разрезе поставщиков", list(res.keys()), res.fetchall()

def export_report_files(title: str, columns: list, rows: list, params: dict, username: str):
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    base_name = f"report_{ts}"
    xlsx_path = os.path.join(EXPORT_DIR, f"{base_name}.xlsx")
    json_path = os.path.join(EXPORT_DIR, f"{base_name}.json")
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Отчёт"
    ws.append(["Наименование отчёта:", title])
    ws.append(["Параметры:", str(params)])
    ws.append(["Дата и время формирования:", now_str])
    ws.append(["Сформировал пользователь:", username])
    ws.append([])
    ws.append(columns)
    for row in rows:
        ws.append([float(v) if hasattr(v, "quantize") else str(v) if isinstance(v, (date, datetime)) else v for v in row])
    wb.save(xlsx_path)

    payload = {
        "report_title": title,
        "parameters": params,
        "generated_at": now_str,
        "generated_by": username,
        "rows_count": len(rows),
        "data": [
            {col: (float(val) if hasattr(val, "quantize") else str(val)) for col, val in zip(columns, row)}
            for row in rows
        ]
    }
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    return xlsx_path, json_path

def create_database_backup(trigger_source: str = "Вручную (Администратор)"):
    ts = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    filename = f"pharmacy_db_{ts}.sql"
    local_path = os.path.join(BACKUP_DIR, filename)
    log_path = os.path.join(BACKUP_DIR, "backup.log")

    try:
        cmd = ["wsl", "-u", "postgres", "pg_dump", "-d", config.DB_NAME]
        with open(local_path, "w", encoding="utf-8") as out_file:
            subprocess.run(cmd, stdout=out_file, stderr=subprocess.PIPE, text=True, check=True)

        remote_status = "Локальное хранилище (SFTP отключён в .env)"
        if config.SFTP_ENABLED:
            transport = paramiko.Transport((config.SFTP_HOST, config.SFTP_PORT))
            transport.connect(username=config.SFTP_USER, password=config.SFTP_PASSWORD)
            sftp = paramiko.SFTPClient.from_transport(transport)
            try:
                sftp.stat(config.SFTP_REMOTE_DIR)
            except FileNotFoundError:
                sftp.mkdir(config.SFTP_REMOTE_DIR)
            sftp.put(local_path, f"{config.SFTP_REMOTE_DIR}/{filename}")
            sftp.close()
            transport.close()
            remote_status = f"Передано по SFTP на {config.SFTP_HOST}:{config.SFTP_REMOTE_DIR}"

        cutoff = time.time() - 7 * 86400
        deleted_old = 0
        for fname in os.listdir(BACKUP_DIR):
            if fname.endswith(".sql"):
                fpath = os.path.join(BACKUP_DIR, fname)
                if os.path.getmtime(fpath) < cutoff:
                    os.remove(fpath)
                    deleted_old += 1

        log_line = f"[{datetime.now():%Y-%m-%d %H:%M:%S}] OK | {trigger_source} | Файл: {filename} | {remote_status} | Удалено старых: {deleted_old}\n"
        with open(log_path, "a", encoding="utf-8") as lf:
            lf.write(log_line)
        return True, log_line.strip()

    except Exception as e:
        err_line = f"[{datetime.now():%Y-%m-%d %H:%M:%S}] ERROR | {trigger_source} | Ошибка: {e}\n"
        with open(log_path, "a", encoding="utf-8") as lf:
            lf.write(err_line)
        return False, err_line.strip()
