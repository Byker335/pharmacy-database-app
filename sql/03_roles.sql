DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'role_admin') THEN
        CREATE ROLE role_admin NOLOGIN;
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'role_manager') THEN
        CREATE ROLE role_manager NOLOGIN;
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'role_pharmacist') THEN
        CREATE ROLE role_pharmacist NOLOGIN;
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'pharmacy_app_user') THEN
        CREATE ROLE pharmacy_app_user LOGIN PASSWORD 'AppSecurePassword2026!';
    END IF;
END
$$;

GRANT USAGE ON SCHEMA public TO role_admin, role_manager, role_pharmacist;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO role_admin, role_manager, role_pharmacist;

GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO role_admin;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public TO role_admin;
GRANT EXECUTE ON ALL PROCEDURES IN SCHEMA public TO role_admin;

GRANT SELECT ON ALL TABLES IN SCHEMA public TO role_manager;
GRANT INSERT, UPDATE ON postavka, stroka_postavki, ostatok, peremeshenie, seriya_preparata TO role_manager;
GRANT EXECUTE ON PROCEDURE sp_move_stock(INT, INT, INT, INT) TO role_manager;
GRANT EXECUTE ON FUNCTION fn_pharmacy_financials(INT, DATE, DATE) TO role_manager;
GRANT EXECUTE ON FUNCTION fn_find_analogs(INT, INT) TO role_manager;

GRANT SELECT ON apteka, mnn, lekarstvennaya_forma, proizvoditel, preparat, seriya_preparata, ostatok, retsept, chek, pozitsiya_cheka TO role_pharmacist;
GRANT SELECT (id, apteka_id, fio, position, login, role, is_blocked) ON sotrudnik TO role_pharmacist;
GRANT INSERT, UPDATE ON retsept, chek, pozitsiya_cheka, ostatok TO role_pharmacist;
GRANT DELETE ON pozitsiya_cheka TO role_pharmacist;
GRANT EXECUTE ON FUNCTION fn_find_analogs(INT, INT) TO role_pharmacist;

GRANT role_admin, role_manager, role_pharmacist TO pharmacy_app_user;
