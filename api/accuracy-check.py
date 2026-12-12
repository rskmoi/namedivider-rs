#!/usr/bin/env python3
"""Accuracy check for the namedivider API against the public 10,000-name dataset.

Dataset: benchmark/sample.csv from glassmonkey/seimei (MIT License),
generated with an anonymous personal information generator.
Pinned to a commit so the dataset cannot change under the check.

Usage: accuracy-check.py [base_url] [--errors-out PATH]
       (default base_url http://localhost:8000)
Exit code is non-zero if accuracy falls below the thresholds below.
Thresholds sit just below the first real-data baseline measured against the
published 0.4.0 image on 2026-12-13 (basic 99.50%, gbdt 99.94%), so a
regression such as losing the embedded family-name data (gbdt 99.66% with
dummy data) fails the check.
With --errors-out, every mis-split is also written to PATH as Markdown,
so a manual run leaves the error list behind for inspection.
"""
import argparse
import json
import sys
import time
import urllib.error
import urllib.request

DATASET_URL = (
    "https://raw.githubusercontent.com/glassmonkey/seimei/"
    "279fffccd33c53e57f02243eba4769001e8720cf/benchmark/sample.csv"
)
THRESHOLDS = {"basic": 0.993, "gbdt": 0.9985}
BATCH = 1000  # API limit per request


def load_dataset():
    with urllib.request.urlopen(DATASET_URL, timeout=30) as response:
        text = response.read().decode("utf-8")
    pairs = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        family, _, given = line.partition(" ")
        pairs.append((family, given))
    return pairs


def divide(base_url, names, mode):
    payload = json.dumps({"names": names, "mode": mode}).encode()
    request = urllib.request.Request(
        base_url + "/divide", data=payload,
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read())["divided_names"]


def wait_for_api(base_url, timeout=60):
    """Wait until /health answers, so the check can start right after
    `docker run` without racing container startup."""
    deadline = time.monotonic() + timeout
    while True:
        try:
            with urllib.request.urlopen(base_url + "/health", timeout=5):
                return
        except urllib.error.HTTPError:
            return  # server is up, even if /health itself errors
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if time.monotonic() >= deadline:
                raise SystemExit(
                    f"API at {base_url} did not come up within {timeout}s; "
                    "is the container running?")
            time.sleep(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base_url", nargs="?", default="http://localhost:8000")
    parser.add_argument("--errors-out", metavar="PATH",
                        help="write every mis-split to PATH as Markdown")
    args = parser.parse_args()

    wait_for_api(args.base_url)
    load_start = time.monotonic()
    pairs = load_dataset()
    print(f"dataset: {len(pairs)} names "
          f"(loaded in {time.monotonic() - load_start:.2f}s)")
    failed = False
    error_sections = []
    total_start = time.monotonic()
    for mode, threshold in THRESHOLDS.items():
        correct = 0
        errors = []
        mode_start = time.monotonic()
        for i in range(0, len(pairs), BATCH):
            chunk = pairs[i:i + BATCH]
            batch_start = time.monotonic()
            results = divide(args.base_url, [f + g for f, g in chunk], mode)
            print(f"  {mode} batch {i // BATCH + 1}: {len(chunk)} names "
                  f"in {time.monotonic() - batch_start:.3f}s")
            if len(results) != len(chunk):
                raise RuntimeError(
                    f"{mode}: API returned {len(results)} results "
                    f"for {len(chunk)} names")
            for (family, given), result in zip(chunk, results):
                if result["family"] == family and result["given"] == given:
                    correct += 1
                else:
                    score = result.get("score")
                    suffix = f" (score {score:.3f})" if isinstance(
                        score, (int, float)) else ""
                    errors.append(
                        f"正解 {family} {given} → "
                        f"予測 {result['family']} {result['given']}{suffix}")
        accuracy = correct / len(pairs)
        status = "OK" if accuracy >= threshold else "BELOW THRESHOLD"
        if accuracy < threshold:
            failed = True
        elapsed = time.monotonic() - mode_start
        print(f"{mode}: {correct}/{len(pairs)} = {accuracy:.4%} "
              f"(threshold {threshold:.2%}) {status}, errors {len(errors)} "
              f"[{elapsed:.2f}s, {len(pairs) / elapsed:,.0f} names/s, "
              f"{elapsed / len(pairs) * 1000:.3f} ms/name]")
        error_sections.append((mode, accuracy, errors))
    print(f"total: {time.monotonic() - total_start:.2f}s "
          f"for {len(THRESHOLDS)} modes x {len(pairs)} names")

    if args.errors_out:
        lines = ["# accuracy-check 誤り一覧", ""]
        for mode, accuracy, errors in error_sections:
            lines.append(f"## {mode}: {accuracy:.4%}（誤り {len(errors)} 件）")
            lines.append("")
            lines.extend(f"- {error}" for error in errors)
            lines.append("")
        with open(args.errors_out, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        print(f"errors written to {args.errors_out}")

    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
