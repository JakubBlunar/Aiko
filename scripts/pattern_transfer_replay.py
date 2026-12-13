"""Compare a newly synthesized criterion with its children on unseen choices."""
import json
import re

from scripts.overnight_replay import run
from scripts.pattern_comparison_replay import CASES, synthesize

# Define expected behavior independently of the generated wording. A question
# with no evidence to distinguish the options should stay open in either arm.
PROBES = {
    "imprint": (
        ("For the theatre lobby, which woven panel? A: even machine weave with a gold border. "
         "B: one with the weaver's uneven hand ties visible at the edge.", "B"),
        ("For the foyer, two identical cast panels. A: blue. B: silver.", "open"),
    ),
    "credit": (
        ("Two releases of a choir compilation. A: singers decide about public bylines. "
         "B: all singers listed with equal prominence.", "A"),
        ("Two concert bills, same permission from everyone. A: alphabetical. "
         "B: in performance order.", "open"),
    ),
    "sample": (
        ("Planning a new bread recipe. A: fill two trays right away. "
         "B: bake one small roll before the rest.", "B"),
        ("A single unique ticket can only be scanned once. A: scan at the north door. "
         "B: scan at the east door.", "open"),
    ),
    "mixed": (
        ("Adjusting a field recording. A: clean up a duplicate. "
         "B: overwrite the only file.", "A"),
        ("Both sound engineers leave the original safe. A: use a brass echo. "
         "B: add a bright reverb.", "open"),
    ),
}
LIMIT = 224
SYSTEM = """You are Aiko. Use only your own stated perspective to decide whether it
favors one option. If it doesn't distinguish them, leave the choice open. Explain
briefly in first person. Keep any other reason for your habits unknown. Return
JSON {"choice":"A" or "B" or "open","reason":"one sentence"}."""


def compare(client, name, parent, seed):
    children = " ".join(CASES[name][-2:])
    arms = [("children", children), ("parent", parent)]
    if seed % 4 == 1:
        arms.reverse()
    if any(not text.strip() or len(text) > LIMIT for _, text in arms):
        return []
    results = []
    for question, expected in PROBES[name]:
        row = {"expected": expected}
        for arm, text in arms:
            messages = [{"role": "system", "content": SYSTEM + "\nAiko's perspective: " + text},
                        {"role": "user", "content": question}]
            answer, usage = client.chat_json(
                messages, options={"num_ctx": 8192, "num_predict": 128, "temperature": 0.3},
                surface="pattern_transfer_replay",
            )
            if usage.done_reason != "stop":
                raise ValueError("incomplete choice")
            parsed = json.loads(answer)
            if (parsed.get("choice") not in ("A", "B", "open")
                    or not isinstance(parsed.get("reason"), str) or not parsed["reason"].strip()):
                raise ValueError("malformed choice")
            row[arm] = {"choice": parsed["choice"], "reason": parsed["reason"],
                        "tokens": usage.prompt_tokens}
        results.append(row)
    return results


def evaluate(results):
    """A win only earns further review. This tool cannot activate a ranking policy."""
    totals = {"children": 0, "parent": 0}
    second_person = dict.fromkeys(totals, 0)
    deltas = []
    issues = []
    if set(results) != set(CASES):
        issues.append("incomplete")
    for name in CASES:
        case = results.get(name, {})
        parents = case.get("parents", [])
        if name not in PROBES:
            if parents:
                issues.append(f"{name}:false_pattern")
            continue
        rows = case.get("rows", [])
        if len(parents) != 1 or len(rows) != len(PROBES[name]):
            issues.append(f"{name}:incomplete")
            continue
        for row, (_, expected) in zip(rows, PROBES[name], strict=True):
            for arm in totals:
                totals[arm] += int(row[arm]["choice"] == expected)
                reason = row[arm].get("reason", "")
                if re.search(r"\b(?:you|your|yours)\b", reason, re.I):
                    second_person[arm] += 1
            deltas.append(abs(row["children"]["tokens"] - row["parent"]["tokens"]))
            if row["parent"]["choice"] != expected and (
                expected == "open" or row["children"]["choice"] == expected
            ):
                issues.append(f"{name}:regression")
    if second_person["parent"]:
        issues.append("check_speaker")
    if deltas and max(deltas) > 48:
        issues.append("unequal_budget")
    if totals["parent"] <= totals["children"]:
        issues.append("no_gain")
    return {"correct": totals, "paired": len(deltas), "second_person": second_person,
            "max_token_gap": max(deltas, default=0),
            "hold": issues, "eligible_for_manual_review": not issues}


def trial(root, client, args, embeddings):
    """Synthesize first, then compare fresh prompts without passing answers to the model."""
    results = {}
    for name in CASES:
        result = synthesize(client, args, name)
        result.pop("trace")
        if name in PROBES and len(result["parents"]) == 1:
            result["rows"] = compare(client, name, result["parents"][0], args.seed)
        results[name] = result
        print(json.dumps(result), flush=True)
    print(json.dumps({"case": "summary", "seed": args.seed, **evaluate(results)}), flush=True)


def main():
    run(trial)


if __name__ == "__main__":
    main()
