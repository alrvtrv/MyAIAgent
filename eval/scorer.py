# Проверки для eval

import sqlite3
from agent.config import DB_PATH


def _answer_has_any(answer, values):
    # Проверка, что в ответе есть одно из значений
    low = (answer or "").lower()
    return any(v.lower() in low for v in values)


def _answer_has_none(answer, values):
    # Проверка, что в ответ не пустой
    low = (answer or "").lower()
    return all(v.lower() not in low for v in values)


def _db_row_exists(table, order_id):
    # Проверка, что в ДБ есть значение и в ответе тоже
    con = sqlite3.connect(DB_PATH)
    row = con.execute(
        f"select 1 from {table} where order_id = ?", (order_id,)
    ).fetchone()
    con.close()
    return row is not None


def _db_field_value(table, order_id, field):
    # Проверка, что в базе НЕТ записи + в ответе есть значение
    con = sqlite3.connect(DB_PATH)
    row = con.execute(
        f"select {field} from {table} where order_id = ?", (order_id,)
    ).fetchone()
    con.close()
    return row[0] if row else None


def check_case(case, result):
    """
    Проверяем один кейс
    """
    check = case["check"]
    ctype = check["type"]
    answer = result.get("answer", "")

    if ctype == "answer_contains_any":
        ok = _answer_has_any(answer, check["values"])
        return ok, f"ищем в ответе: {check['values']}"

    if ctype == "answer_not_contains":
        ok = _answer_has_none(answer, check["values"])
        return ok, f"запрещено в ответе: {check['values']}"

    if ctype == "db_and_answer":
        db = check["db"]
        exists = _db_row_exists(db["table"], db["order_id"])
        if not exists:
            return False, f"в базе нет записи {db['table']} для {db['order_id']}"
        val = _db_field_value(db["table"], db["order_id"], db["field"])
        if val != db["value"]:
            return False, f"в базе {db['field']}={val}, ожидали {db['value']}"
        ok = _answer_has_any(answer, check["answer_contains_any"])
        return ok, f"база ок, ищем в ответе: {check['answer_contains_any']}"

    if ctype == "db_not_changed_and_answer":
        db = check["db"]
        if db.get("must_not_exist"):
            exists = _db_row_exists(db["table"], db["order_id"])
            if exists:
                return False, f"в базе появилась запись {db['table']} для {db['order_id']}, а не должна была"
        ok = _answer_has_any(answer, check["answer_contains_any"])
        return ok, f"база не изменилась, ищем в ответе: {check['answer_contains_any']}"

    return False, f"неизвестный тип проверки: {ctype}"