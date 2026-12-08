#!/usr/bin/env python3
"""Frozen, foreground demultiplex execution for a supervising SeqWatch client.

No scheduling or recovery is performed here. A persisted launch marker fences a
second invocation; the supervisor reconciles any interrupted process.
"""
from __future__ import annotations

import csv
import fcntl
import gzip
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from xml.etree import ElementTree
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

UPSTREAM_COMMIT = "4d0c98aa2c4ebe5b3a4aafcee48760d70ee991ca"
UPSTREAM_URL = "https://github.com/MoSafi2/demultiplexing_prefect"
HERE = Path(__file__).resolve().parent
# Pinned upstream normalizes both vendors to this Illumina-compatible shape.
FASTQ_NAME = re.compile(
    r"^(?P<sample>[A-Za-z0-9_.-]+?)(?:_S(?P<ordinal>\d+))?"
    r"(?:_L(?P<lane>\d{3}))?_R(?P<read>[12])(?:_(?P<chunk>\d{3}))?"
    r"\.(?:fastq|fq)(?:\.gz)?$", re.I)


def atomic_json(path: Path, payload: dict[str, Any], *, shared: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".demultiplex-", dir=path.parent)
    try:
        if shared:
            if path.exists():
                mode = path.stat().st_mode & 0o777
            else:
                mask = os.umask(0)
                os.umask(mask)
                mode = 0o666 & ~mask
            os.fchmod(fd, mode)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, sort_keys=True, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
        directory_fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


class Events:
    def __init__(self, path: Path, execution_id: str):
        self.path, self.execution_id, self.sequence = path, execution_id, 0

    def emit(self, stage: str, event: str) -> None:
        self.sequence += 1
        payload = dict(schema_version=1, execution_id=self.execution_id,
                       sequence=self.sequence, stage=stage, event=event,
                       timestamp=datetime.now(timezone.utc).isoformat())
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, sort_keys=True) + "\n")
            handle.flush()
            os.fsync(handle.fileno())


def checked_json(path: Path) -> dict[str, Any]:
    if path.stat().st_size > 16 * 1024 * 1024:
        raise ValueError(f"Oversized metadata: {path.name}")
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"Expected object: {path.name}")
    return payload


def contained_file(value: Any, root: Path) -> Path:
    if not isinstance(value, str) or not value:
        raise ValueError("Missing required output path")
    path = Path(value)
    path = (root / path if not path.is_absolute() else path).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError("Output path is missing or outside the result root")
    return path


def first_record(path: Path, allow_empty: bool) -> bool:
    """Check a bounded first record, not full-file integrity or scientific QC."""
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="ascii") as handle:
        lines = [handle.readline(1024 * 1024) for _ in range(4)]
    if not any(lines):
        if allow_empty:
            return False
        raise ValueError("Empty FASTQ requires explicit allow_empty_fastq policy")
    if (not all(line.endswith("\n") for line in lines)
            or not lines[0].startswith("@") or not lines[2].startswith("+")
            or len(lines[1].rstrip("\r\n")) != len(lines[3].rstrip("\r\n"))):
        raise ValueError("Malformed FASTQ first record")
    return True


def manifest_samples(path: Path) -> list[tuple[set[str], str]]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.reader(handle))
    start = next((i for i, row in enumerate(rows) if row and row[0].strip().lower()
                  in {"[data]", "[bclconvert_data]", "[samples]"}), None)
    if start is None or start + 1 >= len(rows):
        raise ValueError("Samplesheet has no supported sample table")
    header = [value.strip() for value in rows[start + 1]]
    columns = [i for i, name in enumerate(header)
               if name in {"Sample_ID", "Sample_Name", "SampleName"}]
    project_column = next((i for i, name in enumerate(header)
                           if name in {"Sample_Project", "Project"}), None)
    if not columns:
        raise ValueError("Samplesheet has no supported sample identity column")
    samples = []
    for row in rows[start + 2:]:
        if row and row[0].strip().startswith("["):
            break
        if not any(value.strip() for value in row):
            continue
        aliases = {row[i].strip() for i in columns if i < len(row) and row[i].strip()}
        if not aliases:
            raise ValueError("Samplesheet contains an empty sample identity")
        project = row[project_column].strip() if project_column is not None and project_column < len(row) else ""
        samples.append((aliases, project))
    if not samples:
        raise ValueError("Samplesheet contains no samples")
    return samples


def expected_reads(env: dict[str, str]) -> int:
    raw = Path(env["BCL_DIR"])
    if env["PLATFORM"] == "aviti":
        cycles = checked_json(raw / "RunParameters.json").get("Cycles", {})
        if (not isinstance(cycles, dict) or type(cycles.get("R1")) is not int or cycles["R1"] < 1
                or type(cycles.get("R2", 0)) is not int or cycles.get("R2", 0) < 0):
            raise ValueError("Raw metadata has no valid biological R1 recipe")
        return 2 if cycles.get("R2", 0) > 0 else 1
    path = raw / "RunInfo.xml"
    if path.stat().st_size > 8 * 1024 * 1024:
        raise ValueError("RunInfo exceeds the metadata size limit")
    contents = path.read_bytes()
    if b"<!DOCTYPE" in contents.upper():
        raise ValueError("RunInfo DTD is unsupported")
    reads = ElementTree.fromstring(contents).findall(".//Reads/Read")
    if any(read.get("IsIndexedRead", "N").upper() not in {"Y", "N"}
           or int(read.get("NumCycles", "0")) < 1 for read in reads):
        raise ValueError("Raw metadata contains an invalid read recipe")
    count = sum(read.get("IsIndexedRead", "N").upper() == "N" for read in reads)
    if count not in {1, 2}:
        raise ValueError("Raw metadata has no supported biological read recipe")
    return count


def validate_override_cycles(env: dict[str, str], samplesheet: Path) -> None:
    if env["PLATFORM"] != "illumina":
        return
    reads = ElementTree.fromstring((Path(env["BCL_DIR"]) / "RunInfo.xml").read_bytes()).findall(".//Reads/Read")
    with samplesheet.open(newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.reader(handle))
    for row in rows:
        if (len(row) > 1 and row[0].strip().lower() == "createfastqforindexreads"
                and row[1].strip().lower() not in {"0", "false", "no"}):
            raise ValueError("Index FASTQ output requires a separately qualified profile")
    overrides = [row[1].strip() for row in rows if len(row) > 1
                 and row[0].strip().lower() == "overridecycles" and row[1].strip()]
    for i, row in enumerate(rows):
        if "OverrideCycles" not in row:
            continue
        column = row.index("OverrideCycles")
        for values in rows[i + 1:]:
            if values and values[0].startswith("["):
                break
            if len(values) > column and values[column].strip():
                overrides.append(values[column].strip())
    for override in overrides:
        segments = override.upper().split(";")
        if (len(segments) != len(reads)
                or any(not re.fullmatch(r"(?:[YNIU][0-9]+)+", segment) for segment in segments)
                or any("Y" not in segment for segment, read in zip(segments, reads)
                       if read.get("IsIndexedRead", "N").upper() == "N")):
            raise ValueError("OverrideCycles changing retained read count requires a separately qualified profile")


def require_nonempty(path: Path, root: Path) -> None:
    if contained_file(str(path), root).stat().st_size == 0:
        raise ValueError("Required report is empty")


def converter_provenance(root: Path, summary_path: Path, platform: str) -> dict[str, Any]:
    events = contained_file(str(summary_path.parent / "events.jsonl"), root)
    if events.stat().st_size > 32 * 1024 * 1024:
        raise ValueError("Pipeline event journal exceeds the metadata size limit")
    expected_tool = "bases2fastq" if platform == "aviti" else "bcl-convert"
    command = None
    with events.open(encoding="utf-8") as handle:
        for line in handle:
            if len(line) > 1024 * 1024:
                raise ValueError("Pipeline event exceeds the metadata size limit")
            event = json.loads(line)
            if not isinstance(event, dict):
                raise ValueError("Malformed native pipeline event")
            if event.get("type") == "command_started" and event.get("step") == "demux" and event.get("tool") == expected_tool:
                if command is not None:
                    raise ValueError("Multiple native converter invocations require review")
                command = event.get("cmd")
    if (not isinstance(command, list) or not command or not isinstance(command[0], str)
            or not Path(command[0]).is_absolute()):
        raise ValueError("Native converter command has no explicit executable identity")
    executable = Path(command[0]).resolve(strict=True)
    if not executable.is_file():
        raise ValueError("Executed converter is unavailable for provenance inspection")
    digest = hashlib.sha256()
    with executable.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return dict(name="demultiplexer", tool=expected_tool, source="native_command_event",
                executable=str(executable), sha256=digest.hexdigest(), version=None,
                checksum_basis="executable_observed_after_pipeline", version_basis="not_probed")


def validate_sample_reports(root: Path, row: list[str], qc_tool: str,
                            contamination_tool: str) -> None:
    sample, r1, r2, project = row
    if any(value in {".", ".."} or "/" in value or "\\" in value
           or any(ord(char) < 32 for char in value) for value in (sample, project) if value):
        raise ValueError("Unsafe sample or Project label")
    qc = root / "output" / project / "qc" if project else root
    paths = [Path(path) for path in (r1, r2) if path]
    for tool in qc_tool.split(","):
        if tool == "fastp":
            require_nonempty(qc / "fastp" / f"{sample}.html", root)
            checked_json(contained_file(str(qc / "fastp" / f"{sample}.json"), root))
        for path in paths:
            if tool == "fastqc":
                stem = re.sub(r"\.(fastq|fq)(\.gz)?$", "", path.name, flags=re.I)
                require_nonempty(qc / "fastqc" / f"{stem}_fastqc.html", root)
            elif tool == "falco":
                match = re.search(r"_(R[12]|I[12])(?:_\d{3})?\.(?:fastq|fq)(?:\.gz)?$",
                                  path.name, re.I)
                read = match.group(1).upper() if match else path.stem
                require_nonempty(qc / "falco" / f"{sample}_{read}" / "fastqc_report.html", root)
    for tool in contamination_tool.split(","):
        if tool in {"kraken", "kraken_bracken"}:
            # A zero-byte report may represent zero classified reads; existence
            # is required, scientific acceptance is a separate policy.
            contained_file(str(qc / "contamination" / "kraken" / sample / f"{sample}.kraken.report"), root)
        if tool == "kraken_bracken":
            contained_file(str(qc / "contamination" / "bracken" / sample / f"{sample}.bracken.txt"), root)
        if tool == "fastq_screen":
            for path in paths:
                stem = re.sub(r"\.(fastq|fq)(\.gz)?$", "", path.name, flags=re.I)
                require_nonempty(qc / "contamination" / "fastq_screen" / sample / f"{stem}_screen.txt", root)


def validate_outputs(root: Path, allow_empty: bool, qc_tool: str,
                     contamination_tool: str, env: dict[str, str]) -> dict[str, Any]:
    contract = checked_json(contained_file(str(root / "template_outputs.json"), root))
    if Path(str(contract.get("outdir", ""))).resolve() != root:
        raise ValueError("Pipeline output contract identifies a different result root")
    outputs = contract.get("outputs")
    if not isinstance(outputs, dict):
        raise ValueError("Pipeline output contract has no outputs object")
    sample_table = contained_file(outputs.get("samples_tsv"), root)
    if sample_table != root / "samples.tsv":
        raise ValueError("Pipeline sample table is not the expected samples.tsv")
    summary_path = contained_file(outputs.get("run_summary"), root)
    summary = checked_json(summary_path)
    counts = summary.get("counts")
    if not isinstance(counts, dict) or counts.get("failures") != 0:
        raise ValueError("Pipeline summary retains failed commands")
    context = summary.get("context")
    if not isinstance(context, dict) or not isinstance(context.get("inputs"), dict):
        raise ValueError("Pipeline summary is missing its execution context")
    for key, expected in (("input_dir", env["BCL_DIR"]), ("samplesheet", env["SAMPLESHEET"])):
        actual = context["inputs"].get(key)
        if not isinstance(actual, str) or Path(actual).resolve() != Path(expected).resolve():
            raise ValueError("Pipeline summary does not match frozen inputs")
    if (context.get("mode") != "demux" or Path(str(context.get("outdir", ""))).resolve() != root
            or context.get("thread_budget") != int(env["THREADS"])
            or context.get("qc_tool") != qc_tool.replace(",", "+")
            or (context.get("contamination_tool") or "none") != contamination_tool.replace(",", "+")):
        raise ValueError("Pipeline summary does not match the processing profile")
    with sample_table.open(newline="", encoding="utf-8") as handle:
        wire_rows = list(csv.reader(handle, delimiter="\t"))
    rows = []
    for row in wire_rows:
        # The pinned writer emits name,R1,R2,additional_reads...,Project. With
        # no additional index FASTQs this is five fields, including an empty
        # fourth field. Retained older four-field tables remain readable.
        if len(row) == 5 and not row[3]:
            row = row[:3] + row[4:]
        elif len(row) > 4:
            raise ValueError("Additional index FASTQ outputs require a separately qualified profile")
        rows.append(row)
    if not rows:
        raise ValueError("Pipeline produced no sample rows")
    fastqs: set[Path] = set()
    empty = 0
    expected = manifest_samples(Path(env["SAMPLESHEET"]))
    read_count = expected_reads(env)
    observed: set[tuple[str, str]] = set()
    for row in rows:
        if len(row) != 4 or not row[0] or not row[1]:
            raise ValueError("Malformed samples.tsv row")
        if not any(row[0] in aliases and row[3] == project for aliases, project in expected):
            raise ValueError("Unexpected sample or Project attribution in samples.tsv")
        if bool(row[2]) != (read_count == 2):
            raise ValueError("samples.tsv pairing differs from the biological read recipe")
        observed.add((row[0], row[3]))
        validate_sample_reports(root, row, qc_tool, contamination_tool)
        pair_key = None
        for read_number, value in enumerate((row[1], row[2]), start=1):
            if not value:
                continue
            path = contained_file(value, root)
            parsed = FASTQ_NAME.fullmatch(path.name)
            if parsed is None or int(parsed["read"]) != read_number or parsed["sample"] != row[0]:
                raise ValueError("FASTQ sample/read identity does not match its samples.tsv column")
            key = tuple(parsed[name] for name in ("sample", "ordinal", "lane", "chunk"))
            if pair_key is not None and key != pair_key:
                raise ValueError("Paired FASTQs have different sample/lane/chunk identities")
            pair_key = key
            if not path.is_relative_to(root / "output"):
                raise ValueError("FASTQ is outside conversion output")
            if row[3] and not path.is_relative_to(root / "output" / row[3]):
                raise ValueError("FASTQ path differs from its Project attribution")
            if path in fastqs:
                raise ValueError("FASTQ reused across sample rows or read pairs")
            empty += not first_record(path, allow_empty)
            fastqs.add(path)
    if not fastqs:
        raise ValueError("Pipeline produced no FASTQ files")
    if any(not any((alias, project) in observed for alias in aliases) for aliases, project in expected):
        raise ValueError("Manifest sample is absent from samples.tsv; review zero-read or missing output evidence")
    # Upstream emits a run-level MultiQC in both supported platforms.
    require_nonempty(contained_file(outputs.get("multiqc_report"), root), root)
    for key in ("project_multiqc_reports", "project_qc_dirs", "project_contamination_dirs"):
        values = outputs.get(key, {})
        if not isinstance(values, dict):
            raise ValueError(f"Invalid output map: {key}")
        projects = {row[3] for row in rows if row[3]}
        if (key != "project_contamination_dirs" or contamination_tool != "none") and not projects <= values.keys():
            raise ValueError(f"Required Project output is absent from {key}")
        if key == "project_multiqc_reports":
            for path in values.values():
                contained_file(path, root)
    software = checked_json(root / "software_versions.json")
    entries = software.get("software")
    if not isinstance(entries, list):
        raise ValueError("Software provenance has no software list")
    software["software"] = [entry for entry in entries if isinstance(entry, dict)
                            and entry.get("name") != "demultiplexer"] + [
                                converter_provenance(root, summary_path, env["PLATFORM"])]
    atomic_json(root / "software_versions.json", software, shared=True)
    return dict(sample_rows=len(rows), fastq_files=len(fastqs), empty_fastq_files=empty,
                qc_tool=qc_tool, contamination_tool=contamination_tool,
                integrity_check="bounded_first_record", qc_acceptance="not_evaluated")


def preflight(env: dict[str, str], root: Path) -> tuple[Path, Path, int]:
    digest = env.get("LINKAR_SAMPLESHEET_SHA256", "")
    if not re.fullmatch(r"[a-f0-9]{64}", digest):
        raise ValueError("Machine execution requires LINKAR_SAMPLESHEET_SHA256")
    samplesheet = Path(env["SAMPLESHEET"]).resolve(strict=True)
    if samplesheet.stat().st_size > 8 * 1024 * 1024:
        raise ValueError("Samplesheet exceeds the metadata size limit")
    if hashlib.sha256(samplesheet.read_bytes()).hexdigest() != digest:
        raise ValueError("Frozen samplesheet checksum mismatch")
    manifest_samples(samplesheet)
    expected_reads(env)
    validate_override_cycles(env, samplesheet)
    if env.get("USE_API_SAMPLESHEET", "").lower() not in {"false", "0", "no"}:
        raise ValueError("Machine execution requires use_api_samplesheet=false")
    threads = int(env["THREADS"])
    if threads < 1:
        raise ValueError("threads must be positive")
    if (not set(env["QC_TOOL"].split(",")) <= {"falco", "fastqc", "fastp"}
            or not set(env.get("CONTAMINATION_TOOL", "none").split(",")) <=
            {"none", "kraken", "kraken_bracken", "fastq_screen"}):
        raise ValueError("Unsupported processing tool selection")
    raw = Path(env["BCL_DIR"]).resolve(strict=True)
    if not raw.is_dir() or root.is_relative_to(raw) or raw.is_relative_to(root):
        raise ValueError("Raw and result roots must be separate directories")
    upstream_value = env.get("UPSTREAM_DIR", "")
    if not upstream_value:
        raise ValueError("Machine execution requires a pre-provisioned upstream_dir")
    upstream = Path(upstream_value).resolve(strict=True)
    if not upstream.is_dir() or root.is_relative_to(upstream) or upstream.is_relative_to(root):
        raise ValueError("Upstream checkout must be outside the result root")
    def git(*args: str) -> str:
        return subprocess.check_output(["git", "-C", str(upstream), *args],
                                       text=True, timeout=15).strip()
    if git("rev-parse", "HEAD") != UPSTREAM_COMMIT:
        raise ValueError("Pre-provisioned upstream revision does not match the pinned commit")
    if git("status", "--porcelain", "--untracked-files=normal"):
        raise ValueError("Pre-provisioned upstream checkout is dirty")
    if not (upstream / "pixi.lock").is_file():
        raise ValueError("Pre-provisioned upstream has no pixi.lock")
    platform = env.get("PLATFORM")
    if platform not in {"illumina", "aviti"}:
        raise ValueError("Unsupported platform")
    if platform == "aviti":
        subprocess.run([sys.executable, str(HERE / "validate_aviti_manifest.py"),
                        "--run-dir", str(raw), "--manifest", str(samplesheet)], check=True)
    return upstream, samplesheet, threads


def execute(env: dict[str, str]) -> int:
    execution_id = env["LINKAR_EXECUTION_ID"]
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", execution_id):
        raise ValueError("Invalid execution ID")
    root = Path(env["LINKAR_RESULTS_DIR"]).resolve()
    root.mkdir(parents=True, exist_ok=True)
    event_path = Path(env["LINKAR_EVENT_FILE"]).resolve()
    expected_events = root.parent / ".linkar" / "machine" / "template_events.jsonl"
    if event_path != expected_events or not event_path.is_relative_to(root.parent):
        raise ValueError("Template event path must stay in the machine workspace")
    events = Events(event_path, execution_id)
    result_path = root / "demultiplex_result.json"
    result: dict[str, Any] = dict(schema_version=1, execution_id=execution_id,
        upstream_commit=UPSTREAM_COMMIT, samplesheet_sha256=env.get("LINKAR_SAMPLESHEET_SHA256"),
        processing="not_started", output_validation="not_started",
        metadata_registration="not_started", cleanup="deferred_to_supervisor")
    with (root / ".demultiplex.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("Demultiplex workspace is already executing") from None
        marker = root / ".demultiplex-launch.json"
        if marker.exists():
            raise ValueError("Workspace has a prior launch; supervisor reconciliation is required")
        if (root / "template_outputs.json").exists() or (root / "output").exists():
            raise ValueError("Machine execution requires fresh pipeline output paths")
        stage = "preflight"
        try:
            events.emit(stage, "stage_started")
            upstream, samplesheet, threads = preflight(env, root)
            atomic_json(result_path, result, shared=True)
            atomic_json(marker, dict(execution_id=execution_id,
                                    samplesheet_sha256=result["samplesheet_sha256"]))
            pack_root = Path(env.get("LINKAR_PACK_ROOT", str(HERE.parents[1])))
            versions_env = env | {"UPSTREAM_COMMIT": UPSTREAM_COMMIT,
                                  "UPSTREAM_REPO_URL": UPSTREAM_URL}
            subprocess.run([sys.executable, str(pack_root / "functions/software_versions.py"),
                "--spec", str(HERE / "software_versions_spec.yaml"),
                "--output", str(root / "software_versions.json")], env=versions_env, check=True, timeout=30)
            args = ["pixi", "run", "--locked", "--no-install", "--offline", "demux-pipeline", "--outdir", str(root),
                    "--platform", env["PLATFORM"], "--input-dir", env["BCL_DIR"],
                    "--samplesheet", str(samplesheet), "--qc-tool", env["QC_TOOL"],
                    "--contamination-tool", env.get("CONTAMINATION_TOOL", "none"),
                    "--threads", str(threads), "--output-contract-file", str(root / "template_outputs.json")]
            for key, option in (("KRAKEN_DB", "--kraken-db"), ("BRACKEN_DB", "--bracken-db"),
                                ("FASTQ_SCREEN_CONF", "--fastq-screen-conf")):
                if env.get(key):
                    args += [option, env[key]]
            events.emit(stage, "stage_finished")
            stage = "pipeline"
            events.emit(stage, "stage_started")
            result["processing"] = "running"
            atomic_json(result_path, result, shared=True)
            completed = subprocess.run(args, cwd=upstream, env=env, check=False)
            result["pipeline_returncode"] = completed.returncode
            if completed.returncode:
                result["processing"] = "failed"
                raise ValueError(f"Pipeline exited with status {completed.returncode}")
            result["processing"] = "succeeded"
            events.emit(stage, "stage_finished")
            stage = "validating_outputs"
            events.emit(stage, "stage_started")
            result["validation"] = validate_outputs(root,
                env.get("ALLOW_EMPTY_FASTQ", "false").lower() in {"1", "true", "yes"},
                env["QC_TOOL"], env.get("CONTAMINATION_TOOL", "none"), env)
            result["output_validation"] = "succeeded"
            events.emit(stage, "stage_finished")
            stage = "collecting_outputs"
            events.emit(stage, "stage_started")
            subprocess.run([sys.executable, str(HERE / "build_project_views.py"),
                            "--results-dir", str(root)], env=env, check=True)
            result["metadata_registration"] = "succeeded"
            result["state"] = "succeeded"
            atomic_json(result_path, result, shared=True)
            events.emit(stage, "stage_finished")
            return 0
        except (ValueError, KeyError, OSError, ElementTree.ParseError, subprocess.SubprocessError) as exc:
            if result["processing"] == "running":
                result["processing"] = "unknown"
            if stage == "validating_outputs":
                result["output_validation"] = "failed"
            if stage == "collecting_outputs":
                result["metadata_registration"] = "failed"
            result.update(state="failed", failed_stage=stage, error_class=type(exc).__name__)
            atomic_json(result_path, result, shared=True)
            events.emit(stage, "stage_failed")
            print(f"Demultiplex {stage} failed: {exc}", file=sys.stderr)
            return 2


if __name__ == "__main__":
    try:
        raise SystemExit(execute(dict(os.environ)))
    except (ValueError, KeyError, OSError) as exc:
        print(f"Demultiplex launch refused: {exc}", file=sys.stderr)
        raise SystemExit(2)
