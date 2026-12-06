"""Corpus and library admission for the Nix-evaluation runner."""

import json
from pathlib import Path

import gc_compiler
from nix_evaluation_util import command, digest


def validate_corpus(path, nix):
    corpus = json.loads(path.read_text())
    if (
        corpus.get("kind") != "nixos-nix-evaluation-corpus"
        or corpus.get("schemaVersion") != 1
    ):
        raise ValueError("unsupported evaluation corpus")
    source = corpus["source"]
    root = Path(source["path"])
    lock = json.loads((root / "flake.lock").read_text())
    if digest(root / "flake.lock") != source["lockSha256"]:
        raise ValueError("corpus lock hash mismatch")
    nodes = {
        key: node["locked"] for key, node in lock["nodes"].items() if "locked" in node
    }
    if set(nodes) != set(corpus["inputs"]):
        raise ValueError("corpus input graph mismatch")
    for key, node in nodes.items():
        recorded = corpus["inputs"][key]
        if recorded["narHash"] != node["narHash"] or recorded["revision"] != node.get(
            "rev"
        ):
            raise ValueError("corpus input identity mismatch")
    for item in [source, *corpus["inputs"].values()]:
        tree = Path(item["path"])
        if tree.parent != Path("/nix/store") or not tree.is_dir():
            raise ValueError("corpus source is not a realized store tree")
        actual = command(
            [
                str(nix),
                "--extra-experimental-features",
                "nix-command",
                "hash",
                "path",
                "--type",
                "sha256",
                "--sri",
                str(tree),
            ]
        )
        if actual != item["narHash"]:
            raise ValueError("corpus source NAR hash mismatch")
    return corpus


def validate_libraries(build):
    if build.get("kind") != "nixos-nix-evaluation-build":
        raise ValueError("unsupported evaluation build manifest")
    if build.get("stage", {}).get("kind") == "gc-compiler-comparison":
        return gc_compiler.validate_measurement(build)
    if "compilerComparison" in build:
        raise ValueError("compiler comparison requires an explicit compiler stage")
    if build["collectorPolicy"] != {
        "enableLargeConfig": True,
        "initialMarkStackSize": 1048576,
    }:
        raise ValueError("collector policy mismatch")
    stock, candidate = (build["libraries"][key] for key in ("stock", "candidate"))
    for key in ("source", "version", "configureFlags", "makeFlags"):
        if stock[key] != candidate[key]:
            raise ValueError("GC policy/source changed alongside CPU targeting")
    if (
        "--enable-large-config" not in stock["configureFlags"]
        or "CFLAGS_EXTRA=-DINITIAL_MARK_STACK_SIZE=1048576" not in stock["makeFlags"]
    ):
        raise ValueError("Nix collector settings missing")
    stage = build["stage"]["parameters"]
    expected = f"-march={stage['march']} -mtune={stage['mtune']}"
    if stock["compileFlags"].strip() or candidate["compileFlags"].strip() != expected:
        raise ValueError("unexpected GC compile flags")
    if stage["packageAllowList"] != ["boehm-gc"]:
        raise ValueError("GC package allow-list mismatch")
    if any(
        Path(value["output"]).parent != Path("/nix/store")
        for value in build["libraries"].values()
    ):
        raise ValueError("GC package is not a store output")
    return {
        key: (Path(value["output"]) / "lib/libgc.so.1").resolve(strict=True)
        for key, value in build["libraries"].items()
    }
