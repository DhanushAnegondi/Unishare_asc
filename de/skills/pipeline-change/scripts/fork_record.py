import argparse
import json
import statistics
import subprocess
import sys

MIN_RUNS = 3


def run(command):
    return subprocess.run(command, shell=True, capture_output=True, text=True)


def metric_from(stdout, metric):
    lines = [line for line in stdout.strip().splitlines() if line.strip()]
    if not lines:
        raise ValueError("arm printed nothing; its last line must be a JSON object of engine metrics")
    return float(json.loads(lines[-1])[metric])


def measure(arms, metric, runs, check=None, reset=None):
    results = []
    for name, command in arms:
        values, contract, failure, stderr = [], True, None, ""
        for _ in range(runs):
            if reset and run(reset).returncode != 0:
                raise SystemExit(f"reset failed before arm {name}")
            done = run(command)
            if done.returncode != 0:
                contract, failure, stderr = False, f"exit {done.returncode}", done.stderr.strip()[-500:]
                break
            try:
                values.append(metric_from(done.stdout, metric))
            except (ValueError, KeyError) as error:
                contract, failure, stderr = False, "no metric", str(error)
                break
            if check and run(check.replace("{arm}", name)).returncode != 0:
                contract, failure = False, "output breaks the contract"
                break
        results.append({"arm": name, "runs": values, "contract": contract, "failure": failure, "stderr": stderr})
    return results


def decide(results):
    alive = [r for r in results if r["contract"]]
    for r in alive:
        r["median"] = statistics.median(r["runs"])
        r["spread"] = max(r["runs"]) - min(r["runs"])
    if not alive:
        return None, "no arm kept the contract"
    best = min(alive, key=lambda r: r["median"])
    overlapping = [r for r in alive if r is best or min(r["runs"]) <= max(best["runs"])]
    if len(overlapping) == 1:
        return best["arm"], "beyond spread"
    return overlapping[0]["arm"], "tie, first listed"


def record(results, metric, cache, reverse_if):
    winner, basis = decide(results)
    numbers = "; ".join(
        f"{r['arm']} median {r['median']:g} spread {r['spread']:g}" if r["contract"] else f"{r['arm']} dropped ({r['failure']})"
        for r in results
    )
    return {
        "metric": metric,
        "cache": cache,
        "arms": results,
        "winner": winner,
        "basis": basis,
        "reverse_if": reverse_if,
        "decision": f"{metric}, {cache} cache: {numbers}. Keep {winner} ({basis}). Reverse if {reverse_if}.",
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run each arm several times on the same input, gate on the contract, pick by the engine's metric (lower wins).")
    parser.add_argument("--arm", action="append", required=True, help="name=shell command; list the arm with fewer moving parts first")
    parser.add_argument("--metric", required=True, help="key in the JSON object each arm prints as its last line")
    parser.add_argument("--runs", type=int, default=MIN_RUNS)
    parser.add_argument("--check", help="shell command, {arm} replaced by the arm name; exit 0 means the output keeps the contract")
    parser.add_argument("--reset", help="shell command run before every run so each starts from the same frozen state")
    parser.add_argument("--cache", required=True, choices=["cold", "warm"])
    parser.add_argument("--reverse-if", required=True, help="the condition that would reverse the decision")
    args = parser.parse_args(argv)
    if args.runs < MIN_RUNS:
        raise SystemExit(f"--runs below {MIN_RUNS} gives no spread to judge a difference against")
    arms = [tuple(item.split("=", 1)) for item in args.arm]
    if len(arms) < 2 or any(len(a) != 2 for a in arms):
        raise SystemExit("give at least two arms as name=command")
    outcome = record(measure(arms, args.metric, args.runs, args.check, args.reset), args.metric, args.cache, args.reverse_if)
    print(json.dumps(outcome, indent=2))
    return 0 if outcome["winner"] else 1


if __name__ == "__main__":
    sys.exit(main())
