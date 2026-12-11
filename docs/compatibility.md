# Linkar compatibility and qualification

The supported engine range is **Linkar >=0.9,<0.12** with machine protocol
`linkar-machine/1`, declared in the root `linkar_pack.yaml`. Linkar 0.10 validates
this metadata before activating an updated pack. Linkar 0.9 can use this pack's
machine interface, but does not enforce the compatibility declaration itself.
Versions outside the declared range need qualification before the range changes.

There is no independent pack-wide release number. The resolved Git revision
identifies the pack, while each template retains its own version. Compatibility
metadata and CI qualification do not change the scientific settings or silently
upgrade existing rendered workspaces.

## CI matrix

The three entries in `.github/workflows/ci.yml` pin an exact Linkar commit for 0.9.0,
0.10.1 and 0.11.0. Each job installs the selected runtime alongside the same pinned
`requirements-ci.txt` test dependencies, asserts the actual runtime version,
runs all scripts discovered by `scripts/run_tests.py`, and validates the whole
pack. Fail-fast is disabled so a failure in one pair does not hide the other.

`requirements-ci.txt` supplies the default qualified runtime for manual CI setup;
the matrix overrides that runtime explicitly. A passing job qualifies its exact
runtime commit plus the checked-out pack revision. It does not certify every
future commit with the same version string.

Use the qualified 0.11.0 release for managed updates and lightweight version
discovery. Its `linkar updates --refresh --format json` command reports release
and pack revision observations without cloning, installing, executing templates
or rewriting Project pins. Interactive notices use cached observations and a
bounded background refresh. Availability is not qualification or deployment
permission. The 0.10.1 compatibility row retains acceptance for older installations
and the corrected pipx receipt behavior.

This compatibility expansion does not change `demultiplex` 0.4.1, the pinned
upstream pipeline or processing parameters. The earlier real Illumina single-end
comparison remains evidence for its exact recorded runtime and profile; it is not
relabelled as a new scientific conversion under 0.11.0. The runtime matrix and
machine-mode regressions establish compatibility for the new tool pair.

Use Python 3.12 for the complete suite: the pinned Scanpy 1.12.1 dependency
requires Python >=3.12. Use an isolated environment, temporary Linkar home and
synthetic fixtures; do not substitute a user's active pack or production paths.
Some export tests bind a temporary loopback HTTP server. A sandbox that refuses
local sockets cannot run those cases; do not count that refusal as a pass.

## Updating the qualified pair

1. Select the proposed exact Linkar commit and pack revision. Keep user-owned
   local changes and previously rendered workspaces untouched.
2. Install the pinned test dependencies and selected Linkar in an isolated
   environment. Verify the imported runtime version and source revision.
3. Run `python scripts/run_tests.py` and `linkar pack validate .` for each matrix
   runtime. Fix failures without weakening the assertions or skipping cases.
4. Run the SeqWatch adapter/Linkar/demultiplex synthetic contract when the
   machine interface changes. Pipeline failure, frozen-input changes, launch
   fencing and output-attribution errors must retain the intended outcomes.
5. Update the exact pins, compatibility declaration if necessary, and relevant
   docs. Require the complete matrix before merging the candidate pair.

## Scientific and deployment acceptance

The complete pack suite exercises synthetic fixtures, mocks and orchestration;
it is not evidence that a real converter produced scientifically equivalent
reads. The demultiplex template's bounded first-record check is not full-file
gzip integrity, read-count validation or QC acceptance.

Real converter acceptance needs an explicitly authorized instrument-derived
dataset and reviewed expected output. Keep supplied source data read-only;
write all execution, logs, comparisons and reports to a separate destination.
Record the actual converter executable identity, pipeline/pack/runtime commits,
frozen manifest and comparison results. Existing FASTQs/QC can support a read-only
comparison but do not by themselves prove a fresh conversion was executed.

The installed converter and its permissions also need qualification: a successful
version probe alone does not establish a working conversion environment. CPU/
memory enforcement, supervisor restart/reboot recovery and production activation
remain separate deployment gates owned by SeqWatch. A passing pack matrix does
not enable unattended jobs or broaden the existing observer's permissions.
