import json
import os
import time
from pathlib import Path

from agent.config import reset_db, ROOT
from agent.loop import run_agent
from eval.scorer import check_case

CASES_PATH = ROOT / "eval" / "cases.json"
RESULTS_DIR = ROOT / "eval" / "results"
RUNS_PER_CASE = 3


def load_cases():
    return json.loads(CASES_PATH.read_text(encoding="utf-8"))

def save_traces(all_results, path=None):
    path = path or (RESULTS_DIR / "traces.jsonl")
    with open(path, "w", encoding="utf-8") as f:
        for case in all_results:
            for run in case["runs"]:
                f.write(json.dumps({
                    "case_id": case["case_id"],
                    "category": case["category"],
                    "run": run["run"],
                    "passed": run["passed"],
                    "steps": run["steps"],
                    "tokens": run["tokens"],
                    "time_sec": run["time_sec"],
                    "answer": run["answer"],
                    "trace": run["trace"],
                }, ensure_ascii=False) + "\n")
    print(f"Трейсы сохранены: {path}")

def run_eval(runs_per_case=RUNS_PER_CASE):
    cases = load_cases()
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    all_results = []
    started = time.time()

    for case in cases:
        case_runs = []
        passed_count = 0

        for run_idx in range(runs_per_case):
            # Перед каждым прогоном возвращаем базу в исходное состояние
            reset_db()

            res = run_agent(case["user_message"])
            passed, details = check_case(case, res)

            if passed:
                passed_count += 1

            case_runs.append({
                "run": run_idx + 1,
                "passed": passed,
                "details": details,
                "answer": res["answer"],
                "steps": res["steps"],
                "tokens": res["total_tokens"],
                "time_sec": res["time_sec"],
                "trace": res["trace"],
            })

        all_results.append({
            "case_id": case["id"],
            "category": case["category"],
            "user_message": case["user_message"],
            "expected": case["expected"],
            "passed_runs": passed_count,
            "total_runs": runs_per_case,
            "success_rate": passed_count / runs_per_case,
            "runs": case_runs,
        })
        # Сохраняем промежуточный результат после каждого кейса
        partial_path = RESULTS_DIR / "results_partial.json"
        partial_path.write_text(
            json.dumps({"results": all_results}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(f"[{case['id']}] {passed_count}/{runs_per_case} "
            f"(прошло {round(time.time() - started, 1)} сек)")

    # Итоговые метрики
    total_runs = len(cases) * runs_per_case
    total_passed = sum(r["passed_runs"] for r in all_results)
    total_tokens = sum(run["tokens"] for r in all_results for run in r["runs"])
    total_time = sum(run["time_sec"] for r in all_results for run in r["runs"])

    summary = {
        "cases": len(cases),
        "runs_per_case": runs_per_case,
        "total_runs": total_runs,
        "total_passed": total_passed,
        "success_rate": round(total_passed / total_runs, 4),
        "total_tokens": total_tokens,
        "total_time_sec": round(total_time, 2),
        "eval_time_sec": round(time.time() - started, 2),
    }

    # Сохраняем результаты
    out_path = RESULTS_DIR / "results.json"
    out_path.write_text(
        json.dumps({"summary": summary, "results": all_results}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    save_traces(all_results)  # Сохраняем все трейсы

    print("\n=== ИТОГ ===")
    print(f"Кейсов: {summary['cases']}, прогонов: {summary['total_runs']}")
    print(f"Успешных: {summary['total_passed']}/{summary['total_runs']} ({summary['success_rate']*100:.1f}%)")
    print(f"Токенов: {summary['total_tokens']}, время: {summary['total_time_sec']} сек")
    print(f"Результаты: {out_path}")

    return summary, all_results


if __name__ == "__main__":
    run_eval()