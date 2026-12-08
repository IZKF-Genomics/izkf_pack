# demultiplex

This Linkar template runs a pinned upstream `demultiplexing_prefect` checkout.
Manual execution can clone it; machine execution uses a pre-provisioned checkout
without runtime downloads. The pack does not vendor the pipeline source.

Version **0.4.1** retains the opt-in frozen machine execution contract introduced
in 0.4.0 and reads the actual pinned pipeline's five-column sample table.
Existing manual render/run workflows remain available.

## Upstream source

- repo: `https://github.com/MoSafi2/demultiplexing_prefect`
- pinned commit: `4d0c98aa2c4ebe5b3a4aafcee48760d70ee991ca`

Manual execution clones the upstream repository into the run directory, checks
out the pinned commit above, and launches the pipeline from that staged checkout.
Rendering alone does not run the pipeline. Machine execution uses the separately
provisioned checkout described below.

## Linkar interface

Linkar owns the run directory, so the upstream `--outdir` parameter is mapped internally to
`${LINKAR_RESULTS_DIR}` and is not exposed as a template parameter.

Exposed parameters:

- `bcl_dir`
- `platform`
- `samplesheet`
- `use_api_samplesheet`
- `flowcell_id`
- `qc_tool`
- `contamination_tool`
- `threads`
- `kraken_db`
- `bracken_db`
- `fastq_screen_conf`
- `upstream_dir` (required pre-provisioned checkout in machine mode)
- `allow_empty_fastq` (explicit zero-read policy, default `false`)

Pack defaults:

- render `outdir` resolves through `get_demultiplex_render_outdir`
- `get_demultiplex_render_outdir` returns `/data/fastq/<basename(bcl_dir)>` by default
- API, explicit-file, and manual-entry modes use the same unmodified run basename; do not add `_manual` or another source-mode suffix
- `threads` resolves through `get_host_max_cpus`
- `get_host_max_cpus` returns `max(1, int(os.cpu_count() * 0.8))`

That means a normal `linkar render demultiplex ...` run through `izkf_pack` renders into
`/data/fastq/<run-folder-name>` unless you pass an explicit `--outdir` value, and upstream
`--threads` uses 80% of the detected host CPUs unless you pass an explicit `--threads` value.

Not exposed anymore:

- `mode`
- `manifest_tsv`
- `in_fastq_dir`

Those belonged to the older wrapper, not the current upstream `main` CLI.

## Runtime behavior

The template keeps the execution logic in a standalone [run.sh](run.sh):

```bash
git clone --depth 1 https://github.com/MoSafi2/demultiplexing_prefect ./demultiplexing_prefect
git -C ./demultiplexing_prefect fetch --depth 1 origin 4d0c98aa2c4ebe5b3a4aafcee48760d70ee991ca
git -C ./demultiplexing_prefect checkout 4d0c98aa2c4ebe5b3a4aafcee48760d70ee991ca
cd ./demultiplexing_prefect
pixi run demux-pipeline --platform ... --input-dir ...
```

`linkar_template.yaml` now points to `run.entry: run.sh`, and Linkar still renders the outer
launcher for render mode. That keeps the template contract small while the real shell logic stays in
one script that is easier to test and review. The rendered `run.sh` writes
`software_versions.json` through the shared pack helper and the template-level
`software_versions_spec.yaml`.
After demultiplexing, it normalizes directory permissions under `results/output` to `775` so
sample-project subdirectories match the surrounding output directories. When `Sample_Project`
is present, Linkar captures raw FASTQs from `results/output/<Sample_Project>/` and project-local
QC and contamination outputs from `results/output/<Sample_Project>/qc/`.

The template also writes adoptable project metadata directly inside each project output folder:

```text
results/output/<Sample_Project>/
├── .linkar/
│   └── meta.json
├── template_outputs.json
├── *.fastq.gz
└── qc/
```

Both `.linkar/meta.json` and `template_outputs.json` identify the adopted slice as a
`demultiplex` template result and include the same project-local outputs, including
`demux_fastq_files`. They also include project-local `declared_outputs` so
`linkar project init --adopt` can refresh the adopted slice without replacing those outputs with an
empty result set. This keeps project initialization and downstream bindings consistent whether
Linkar reads the project metadata file or the template outputs contract.

Use that project folder when one demultiplex run contains several projects but you want a Linkar
project history for just one `Sample_Project`:

```bash
linkar project init \
  --name Project_A \
  --adopt /path/to/processed_runs/example_run/results/output/Project_A
```

## Samplesheet resolution

When you run with `--binding default`, `samplesheet` resolves in this order:

1. explicit `--samplesheet`
2. facility API lookup at `/api/get/samplesheet/flowcell/{flowcell}` using `--flowcell-id` when provided
3. when `--flowcell-id` is omitted, derive the lookup key from `--bcl-dir`: the final Illumina folder component without its leading `A`, or `FlowcellID` from AVITI `RunParameters.json`
4. safely extract the primary manifest from the returned ZIP review bundle and cache the complete bundle, evidence, and README under `~/.linkar/api_samplesheets/<flowcell>/<bundle-sha256>/`

API authentication, lookup, ZIP validation, and primary-manifest selection errors stop rendering.
When API lookup is explicitly disabled, the binding selects a valid sample-row-free skeleton for
the requested platform:

- Illumina: [assets/SampleSheet.csv](assets/SampleSheet.csv), using BCL Convert SampleSheet v2 sections
- AVITI: [assets/RunManifest.csv](assets/RunManifest.csv), using the bases2fastq RunManifest format

Add real sample names and indexes before execution. The skeletons intentionally contain no fake
sample rows, so they cannot silently demultiplex placeholder indexes.

Render an editable Illumina workspace without calling the API:

```bash
linkar render demultiplex \
  --binding default \
  --bcl-dir /data/bcl/RUN_DIRECTORY \
  --use-api-samplesheet false \
  --outdir /data/fastq/RUN_DIRECTORY

cd /data/fastq/RUN_DIRECTORY
# Edit the staged SampleSheet.csv and add rows below [BCLConvert_Data].
bash run.sh
```

For manual AVITI entry, add `--platform aviti`; the rendered editable manifest is
The rendered editable manifest is `RunManifest.csv`:

```bash
linkar render demultiplex \
  --binding default \
  --platform aviti \
  --bcl-dir /data/raw/AVITI_RUN_DIRECTORY \
  --use-api-samplesheet false \
  --outdir /data/fastq/AVITI_RUN_DIRECTORY
```

An explicit flowcell override remains available for unusual run folders:

```bash
linkar render demultiplex \
  --binding default \
  --bcl-dir /data/bcl/260407_NB501289_0992_AHLHGVBGYX \
  --flowcell-id HLHGVBGYX
```

For AVITI runs, set the platform explicitly. The default binding reads `FlowcellID` from
`<run>/RunParameters.json`, queries the facility API, and does not use `<run>/RunManifest.csv`:

```bash
linkar render demultiplex \
  --binding default \
  --platform aviti \
  --bcl-dir /data/raw/AVITI_RUN_001
```

## Test commands

Direct local test:

```bash
cd templates/demultiplex
python test.py
```

Through Linkar:

```bash
cd /path/to/linkar
pixi run linkar test demultiplex --pack /path/to/izkf_pack
```


## SeqWatch machine execution

Machine mode is selected only when Linkar supplies `LINKAR_EXECUTION_ID`. Use the
versioned machine interface in the supported Linkar 0.9.x or 0.10.x runtime,
not a remote HTTP run call. See the [qualified pair guide](../../docs/compatibility.md).
SeqWatch owns job admission, supervision, resources, retries and recovery.

The fixed request supplies `bcl_dir`, `platform`, `samplesheet`,
`use_api_samplesheet=false`, explicit positive `threads`, `qc_tool`,
`contamination_tool`, and `upstream_dir`. Linkar supplies the frozen manifest
checksum through `LINKAR_SAMPLESHEET_SHA256`, and a separate template-event file
through `LINKAR_EVENT_FILE`. No samplesheet API lookup occurs in this mode.

Provision `upstream_dir` at the pinned upstream commit above with a clean Git
worktree, its retained `pixi.lock`, and an installed compatible Pixi environment.
Machine execution uses `pixi run --locked --no-install --offline demux-pipeline`:
there is no clone/fetch, dependency installation or online resolution during the
job. The checkout must be outside the result root. Runtime paths and credentials
remain under the execution service account's approved roots and permissions.

The automation profile requires recognizable biological read metadata in
Illumina `RunInfo.xml` or AVITI `RunParameters.json`. XML DTDs and metadata over
the documented size limits are rejected. Illumina `OverrideCycles` that omits an
entire biological read is blocked before launch and needs a separately qualified
profile. Index orientation, UMI interpretation and other scientific settings are
not re-derived by this wrapper: SeqWatch freezes the reviewed manifest.

A persistent launch marker and nonblocking workspace lock reject duplicate
execution. A previous marker, even without a terminal result, requires supervisor
reconciliation rather than a new launch. Each attempt therefore needs its own
workspace; do not delete the marker to retry. New attempts use a new workspace.

The wrapper emits versioned JSONL events with `execution_id`, `sequence`, `stage`,
`event`, and `timestamp`. Its truthful stages are `preflight`, `pipeline`,
`validating_outputs`, and `collecting_outputs`. The upstream pipeline combines
conversion, QC, contamination and MultiQC inside the `pipeline` stage; no invented
percentage or inferred phase timing is emitted. Native upstream events remain
available in `results/.pipeline/` for separately qualified consumers.

`results/demultiplex_result.json` records independent `processing`,
`output_validation`, `metadata_registration`, and `cleanup` outcomes. Validation
requires a parseable matching output contract and pipeline summary, the frozen
input/resource/profile context, expected manifest samples and Project labels,
consistent single/paired FASTQ assignments without path escapes or reused files,
and the requested per-sample QC/contamination reports. Required run-level MultiQC
must exist. Declared outputs are relative to the result directory; version 0.4.0
corrects earlier double-`results/` declarations without moving output files.

The pinned pipeline writes `samples.tsv` as sample name, R1, optional R2,
additional index FASTQs, then Project. With no index FASTQs this contains five
tab-separated columns, including an empty fourth column. Version 0.4.1 validates
that shape and retains the older four-column form. Index FASTQ output is outside
the initial qualified profile: an explicit `CreateFastqForIndexReads` request is
blocked before conversion, and nonempty additional FASTQ columns fail validation
instead of being mistaken for Project labels.

FASTQ validation checks a bounded first record, not full-file gzip integrity,
read counts or QC acceptance. Empty existing FASTQs fail by default; explicitly
set `allow_empty_fastq=true` only for an accepted zero-read edge case. Missing
manifest samples or missing files always require review: absence is not evidence
of zero reads. Samplesheet aliases are matched exactly, with no automatic sample
renaming or inferred SeqWatch Project UUIDs. Unsupported naming/read recipes must
be qualified before enabling this profile.

Machine mode never calls nested `linkar collect` or `linkar clean`: Linkar owns
its terminal execution state, and cleanup is deferred to supervised maintenance.
Diagnostics, native reports and frozen inputs remain available after failures.
Project metadata retains the parent `execution_id`. Hard kills may leave a launch
marker without a terminal result; only the supervising service can reconcile that
state. In manual mode, cleanup failure is a warning in
`results/cleanup_warning.json` and does not change successful processing to a
converter failure.

Machine converter provenance comes from the actual native `command_started`
event, not an outer-shell PATH version probe. It records the resolved converter
path and SHA-256 observed after pipeline completion; `version` remains unknown
rather than claiming a different installed executable's version. Provisioning
must keep vendor binaries immutable: the Git commit alone does not pin ignored
local binaries or the Pixi environment. Project metadata and the public result
summary preserve existing file modes or the process umask so the configured
collector group can read them; private launch state remains restricted.

Bounded Linkar logs do not bound buffers inside the pinned upstream pipeline:
its subprocess helper currently uses `communicate()`. Also, `threads` budgets
upstream QC/contamination and AVITI conversion, while Illumina conversion may use
its own defaults. Host memory/CPU enforcement and supervisor/reboot qualification
are still required before unattended production activation. This template does
not implement that supervisor or authorize production jobs.

## Reliability regression tests

`python3 templates/demultiplex/test.py` runs the existing manual/manifest tests
and the synthetic machine suite in `test_execution.py`. No real instrument data,
converter, network or production identity is used. It exercises frozen-input and
checkout refusal, one-launch replay fencing, pipeline nonzero exit, malformed or
missing outputs, incorrect sample/Project attribution, pairing requirements,
empty-file policy, XML/override preflight and manual cleanup warnings. Real
converter equivalence and host supervisor/reboot qualification remain separate
acceptance before production automation.
