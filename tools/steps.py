"""Extract one cumulative Forth job from the C chapters, without running it."""
import argparse
import sys

from edition import fences, published_files


# Each step adds definitions. Only the selected step's last line runs.
STEPS = ("emit", "digits", "literal", "pair", "math", "main", "locals",
         "branch", "loop", "functions")


def programs(blocks):
    definitions = []
    jobs = {}
    pending = False
    for where, info, body in blocks:
        language, tag, *rest = info
        kind, _, name = tag.partition("=")
        if kind not in ("step", "run"):
            continue
        if (language != "forth" or rest or not body.strip() or
                len(jobs) == len(STEPS) or name != STEPS[len(jobs)]):
            raise ValueError(f"{where}: invalid or out-of-order compiler step {info}")
        if kind == "step":
            definitions.append(body)
            pending = True
        else:
            if not pending:
                raise ValueError(f"{where}: missing definitions for {name}")
            jobs[name] = "\n".join([*definitions, body])
            pending = False
    if len(jobs) != len(STEPS):
        raise ValueError(f"missing compiler step or run line for {STEPS[len(jobs)]}")
    return jobs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=STEPS)
    args = parser.parse_args()
    jobs = programs(fences(published_files()))
    sys.stdout.buffer.write(jobs[args.step].encode())


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as exc:
        sys.exit(f"steps: {exc}")
