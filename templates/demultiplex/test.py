#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


TEMPLATE_DIR = Path(__file__).resolve().parent


def make_fake_pixi_bin(root: Path) -> Path:
    bin_dir = root / "bin-pixi"
    bin_dir.mkdir()
    pixi = bin_dir / "pixi"
    pixi.write_text(
        "#!/usr/bin/env bash\n"
        "set -euo pipefail\n"
        "if [[ \"${1:-}\" == \"--version\" ]]; then\n"
        "  echo 'pixi 0.42.1'\n"
        "  exit 0\n"
        "fi\n"
        "if [[ \"${1:-}\" != \"run\" || \"${2:-}\" != \"demux-pipeline\" ]]; then\n"
        "  echo \"unsupported fake pixi invocation: $*\" >&2\n"
        "  exit 1\n"
        "fi\n"
        "shift 2\n"
        f"{sys.executable} - \"$@\" <<'PY'\n"
        "from __future__ import annotations\n"
        "import argparse\n"
        "import json\n"
        "from pathlib import Path\n"
        "parser = argparse.ArgumentParser()\n"
        "parser.add_argument('--outdir', required=True, type=Path)\n"
        "parser.add_argument('--platform', required=False, default='illumina')\n"
        "parser.add_argument('--input-dir', required=False, type=Path)\n"
        "parser.add_argument('--bcl_dir', required=False, type=Path)\n"
        "parser.add_argument('--samplesheet', required=True, type=Path)\n"
        "parser.add_argument('--qc-tool', required=True)\n"
        "parser.add_argument('--contamination-tool', default='none')\n"
        "parser.add_argument('--threads', required=True, type=int)\n"
        "parser.add_argument('--kraken-db', default='')\n"
        "parser.add_argument('--bracken-db', default='')\n"
        "parser.add_argument('--fastq-screen-conf', default='')\n"
        "parser.add_argument('--output-contract-file', required=True, type=Path)\n"
        "args = parser.parse_args()\n"
        "args.input_dir = args.input_dir or args.bcl_dir\n"
        "args.outdir.mkdir(parents=True, exist_ok=True)\n"
        "project_dir = args.outdir / 'output' / 'sample_project'\n"
        "project_dir.mkdir(parents=True, exist_ok=True)\n"
        "(project_dir / 'sample_R1.fastq.gz').write_text('demux\\n', encoding='utf-8')\n"
        "if 'fastqc' in args.qc_tool:\n"
        "    fastqc_dir = project_dir / 'qc' / 'fastqc'\n"
        "    fastqc_dir.mkdir(parents=True, exist_ok=True)\n"
        "    (fastqc_dir / 'sample_fastqc.html').write_text('<html>fastqc</html>\\n', encoding='utf-8')\n"
        "if 'fastp' in args.qc_tool:\n"
        "    fastp_dir = project_dir / 'qc' / 'fastp'\n"
        "    fastp_dir.mkdir(parents=True, exist_ok=True)\n"
        "    (fastp_dir / 'sample.html').write_text('<html>fastp</html>\\n', encoding='utf-8')\n"
        "    (fastp_dir / 'sample.json').write_text('{}\\n', encoding='utf-8')\n"
        "    passthrough = project_dir / 'qc' / 'fastp_passthrough'\n"
        "    passthrough.mkdir(parents=True, exist_ok=True)\n"
        "    (passthrough / 'sample_R1.fastq.gz').write_text('fastp\\n', encoding='utf-8')\n"
        "if 'falco' in args.qc_tool:\n"
        "    falco_dir = project_dir / 'qc' / 'falco' / 'sample_R1'\n"
        "    falco_dir.mkdir(parents=True, exist_ok=True)\n"
        "    (falco_dir / 'report.html').write_text('<html>falco</html>\\n', encoding='utf-8')\n"
        "if args.contamination_tool != 'none':\n"
        "    contamination = project_dir / 'qc' / 'contamination' / 'kraken' / 'sample'\n"
        "    contamination.mkdir(parents=True, exist_ok=True)\n"
        "    (contamination / 'summary.txt').write_text(args.contamination_tool + '\\n', encoding='utf-8')\n"
        "multiqc_dir = args.outdir / 'multiqc'\n"
        "multiqc_dir.mkdir(exist_ok=True)\n"
        "(multiqc_dir / 'multiqc_report.html').write_text('<html>multiqc</html>\\n', encoding='utf-8')\n"
        "project_multiqc_dir = project_dir / 'qc' / 'multiqc'\n"
        "project_multiqc_dir.mkdir(parents=True, exist_ok=True)\n"
        "(project_multiqc_dir / 'multiqc_report.html').write_text('<html>project multiqc</html>\\n', encoding='utf-8')\n"
        "(args.outdir / 'samples.tsv').write_text('sample\\tR1\\t\\tsample_project\\n', encoding='utf-8')\n"
        "pipeline_dir = args.outdir / '.pipeline' / 'run-001'\n"
        "pipeline_dir.mkdir(parents=True, exist_ok=True)\n"
        "(pipeline_dir / 'run_summary.json').write_text(json.dumps({'threads': args.threads}) + '\\n', encoding='utf-8')\n"
        "payload = {\n"
        "    'outdir': str(args.outdir),\n"
        "    'outputs': {\n"
        "        'aviti_auxiliary_dir': str(args.outdir / 'bases2fastq') if args.platform == 'aviti' else None,\n"
        "        'samples_tsv': str(args.outdir / 'samples.tsv'),\n"
        "        'qc_dir': str(project_dir / 'qc'),\n"
        "        'project_qc_dirs': {'sample_project': str(project_dir / 'qc')},\n"
        "        'contamination_dir': None,\n"
        "        'project_contamination_dirs': {'sample_project': str(project_dir / 'qc' / 'contamination')},\n"
        "        'multiqc_report': str(args.outdir / 'multiqc' / 'multiqc_report.html'),\n"
        "        'project_multiqc_reports': {'sample_project': str(project_multiqc_dir / 'multiqc_report.html')},\n"
        "        'run_summary': str(pipeline_dir / 'run_summary.json'),\n"
        "    },\n"
        "}\n"
        "args.output_contract_file.write_text(json.dumps(payload, indent=2) + '\\n', encoding='utf-8')\n"
        "PY\n"
    )
    pixi.chmod(0o755)
    return bin_dir


def make_fake_git_bin(root: Path) -> Path:
    bin_dir = root / "bin-git"
    bin_dir.mkdir()
    git = bin_dir / "git"
    git.write_text(
        "#!/usr/bin/env bash\n"
        "set -euo pipefail\n"
        "if [[ \"${1:-}\" == \"clone\" ]]; then\n"
        "  target=\"${@: -1}\"\n"
        "  printf 'clone=%s\\n' \"${target}\" >> \"${GIT_ARGS_LOG:?}\"\n"
        "  mkdir -p \"${target}/demux_pipeline\"\n"
        "  printf '[tasks]\\ndemux-pipeline = \"python -m demux_pipeline.cli\"\\n' > \"${target}/pixi.toml\"\n"
        "  printf '[project]\\nname = \"demux-pipeline\"\\nversion = \"0.1.0\"\\n' > \"${target}/pyproject.toml\"\n"
        "  printf '#!/usr/bin/env bash\\n' > \"${target}/run.sh\"\n"
        "  printf '__all__ = []\\n' > \"${target}/demux_pipeline/__init__.py\"\n"
        "  printf 'repo=%s\\n' \"${4:-}\" > \"${target}/CLONED_FROM.txt\"\n"
        "  exit 0\n"
        "fi\n"
        "if [[ \"${1:-}\" == \"-C\" && \"${3:-}\" == \"fetch\" ]]; then\n"
        "  printf 'fetch=%s:%s\\n' \"${2}\" \"${7:-}\" >> \"${GIT_ARGS_LOG:?}\"\n"
        "  printf 'fetch=%s\\n' \"${7:-}\" > \"${2}/FETCHED_COMMIT.txt\"\n"
        "  exit 0\n"
        "fi\n"
        "if [[ \"${1:-}\" == \"-C\" && \"${3:-}\" == \"checkout\" ]]; then\n"
        "  printf 'checkout=%s:%s\\n' \"${2}\" \"${4:-}\" >> \"${GIT_ARGS_LOG:?}\"\n"
        "  printf 'commit=%s\\n' \"${4:-}\" > \"${2}/CHECKED_OUT_COMMIT.txt\"\n"
        "  exit 0\n"
        "fi\n"
        "echo \"unsupported fake git invocation: $*\" >&2\n"
        "exit 1\n",
        encoding="utf-8",
    )
    git.chmod(0o755)
    return bin_dir


def make_fake_demux_bin(root: Path) -> Path:
    bin_dir = root / "bin-demux"
    bin_dir.mkdir()
    for name in ("bcl-convert", "bcl_convert"):
        path = bin_dir / name
        path.write_text(
            "#!/usr/bin/env bash\n"
            "set -euo pipefail\n"
            "if [[ \"${1:-}\" == \"--version\" ]]; then\n"
            "  echo 'bcl-convert v4.4.6'\n"
            "fi\n"
            "exit 0\n"
        )
        path.chmod(0o755)
    bases2fastq = bin_dir / "bases2fastq"
    bases2fastq.write_text(
        "#!/usr/bin/env bash\n"
        "set -euo pipefail\n"
        "if [[ \"${1:-}\" == \"--version\" ]]; then\n"
        "  echo 'bases2fastq 1.2.3'\n"
        "fi\n"
        "exit 0\n"
    )
    bases2fastq.chmod(0o755)
    linkar = bin_dir / "linkar"
    linkar.write_text(
        "#!/usr/bin/env bash\n"
        "set -euo pipefail\n"
        "if [[ \"${1:-}\" == \"collect\" ]]; then\n"
        "  exit 0\n"
        "fi\n"
        "if [[ \"${1:-}\" == \"clean\" ]]; then\n"
        "  rm -rf \"${2:?}/demultiplexing_prefect\" \"${2:?}/.pixi\"\n"
        "  if [[ \"${TEST_CLEAN_FAIL:-}\" == 1 ]]; then exit 73; fi\n"
        "  exit 0\n"
        "fi\n"
        "echo \"unsupported fake linkar invocation: $*\" >&2\n"
        "exit 1\n",
        encoding="utf-8",
    )
    linkar.chmod(0o755)
    return bin_dir


def make_demux_inputs(root: Path) -> tuple[Path, Path]:
    demux_input = root / "demux_input"
    demux_input.mkdir()
    samplesheet = root / "SampleSheet.csv"
    samplesheet.write_text(
        "[Header]\n"
        "IEMFileVersion,4\n"
        "[Reads]\n"
        "151\n"
        "151\n"
        "[Data]\n"
        "Sample_ID,Sample_Name\n"
        "S1,S1\n"
    )
    return demux_input, samplesheet


def run_case(env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    merged_env = os.environ.copy()
    merged_env.update(env)
    return subprocess.run(
        ["bash", "run.sh"],
        cwd=TEMPLATE_DIR,
        env=merged_env,
        text=True,
        capture_output=True,
        check=False,
    )


def assert_manual_manifest_skeletons() -> None:
    illumina = (TEMPLATE_DIR / "assets" / "SampleSheet.csv").read_text(encoding="utf-8")
    assert illumina == (
        "[Header]\n"
        "FileFormatVersion,2\n"
        "\n"
        "[BCLConvert_Settings]\n"
        "CreateFastqForIndexReads,0\n"
        "NoLaneSplitting,true\n"
        "\n"
        "[BCLConvert_Data]\n"
        "Sample_ID,index,index2,Sample_Project\n"
    )
    assert "\n[Settings]\n" not in illumina
    assert "\n[Data]\n" not in illumina
    assert "Sample1_A" not in illumina
    assert "AAAAAAAA" not in illumina

    aviti = (TEMPLATE_DIR / "assets" / "RunManifest.csv").read_text(encoding="utf-8")
    assert aviti == (
        "[SETTINGS],,,\n"
        "SettingName,Value,Lane,\n"
        "R1Adapter,,1+2,\n"
        "R1AdapterTrim,FALSE,1+2,\n"
        "R2Adapter,,1+2,\n"
        "R2AdapterTrim,FALSE,1+2,\n"
        "[SAMPLES],,,\n"
        "SampleName,Index1,Index2,Lane\n"
    )


def assert_aviti_manifest_validation() -> None:
    with tempfile.TemporaryDirectory(prefix="linkar-aviti-manifest-test-") as tmp:
        tmpdir = Path(tmp)
        run_dir = tmpdir / "run"
        run_dir.mkdir()
        (run_dir / "RunParameters.json").write_text(
            json.dumps(
                {
                    "Cycles": {"R1": 29, "R2": 91, "I1": 10, "I2": 10},
                    "AnalysisLanes": "1+2",
                }
            )
            + "\n",
            encoding="utf-8",
        )
        valid = tmpdir / "valid.csv"
        valid.write_text(
            "[SETTINGS],,,\n"
            "SettingName,Value,Lane,\n"
            "[SAMPLES],,,\n"
            "SampleName,Index1,Index2,Lane,Project\n"
            "PhiX,ATGTCGCTAG,CTAGCTCGTA,1+2,\n"
            "PhiX,CACAGATCGT,ACGAGAGTCT,1+2,\n"
            "S1,GCACATAGTC,GACTACTAGC,1,P1\n"
            "S2,GCACATAGTC,GACTACTAGC,2,P2\n",
            encoding="utf-8",
        )
        invalid = tmpdir / "invalid.csv"
        invalid.write_text(
            valid.read_text(encoding="utf-8").replace(
                "ATGTCGCTAG,CTAGCTCGTA", "ATGTCGCTAGAT,CTAGCTCGTAAC"
            ),
            encoding="utf-8",
        )
        validator = TEMPLATE_DIR / "validate_aviti_manifest.py"
        valid_result = subprocess.run(
            [sys.executable, str(validator), "--run-dir", str(run_dir), "--manifest", str(valid)],
            text=True,
            capture_output=True,
            check=False,
        )
        assert valid_result.returncode == 0, valid_result.stderr
        assert "Index1=10 bp, Index2=10 bp, lanes=1+2" in valid_result.stdout

        invalid_result = subprocess.run(
            [sys.executable, str(validator), "--run-dir", str(run_dir), "--manifest", str(invalid)],
            text=True,
            capture_output=True,
            check=False,
        )
        assert invalid_result.returncode == 2
        assert "PhiX Index1 has 12 bases" in invalid_result.stderr
        assert "PhiX Index2 has 12 bases" in invalid_result.stderr

        structural_errors = tmpdir / "structural-errors.csv"
        structural_errors.write_text(
            "[SETTINGS],,,\n"
            "SettingName,Value,Lane,\n"
            "[SAMPLES],,,\n"
            "SampleName,Index1,Index2,Lane,Project\n"
            ",ATGTCGCTAG,CTAGCTCGTA,1,P1\n"
            "BadBase,ATGTCGCTAX,CTAGCTCGTA,1,P1\n"
            "BadLane,CACAGATCGT,ACGAGAGTCT,1+X,P1\n"
            "WrongLane,GCACATAGTC,GACTACTAGC,3,P1\n"
            "UnsafeProject,TGTGTCGACA,TGTCTGACAG,1,../P1\n"
            "First,TCTACCATTT,CGGGAGAGTC,1+2,P1\n"
            "Second,TCTACCATTT,CGGGAGAGTC,2,P2\n",
            encoding="utf-8",
        )
        structural_result = subprocess.run(
            [
                sys.executable,
                str(validator),
                "--run-dir",
                str(run_dir),
                "--manifest",
                str(structural_errors),
            ],
            text=True,
            capture_output=True,
            check=False,
        )
        assert structural_result.returncode == 2
        assert "SampleName is empty" in structural_result.stderr
        assert "BadBase Index1 contains invalid base characters: 'X'" in structural_result.stderr
        assert "BadLane Lane '1+X' is invalid" in structural_result.stderr
        assert "WrongLane uses lane(s) 3" in structural_result.stderr
        assert "UnsafeProject Project '../P1' is unsafe" in structural_result.stderr
        assert "Second duplicates the Index1/Index2 pair from line 10 (First)" in structural_result.stderr


def main() -> None:
    assert_manual_manifest_skeletons()
    assert_aviti_manifest_validation()
    subprocess.run([sys.executable, str(TEMPLATE_DIR / "test_execution.py")], check=True)

    with tempfile.TemporaryDirectory(prefix="linkar-demultiplex-test-") as tmp:
        tmpdir = Path(tmp)
        fake_pixi_bin = make_fake_pixi_bin(tmpdir)
        fake_git_bin = make_fake_git_bin(tmpdir)
        fake_demux_bin = make_fake_demux_bin(tmpdir)
        demux_input, samplesheet = make_demux_inputs(tmpdir)

        results_dir = tmpdir / "results"
        env = {
            "PLATFORM": "illumina",
            "QC_TOOL": "fastqc,fastp",
            "THREADS": "2",
            "BCL_DIR": str(demux_input),
            "SAMPLESHEET": str(samplesheet),
            "CONTAMINATION_TOOL": "kraken",
            "KRAKEN_DB": str(tmpdir / "kraken_db"),
            "BRACKEN_DB": "",
            "FASTQ_SCREEN_CONF": "",
            "LINKAR_OUTPUT_DIR": str(tmpdir / "demux-run"),
            "LINKAR_RESULTS_DIR": str(results_dir),
            "GIT_ARGS_LOG": str(tmpdir / "git_args.log"),
            "PATH": f"{fake_pixi_bin}:{fake_git_bin}:{fake_demux_bin}:{os.environ.get('PATH', '')}",
        }
        completed = subprocess.run(
            ["bash", str(TEMPLATE_DIR / "run.sh")],
            cwd=tmpdir,
            env={**os.environ, **env},
            text=True,
            capture_output=True,
            check=False,
        )
        assert completed.returncode == 0, completed.stderr
        assert not (results_dir / "output" / "sample_R1.fastq.gz").exists()
        assert (results_dir / "output" / "sample_project" / "sample_R1.fastq.gz").exists()
        assert (results_dir / "output" / "sample_project").stat().st_mode & 0o777 == 0o775
        assert (results_dir / "output" / "sample_project" / "qc" / "fastqc" / "sample_fastqc.html").exists()
        assert (results_dir / "output" / "sample_project" / "qc" / "fastp" / "sample.html").exists()
        assert (results_dir / "output" / "sample_project" / "qc" / "fastp" / "sample.json").exists()
        assert (results_dir / "output" / "sample_project" / "qc" / "fastp_passthrough" / "sample_R1.fastq.gz").exists()
        assert (results_dir / "output" / "sample_project" / "qc" / "contamination" / "kraken" / "sample" / "summary.txt").exists()
        assert (results_dir / "output" / "sample_project" / "qc" / "multiqc" / "multiqc_report.html").exists()
        assert (results_dir / "multiqc" / "multiqc_report.html").exists()
        assert (results_dir / "samples.tsv").exists()
        project_dir = results_dir / "output" / "sample_project"
        assert (project_dir / ".linkar" / "meta.json").exists()
        assert (project_dir / "template_outputs.json").exists()
        assert not (results_dir / "project_views").exists()

        contract = json.loads((results_dir / "template_outputs.json").read_text(encoding="utf-8"))
        assert contract["outputs"]["contamination_dir"] is None
        assert contract["outputs"]["samples_tsv"] == str(results_dir / "samples.tsv")
        assert contract["outputs"]["aviti_auxiliary_dir"] is None
        assert contract["outputs"]["project_qc_dirs"] == {
            "sample_project": str(results_dir / "output" / "sample_project" / "qc")
        }
        assert contract["outputs"]["project_contamination_dirs"] == {
            "sample_project": str(results_dir / "output" / "sample_project" / "qc" / "contamination")
        }
        assert contract["outputs"]["project_multiqc_reports"] == {
            "sample_project": str(results_dir / "output" / "sample_project" / "qc" / "multiqc" / "multiqc_report.html")
        }
        view_meta = json.loads((project_dir / ".linkar" / "meta.json").read_text(encoding="utf-8"))
        assert view_meta["declared_outputs"] == {
            "results_dir": {"path": ".."},
            "output_dir": {"path": ".."},
            "demux_fastq_files": {"glob": "../*.fastq.gz"},
            "qc_dir": {"path": "../qc"},
            "contamination_dir": {"path": "../qc/contamination"},
            "multiqc_report": {"path": "../qc/multiqc/multiqc_report.html"},
        }
        assert view_meta["id"] == "demultiplex"
        assert view_meta["instance_id"] == "demultiplex_sample_project"
        assert view_meta["template"] == "demultiplex"
        assert view_meta["source_template"] == "demultiplex"
        assert view_meta["outdir"] == str(project_dir.resolve())
        assert view_meta["params"]["sample_project"] == "sample_project"
        assert view_meta["outputs"]["output_dir"] == str(project_dir.resolve())
        assert view_meta["outputs"]["demux_fastq_files"] == [
            str((project_dir / "sample_R1.fastq.gz").resolve())
        ]
        assert view_meta["outputs"]["multiqc_report"] == str(
            (project_dir / "qc" / "multiqc" / "multiqc_report.html").resolve()
        )
        assert "sample_project" not in view_meta["outputs"]
        assert "source_results_dir" not in view_meta["outputs"]
        assert "source_output_dir" not in view_meta["outputs"]
        assert "project_qc_dirs" not in view_meta["outputs"]
        assert "project_contamination_dirs" not in view_meta["outputs"]
        assert "project_multiqc_reports" not in view_meta["outputs"]
        project_outputs = json.loads((project_dir / "template_outputs.json").read_text(encoding="utf-8"))
        assert project_outputs["declared_outputs"] == view_meta["declared_outputs"]
        assert project_outputs["id"] == "demultiplex"
        assert project_outputs["instance_id"] == "demultiplex_sample_project"
        assert project_outputs["template"] == "demultiplex"
        assert project_outputs["source_template"] == "demultiplex"
        assert project_outputs["outdir"] == str(project_dir.resolve())
        assert project_outputs["params"]["sample_project"] == "sample_project"
        assert project_outputs["outputs"]["output_dir"] == str(project_dir.resolve())
        assert project_outputs["outputs"]["demux_fastq_files"] == [
            str((project_dir / "sample_R1.fastq.gz").resolve())
        ]
        assert "sample_project" not in project_outputs["outputs"]
        assert "source_results_dir" not in project_outputs["outputs"]
        assert "source_output_dir" not in project_outputs["outputs"]
        assert "project_qc_dirs" not in project_outputs["outputs"]
        assert "project_contamination_dirs" not in project_outputs["outputs"]
        assert "project_multiqc_reports" not in project_outputs["outputs"]
        versions_payload = json.loads((results_dir / "software_versions.json").read_text(encoding="utf-8"))
        versions = {entry["name"]: entry for entry in versions_payload["software"]}
        assert list(versions) == [
            "pixi",
            "demultiplexer",
            "demultiplexing_prefect",
            "qc_tool",
            "contamination_tool",
        ]
        assert versions["pixi"]["version"] == "pixi 0.42.1"
        assert versions["demultiplexer"]["version"] == "bcl-convert v4.4.6"
        assert versions["demultiplexing_prefect"]["version"] == "4d0c98aa2c4ebe5b3a4aafcee48760d70ee991ca"
        assert versions["demultiplexing_prefect"]["repository"] == "https://github.com/MoSafi2/demultiplexing_prefect"
        assert versions["qc_tool"]["version"] == "fastqc,fastp"
        assert versions["contamination_tool"]["version"] == "kraken"
        git_log = (tmpdir / "git_args.log").read_text(encoding="utf-8")
        staged_repo = TEMPLATE_DIR / "demultiplexing_prefect"
        assert f"clone={staged_repo}" in git_log
        assert f"fetch={staged_repo}:4d0c98aa2c4ebe5b3a4aafcee48760d70ee991ca" in git_log
        assert f"checkout={staged_repo}:4d0c98aa2c4ebe5b3a4aafcee48760d70ee991ca" in git_log
        assert not staged_repo.exists()
        assert not (tmpdir / "demultiplexing_prefect").exists()

        template_yaml = (TEMPLATE_DIR / "linkar_template.yaml").read_text(encoding="utf-8")
        template_run_sh = (TEMPLATE_DIR / "run.sh").read_text(encoding="utf-8")
        assert 'entry: run.sh' in template_yaml
        assert "  samplesheet:\n    type: path\n    stage: copy" in template_yaml
        assert 'upstream_repo_dir="${script_dir}/demultiplexing_prefect"' in template_run_sh
        assert 'python3 "${script_dir}/validate_aviti_manifest.py"' in template_run_sh
        assert 'git clone --depth 1 "${upstream_repo_url}" "${upstream_repo_dir}"' in template_run_sh
        assert 'git -C "${upstream_repo_dir}" fetch --depth 1 origin "${upstream_commit}"' in template_run_sh
        assert 'git -C "${upstream_repo_dir}" checkout "${upstream_commit}"' in template_run_sh
        assert 'python3 "${script_dir}/build_project_views.py" --results-dir "${results_dir}"' in template_run_sh
        assert 'pixi run demux-pipeline' in template_run_sh
        assert '--platform "${PLATFORM:?}"' in template_run_sh
        assert '--input-dir "${BCL_DIR:?}"' in template_run_sh
        assert 'find "${results_dir}/output" -type d -exec chmod 775 {} +' in template_run_sh
        assert 'upstream_commit="4d0c98aa2c4ebe5b3a4aafcee48760d70ee991ca"' in template_run_sh
        assert 'upstream_repo_url="https://github.com/MoSafi2/demultiplexing_prefect"' in template_run_sh
        assert "glob: output/*/qc/contamination/**/*" in template_yaml
        assert "glob: output/*/qc/multiqc/multiqc_report.html" in template_yaml
        assert "glob: output/*/.linkar/meta.json" in template_yaml
        assert "glob: output/*/template_outputs.json" in template_yaml
        assert "glob: output/*/qc/fastp_passthrough/**/*.fastq.gz" in template_yaml
        assert "path: samples.tsv" in template_yaml
        assert "software_versions.json" in template_run_sh
        assert 'python3 "${pack_root}/functions/software_versions.py"' in template_run_sh
        assert '--command "demultiplexer=$(' in template_run_sh
        assert '--spec "${script_dir}/software_versions_spec.yaml"' in template_run_sh
        assert 'export UPSTREAM_COMMIT="${upstream_commit}"' in template_run_sh
        assert 'rm -rf "${upstream_repo_dir}"' in template_run_sh
        assert 'linkar collect --project "${LINKAR_PROJECT_DIR}" "${script_dir}"' in template_run_sh
        assert 'linkar clean "${script_dir}" --yes' in template_run_sh
        assert not (TEMPLATE_DIR / "demux_pipeline" / "cli.py").exists()
        assert not (TEMPLATE_DIR / "pixi.toml").exists()
        assert not (TEMPLATE_DIR / "pixi.lock").exists()

        cleanup_warning = subprocess.run(
            ["bash", str(TEMPLATE_DIR / "run.sh")], cwd=tmpdir,
            env={**os.environ, **env, "TEST_CLEAN_FAIL": "1"},
            text=True, capture_output=True, check=False,
        )
        assert cleanup_warning.returncode == 0, cleanup_warning.stderr
        assert "cleanup requires maintenance" in cleanup_warning.stderr
        assert json.loads((results_dir / "cleanup_warning.json").read_text()) == {
            "cleanup": "warning", "processing": "succeeded"
        }

    print("demultiplex template test passed")


if __name__ == "__main__":
    main()
