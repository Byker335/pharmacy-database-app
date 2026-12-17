CREATE OR REPLACE FUNCTION fn_validate_sale_item()
RETURNS TRIGGER AS $$
DECLARE
    v_exp_date DATE;
    v_sale_price NUMERIC(10, 2);
    v_is_rx BOOLEAN;
    v_apteka_id INT;
    v_retsept_id INT;
    v_stock INT;
BEGIN
    SELECT apteka_id, retsept_id INTO v_apteka_id, v_retsept_id
    FROM chek WHERE id = NEW.chek_id;

    SELECT s.expiration_date, s.sale_price, p.is_prescription
    INTO v_exp_date, v_sale_price, v_is_rx
    FROM seriya_preparata s
    JOIN preparat p ON p.id = s.preparat_id
    WHERE s.id = NEW.seriya_id;

    IF v_exp_date < CURRENT_DATE THEN
        RAISE EXCEPTION 'Запрещена продажа просроченной серии (срок годности истёк %)', v_exp_date;
    END IF;

    IF v_is_rx AND v_retsept_id IS NULL THEN
        RAISE EXCEPTION 'Препарат является рецептурным: необходимо привязать рецепт к чеку';
    END IF;

    SELECT quantity INTO v_stock
    FROM ostatok
    WHERE apteka_id = v_apteka_id AND seriya_id = NEW.seriya_id;

    IF COALESCE(v_stock, 0) < NEW.quantity THEN
        RAISE EXCEPTION 'Недостаточно товара на остатке в аптеке (доступно: %, запрошено: %)', COALESCE(v_stock, 0), NEW.quantity;
    END IF;

    NEW.item_sum := NEW.quantity * v_sale_price;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_pozitsiya_cheka_before_insert
BEFORE INSERT ON pozitsiya_cheka
FOR EACH ROW EXECUTE FUNCTION fn_validate_sale_item();

CREATE OR REPLACE FUNCTION fn_update_stock_and_chek_total()
RETURNS TRIGGER AS $$
DECLARE
    v_apteka_id INT;
BEGIN
    IF TG_OP = 'INSERT' THEN
        SELECT apteka_id INTO v_apteka_id FROM chek WHERE id = NEW.chek_id;

        UPDATE ostatok
        SET quantity = quantity - NEW.quantity
        WHERE apteka_id = v_apteka_id AND seriya_id = NEW.seriya_id;

        UPDATE chek
        SET total_sum = (SELECT COALESCE(SUM(item_sum), 0) FROM pozitsiya_cheka WHERE chek_id = NEW.chek_id)
        WHERE id = NEW.chek_id;
        RETURN NEW;
    ELSIF TG_OP = 'DELETE' THEN
        SELECT apteka_id INTO v_apteka_id FROM chek WHERE id = OLD.chek_id;

        UPDATE ostatok
        SET quantity = quantity + OLD.quantity
        WHERE apteka_id = v_apteka_id AND seriya_id = OLD.seriya_id;

        UPDATE chek
        SET total_sum = (SELECT COALESCE(SUM(item_sum), 0) FROM pozitsiya_cheka WHERE chek_id = OLD.chek_id)
        WHERE id = OLD.chek_id;
        RETURN OLD;
    END IF;
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_pozitsiya_cheka_after_change
AFTER INSERT OR DELETE ON pozitsiya_cheka
FOR EACH ROW EXECUTE FUNCTION fn_update_stock_and_chek_total();

CREATE OR REPLACE FUNCTION fn_add_stock_on_supply()
RETURNS TRIGGER AS $$
DECLARE
    v_apteka_id INT;
BEGIN
    SELECT apteka_id INTO v_apteka_id FROM postavka WHERE id = NEW.postavka_id;

    INSERT INTO ostatok (apteka_id, seriya_id, quantity)
    VALUES (v_apteka_id, NEW.seriya_id, NEW.quantity)
    ON CONFLICT (apteka_id, seriya_id)
    DO UPDATE SET quantity = ostatok.quantity + EXCLUDED.quantity;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_stroka_postavki_after_insert
AFTER INSERT ON stroka_postavki
FOR EACH ROW EXECUTE FUNCTION fn_add_stock_on_supply();

CREATE OR REPLACE PROCEDURE sp_move_stock(
    p_from_apteka INT,
    p_to_apteka INT,
    p_seriya_id INT,
    p_quantity INT
)
LANGUAGE plpgsql AS $$
DECLARE
    v_current_qty INT;
BEGIN
    IF p_from_apteka = p_to_apteka THEN
        RAISE EXCEPTION 'Аптека-отправитель и аптека-получатель должны различаться';
    END IF;

    SELECT quantity INTO v_current_qty
    FROM ostatok
    WHERE apteka_id = p_from_apteka AND seriya_id = p_seriya_id
    FOR UPDATE;

    IF COALESCE(v_current_qty, 0) < p_quantity THEN
        RAISE EXCEPTION 'Недостаточно препарата для перемещения (в наличии: %)', COALESCE(v_current_qty, 0);
    END IF;

    UPDATE ostatok
    SET quantity = quantity - p_quantity
    WHERE apteka_id = p_from_apteka AND seriya_id = p_seriya_id;

    INSERT INTO ostatok (apteka_id, seriya_id, quantity)
    VALUES (p_to_apteka, p_seriya_id, p_quantity)
    ON CONFLICT (apteka_id, seriya_id)
    DO UPDATE SET quantity = ostatok.quantity + EXCLUDED.quantity;

    INSERT INTO peremeshenie (from_apteka_id, to_apteka_id, seriya_id, quantity)
    VALUES (p_from_apteka, p_to_apteka, p_seriya_id, p_quantity);
END;
$$;

CREATE OR REPLACE FUNCTION fn_pharmacy_financials(
    p_apteka_id INT,
    p_date_from DATE,
    p_date_to DATE
)
RETURNS TABLE (
    total_cheks BIGINT,
    revenue NUMERIC(12, 2),
    cost_of_goods NUMERIC(12, 2),
    gross_profit NUMERIC(12, 2)
) AS $$
BEGIN
    RETURN QUERY
    SELECT
        COUNT(DISTINCT c.id) AS total_cheks,
        COALESCE(SUM(pc.item_sum), 0)::NUMERIC(12, 2) AS revenue,
        COALESCE(SUM(pc.quantity * sp.purchase_price), 0)::NUMERIC(12, 2) AS cost_of_goods,
        COALESCE(SUM(pc.item_sum - pc.quantity * sp.purchase_price), 0)::NUMERIC(12, 2) AS gross_profit
    FROM chek c
    JOIN pozitsiya_cheka pc ON pc.chek_id = c.id
    JOIN seriya_preparata sp ON sp.id = pc.seriya_id
    WHERE (p_apteka_id IS NULL OR c.apteka_id = p_apteka_id)
      AND c.created_at::DATE BETWEEN p_date_from AND p_date_to;
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION fn_find_analogs(
    p_preparat_id INT,
    p_apteka_id INT
)
RETURNS TABLE (
    preparat_id INT,
    trade_name VARCHAR,
    forma VARCHAR,
    proizvoditel VARCHAR,
    series_number VARCHAR,
    expiration_date DATE,
    sale_price NUMERIC,
    available_qty INT
) AS $$
DECLARE
    v_mnn_id INT;
BEGIN
    SELECT mnn_id INTO v_mnn_id FROM preparat WHERE id = p_preparat_id;

    RETURN QUERY
    SELECT
        p.id,
        p.trade_name,
        lf.name,
        pr.name,
        sp.series_number,
        sp.expiration_date,
        sp.sale_price,
        o.quantity
    FROM preparat p
    JOIN lekarstvennaya_forma lf ON lf.id = p.forma_id
    JOIN proizvoditel pr ON pr.id = p.proizvoditel_id
    JOIN seriya_preparata sp ON sp.preparat_id = p.id
    JOIN ostatok o ON o.seriya_id = sp.id
    WHERE p.mnn_id = v_mnn_id
      AND o.apteka_id = p_apteka_id
      AND o.quantity > 0
      AND sp.expiration_date >= CURRENT_DATE
    ORDER BY sp.sale_price ASC;
END;
$$ LANGUAGE plpgsql;
