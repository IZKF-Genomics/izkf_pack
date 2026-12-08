#!/usr/bin/env bash
set -euo pipefail

upstream_repo_url="https://github.com/MoSafi2/demultiplexing_prefect"
upstream_commit="4d0c98aa2c4ebe5b3a4aafcee48760d70ee991ca"

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
upstream_repo_dir="${script_dir}/demultiplexing_prefect"
pack_root="${LINKAR_PACK_ROOT:-$(cd "${script_dir}/../.." && pwd)}"
results_dir="${LINKAR_RESULTS_DIR:?}"
samplesheet_path="${SAMPLESHEET:?}"

# Machine execution has its own frozen-input and no-replay contract. Linkar owns
# its terminal state and cleanup; do not call collect/clean from inside this run.
if [[ -n "${LINKAR_EXECUTION_ID:-}" ]]; then
  exec python3 "${script_dir}/execution.py"
fi

if [[ "${samplesheet_path}" != /* ]]; then
  samplesheet_path="${script_dir}/${samplesheet_path#./}"
fi

if [[ "${results_dir}" != /* ]]; then
  results_dir="${script_dir}/${results_dir#./}"
fi

if [[ "${PLATFORM:?}" == "aviti" ]]; then
  python3 "${script_dir}/validate_aviti_manifest.py" \
    --run-dir "${BCL_DIR:?}" \
    --manifest "${samplesheet_path}"
fi

rm -rf "${upstream_repo_dir}"
git clone --depth 1 "${upstream_repo_url}" "${upstream_repo_dir}"
git -C "${upstream_repo_dir}" fetch --depth 1 origin "${upstream_commit}"
git -C "${upstream_repo_dir}" checkout "${upstream_commit}"

mkdir -p "${results_dir}"
export UPSTREAM_COMMIT="${upstream_commit}"
export UPSTREAM_REPO_URL="${upstream_repo_url}"
python3 "${pack_root}/functions/software_versions.py" \
  --spec "${script_dir}/software_versions_spec.yaml" \
  --command "demultiplexer=$(
    if [[ "${PLATFORM:?}" == "aviti" ]]; then
      printf '%s' 'bases2fastq --version'
    else
      printf '%s' 'bcl-convert --version'
    fi
  )" \
  --output "${results_dir}/software_versions.json"

pushd "${upstream_repo_dir}" >/dev/null
pixi run demux-pipeline \
  --outdir "${results_dir}" \
  --platform "${PLATFORM:?}" \
  --input-dir "${BCL_DIR:?}" \
  --samplesheet "${samplesheet_path}" \
  --qc-tool "${QC_TOOL:?}" \
  --contamination-tool "${CONTAMINATION_TOOL:?}" \
  --threads "${THREADS:?}" \
  --output-contract-file "${results_dir}/template_outputs.json" \
  ${KRAKEN_DB:+--kraken-db "${KRAKEN_DB}"} \
  ${BRACKEN_DB:+--bracken-db "${BRACKEN_DB}"} \
  ${FASTQ_SCREEN_CONF:+--fastq-screen-conf "${FASTQ_SCREEN_CONF}"}
popd >/dev/null

if [[ -d "${results_dir}/output" ]]; then
  find "${results_dir}/output" -type d -exec chmod 775 {} +
fi

python3 "${script_dir}/build_project_views.py" --results-dir "${results_dir}"

# Record outputs in Linkar after successful manual execution.
if [[ -n "${LINKAR_PROJECT_DIR:-}" ]]; then
  linkar collect --project "${LINKAR_PROJECT_DIR}" "${script_dir}"
else
  linkar collect "${script_dir}"
fi

# Processing/registration already succeeded. Cleanup failure needs maintenance,
# not another converter run, and must not change the processing exit outcome.
if ! linkar clean "${script_dir}" --yes; then
  printf '%s\n' 'WARNING: demultiplex succeeded; cleanup requires maintenance.' >&2
  printf '%s\n' '{"cleanup":"warning","processing":"succeeded"}' > "${results_dir}/cleanup_warning.json"
fi
