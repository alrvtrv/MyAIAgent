# Агентский цикл

import json
import time

from agent.llm import chat
from agent.prompts import SYSTEM_PROMPT
from agent.tools import TOOL_SCHEMAS, TOOL_FUNCTIONS


def run_agent(user_message, history=None, max_steps=8, max_tokens=50000, reasoning=True):
    """
    Запускаем агента на одном сообщении пользователя.
    Возвращаем ответ, трейс (шаги, инструменты, токены) и стату.
    Останавливаемся по лимиту шагов или токенов.
    """

    # История сообщений
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    if history:
        messages.extend(history)
    messages.append({"role": "user", "content": user_message})

    trace = []
    total_tokens = 0
    started = time.time()

    for step in range(max_steps):
        step_started = time.time()

        response = chat(
            messages,
            tools=TOOL_SCHEMAS,
            reasoning=reasoning,
        )

        usage = response.get("usage", {}) or {}
        step_tokens = usage.get("total_tokens", 0) or 0
        total_tokens += step_tokens

        msg = response["choices"][0]["message"]
        tool_calls = msg.get("tool_calls")

        # Запоминаем шаг в трейс
        trace.append({
            "step": step,
            "tokens": step_tokens,
            "time_sec": round(time.time() - step_started, 2),
            "tool_calls": [
                {"name": tc["function"]["name"], "arguments": tc["function"]["arguments"]}
                for tc in (tool_calls or [])
            ],
            "content": msg.get("content"),
        })

        # Проверяем лимит токенов после каждого шага
        if total_tokens > max_tokens:
            trace.append({"warning": "превышен лимит токенов", "tokens": total_tokens})
            return {
                "answer": "Превышен лимит токенов. Не удалось решить задачу. "
                          "Попробуйте уточнить запрос или напишите на support@example.com.",
                "trace": trace,
                "steps": step + 1,
                "total_tokens": total_tokens,
                "time_sec": round(time.time() - started, 2),
                "finished": False,
                "stopped_reason": "max_tokens",
            }

        # Если инструментов нет, то это финальный ответ
        if not tool_calls:
            answer = (msg.get("content") or "").strip()
            return {
                "answer": answer,
                "trace": trace,
                "steps": step + 1,
                "total_tokens": total_tokens,
                "time_sec": round(time.time() - started, 2),
                "finished": True,
                "stopped_reason": None,
            }

        # Добавляем сообщение ассистента с tool_calls в историю
        messages.append(msg)

        # Выполняем каждый запрошенный инструмент
        for tc in tool_calls:
            name = tc["function"]["name"]
            raw_args = tc["function"]["arguments"]

            try:
                args = json.loads(raw_args) if raw_args else {}
            except json.JSONDecodeError:
                args = {}

            func = TOOL_FUNCTIONS.get(name)
            if not func:
                result = {"ok": False, "error": "unknown_tool",
                          "message": f"Инструмент {name} не найден."}
            else:
                try:
                    result = func(**args)
                except Exception as e:
                    result = {"ok": False, "error": "tool_exception",
                              "message": f"Ошибка инструмента {name}: {e}"}

            # Результат инструмента кладём в историю как сообщение
            messages.append({
                "role": "tool",
                "tool_call_id": tc["id"],
                "name": name,
                "content": json.dumps(result, ensure_ascii=False),
            })

    # Если дошли до лимита шагов, то сообщаем, что не справились
    trace.append({"warning": "много шагов", "steps": step + 1})
    return {
        "answer": "Не удалось решить задачу за отведённое число шагов. "
                  "Попробуйте уточнить запрос или напишите на support@example.com.",
        "trace": trace,
        "steps": max_steps,
        "total_tokens": total_tokens,
        "time_sec": round(time.time() - started, 2),
        "finished": False,
        "stopped_reason": "max_steps",
    }