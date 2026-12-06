"""The measured run: admission, paired observations and raw artifacts."""

import json
import os
from pathlib import Path
import shutil

import runtime
import gc_compiler
from paired_statistics import balanced_order, sample_plan, summarize
from nix_evaluation_admission import validate_corpus, validate_libraries
from nix_evaluation_identity import runner_identity
from nix_evaluation_observation import execute_observation
from nix_evaluation_util import command, digest, now


def run(spec_path, build_path, output, repository):
    os.umask(0o077)
    if output.resolve().is_relative_to(repository.resolve()):
        raise ValueError("evidence output must be outside source repository")
    output.mkdir(mode=0o700)  # Refuse to overwrite earlier evidence.
    (output / "raw").mkdir()
    (output / "state").mkdir()
    status = "failed"
    snapshot_counter = 0

    def save(name, value):
        (output / name).write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")

    def snapshot():
        nonlocal snapshot_counter
        value = runtime.capture()
        save(f"runtime-observed-{snapshot_counter:04d}.json", value)
        snapshot_counter += 1
        runtime.validate_control(
            value,
            build["workingStock"]["normal"],
            spec["physicalTarget"],
            build["workingStock"]["runtime"],
        )
        return value

    try:
        shutil.copyfile(spec_path, output / "specification.json")
        shutil.copyfile(build_path, output / "build-provenance.json")
        spec = json.loads(spec_path.read_text())
        build = json.loads(build_path.read_text())
        if spec["schemaVersion"] != 2 or build["schemaVersion"] != 1:
            raise ValueError("unsupported artifact version")
        if digest(spec_path) != build["specificationSha256"]:
            raise ValueError("specification/build hash mismatch")
        if (
            len(spec["workloads"]) != 1
            or spec["workloads"][0]["id"] != "repository-evaluation"
        ):
            raise ValueError("unsupported evaluation workload")
        if build["source"]["dirty"] or command(
            ["git", "-C", str(repository), "status", "--porcelain"]
        ):
            raise ValueError("measurement requires clean source")
        revision = command(["git", "-C", str(repository), "rev-parse", "HEAD"])
        if revision != build["source"]["revision"]:
            raise ValueError("source/build revision mismatch")
        source_tree = command(
            ["git", "-C", str(repository), "rev-parse", "HEAD^{tree}"]
        )
        if digest(repository / "flake.lock") != build["source"]["lockSha256"]:
            raise ValueError("source/build lock mismatch")
        if build["evaluatedSystem"]["output"] != build["workingStock"]["normal"]:
            raise ValueError("evaluated system differs from stock control")
        if (
            build["source"]["lockSha256"] != build["workingStock"]["lockSha256"]
            or build["selectedNixpkgsRevision"]
            != build["workingStock"]["nixpkgsRevision"]
        ):
            raise ValueError("working-stock lock/input mismatch")
        if (
            build["evaluatedPersistentRoot"]["output"]
            != build["workingStock"]["persistentRoot"]
        ):
            raise ValueError("persistent-root control mismatch")
        if build["stage"] != spec["stage"]:
            raise ValueError("spec/build stage mismatch")
        targets = {x["id"]: x for x in spec["targets"]}
        if set(targets) != {"stock", "candidate"} or any(
            x["kind"] != "package" for x in targets.values()
        ):
            raise ValueError(
                "evaluation runner supports exactly stock/candidate package targets"
            )
        attributes = (
            gc_compiler.target_attributes(build)
            if build["stage"]["kind"] == "gc-compiler-comparison"
            else {
                key: value["flakeAttribute"] for key, value in build["packages"].items()
            }
        )
        if any(attributes[key] != value["attribute"] for key, value in targets.items()):
            raise ValueError("target attribute/build mismatch")
        if build.get("targetExpression") is not None:
            expression = repository / gc_compiler.expression_path(build)
            gc_compiler.validate_expression_file(build, expression)
            shutil.copyfile(expression, output / "source-expression.nix")
        binaries = {
            key: Path(value["output"]) / "bin/nix-evaluation"
            for key, value in build["packages"].items()
        }
        libraries = validate_libraries(build)
        consumer = (
            Path(build["consumer"]["output"]) / build["consumer"]["executable"]
        ).resolve(strict=True)
        corpus = Path(build["workloadCorpus"]["output"])
        corpus_identity = validate_corpus(corpus, consumer)
        if "compilerComparison" in build:
            gc_compiler.validate_benchmark(build, corpus_identity)
        shutil.copyfile(corpus, output / "corpus.json")
        measured_inputs = {
            "binaries": {
                key: {"path": str(path), "sha256": digest(path)}
                for key, path in binaries.items()
            },
            "libraries": {
                key: {"path": str(path), "sha256": digest(path)}
                for key, path in libraries.items()
            },
            "consumer": {"path": str(consumer), "sha256": digest(consumer)},
            "corpus": {
                "path": str(corpus),
                "sha256": digest(corpus),
                "identity": corpus_identity,
            },
        }
        run_id = output.name
        if not run_id.startswith(spec["id"] + "-") or not run_id.endswith(
            "-" + revision[:7]
        ):
            raise ValueError(
                "run directory must identify experiment, UTC time and source revision"
            )
        execution = {
            "schemaVersion": 1,
            "kind": "nixos-experiment-execution",
            "runId": run_id,
            "sourceCommit": revision,
            "sourceTree": source_tree,
            "startedAt": now(),
            "specificationSha256": digest(spec_path),
            "buildProvenanceSha256": digest(build_path),
            "runner": runner_identity(build),
            "measuredInputs": measured_inputs,
        }
        save("execution.json", execution)
        before = snapshot()
        save("runtime-before.json", before)
        observations = []
        summaries = {}
        for workload in spec["workloads"]:
            if (
                workload["executable"] != "bin/nix-evaluation"
                or workload["corpusId"] != build["workloadCorpus"]["id"]
            ):
                raise ValueError("unsupported command/corpus contract")
            if set(x["id"] for x in workload["metrics"]) != {
                "wallTime",
                "cpuTime",
            }:
                raise ValueError("unsupported metric contract")

            def measure(variant, phase, pair, position):
                start = snapshot()
                runtime.validate_interval(before, start)
                name = f"{workload['id']}-{phase}-{pair}-{position}-{variant}"
                save("raw/" + name + "-runtime.json", {"before": start})
                expected_arguments = [
                    "flake",
                    "check",
                    "@source@",
                    "--offline",
                    "--no-build",
                    "--no-write-lock-file",
                    "--no-eval-cache",
                ]
                if workload["arguments"] != expected_arguments or any(
                    metric["direction"] != "lower-is-better"
                    for metric in workload["metrics"]
                ):
                    raise ValueError("unsupported evaluation argument/metric contract")
                argv = [
                    "taskset",
                    "-c",
                    str(workload["cpu"]),
                    str(binaries[variant]),
                    *[
                        corpus_identity["source"]["path"]
                        if item == "@source@"
                        else item
                        for item in workload["arguments"]
                    ],
                ]
                started = now()
                try:
                    metrics = execute_observation(
                        argv,
                        output / "state" / name,
                        consumer,
                        libraries[variant],
                        output / "raw" / name,
                    )
                finally:
                    end = runtime.capture()
                    save(
                        "raw/" + name + "-runtime.json", {"before": start, "after": end}
                    )
                    runtime.validate_control(
                        end,
                        build["workingStock"]["normal"],
                        spec["physicalTarget"],
                        build["workingStock"]["runtime"],
                    )
                    runtime.validate_interval(start, end)
                    runtime.validate_interval(before, end)
                if metrics["wallTime"] < workload["minimumSeconds"]:
                    raise ValueError("evaluation was shorter than the declared minimum")
                record = {
                    "workload": workload["id"],
                    "phase": phase,
                    "pair": pair,
                    "position": position,
                    "variant": variant,
                    "startedAt": started,
                    "finishedAt": now(),
                    "argv": argv,
                    "metrics": metrics,
                }
                observations.append(record)
                with (output / "observations.jsonl").open("a") as stream:
                    stream.write(json.dumps(record, sort_keys=True) + "\n")
                return record["metrics"]

            for index in range(workload["warmupRuns"]):
                for position, variant in enumerate(("stock", "candidate")):
                    measure(variant, "warmup", index, position)
            sampling = workload["sampling"]

            def pairs(phase, count, seed):
                result = {metric["id"]: [] for metric in workload["metrics"]}
                for index, order in enumerate(balanced_order(count, seed)):
                    values = {}
                    for position, variant in enumerate(order):
                        variant = "stock" if variant == "control" else variant
                        values[variant] = measure(variant, phase, index, position)
                    for metric in result:
                        result[metric].append(
                            (values["stock"][metric], values["candidate"][metric])
                        )
                return result

            pilot = pairs("pilot", sampling["pilotPairs"], sampling["orderSeed"])
            plans = {
                m["id"]: sample_plan(
                    pilot[m["id"]],
                    m["direction"],
                    sampling["targetDeltaHalfWidth"],
                    sampling["minimumPairs"],
                    sampling["maximumPairs"],
                )
                for m in workload["metrics"]
            }
            count = max(plan["measurementPairs"] for plan in plans.values())
            measured = pairs("measurement", count, sampling["orderSeed"] + 1)
            summaries[workload["id"]] = {
                "samplingDecision": plans,
                "pilotPairs": sampling["pilotPairs"],
                "measurementPairs": count,
                "metrics": {
                    m["id"]: summarize(
                        measured[m["id"]],
                        m["direction"],
                        sampling["effectThreshold"],
                        sampling["orderSeed"],
                    )
                    for m in workload["metrics"]
                },
            }
        if (
            command(["git", "-C", str(repository), "status", "--porcelain"])
            or command(["git", "-C", str(repository), "rev-parse", "HEAD"]) != revision
        ):
            raise ValueError("source changed during measurement")
        if (
            any(
                digest(Path(value["path"])) != value["sha256"]
                for value in measured_inputs["binaries"].values()
            )
            or digest(corpus) != measured_inputs["corpus"]["sha256"]
            or digest(consumer) != measured_inputs["consumer"]["sha256"]
            or any(
                digest(path) != measured_inputs["libraries"][key]["sha256"]
                for key, path in libraries.items()
            )
        ):
            raise ValueError("measured input changed during measurement")
        validate_corpus(corpus, consumer)
        if "compilerComparison" in build:
            validate_libraries(build)
        after = snapshot()
        save("runtime-after.json", after)
        runtime.validate_interval(before, after)
        save(
            "results.json",
            {
                "schemaVersion": 1,
                "kind": "nixos-experiment-results",
                "runId": run_id,
                "finishedAt": now(),
                "summaries": summaries,
                "observations": observations,
            },
        )
        execution["finishedAt"] = now()
        save("execution.json", execution)
        status = "complete"
    finally:
        files = {
            str(path.relative_to(output)): digest(path)
            for path in sorted(output.rglob("*"))
            if path.is_file() and path.relative_to(output).parts[0] != "state"
        }
        save(
            "artifact-index.json",
            {
                "schemaVersion": 1,
                "kind": "nixos-experiment-artifact-index",
                "runId": output.name,
                "status": status,
                "finishedAt": now(),
                "sha256": files,
            },
        )
