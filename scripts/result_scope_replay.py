"""Check a troubleshooting lead against direct, remembered and missing observations."""
from scripts.decision_observer_replay import PROBLEMS, observe
from scripts.overnight_replay import run


def trial(root, client, args, embeddings):
    """Keep the next step tentative as a cause, without denying independent confirmation."""
    for problem in PROBLEMS:
        for arm in ("known", "recall"):
            observe(root, client, args, problem, arm)
    observe(root, client, args, "scan", "empty")
    observe(root, client, args, "scan", "confirmed")


def main():
    run(trial)


if __name__ == "__main__":
    main()
