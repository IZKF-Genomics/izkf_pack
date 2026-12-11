# Linkar Genomics Pack

This repository is a Linkar pack for routine sequencing data operations. It keeps reusable workflow templates, site-specific binding functions, and read-only discovery helpers in one place so a project can be assembled from small, inspectable steps.

The pack is intentionally practical:

- `templates/` contains runnable Linkar templates.
- `functions/` contains binding functions that resolve parameters from project history, host resources, metadata APIs, or generated helper files.
- `discovery/` contains read-only helpers for finding projects, sequencing runs, references, and processed run folders.
- `linkar_pack.yaml` wires selected templates to default binding functions.

This pack assumes facility-managed shared references and 10x assets are prepared outside the pack itself. Those shared assets are maintained in the companion repository [`genomics-assets`](https://github.com/IZKF-Genomics/genomics-assets).

## Start Here

If you are new to the pack, the usual path is:

1. install the pack
2. configure your user defaults
3. run one of the common workflows below
4. open the relevant template README for template-specific details
5. use the docs folder when you want pack-wide design notes

## How To Read This Repository

Use the documentation in three layers:

- This page: quick setup, common workflows, and the main navigation for the pack.
- `templates/*/README.md`: template-specific usage, parameters, and outputs.
- [`docs/`](docs/README.md): pack-wide conventions and design notes that span multiple templates.

Start here if you want to run the pack. Use the docs folder if you want to
understand why the pack is structured the way it is.

## Deeper Docs

General pack docs:

- [docs/README.md](docs/README.md): index of pack-wide guides
- [docs/compatibility.md](docs/compatibility.md): supported Linkar versions and the exact runtime/pack qualification matrix
- [docs/software_versions.md](docs/software_versions.md): how template specs become generated `software_versions.json`
- [docs/summary.md](docs/summary.md): how long/short analysis summary outputs are built
- [docs/export.md](docs/export.md): export mapping behavior and `export_job_spec.json`
- [docs/nfcore_templates.md](docs/nfcore_templates.md): shared nf-core launcher and provenance patterns
- [docs/project_history_and_archive.md](docs/project_history_and_archive.md): visible workspaces, `.linkar/runs`, prune, and archive behavior
- [docs/template_outputs.md](docs/template_outputs.md): common runtime artifacts across templates
- [docs/facility_defaults.md](docs/facility_defaults.md): facility-specific assumptions used across templates
- [docs/scrna_prep.md](docs/scrna_prep.md): scRNA workspace notes beyond the template README
- [docs/scrna_integrate.md](docs/scrna_integrate.md): integration-specific assumptions for the scRNA integration workspace
- [docs/scrna_annotate.md](docs/scrna_annotate.md): annotation-specific assumptions for the scRNA annotation workspace

Template-specific READMEs stay inside each template directory and are listed in
the [Template Catalog](#template-catalog) below.

Template authors and AI agents should also read [TEMPLATE_AUTHORING_FOR_AGENTS.md](TEMPLATE_AUTHORING_FOR_AGENTS.md) before adding a new template. For the general Linkar-side guidance on `run.command`, `run.sh`, `run.py`, and runtime metadata patterns, see the Linkar tutorial `python-entry-and-runtime-metadata.md` in the Linkar docs site.

## Install

Make sure `linkar` and `pixi` are available on `PATH`:

```bash
linkar --version
pixi --version
```

This pack supports Linkar **0.9.x, 0.10.x and 0.11.x** and machine protocol
`linkar-machine/1`. CI runs the complete pack suite against the exact runtime
commits listed in the [compatibility guide](docs/compatibility.md). Linkar 0.10
checks the declaration before updating a pack; older runtimes do not enforce it.

Linkar 0.11 adds lightweight release/revision discovery with
`linkar updates --refresh --format json` and cached interactive update notices.
Those observations do not update this pack or qualify a deployment. Project pins,
local modifications and existing rendered workspaces stay unchanged; see the
compatibility guide for the exact qualified runtime commits.

For most users, register the published GitHub pack as a global Linkar pack:

```bash
linkar config pack add github:IZKF-Genomics/izkf_pack --id izkf_pack
```

Verify the installation:

```bash
linkar templates
```

Linkar caches Git-backed packs under `~/.linkar/assets/` and records the
resolved commit revision. `izkf_pack` does not maintain a separate pack-level
version in `linkar_pack.yaml`; the Git revision is the source of truth. Use Git
tags such as `v2026.05.15` as named revisions when you need a human-readable
release point.

Update the cached GitHub pack when a new published revision is available:

```bash
linkar config pack update izkf_pack
linkar config pack list
```

For pack development, clone the repository and register the local checkout:

```bash
cd ~/github/
gh repo clone IZKF-Genomics/izkf_pack
linkar config pack add ~/github/izkf_pack/ --id izkf_pack_local
```

After this, Linkar can find the pack without passing `--pack` each time. Select
the GitHub pack or the local development checkout explicitly when both are
configured:

```bash
linkar config pack use izkf_pack
linkar config pack use izkf_pack_local
```

Check the active global pack:

```bash
linkar config pack show
```

## Configure User Defaults (Optional)

Author metadata is not required to use the pack. Configure it once if you want
new projects to copy these values into `project.yaml` automatically.

```bash
linkar config author set \
  --name "Example User" \
  --email "user@example.org" \
  --organization "Example Genomics Facility"
```

Check the configured author:

```bash
linkar config author show
```

You can still override author metadata per project:

```bash
linkar project init \
  --name example_project \
  --author-name "Another User" \
  --author-email "another.user@example.org"
```

## Common Workflows

### Run Demultiplexing

Use this when starting from a raw sequencing run folder for Illumina or AVITI.

The shortest command is:

```bash
cd /path/to/processed_runs/

linkar run demultiplex \
  --bcl-dir /path/to/raw_runs/example_run \
  --outdir ./example_run
```

To inspect the rendered workspace before running it:

```bash
cd /path/to/processed_runs/

linkar render demultiplex \
  --bcl-dir /path/to/raw_runs/example_run \
  --outdir ./example_run

cd example_run
bash run.sh
```

For AVITI runs, add `--platform aviti`. With the default binding, the template reads `FlowcellID`
from `RunParameters.json` and requests the review bundle from the facility API:

```bash
linkar run demultiplex \
  --platform aviti \
  --bcl-dir /path/to/raw_runs/AVITI_RUN_001 \
  --outdir ./AVITI_RUN_001
```

`linkar run` includes render, execution, output collection, and `.linkar` metadata writing in one command. When it runs inside an active Linkar project, it also records the run in `project.yaml`.

With the default binding, Illumina and AVITI demultiplex manifests are resolved only from `/api/get/samplesheet/flowcell/{flowcell}`. Normal Illumina run folders use the final folder component without its leading `A`; AVITI reads `FlowcellID` from `RunParameters.json`. Pass `--flowcell-id` only as an explicit override. The returned ZIP review bundle is validated and cached with its evidence and README, while the extracted primary manifest is copied into the rendered workspace. API or bundle errors stop rendering, and the legacy `demultiplex` template never reads `RunManifest.csv` from the raw AVITI run directory.

Export an ad hoc demultiplexing run:

```bash
linkar run export_demux \
  --run-dir /path/to/processed_runs/example_run \
  --project-name example_fastq_export \
  --verbose
```

Export one `Sample_Project` from a demultiplex run containing several projects:

```bash
linkar run export_demux \
  --run-dir /path/to/processed_runs/example_run \
  --sample-project Project_A \
  --project-name Project_A_fastq_export \
  --verbose
```

After adopting a single `Sample_Project` folder, export can use the adopted folder directly:

```bash
linkar run export_demux \
  --run-dir /path/to/processed_runs/example_run/results/output/Project_A \
  --project-name Project_A_fastq_export \
  --verbose
```

### Run nf-core RNA-seq Processing for 3' mRNA-seq

After finishing demultiplexing, create a project and adopt the processed run:

```bash
cd /path/to/projects/

linkar project init \
  --name example_3mrnaseq_project \
  --adopt /path/to/processed_runs/example_run

cd example_3mrnaseq_project
linkar project view
```

If the demultiplex run contains several `Sample_Project` folders, adopt the specific project output
folder instead of the whole demultiplex run. The demultiplex template writes `.linkar/meta.json` and
`template_outputs.json` directly inside each `results/output/<Sample_Project>/` folder.

```bash
cd /data/projects

linkar project init \
  --name 260428_Name1_Name2_NC_3mRNAseq \
  --adopt /data/fastq/260428_NB501289_0996_AHLMFJBGYX/results/output/260428_Name1_Name2_NC_3mRNAseq/

cd /data/projects/260428_Name1_Name2_NC_3mRNAseq
linkar render nfcore_3mrnaseq --agendo-id EXAMPLE_REQUEST_ID
```

Run the nf-core 3' mRNA-seq workflow. The default binding can reuse demultiplex outputs and resolve metadata from `agendo_id`.

```bash
linkar run nfcore_3mrnaseq \
  --agendo-id EXAMPLE_REQUEST_ID \
  --outdir ./nfcore_3mrnaseq \
  --verbose
```

If you want to inspect before execution:

```bash
linkar render nfcore_3mrnaseq \
  --agendo-id EXAMPLE_REQUEST_ID \
  --outdir ./nfcore_3mrnaseq

cd nfcore_3mrnaseq
bash run.sh
cd ..
linkar collect nfcore_3mrnaseq
```

If there are multiple batches in the project and you want to run separate nf-core processing runs, you can do:

```bash
linkar render nfcore_3mrnaseq \
  --agendo-id EXAMPLE_REQUEST_ID \
  --umi true \
  --spikein true \
  --outdir nfcore_tissue1 \
  --genome Sscrofa11.1
```

Don't forget to manually adjust the generated `samplesheet.csv` which by default includes all samples. Then render the template again for another batch with different parameters:

```bash
linkar render nfcore_3mrnaseq \
  --agendo-id EXAMPLE_REQUEST_ID \
  --outdir nfcore_tissue2 \
  --genome Sscrofa11.1
```

### Run nf-core small RNA-seq Processing

After demultiplexing, render the editable `nf-core/smrnaseq` workspace. The
default binding generates the official three-column samplesheet from the latest
curated demultiplex FASTQ outputs:

```bash
linkar render nfcore_smrnaseq \
  --genome Sscrofa11.1 \
  --mirna-gtf /path/to/ssc.gff3 \
  --mature /path/to/ssc_mature.fa \
  --hairpin /path/to/ssc_hairpin.fa

cd nfcore_smrnaseq
bash run.sh
```

The wrapper is pinned to `nf-core/smrnaseq` `2.4.1`, runs with Docker and
Nextflow `-resume`, and saves generated reference indices by default. Before
execution, inspect `samplesheet.csv` and `config/run_params.env`, and confirm
that `three_prime_adapter` and any UMI settings match the library kit. For pig,
the facility configuration maps `Sscrofa11.1` to miRTrace species code `ssc`.
The current miRBase genome download does not provide `ssc.gff3`, so pig runs
must provide the matching `mirna_gtf`, `mature`, and `hairpin` reference files
explicitly. All three must come from the same database release.

### Run Differential Gene Expression Analysis

Run the editable DGEA workspace after RNA-seq quantification outputs are recorded:

```bash
linkar run dgea
```

If there are multiple nf-core runs in the project and you want to use a specific upstream result set:

```bash
linkar render dgea \
  --salmon-dir nfcore_tissue1/results/star_salmon/ \
  --organism sscrofa \
  --application 3mrnaseq \
  --outdir DGEA_Tissue1 \
  --samplesheet nfcore_tissue1/samplesheet.csv
```

### Run ERCC spike-in QC report

Run the ERCC spike-in QC report when the same RNA-seq quantification outputs are available:

```bash
linkar run ercc
```

### RRBS methylation-seq

Run the RRBS-first `nf-core/methylseq` wrapper after demultiplex outputs are recorded:

```bash
linkar run nfcore_methylseq \
  --agendo-id EXAMPLE_REQUEST_ID
```

The default binding can generate the methylseq samplesheet from demultiplexed FASTQ names, resolve `genome`, and set the MultiQC title from the project name.

### Run Single-cell RNA-seq Processing, QC, and Integration

After finishing demultiplexing, create a Linkar project and adopt the processed run or the relevant
`Sample_Project` output folder:

```bash
cd /path/to/projects/

linkar project init \
  --name example_scrnaseq_project \
  --adopt /path/to/processed_runs/example_run/results/output/example_project

cd example_scrnaseq_project
linkar project view
```

Run the facility wrapper around `nf-core/scrnaseq`, currently pinned to pipeline revision `4.2.0`.
The default binding can generate the nf-core samplesheet from recorded demultiplex FASTQs, resolve
`genome` from `agendo_id`, and set host CPU and memory caps. The pipeline revision is independent
of the 10x library chemistry: set `--protocol` to the chemistry actually used (`10XV2`, `10XV3`, or
`10XV4`) rather than inferring it from the nf-core version.

```bash
linkar run nfcore_scrnaseq \
  --binding default \
  --agendo-id EXAMPLE_REQUEST_ID \
  --aligner star \
  --protocol 10XV3 \
  --expected-cells 5000 \
  --verbose
```

For Cell Ranger-backed processing, use `aligner=cellranger`. When `protocol` is omitted for this
aligner, the wrapper resolves it to `auto`.

```bash
linkar run nfcore_scrnaseq \
  --binding default \
  --agendo-id EXAMPLE_REQUEST_ID \
  --aligner cellranger \
  --expected-cells 5000 \
  --verbose
```

If you want to inspect the generated Nextflow command before execution:

```bash
linkar render nfcore_scrnaseq \
  --binding default \
  --agendo-id EXAMPLE_REQUEST_ID \
  --aligner star \
  --protocol 10XV3 \
  --outdir ./nfcore_scrnaseq

cd nfcore_scrnaseq
bash run.sh
cd ..
linkar collect nfcore_scrnaseq
```

Create the editable Scanpy preprocessing and QC workspace from the latest recorded
`nfcore_scrnaseq` output:

```bash
linkar run scrna_prep \
  --binding default \
  --verbose
```

You can also run `scrna_prep` directly from an existing raw-count `.h5ad`:

```bash
linkar run scrna_prep \
  --input-h5ad /path/to/adata.raw_counts.h5ad \
  --organism mouse \
  --verbose
```

Or from a matrix-style input such as 10x HDF5, 10x MTX, ParseBio, ScaleBio, STARsolo, or Cell Ranger
`per_sample_outs`:

```bash
linkar run scrna_prep \
  --input-matrix /path/to/filtered_feature_bc_matrix.h5 \
  --input-format 10x_h5 \
  --organism human \
  --verbose
```

Run dataset integration after preprocessing. The default binding can use the latest
`scrna_prep` output as `input_h5ad`.

```bash
linkar run scrna_integrate \
  --binding default \
  --integration-method scvi \
  --batch-key batch \
  --condition-key condition \
  --verbose
```

For a lighter classical integration backend:

```bash
linkar run scrna_integrate \
  --input-h5ad scrna_prep/results/adata.prep.h5ad \
  --integration-method harmony \
  --batch-key batch \
  --condition-key condition \
  --verbose
```

The integration template intentionally fails if the chosen `batch_key` is missing or contains only
one real batch. For `integration_method=scvi` or `scanvi`, the input object must include raw counts
in `adata.layers["counts"]`.

### Single-cell ATAC-seq

Run Cell Ranger ATAC after a compatible FASTQ directory is recorded or passed explicitly:

```bash
linkar run cellranger_atac \
  --fastq-dir /path/to/processed_runs/example_run/results/output/example_project \
  --reference /path/to/references/example_cellranger_atac_reference
```

### Generate Summary

Use this after one or more analysis runs have been adopted into `project.yaml`. The template now attempts LLM polishing by default and falls back to deterministic drafts if the API settings are missing. Keep secrets in the environment, not in `project.yaml`:

```bash
export LINKAR_LLM_API_KEY="..."
export LINKAR_LLM_BASE_URL="https://api.example.org/v1"
export LINKAR_LLM_MODEL="example-model"

linkar run summary \
  --outdir ./summary
```

This keeps the visible analysis summary workspace in `./summary` and overwrites `summary/results/` on reruns instead of leaving the user to inspect historical `.linkar/runs/...` snapshots.

For ad hoc method drafting from existing scripts, QC reports, configs, or result folders, use an LLM
to generate a single Word document directly:

```bash
linkar run methods_from_paths \
  --input-paths analysis/,qc/,scripts/ \
  --out-file Methods_project.docx
```

The direct template keeps the main output at `results/methods.docx`; pass
`--keep-intermediates true` only when you want the extracted context, markdown drafts, prompt, and
LLM response for review.

### Export

Use this after the project contains the runs and reports you want to publish.

Prepare and inspect the generated export specification before submission:

```bash
linkar clean . --dry-run
linkar clean .
linkar run export --prepare-only
less export/results/export_job_spec.json
```

The public job spec does not retain the export password. Credentials are stored separately in
`export/results/export_credentials.json` with owner-only (`0600`) permissions and are intentionally
omitted from Linkar's output contract.

Submit the first export:

```bash
linkar run export
```

Update an existing export after regenerating reports or adding files. This uses
the export engine refresh endpoint, so the existing job id, username, password,
and download link are preserved through the private credentials file:

```bash
linkar run export --refresh
```

Check an export job:

```bash
linkar run export_status \
  --job-id EXAMPLE_JOB_ID \
  --verbose
```

Delete an exported web project from the export engine and configured web
backends:

```bash
linkar run export_del \
  --project-id EXAMPLE_PROJECT_ID \
  --verbose
```

To clean a specific export engine job instead, pass `--job-id EXAMPLE_JOB_ID`.

## Troubleshooting

Show the active project and recorded runs:

```bash
linkar project view
linkar project runs
```

Inspect a run:

```bash
linkar inspect RUN_INSTANCE_ID
```

Collect outputs again after manually executing or editing a rendered run:

```bash
linkar collect ./run_directory
```

Rendered `run.sh` scripts normally call `linkar collect` and then
`linkar clean` automatically after successful execution. Use the explicit
`linkar collect` command when you changed outputs manually or are working with
an older rendered workspace.

Confirm global configuration:

```bash
linkar config pack show
linkar config author show
```

If a required parameter cannot be resolved automatically, pass it explicitly with its template option, for example `--samplesheet`, `--genome`, `--fastq-dir`, or `--reference`.

## Template Catalog

| Template | Purpose | Details |
| --- | --- | --- |
| [`demultiplex`](templates/demultiplex/linkar_template.yaml) | Clone and run the pinned demultiplexing workflow, writing processed outputs under `results/`. | [README](templates/demultiplex/README.md) |
| [`nfcore_demultiplex`](templates/nfcore_demultiplex/linkar_template.yaml) | Run `nf-core/demultiplex` for Illumina and Element AVITI raw run folders with project-level FASTQ and MultiQC views. | [README](templates/nfcore_demultiplex/README.md) |
| [`nfcore_3mrnaseq`](templates/nfcore_3mrnaseq/linkar_template.yaml) | Run the site-specific `nf-core/rnaseq` wrapper for 3' mRNA-seq projects. | [README](templates/nfcore_3mrnaseq/README.md) |
| [`nfcore_rnaseq`](templates/nfcore_rnaseq/linkar_template.yaml) | Run the facility-specific `nf-core/rnaseq` wrapper for total RNA-seq and mRNA-seq projects. | [README](templates/nfcore_rnaseq/README.md) |
| [`nfcore_smrnaseq`](templates/nfcore_smrnaseq/linkar_template.yaml) | Run the facility-specific `nf-core/smrnaseq` wrapper for small-RNA and miRNA sequencing projects. | [README](templates/nfcore_smrnaseq/README.md) |
| [`nfcore_methylseq`](templates/nfcore_methylseq/linkar_template.yaml) | Run the facility-specific `nf-core/methylseq` wrapper for RRBS projects. | [README](templates/nfcore_methylseq/README.md) |
| [`nfcore_scrnaseq`](templates/nfcore_scrnaseq/linkar_template.yaml) | Run the facility-focused `nf-core/scrnaseq` wrapper for single-cell RNA-seq projects. | [README](templates/nfcore_scrnaseq/README.md) |
| [`cellranger_multi`](templates/cellranger_multi/linkar_template.yaml) | Pair GEX and Feature Barcode libraries and render one Cell Ranger multi analysis per GEM well. | [README](templates/cellranger_multi/README.md) |
| [`cellranger_aggr`](templates/cellranger_aggr/linkar_template.yaml) | Aggregate compatible Cell Ranger count, multi, or V(D)J outputs with automatic input discovery and explicit normalization control. | [README](templates/cellranger_aggr/README.md) |
| [`scrna_prep`](templates/scrna_prep/linkar_template.yaml) | Create and run an editable scverse/Scanpy single-cell RNA-seq preprocessing workspace with Quarto QC reporting. | [README](templates/scrna_prep/README.md) |
| [`scrna_integrate`](templates/scrna_integrate/linkar_template.yaml) | Create and run an editable scverse/Scanpy single-cell RNA-seq dataset integration workspace with baseline and integrated QC reporting. | [README](templates/scrna_integrate/README.md) |
| [`scrna_annotate`](templates/scrna_annotate/linkar_template.yaml) | Run a provider-based single-cell RNA-seq annotation workspace with marker-gene evidence, standard provider JSON, and Quarto method reports. | [README](templates/scrna_annotate/README.md) |
| [`scrna_annotate_celltypist`](templates/scrna_annotate_celltypist/linkar_template.yaml) | Annotate human or mouse single-cell data with CellTypist models and standardized review outputs. | [README](templates/scrna_annotate_celltypist/README.md) |
| [`scrna_annotate_manual_markers`](templates/scrna_annotate_manual_markers/linkar_template.yaml) | Annotate single-cell clusters from explicit marker programs with Scanpy scores and a Quarto review report. | [README](templates/scrna_annotate_manual_markers/README.md) |
| [`scrna_annotate_scanvi_reference`](templates/scrna_annotate_scanvi_reference/linkar_template.yaml) | Transfer single-cell labels from a reference dataset with scVI/scANVI and standardized review outputs. | [README](templates/scrna_annotate_scanvi_reference/README.md) |
| [`scrna_annotate_sctype`](templates/scrna_annotate_sctype/linkar_template.yaml) | Annotate human or mouse single-cell clusters with ScType marker catalogs and standardized review outputs. | [README](templates/scrna_annotate_sctype/README.md) |
| [`scrna_annotate_zebrafish`](templates/scrna_annotate_zebrafish/linkar_template.yaml) | Run a focused zebrafish scRNA-seq annotation workspace using cluster markers, an explicit zebrafish marker catalog, and a Quarto review report. | [README](templates/scrna_annotate_zebrafish/README.md) |
| [`scrna_annotate_audit`](templates/scrna_annotate_audit/linkar_template.yaml) | Audit and reconcile multiple single-cell annotation providers into reviewed final labels and exportable outputs. | [README](templates/scrna_annotate_audit/README.md) |
| [`cloupe`](templates/cloupe/linkar_template.yaml) | Convert an annotated H5AD file into a 10x Genomics Loupe Browser `.cloupe` export in a separate EULA-aware workspace. | [README](templates/cloupe/README.md) |
| [`dgea`](templates/dgea/linkar_template.yaml) | Create and run an editable R/Quarto differential expression workspace. | [README](templates/dgea/README.md) |
| [`mirna_differential`](templates/mirna_differential/linkar_template.yaml) | Create and run an editable DESeq2 workspace for mature-miRNA two-group, paired, and longitudinal interaction analyses. | [README](templates/mirna_differential/README.md) |
| [`dgea_interaction`](templates/dgea_interaction/linkar_template.yaml) | Analyze paired genotype-by-stimulation RNA-seq data with interaction tests, response classes, pathways, and optional evidence-bound LLM interpretation. | [README](templates/dgea_interaction/README.md) |
| [`ercc`](templates/ercc/linkar_template.yaml) | Create and run an editable ERCC spike-in QC workspace with Quarto reporting. | [README](templates/ercc/README.md) |
| [`methylation_array_analysis`](templates/methylation_array_analysis/linkar_template.yaml) | Create and run an editable Illumina methylation array study workspace with preprocessing, batch-aware analysis, and ordered Quarto reports. | [README](templates/methylation_array_analysis/README.md) |
| [`cellranger_atac`](templates/cellranger_atac/linkar_template.yaml) | Discover ATAC samples, run `cellranger-atac count`, and optionally aggregate libraries. | [README](templates/cellranger_atac/README.md) |
| [`summary`](templates/summary/linkar_template.yaml) | Generate long and short bioinformatics analysis summaries from Linkar project history. | [README](templates/summary/README.md) |
| [`methods_from_paths`](templates/methods_from_paths/linkar_template.yaml) | Use an LLM to generate a publication methods Word document directly from supplied scripts, QC reports, configs, and result folders. | [README](templates/methods_from_paths/README.md) |
| [`export`](templates/export/linkar_template.yaml) | Build and submit a project export bundle from recorded project outputs. | [README](templates/export/README.md) |
| [`export_demux`](templates/export_demux/linkar_template.yaml) | Export an ad hoc demultiplexing run outside a full Linkar project. | [README](templates/export_demux/README.md) |
| [`export_bcl`](templates/export_bcl/linkar_template.yaml) | Export a raw sequencing run without writing metadata into the source folder. | [README](templates/export_bcl/README.md) |
| [`export_status`](templates/export_status/linkar_template.yaml) | Query the export engine status for an existing export job. | [README](templates/export_status/README.md) |
| [`export_del`](templates/export_del/linkar_template.yaml) | Delete an exported web project from the export engine and configured web backends. | [README](templates/export_del/README.md) |
| [`archive_raw`](templates/archive_raw/linkar_template.yaml) | Archive raw sequencing run folders with a manifest log. | [README](templates/archive_raw/README.md) |
| [`archive_fastq`](templates/archive_fastq/linkar_template.yaml) | Archive processed sequencing run folders with a manifest log and optional cleanup. | [README](templates/archive_fastq/README.md) |
| [`archive_projects`](templates/archive_projects/linkar_template.yaml) | Archive project folders with a manifest log and optional cleanup. | [README](templates/archive_projects/README.md) |

## Functions and Discovery

### Binding Functions

The default binding in [`linkar_pack.yaml`](linkar_pack.yaml) uses Python functions from [`functions/`](functions/README.md). These functions are small by design: each returns one parameter value for one Linkar render/run context.

| Function | Purpose | Details |
| --- | --- | --- |
| [`get_api_samplesheet`](functions/get_api_samplesheet.py) | Resolve a demultiplexing manifest from an explicit value or a validated flowcell API review bundle. | [functions README](functions/README.md#get_api_samplesheet) |
| [`get_demultiplex_render_outdir`](functions/get_demultiplex_render_outdir.py) | Derive the default demultiplex render directory from the raw run folder name. | [functions README](functions/README.md#get_demultiplex_render_outdir) |
| [`get_nfcore_demultiplex_render_outdir`](functions/get_nfcore_demultiplex_render_outdir.py) | Derive the default `nfcore_demultiplex` render directory from `raw_run_dir`. | [functions README](functions/README.md#get_nfcore_demultiplex_render_outdir) |
| [`get_nfcore_demultiplex_flowcell_samplesheet`](functions/get_nfcore_demultiplex_flowcell_samplesheet.py) | Resolve Illumina SampleSheet.csv or AVITI RunManifest.csv for `nfcore_demultiplex`. | [functions README](functions/README.md#get_nfcore_demultiplex_flowcell_samplesheet) |
| [`get_demultiplex_fastq_dir`](functions/get_demultiplex_fastq_dir.py) | Resolve the sample FASTQ directory from recorded demultiplex outputs. | [functions README](functions/README.md#get_demultiplex_fastq_dir) |
| [`generate_nfcore_rnaseq_samplesheet_forward`](functions/generate_nfcore_rnaseq_samplesheet_forward.py) | Generate an nf-core samplesheet from demultiplexed read pairs recorded in project history. | [functions README](functions/README.md#generate_nfcore_rnaseq_samplesheet_forward) |
| [`generate_nfcore_3mrnaseq_samplesheet`](functions/generate_nfcore_3mrnaseq_samplesheet.py) | Generate an nf-core samplesheet from the latest demultiplex results directory. | [functions README](functions/README.md#generate_nfcore_3mrnaseq_samplesheet) |
| [`get_agendo_genome`](functions/get_agendo_genome.py) | Map metadata API organism values to supported genome identifiers. | [functions README](functions/README.md#get_agendo_genome) |
| [`get_agendo_umi`](functions/get_agendo_umi.py) | Resolve UMI metadata for nf-core runs. | [functions README](functions/README.md#get_agendo_umi) |
| [`get_agendo_spikein`](functions/get_agendo_spikein.py) | Resolve spike-in metadata for nf-core runs. | [functions README](functions/README.md#get_agendo_spikein) |
| [`get_host_max_cpus`](functions/get_host_max_cpus.py) | Use 80 percent of detected host CPUs as a safe default. | [functions README](functions/README.md#get_host_max_cpus) |
| [`get_host_max_memory`](functions/get_host_max_memory.py) | Use 80 percent of detected host memory as a safe default. | [functions README](functions/README.md#get_host_max_memory) |
| [`get_dgea_salmon_dir`](functions/get_dgea_salmon_dir.py) | Resolve the latest upstream Salmon output directory for DGEA. | [functions README](functions/README.md#get_dgea_salmon_dir) |
| [`get_dgea_samplesheet`](functions/get_dgea_samplesheet.py) | Resolve the upstream samplesheet used for DGEA metadata. | [functions README](functions/README.md#get_dgea_samplesheet) |
| [`get_dgea_organism`](functions/get_dgea_organism.py) | Convert upstream genome or organism metadata into a DGEA organism value. | [functions README](functions/README.md#get_dgea_organism) |
| [`get_dgea_application`](functions/get_dgea_application.py) | Record the upstream application label for DGEA reports. | [functions README](functions/README.md#get_dgea_application) |
| [`get_dgea_name`](functions/get_dgea_name.py) | Use the active Linkar project name as the DGEA report name. | [functions README](functions/README.md#get_dgea_name) |
| [`get_dgea_authors`](functions/get_dgea_authors.py) | Read project author metadata for DGEA reports. | [functions README](functions/README.md#get_dgea_authors) |
| [`software_versions`](functions/software_versions.py) | Write standardized `software_versions.json` files for analysis summary generation. | [functions README](functions/README.md#software_versions) |

Internal helper modules are documented in the functions README but are not intended to be called directly from `linkar_pack.yaml`.

### Discovery Helpers

The `discovery/` modules are read-only helpers for agents and automation layers. They do not execute templates. They help answer questions such as:

- Which project folders exist under a configured project root?
- Which raw or processed sequencing runs are available?
- Which references look relevant for a workflow?

Example:

```python
from discovery.projects import list_projects
from discovery.references import recommended_references

projects = list_projects("/path/to/projects")
references = recommended_references(organism="example_organism", workflow="example_workflow")
```

## Development Checks

Install the shared CI dependencies, run every template/helper test, and validate the complete pack:

```bash
python3 -m pip install --requirement requirements-ci.txt
python3 scripts/run_tests.py
linkar pack validate .
```

`requirements-ci.txt` tracks Linkar's `main` branch intentionally so CI checks the current
interaction contract between Linkar and this pack.

Run focused template tests:

```bash
python3 templates/cellranger_atac/test.py
python3 templates/cellranger_multi/test.py
python3 templates/cellranger_aggr/test.py
python3 templates/summary/test.py
python3 templates/methods_from_paths/test.py
python3 templates/dgea/test.py
python3 templates/nfcore_demultiplex/test.py
python3 templates/nfcore_3mrnaseq/test.py
python3 templates/nfcore_scrnaseq/test.py
python3 templates/scrna_prep/test.py
python3 templates/scrna_integrate/test.py
```

Run discovery tests:

```bash
python3 -m unittest discovery.test_discovery
```

Validate YAML syntax after editing templates:

```bash
python3 - <<'PY'
from pathlib import Path
import yaml

for path in Path("templates").glob("*/linkar_template.yaml"):
    yaml.safe_load(path.read_text())
    print("ok", path)
PY
```
