# Просмотр трейсов
import json
import sys
from pathlib import Path

TRACES_PATH = Path(__file__).parent / "results" / "traces.jsonl"


def load_traces():
    if not TRACES_PATH.exists():
        print(f"Файл трейсов не найден: {TRACES_PATH}")
        print("Сначала запусти: python -m eval.runner")
        return []
    return [json.loads(line) for line in TRACES_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]


def main():
    traces = load_traces()
    if not traces:
        return

    if len(sys.argv) < 2:
        # Показываем список кейсов
        seen = {}
        for t in traces:
            seen.setdefault(t["case_id"], []).append(t)
        print(f"Всего трейсов: {len(traces)}, кейсов: {len(seen)}\n")
        for cid, runs in seen.items():
            passed = sum(1 for r in runs if r["passed"])
            print(f"  {cid}: {passed}/{len(runs)} (шагов: {[r['steps'] for r in runs]}, "
                  f"токенов: {[r['tokens'] for r in runs]})")
        return

    case_id = sys.argv[1]
    matching = [t for t in traces if t["case_id"] == case_id]
    if not matching:
        print(f"Кейс {case_id} не найден.")
        return

    for t in matching:
        print(f"\n=== {t['case_id']} / прогон {t['run']} / "
              f"{'OK' if t['passed'] else 'FAIL'} ===")
        print(f"Шагов: {t['steps']}, токенов: {t['tokens']}, время: {t['time_sec']} сек")
        for step in t["trace"]:
            tools = [tc["name"] for tc in step.get("tool_calls", [])]
            print(f"  шаг {step['step']}: tools={tools}, tokens={step['tokens']}, "
                  f"time={step['time_sec']} сек")
        print(f"Ответ: {t['answer'][:300]}...")


if __name__ == "__main__":
    main()