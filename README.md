# Linyaps Baseline Test Suite

This project provides a Python 3 baseline test program for Linyaps container
environments. It checks filesystem structure, filesystem permissions, built-in
commands, timezone availability, mount points, and /media mount propagation.

## Run Locally

```bash
PYTHONPATH=src python3 -m linyaps_baseline
PYTHONPATH=src python3 -m linyaps_baseline --format json
PYTHONPATH=src python3 -m linyaps_baseline --list-checks
```

Run a single check:

```bash
PYTHONPATH=src python3 -m linyaps_baseline --check timezone
PYTHONPATH=src python3 -m linyaps_baseline --check media_mount_propagation
```

## Add Checks

Add a function in `src/linyaps_baseline/checks.py` that returns `CheckResult`,
create a local result factory with `CheckResult.create("check_name")`, then
register it in `REGISTRY`. The CLI automatically exposes registered checks
through `--list-checks` and `--check`.

## Build As Linyaps App

```bash
ll-builder build
```

Validate the packaged application inside the Linyaps container:

```bash
ll-builder run
ll-builder run -- linyaps-baseline --format json
ll-builder run -- linyaps-baseline --check timezone
```
