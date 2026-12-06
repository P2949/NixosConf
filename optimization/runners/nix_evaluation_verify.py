"""Independent verification of a recorded run from its raw data."""

import json
import math
from pathlib import Path

import runtime
import gc_compiler
from paired_statistics import balanced_order, sample_plan, summarize
from nix_evaluation_admission import validate_corpus, validate_libraries
from nix_evaluation_identity import require_runner_identity
from nix_evaluation_util import digest


def verify(output):
    def read(name):
        return json.loads((output / name).read_text())

    index = read("artifact-index.json")
    if index.get("status") != "complete":
        raise ValueError("evidence run is not complete")
    actual_files = {
        str(path.relative_to(output))
        for path in output.rglob("*")
        if path.is_file()
        and path.relative_to(output).parts[0] != "state"
        and str(path.relative_to(output)) != "artifact-index.json"
    }
    if set(index["sha256"]) != actual_files:
        raise ValueError("artifact index file set mismatch")
    for name, expected in index["sha256"].items():
        path = output / name
        if not path.resolve().is_relative_to(output.resolve()) or path.is_symlink():
            raise ValueError("artifact path escapes evidence directory")
        if digest(path) != expected:
            raise ValueError("artifact hash mismatch: " + name)
    spec, build, execution, results = [
        read(name)
        for name in (
            "specification.json",
            "build-provenance.json",
            "execution.json",
            "results.json",
        )
    ]
    if (
        digest(output / "specification.json") != build["specificationSha256"]
        or digest(output / "specification.json") != execution["specificationSha256"]
    ):
        raise ValueError("specification identity mismatch")
    if digest(output / "build-provenance.json") != execution["buildProvenanceSha256"]:
        raise ValueError("build identity mismatch")
    if (
        build["source"]["dirty"]
        or execution["sourceCommit"] != build["source"]["revision"]
    ):
        raise ValueError("source identity mismatch")
    if (
        len(spec["workloads"]) != 1
        or spec["workloads"][0]["id"] != "repository-evaluation"
    ):
        raise ValueError("unsupported evaluation workload")
    if build["stage"] != spec["stage"]:
        raise ValueError("stage identity mismatch")
    if build.get("targetExpression") is not None:
        attributes = gc_compiler.target_attributes(build)
        if attributes != {
            target["id"]: target["attribute"] for target in spec["targets"]
        }:
            raise ValueError("expression target identity mismatch")
        gc_compiler.validate_expression_file(build, output / "source-expression.nix")
    if any(value["runId"] != output.name for value in (index, execution, results)):
        raise ValueError("run identity mismatch")
    require_runner_identity(execution["runner"], build)
    measured = execution["measuredInputs"]
    libraries = validate_libraries(build)
    consumer = (
        Path(build["consumer"]["output"]) / build["consumer"]["executable"]
    ).resolve(strict=True)
    if str(consumer) != measured["consumer"]["path"]:
        raise ValueError("consumer identity mismatch")
    for key, path in libraries.items():
        if str(path) != measured["libraries"][key]["path"]:
            raise ValueError("GC identity mismatch")
    for item in [
        measured["consumer"],
        *measured["binaries"].values(),
        *measured["libraries"].values(),
    ]:
        if digest(Path(item["path"])) != item["sha256"]:
            raise ValueError("measured executable/library hash mismatch")
    if digest(output / "corpus.json") != measured["corpus"]["sha256"]:
        raise ValueError("corpus artifact hash mismatch")
    if (
        validate_corpus(output / "corpus.json", consumer)
        != measured["corpus"]["identity"]
    ):
        raise ValueError("corpus identity mismatch")
    if "compilerComparison" in build:
        gc_compiler.validate_benchmark(build, measured["corpus"]["identity"])

    anchor = read("runtime-before.json")

    def runtime_pair(value):
        for snapshot in (value["before"], value["after"]):
            runtime.validate_control(
                snapshot,
                build["workingStock"]["normal"],
                spec["physicalTarget"],
                build["workingStock"]["runtime"],
            )
            runtime.validate_interval(anchor, snapshot)
        runtime.validate_interval(value["before"], value["after"])

    runtime_pair(
        {"before": read("runtime-before.json"), "after": read("runtime-after.json")}
    )
    observations = [
        json.loads(line)
        for line in (output / "observations.jsonl").read_text().splitlines()
    ]
    if observations != results["observations"]:
        raise ValueError("results/observations mismatch")
    workload = spec["workloads"][0]
    expected_arguments = [
        "flake",
        "check",
        "@source@",
        "--offline",
        "--no-build",
        "--no-write-lock-file",
        "--no-eval-cache",
    ]
    if (
        workload["arguments"] != expected_arguments
        or workload["executable"] != "bin/nix-evaluation"
    ):
        raise ValueError("evaluation command contract mismatch")
    if {metric["id"] for metric in workload["metrics"]} != {
        "wallTime",
        "cpuTime",
    } or any(
        metric["direction"] != "lower-is-better" for metric in workload["metrics"]
    ):
        raise ValueError("evaluation metric contract mismatch")
    cursor = 0
    previous_finished = None

    def observation(phase, pair, position, variant):
        nonlocal cursor, previous_finished
        if cursor >= len(observations):
            raise ValueError("missing complete observation")
        record = observations[cursor]
        cursor += 1
        if (
            record["workload"],
            record["phase"],
            record["pair"],
            record["position"],
            record["variant"],
        ) != (workload["id"], phase, pair, position, variant):
            raise ValueError("observation ordering mismatch")
        name = f"{workload['id']}-{phase}-{pair}-{position}-{variant}"
        receipt = read("raw/" + name + ".receipt.json")
        expected_argv = [
            "taskset",
            "-c",
            str(workload["cpu"]),
            measured["binaries"][variant]["path"],
            *[
                measured["corpus"]["identity"]["source"]["path"]
                if item == "@source@"
                else item
                for item in expected_arguments
            ],
        ]
        if record["argv"] != expected_argv or receipt["argv"] != expected_argv:
            raise ValueError("observed command identity mismatch")
        if receipt["returncode"] != 0 or "error" in receipt:
            raise ValueError("failed command entered accepted results")
        state = Path(receipt["stateDirectory"])
        environment = receipt["environment"]
        expected_environment = {
            "PATH": environment["PATH"],
            "LC_ALL": "C",
            "TZ": "UTC",
            "HOME": str(state / "home"),
            "XDG_CACHE_HOME": str(state / "cache"),
            "XDG_CONFIG_HOME": str(state / "config"),
            "XDG_STATE_HOME": str(state / "state"),
            "NIX_USER_CONF_FILES": "/dev/null",
            "NIX_CONF_DIR": str(state / "config"),
            "NIX_CONFIG": "experimental-features = nix-command flakes\naccept-flake-config = false\n",
        }
        if (
            state.name != name
            or state.parent.name != "state"
            or state.parent.parent.name != execution["runId"]
            or environment != expected_environment
        ):
            raise ValueError("observation environment identity mismatch")
        binding = receipt["binding"]
        if binding["executable"] != str(consumer) or binding["gcMappings"] != [
            str(libraries[variant])
        ]:
            raise ValueError("observed process binding mismatch")
        metrics = {
            "wallTime": receipt["monotonicEnd"] - receipt["monotonicStart"],
            "cpuTime": sum(receipt["childUsageAfter"].values())
            - sum(receipt["childUsageBefore"].values()),
        }
        if (
            metrics != record["metrics"]
            or metrics != receipt["metrics"]
            or any(not math.isfinite(value) or value <= 0 for value in metrics.values())
        ):
            raise ValueError("raw timing reconstruction mismatch")
        if metrics["wallTime"] < workload["minimumSeconds"]:
            raise ValueError("short observation")
        if previous_finished is not None and record["startedAt"] < previous_finished:
            raise ValueError("overlapping observations")
        previous_finished = record["finishedAt"]
        if not (
            record["startedAt"]
            <= receipt["startedAt"]
            <= binding["observedAt"]
            <= receipt["finishedAt"]
            <= record["finishedAt"]
        ):
            raise ValueError("observation timestamp order mismatch")
        runtime_pair(read("raw/" + name + "-runtime.json"))
        return metrics

    for pair in range(workload["warmupRuns"]):
        for position, variant in enumerate(("stock", "candidate")):
            observation("warmup", pair, position, variant)

    def pairs(phase, count, seed):
        values = {metric["id"]: [] for metric in workload["metrics"]}
        for pair, order in enumerate(balanced_order(count, seed)):
            one = {}
            for position, variant in enumerate(order):
                variant = "stock" if variant == "control" else variant
                one[variant] = observation(phase, pair, position, variant)
            for metric in values:
                values[metric].append((one["stock"][metric], one["candidate"][metric]))
        return values

    sampling = workload["sampling"]
    pilot = pairs("pilot", sampling["pilotPairs"], sampling["orderSeed"])
    plans = {
        metric["id"]: sample_plan(
            pilot[metric["id"]],
            metric["direction"],
            sampling["targetDeltaHalfWidth"],
            sampling["minimumPairs"],
            sampling["maximumPairs"],
        )
        for metric in workload["metrics"]
    }
    count = max(plan["measurementPairs"] for plan in plans.values())
    measured_pairs = pairs("measurement", count, sampling["orderSeed"] + 1)
    reconstructed = {
        workload["id"]: {
            "samplingDecision": plans,
            "pilotPairs": sampling["pilotPairs"],
            "measurementPairs": count,
            "metrics": {
                metric["id"]: summarize(
                    measured_pairs[metric["id"]],
                    metric["direction"],
                    sampling["effectThreshold"],
                    sampling["orderSeed"],
                )
                for metric in workload["metrics"]
            },
        }
    }
    if cursor != len(observations) or results["summaries"] != reconstructed:
        raise ValueError("measurement/statistics reconstruction mismatch")
    return reconstructed
