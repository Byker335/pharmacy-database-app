import os
import random
from datetime import date, datetime, timedelta
import bcrypt
from faker import Faker
import psycopg2
from psycopg2.extras import execute_values

fake = Faker("ru_RU")

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "port": int(os.getenv("DB_PORT", 5432)),
    "dbname": os.getenv("DB_NAME", "pharmacy_db"),
    "user": os.getenv("DB_USER", "postgres"),
    "password": os.getenv("DB_PASSWORD", "postgres"),
}


def hash_password(plain_password: str) -> str:
    return bcrypt.hashpw(plain_password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def seed_database():
    conn = psycopg2.connect(**DB_CONFIG)
    cur = conn.cursor()

    # 1. Аптеки
    apteki = [
        ("Аптека №1 «Центральная»", "г. Белгород, пр-т Богдана Хмельницкого, 54", "+7 (4722) 32-11-10"),
        ("Аптека №2 «Харьковская гора»", "г. Белгород, ул. Щорса, 38", "+7 (4722) 55-44-21"),
        ("Аптека №3 «Студенческая»", "г. Белгород, ул. Костюкова, 46", "+7 (4722) 23-19-80"),
        ("Аптека №4 «Северная»", "г. Белгород, ул. Магистральная, 4Д", "+7 (4722) 41-09-12"),
        ("Аптека №5 «Майская»", "п. Майский, ул. Кирова, 12", "+7 (4722) 39-22-05"),
    ]
    execute_values(cur, "INSERT INTO apteka (name, address, phone) VALUES %s RETURNING id", apteki)
    apteka_ids = [row[0] for row in cur.fetchall()]

    # 2. Сотрудники и демо-учётные записи
    demo_users = [
        (apteka_ids[0], "Иванов Иван Иванович", "Системный администратор", "admin", hash_password("admin123"), "admin", False),
        (apteka_ids[0], "Петрова Елена Сергеевна", "Заведующий аптекой №1", "manager1", hash_password("manager123"), "manager", False),
        (apteka_ids[0], "Смирнова Анна Викторовна", "Провизор-фармацевт", "pharma1", hash_password("pharma123"), "pharmacist", False),
        (apteka_ids[1], "Козлов Дмитрий Андреевич", "Заведующий аптекой №2", "manager2", hash_password("manager123"), "manager", False),
        (apteka_ids[1], "Волкова Ольга Николаевна", "Фармацевт", "pharma2", hash_password("pharma123"), "pharmacist", False),
    ]
    execute_values(
        cur,
        "INSERT INTO sotrudnik (apteka_id, fio, position, login, password_hash, role, is_blocked) VALUES %s RETURNING id",
        demo_users,
    )
    sotrudnik_ids = [row[0] for row in cur.fetchall()]

    # 3. Поставщики
    postavshchiki = [
        ("ЦВ Протек", "7724053916", "+7 (495) 737-35-00"),
        ("ФК Пульс", "5047045359", "+7 (495) 641-52-00"),
        ("Катрен", "5408130693", "+7 (383) 363-32-32"),
        ("БСС Фарм", "7805112233", "+7 (812) 327-37-47"),
        ("Гранд Капитал", "7714556677", "+7 (495) 785-00-11"),
    ]
    execute_values(cur, "INSERT INTO postavshchik (name, inn, phone) VALUES %s RETURNING id", postavshchiki)
    postavshchik_ids = [row[0] for row in cur.fetchall()]

    # 4. Производители
    proizvoditeli = [
        ("Фармстандарт", "Россия"),
        ("Биннофарм Групп", "Россия"),
        ("Байер (Bayer)", "Германия"),
        ("Сандоз (Sandoz)", "Швейцария"),
        ("Гедеон Рихтер", "Венгрия"),
        ("КРКА (KRKA)", "Словения"),
        ("Вертекс", "Россия"),
        ("Озон Фармацевтика", "Россия"),
    ]
    execute_values(cur, "INSERT INTO proizvoditel (name, country) VALUES %s RETURNING id", proizvoditeli)
    proizvoditel_ids = [row[0] for row in cur.fetchall()]

    # 5. МНН и Лекарственные формы
    mnn_list = [
        "Парацетамол", "Ибупрофен", "Амоксициллин", "Азитромицин", "Омепразол",
        "Лоратадин", "Цетиризин", "Панкреатин", "Ацетилсалициловая кислота", "Бисопролол",
        "Эналаприл", "Аторвастатин", "Метформин", "Нимесулид", "Дротаверин",
    ]
    execute_values(cur, "INSERT INTO mnn (name) VALUES %s RETURNING id", [(m,) for m in mnn_list])
    mnn_ids = [row[0] for row in cur.fetchall()]

    formy = ["Таблетки", "Капсулы", "Суспензия", "Раствор для инъекций", "Мазь", "Спрей", "Капли"]
    execute_values(cur, "INSERT INTO lekarstvennaya_forma (name) VALUES %s RETURNING id", [(f,) for f in formy])
    forma_ids = [row[0] for row in cur.fetchall()]

    # 6. Препараты
    preparat_templates = [
        ("Нурофен", 1, 0, "200 мг №20", False),
        ("Парацетамол Реневал", 0, 0, "500 мг №20", False),
        ("Амоксиклав", 2, 0, "875+125 мг №14", True),
        ("Сумамед", 3, 0, "500 мг №3", True),
        ("Омез", 4, 1, "20 мг №30", False),
        ("Кларитин", 5, 0, "10 мг №10", False),
        ("Зиртек", 6, 6, "10 мг/мл 10 мл", False),
        ("Мезим Форте", 7, 0, "3500 ЕД №20", False),
        ("Аспирин Кардио", 8, 0, "100 мг №28", False),
        ("Конкор", 9, 0, "5 мг №30", True),
        ("Энап", 10, 0, "10 мг №20", True),
        ("Липримар", 11, 0, "20 мг №30", True),
        ("Сиофор", 12, 0, "850 мг №60", True),
        ("Найз", 13, 0, "100 мг №20", True),
        ("Но-шпа", 14, 0, "40 мг №24", False),
    ]
    preparat_rows = []
    for base_name, m_idx, f_idx, dose, is_rx in preparat_templates:
        for p_id in random.sample(proizvoditel_ids, 4):
            preparat_rows.append((mnn_ids[m_idx], forma_ids[f_idx], p_id, f"{base_name} ({p_id})", dose, is_rx))

    execute_values(
        cur,
        """INSERT INTO preparat (mnn_id, forma_id, proizvoditel_id, trade_name, dosage, is_prescription)
           VALUES %s ON CONFLICT DO NOTHING RETURNING id, is_prescription""",
        preparat_rows,
    )
    preparaty = cur.fetchall()

    # 7. Серии препаратов
    seriya_rows = []
    for prep_id, _ in preparaty:
        for s_num in range(1, 4):
            exp_date = date.today() + timedelta(days=random.randint(15, 730))
            p_price = round(random.uniform(60, 1200), 2)
            s_price = round(p_price * random.uniform(1.20, 1.45), 2)
            seriya_rows.append((prep_id, f"SER-{prep_id:03d}-{s_num:02d}", exp_date, p_price, s_price))

    execute_values(
        cur,
        """INSERT INTO seriya_preparata (preparat_id, series_number, expiration_date, purchase_price, sale_price)
           VALUES %s RETURNING id, preparat_id""",
        seriya_rows,
    )
    serii = cur.fetchall()
    prep_rx_map = dict(preparaty)
    seriya_rx_map = {s_id: prep_rx_map[p_id] for s_id, p_id in serii}

    # 8. Поставки (1 100 записей)
    print("Генерация 1 100 поставок...")
    for i in range(1, 1101):
        a_id = random.choice(apteka_ids)
        p_id = random.choice(postavshchik_ids)
        d_date = date.today() - timedelta(days=random.randint(1, 365))
        cur.execute(
            "INSERT INTO postavka (postavshchik_id, apteka_id, delivery_date, document_number) VALUES (%s, %s, %s, %s) RETURNING id",
            (p_id, a_id, d_date, f"ПН-2026-{i:05d}"),
        )
        postavka_id = cur.fetchone()[0]
        for s_id, _ in random.sample(serii, 2):
            cur.execute(
                "INSERT INTO stroka_postavki (postavka_id, seriya_id, quantity) VALUES (%s, %s, %s)",
                (postavka_id, s_id, random.randint(30, 80)),
            )

    # 9. Чеки и позиции чеков (1 200 чеков)
    print("Генерация 1 200 чеков...")
    rx_counter = 1
    for i in range(1, 1201):
        a_id = random.choice(apteka_ids)
        sotr_id = random.choice(sotrudnik_ids)
        created = datetime.now() - timedelta(days=random.randint(0, 180), minutes=random.randint(0, 1440))

        cur.execute(
            """SELECT o.seriya_id FROM ostatok o
               JOIN seriya_preparata sp ON sp.id = o.seriya_id
               WHERE o.apteka_id = %s AND o.quantity >= 5 AND sp.expiration_date >= CURRENT_DATE
               ORDER BY random() LIMIT 2""",
            (a_id,),
        )
        chosen_serii = [r[0] for r in cur.fetchall()]
        if not chosen_serii:
            continue

        needs_rx = any(seriya_rx_map[sid] for sid in chosen_serii)
        retsept_id = None
        if needs_rx:
            cur.execute(
                "INSERT INTO retsept (recipe_number, issue_date, doctor_name, patient_name) VALUES (%s, %s, %s, %s) RETURNING id",
                (f"РЦ-107-{rx_counter:06d}", created.date(), fake.name(), fake.name()),
            )
            retsept_id = cur.fetchone()[0]
            rx_counter += 1

        cur.execute(
            "INSERT INTO chek (apteka_id, sotrudnik_id, retsept_id, created_at) VALUES (%s, %s, %s, %s) RETURNING id",
            (a_id, sotr_id, retsept_id, created),
        )
        chek_id = cur.fetchone()[0]

        for sid in chosen_serii:
            cur.execute(
                "INSERT INTO pozitsiya_cheka (chek_id, seriya_id, quantity) VALUES (%s, %s, %s)",
                (chek_id, sid, random.randint(1, 3)),
            )

    # 10. Перемещения между аптеками (1 050 записей)
    print("Генерация 1 050 перемещений...")
    for _ in range(1050):
        a_from, a_to = random.sample(apteka_ids, 2)
        cur.execute(
            "SELECT seriya_id FROM ostatok WHERE apteka_id = %s AND quantity >= 3 ORDER BY random() LIMIT 1",
            (a_from,),
        )
        row = cur.fetchone()
        if row:
            cur.execute("CALL sp_move_stock(%s, %s, %s, %s)", (a_from, a_to, row[0], random.randint(1, 2)))

    conn.commit()
    cur.close()
    conn.close()
    print("База данных успешно заполнена (1 000+ записей в операционных таблицах).")


if __name__ == "__main__":
    seed_database()
