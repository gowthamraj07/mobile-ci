#!/usr/bin/env python3
"""Tests for pr-check.yml's "Resolve Android tasks" step.

Under AGP 9 a Compose Multiplatform app is two Gradle modules: the KMP library
(`composeApp`, where the iOS tasks and the Android host tests live) and the Android
application (`androidApp`, which lints and assembles), and the host-test / Roborazzi
tasks are renamed (`testAndroidHostTest`, `verifyRoborazziAndroidHostTest`). The step
maps the optional inputs to task paths. Every input defaults to the pre-AGP 9 shape,
because consumers pin the moving `v1` tag: an app that passes nothing must get exactly
the tasks it got before.

    python3 tests/test_android_tasks.py
"""

import os
import pathlib
import subprocess
import sys
import tempfile

import yaml

WORKFLOW = pathlib.Path(__file__).resolve().parent.parent / ".github/workflows/pr-check.yml"
STEP_NAME = "Resolve Android tasks"


def step() -> dict:
    doc = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    for s in doc["jobs"]["build"]["steps"]:
        if s.get("name") == STEP_NAME:
            return s
    raise AssertionError(f"No step named {STEP_NAME!r} in the build job of {WORKFLOW}")


def resolve(module="composeApp", app_module="", unit="", screenshot="") -> dict:
    with tempfile.NamedTemporaryFile("r", delete=False) as out:
        path = out.name
    try:
        result = subprocess.run(
            ["bash", "-e", "-c", step()["run"]],
            env={"PATH": "/usr/bin:/bin:/usr/local/bin", "GITHUB_OUTPUT": path,
                 "ANDROID_MODULE": module, "ANDROID_APP_MODULE": app_module,
                 "UNIT_TEST_TASK": unit, "SCREENSHOT_TASK": screenshot},
            capture_output=True, text=True,
        )
        assert result.returncode == 0, result.stderr
        return dict(line.split("=", 1) for line in pathlib.Path(path).read_text().splitlines() if "=" in line)
    finally:
        os.unlink(path)


CASES = [
    ("defaults: one module, pre-AGP 9 task names", {},
     {"app-module": "composeApp", "lint": ":composeApp:lintDebug", "assemble": ":composeApp:assembleDebug",
      "unit": ":composeApp:testDebugUnitTest", "screenshot": ":composeApp:verifyRoborazziDebug"}),
    ("renamed single module keeps working", {"module": "app"},
     {"app-module": "app", "lint": ":app:lintDebug", "assemble": ":app:assembleDebug",
      "unit": ":app:testDebugUnitTest", "screenshot": ":app:verifyRoborazziDebug"}),
    ("AGP 9 split: app module lints and assembles", {"app_module": "androidApp"},
     {"app-module": "androidApp", "lint": ":androidApp:lintDebug", "assemble": ":androidApp:assembleDebug",
      "unit": ":composeApp:testDebugUnitTest", "screenshot": ":composeApp:verifyRoborazziDebug"}),
    ("AGP 9 split: library test task names", {"app_module": "androidApp", "unit": "testAndroidHostTest",
                                              "screenshot": "verifyRoborazziAndroidHostTest"},
     {"app-module": "androidApp", "lint": ":androidApp:lintDebug", "assemble": ":androidApp:assembleDebug",
      "unit": ":composeApp:testAndroidHostTest", "screenshot": ":composeApp:verifyRoborazziAndroidHostTest"}),
    ("a qualified task path is used as given", {"app_module": "androidApp", "unit": ":shared:allTests"},
     {"unit": ":shared:allTests"}),
]


def main() -> int:
    failures = 0
    for name, kwargs, expected in CASES:
        got = resolve(**kwargs)
        wrong = {k: (v, got.get(k)) for k, v in expected.items() if got.get(k) != v}
        print(("FAIL " if wrong else "ok   ") + name + (f"  {wrong}" if wrong else ""))
        failures += bool(wrong)

    # Every Android step must take its task from the resolver, not build its own path.
    runs = "\n".join(s.get("run", "") for s in yaml.safe_load(WORKFLOW.read_text())["jobs"]["build"]["steps"])
    for hardcoded in (":lintDebug", ":testDebugUnitTest", ":verifyRoborazziDebug", ":assembleDebug"):
        if "inputs.android-module }}" + hardcoded in runs:
            print(f"FAIL a step still hard-codes {hardcoded}")
            failures += 1
    print(f"\n{failures} check(s) failed." if failures else f"\nAll {len(CASES)} Android-task cases passed.")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
