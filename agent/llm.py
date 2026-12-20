# Простой клиент к нашей модели (как в code.ipynb и на семинаре).
# Умеет обычный запрос и потоковый (stream).

import json
import urllib.request
from agent.config import AI_URL, AI_TOKEN, MODEL


def chat(messages, tools=None, tool_choice=None, reasoning=True, **params):
    # Отправляем список сообщений модели и получаем ответ целиком.
    body = {
        "model": MODEL,
        "messages": messages,
        **params,
    }

    if tools:
        body["tools"] = tools
    if tool_choice:
        body["tool_choice"] = tool_choice

    # Отключени thinking модели
    if not reasoning:
        body["chat_template_kwargs"] = {"enable_thinking": False}

    request = urllib.request.Request(
        AI_URL,
        data=json.dumps(body).encode(),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {AI_TOKEN}",
        },
    )

    with urllib.request.urlopen(request) as response:
        return json.load(response)


def reply(messages, **kwargs):
    # Достаём только сообщение ассистента из ответа
    return chat(messages, **kwargs)["choices"][0]["message"]


def stream(prompt, model=None):
    # Потоковый вызов
    body = {
        "model": model or MODEL,
        "stream": True,
        "messages": [{"role": "user", "content": prompt}],
    }
    request = urllib.request.Request(
        AI_URL,
        json.dumps(body).encode(),
        {
            "Authorization": f"Bearer {AI_TOKEN}",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(request) as response:
        for line in response:
            line = line.decode().strip()
            if not line.startswith("data: ") or line == "data: [DONE]":
                continue
            delta = json.loads(line[6:])["choices"][0]["delta"]
            thinking = delta.get("reasoning") or delta.get("reasoning_content")
            if thinking:
                print(f"\033[90m{thinking}\033[0m", end="", flush=True)
            if delta.get("content"):
                print(delta["content"], end="", flush=True)
    print()