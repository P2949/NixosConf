"""Source identity of the Nix-evaluation runner: the CLI plus every module it executes.

A run records the SHA-256 of the CLI and of each support module; verification requires the exact
same module-key set and hashes. A recorded subset is never trusted, so splitting or editing any
executed module invalidates older evidence under this verifier. Verify such evidence with the
runner from the Git revision that produced it.
"""

import importlib
from pathlib import Path

import gc_compiler
import paired_statistics
import runtime
from nix_evaluation_util import digest

CLI = Path(__file__).with_name("nix_evaluation.py")
SPLIT_MODULES = {
    "nixEvaluationUtil": "nix_evaluation_util",
    "nixEvaluationAdmission": "nix_evaluation_admission",
    "nixEvaluationObservation": "nix_evaluation_observation",
    "nixEvaluationRun": "nix_evaluation_run",
    "nixEvaluationVerify": "nix_evaluation_verify",
    "nixEvaluationIdentity": "nix_evaluation_identity",
}


def support_modules(build):
    modules = {"runtime": runtime, "statistics": paired_statistics}
    if build.get("stage", {}).get("kind") == "gc-compiler-comparison":
        modules["gcCompiler"] = gc_compiler
    for key, name in SPLIT_MODULES.items():
        modules[key] = importlib.import_module(name)
    return modules


def runner_identity(build):
    return {
        "path": str(CLI.resolve()),
        "sha256": digest(CLI),
        "supportModules": {
            name: {
                "path": str(Path(module.__file__).resolve()),
                "sha256": digest(Path(module.__file__)),
            }
            for name, module in support_modules(build).items()
        },
    }


def require_runner_identity(recorded, build):
    expected = support_modules(build)
    modules = recorded.get("supportModules")
    if not isinstance(modules, dict) or set(modules) != set(expected):
        raise ValueError(
            "recorded runner layout differs from this verifier; verify with the runner "
            "from the Git revision that produced the evidence"
        )
    if recorded.get("sha256") != digest(CLI):
        raise ValueError("verification requires the recorded runner version")
    for name, module in expected.items():
        if modules[name].get("sha256") != digest(Path(module.__file__)):
            raise ValueError("verification support module identity mismatch")
