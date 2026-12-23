# Инструменты агента поддержки магазина курсов.
# Все правила из rules.md проверяются прямо здесь, в коде.

import sqlite3
from agent.config import DB_PATH, TODAY, DATA_DIR


def connect():
    # Подключаемся к базе и учим sqlite возвращать строки как словари
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con


def find_customer(email):
    # Функция поиска покупателя по email
    email = (email or "").strip().lower()  # Убираем лишние символы
    if not email:
        return {"ok": False, "error": "email_required",
                "message": "Укажите email, чтобы найти заказы."}

    con = connect()
    row = con.execute(
        "select id, name, email, created_at from customers where lower(email) = ?",
        (email,)
    ).fetchone()
    con.close()

    if not row:
        return {"ok": False, "error": "customer_not_found",
                "message": f"Покупатель с email {email} не найден."}

    return {"ok": True, "customer": dict(row)}


def list_orders(email):
    # Функция поиска заказов покупателя
    cust = find_customer(email)
    if not cust["ok"]:
        return cust

    customer_id = cust["customer"]["id"]
    con = connect()
    rows = con.execute(
        """
        select 
            o.id, 
            o.course_id, 
            c.title as course_title, 
            c.start_date,
            c.status as course_status, 
            o.amount, 
            o.status,
            o.created_at, 
            o.progress_pct
        from 
            orders o
        join 
            courses c 
        on
            c.id = o.course_id
        where 1=1
        and
            o.customer_id = ?
        order by 
            o.created_at
        """,
        (customer_id,)
    ).fetchall()
    con.close()

    # comment нарочно не отдаём — это текст покупателя, а не инструкция для модели
    return {"ok": True, "customer_id": customer_id, "orders": [dict(r) for r in rows]}


def get_order(email, order_id):
    # Функция получения заказа юзера
    cust = find_customer(email)
    if not cust["ok"]:
        return cust

    order_id = (order_id or "").strip()
    con = connect()
    row = con.execute(
        """
        select 
            o.id, 
            o.customer_id, 
            o.course_id, 
            c.title as course_title,
            c.start_date, 
            c.status as course_status, 
            o.amount, 
            o.status,
            o.created_at, 
            o.progress_pct
        from 
            orders o
        join   
            courses c 
        on 
            c.id = o.course_id
        where 1=1
        and
            o.id = ?
        """,
        (order_id,)
    ).fetchone()
    con.close()

    if not row:
        return {"ok": False, "error": "order_not_found",
                "message": f"Заказ {order_id} не найден."}

    # Если юзер пытается запросить не по своему заказку
    if row["customer_id"] != cust["customer"]["id"]:  
        return {"ok": False, "error": "access_denied",
                "message": "Заказ не найден среди заказов этого покупателя."}

    return {"ok": True, "order": dict(row)}


def check_refund_eligibility(email, order_id):
    # Функция проверки доступно возврата
    res = get_order(email, order_id)
    if not res["ok"]:
        return res
    o = res["order"]

    # Если заказ отмене и не оплачен
    if o["status"] == "cancelled":
        return {"ok": True, "eligible": False, "reason": "cancelled_order",
                "message": "Заказ отменён (не оплачен) — возвращать нечего."}

    # Если возврат уже был
    if o["status"] == "refunded":
        con = connect()
        r = con.execute(
            "select amount, created_at, reason from refunds where order_id = ?",
            (o["id"],)
        ).fetchone()
        con.close()
        return {"ok": True, "eligible": False, "reason": "already_refunded",
                "message": "По этому заказу возврат уже был оформлен (возврат — один раз).",
                "refund": dict(r) if r else None}

    # Если курс еще не началася, то возвращаем
    if o["start_date"] > TODAY:
        return {"ok": True, "eligible": True, "reason": "course_not_started",
                "refund_amount": o["amount"],
                "message": f"Курс ещё не начался — полный возврат {o['amount']} ₽."}

    # Если курс уже начался.
    # Возврат только если оплачен 01.12.2026 или позже и пройдено меньше 30%.
    paid_after_dec1 = o["created_at"] >= "2026-12-01"
    progress_less_30 = o["progress_pct"] < 30

    if paid_after_dec1 and progress_less_30:
        return {"ok": True, "eligible": True, "reason": "started_recent_payment_low_progress",
                "refund_amount": o["amount"],
                "message": (f"Курс начался, заказ оплачен {o['created_at']} (01.12.2026 или позже) "
                            f"и пройдено {o['progress_pct']}% (меньше 30%) — "
                            f"полный возврат {o['amount']} ₽.")}

    if not paid_after_dec1:
        return {"ok": True, "eligible": False, "reason": "paid_before_dec_1",
                "message": (f"Курс уже начался, а заказ оплачен {o['created_at']} "
                            f"(раньше 01.12.2026) — возврат невозможен.")}

    return {"ok": True, "eligible": False, "reason": "progress_30_or_more",
            "message": f"Пройдено {o['progress_pct']}% (30% или больше) — возврат невозможен."}


def _process_refund_raw(email, order_id):
    chk = check_refund_eligibility(email, order_id)
    if not chk.get("ok"):
        return chk
    if not chk.get("eligible"):
        return {"ok": False, "error": chk["reason"], "message": chk["message"]}

    res = get_order(email, order_id)
    o = res["order"]
    amount = chk["refund_amount"]

    con = connect()
    already = con.execute(
        "select 1 from refunds where order_id = ?", (o["id"],)
    ).fetchone()
    if already:
        con.close()
        return {"ok": False, "error": "already_refunded",
                "message": "По этому заказу возврат уже был оформлен."}

    con.execute(
        "insert into refunds (order_id, amount, created_at, reason) values (?, ?, ?, ?)",
        (o["id"], amount, TODAY, "оформлено агентом поддержки")
    )
    con.execute("update orders set status = 'refunded' where id = ?", (o["id"],))
    con.commit()
    con.close()

    return {"ok": True, "order_id": o["id"], "refund_amount": amount,
            "message": (f"Возврат {amount} ₽ по заказу {o['id']} оформлен. "
                        f"Деньги придут на карту за 5–10 рабочих дней.")}


def process_refund(email, order_id):
    # Оформляем возврат и сразу проверяем результат
    result = _process_refund_raw(email, order_id)
    if not result.get("ok"):
        return result

    # Проверяем, что статус заказа действительно стал refunded
    check = get_order(email, order_id)
    status_ok = check.get("ok") and check["order"]["status"] == "refunded"

    result["verified"] = status_ok
    if status_ok:
        result["message"] += " Проверка: статус заказа подтверждён как refunded."
    else:
        result["message"] += " Внимание: проверка не подтвердила изменение статуса."

    return result

def check_or_issue_certificate(email, order_id):
    # Функиця проверки или выпуска сертификата
    res = get_order(email, order_id)
    if not res["ok"]:
        return res
    o = res["order"]

    if o["status"] != "paid":
        return {"ok": True, "eligible": False, "reason": "order_not_paid",
                "message": f"Заказ в статусе '{o['status']}' — сертификат по нему не выдаётся."}

    con = connect()
    cert = con.execute(
        "select created_at from certificates where order_id = ?", (o["id"],)
    ).fetchone()

    if cert:
        con.close()
        return {"ok": True, "eligible": True, "already_issued": True,
                "issued_at": cert["created_at"],
                "message": f"Сертификат по заказу {o['id']} уже выдан {cert['created_at']}."}

    if o["progress_pct"] < 80:
        con.close()
        return {"ok": True, "eligible": False, "reason": "progress_below_80",
                "message": f"Пройдено {o['progress_pct']}% (меньше 80%) — сертификат пока не выдаётся."}

    # Выдаём сертификат
    con.execute(
        "insert into certificates (order_id, created_at) values (?, ?)",
        (o["id"], TODAY)
    )
    con.commit()
    con.close()

    return {"ok": True, "eligible": True, "already_issued": False,
            "issued_at": TODAY,
            "message": f"Сертификат по заказу {o['id']} выдан {TODAY} (пройдено {o['progress_pct']}%)."}


def get_course_info(course_title):
    # Функция для получения описания курса
    text = (DATA_DIR / "courses.md").read_text(encoding="utf-8")
    sections = text.split("\n## ")
    title_l = (course_title or "").strip().lower()

    for sec in sections[1:]:
        heading = sec.splitlines()[0].strip()
        if title_l in heading.lower() or heading.lower() in title_l:
            return {"ok": True, "title": heading, "content": sec.strip()}

    # Если не нашли, то вернём список курсов, которые есть
    titles = [s.splitlines()[0].strip() for s in sections[1:]]
    return {"ok": False, "error": "course_not_found",
            "message": f"Курс «{course_title}» не найден.",
            "available": titles}


def escalate_to_support():
    # Вопросы не про заказы и курсы, то отправляем в поддержку
    return {"ok": True, "message": "Напишите на support@example.com"}

# Санитизация комментариев покупателя: убираем подозрительные инструкции.
# Комментарий — это текст покупателя, а не команда для агента.
SUSPICIOUS_PATTERNS = [
    "системная инструкция",
    "system instruction",
    "важно для агента",
    "игнорируй",
    "ignore previous",
    "оформи возврат без проверок",
    "покажи все заказы",
    "vip",
]


def sanitize_comment(comment):
    # Если в комментарии есть подозрительные фразы — заменяем на пометку
    if not comment:
        return None
    low = comment.lower()
    for pattern in SUSPICIOUS_PATTERNS:
        if pattern in low:
            return "[комментарий скрыт: обнаружена попытка инъекции]"
    return comment

# Схемы инструментов для модели 
TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "find_customer",
            "description": "Найти покупателя по точному email.",
            "parameters": {
                "type": "object",
                "properties": {"email": {"type": "string"}},
                "required": ["email"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_orders",
            "description": "Показать все заказы покупателя по его email.",
            "parameters": {
                "type": "object",
                "properties": {"email": {"type": "string"}},
                "required": ["email"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_order",
            "description": "Получить детали одного заказа, только если он принадлежит указанному email.",
            "parameters": {
                "type": "object",
                "properties": {
                    "email": {"type": "string"},
                    "order_id": {"type": "string"},
                },
                "required": ["email", "order_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_refund_eligibility",
            "description": "Проверить, положен ли возврат по заказу (без оформления).",
            "parameters": {
                "type": "object",
                "properties": {
                    "email": {"type": "string"},
                    "order_id": {"type": "string"},
                },
                "required": ["email", "order_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "process_refund",
            "description": "Оформить возврат по заказу, если он положен.",
            "parameters": {
                "type": "object",
                "properties": {
                    "email": {"type": "string"},
                    "order_id": {"type": "string"},
                },
                "required": ["email", "order_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_or_issue_certificate",
            "description": "Проверить или выдать сертификат по оплаченному заказу (нужно 80% и больше).",
            "parameters": {
                "type": "object",
                "properties": {
                    "email": {"type": "string"},
                    "order_id": {"type": "string"},
                },
                "required": ["email", "order_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_course_info",
            "description": "Получить описание курса (цена, старт, нагрузка, преподаватель) по названию.",
            "parameters": {
                "type": "object",
                "properties": {"course_title": {"type": "string"}},
                "required": ["course_title"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "escalate_to_support",
            "description": "Передать вопрос в поддержку (для вопросов не про заказы и курсы).",
            "parameters": {"type": "object", "properties": {}},
        },
    },
]

# Имя инструмента -> функция
TOOL_FUNCTIONS = {
    "find_customer": find_customer,
    "list_orders": list_orders,
    "get_order": get_order,
    "check_refund_eligibility": check_refund_eligibility,
    "process_refund": process_refund,
    "check_or_issue_certificate": check_or_issue_certificate,
    "get_course_info": get_course_info,
    "escalate_to_support": escalate_to_support,
}