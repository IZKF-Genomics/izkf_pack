#!/usr/bin/env python3
"""Synthetic machine execution regressions; no converters, real runs or network."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
PIN = "4d0c98aa2c4ebe5b3a4aafcee48760d70ee991ca"

FAKE_PIPELINE = r'''#!/usr/bin/env python3
import argparse, gzip, json, os, sys, shutil
from pathlib import Path
if sys.argv[1:] == ['--version']:
    print('pixi test')
    raise SystemExit(0)
assert sys.argv[1:6] == ['run', '--locked', '--no-install', '--offline', 'demux-pipeline'], sys.argv
p=argparse.ArgumentParser()
for key in ('outdir','platform','input-dir','samplesheet','qc-tool','contamination-tool','threads','output-contract-file'):
    p.add_argument('--'+key, required=True)
a=p.parse_args(sys.argv[6:])
r=Path(a.outdir); mode=os.environ.get('TEST_MODE','')
with open(os.environ['LAUNCH_LOG'],'a') as h: h.write('launch\n')
if mode == 'pipeline_failure': raise SystemExit(9)
q=r/'output'/'P1'; q.mkdir(parents=True)
fastq=q/'S1_R1.fastq.gz'
with gzip.open(fastq,'wt') as h:
    h.write('' if mode=='empty_fastq' else '@read\nACGT\n+\nIIII\n')
if mode=='corrupt_fastq': fastq.write_text('broken gzip')
qc=q/'qc'/'falco'/'S1_R1'; qc.mkdir(parents=True)
if mode!='missing_qc': (qc/'fastqc_report.html').write_text('<html>QC</html>')
mq=r/'multiqc'; mq.mkdir()
(mq/'multiqc_report.html').write_text('<html>MultiQC</html>')
project_mq=q/'qc'/'multiqc'; project_mq.mkdir()
(project_mq/'multiqc_report.html').write_text('<html>Project MultiQC</html>')
(r/'samples.tsv').write_text('S1\t'+str(fastq)+'\t\t\tP1\n')
if mode=='legacy_four_columns': (r/'samples.tsv').write_text('S1\t'+str(fastq)+'\t\tP1\n')
if mode=='index_fastq_column': (r/'samples.tsv').write_text('S1\t'+str(fastq)+'\t\t'+str(q/'S1_I1.fastq.gz')+'\tP1\n')
if mode=='wrong_project': (r/'samples.tsv').write_text('S1\t'+str(fastq)+'\t\tOther\n')
if mode=='unexpected_sample': (r/'samples.tsv').write_text('S2\t'+str(fastq)+'\t\tP1\n')
if mode=='duplicate_fastq': (r/'samples.tsv').write_text(('S1\t'+str(fastq)+'\t\tP1\n')*2)
if mode=='reused_pair': (r/'samples.tsv').write_text('S1\t'+str(fastq)+'\t'+str(fastq)+'\tP1\n')
s=r/'.pipeline'/'invocation'; s.mkdir(parents=True)
context={'outdir':str(r),'mode':'demux','thread_budget':int(a.threads),'qc_tool':a.qc_tool.replace(',','+'),'contamination_tool':None,
         'inputs':{'input_dir':a.input_dir,'samplesheet':a.samplesheet}}
if mode=='wrong_context': context['inputs']['input_dir']='/wrong/raw'
(s/'run_summary.json').write_text(json.dumps({'context':context,'counts':{'failures':0}}))
(s/'events.jsonl').write_text(json.dumps({'type':'command_started','step':'demux','tool':'bcl-convert','cmd':[shutil.which('bcl-convert'),'--input-dir',a.input_dir]})+'\n')
payload={'outdir':str(r),'outputs':{'samples_tsv':str(r/'samples.tsv'),'run_summary':str(s/'run_summary.json'),
         'multiqc_report':str(mq/'multiqc_report.html'),'project_multiqc_reports':{'P1':str(project_mq/'multiqc_report.html')},'project_qc_dirs':{'P1':str(q/'qc')},'project_contamination_dirs':{}}}
if mode=='missing_project_report': payload['outputs']['project_multiqc_reports']={}
if mode=='missing_converter_provenance': (s/'events.jsonl').unlink()
if mode=='missing_fastq': fastq.unlink()
if mode=='escaped_fastq':
    fastq.unlink(); fastq.symlink_to(os.environ['SAMPLESHEET'])
if mode=='wrong_fastq_sample':
    renamed=fastq.with_name('Other_R1.fastq.gz'); fastq.rename(renamed)
    (r/'samples.tsv').write_text('S1\t'+str(renamed)+'\t\tP1\n')
Path(a.output_contract_file).write_text('broken json' if mode=='corrupt_contract' else json.dumps(payload))
'''


class ExecutionTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="demux-machine-test-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.workspace = self.root / "attempt"
        self.workspace.mkdir()
        self.raw = self.root / "raw"
        self.raw.mkdir()
        (self.raw / "RunInfo.xml").write_text('<RunInfo><Run><Reads><Read Number="1" NumCycles="151" IsIndexedRead="N"/></Reads></Run></RunInfo>')
        self.manifest = self.workspace / "SampleSheet.csv"
        self.manifest.write_text("[Data]\nSample_ID,Sample_Project,index\nS1,P1,ACGT\n")
        upstream = self.root / "upstream"
        upstream.mkdir()
        (upstream / "pixi.lock").write_text("synthetic locked environment")
        bins = self.root / "bin"
        bins.mkdir()
        for name, content in {
            "pixi": FAKE_PIPELINE,
            "bcl-convert": "#!/bin/sh\necho bcl-convert-test\n",
            "git": "#!/bin/sh\ncase \"$3\" in\nrev-parse) printf '%s\\n' \"${TEST_PIN:-" + PIN + "}\";;\nstatus) printf '%s' \"${TEST_DIRTY:-}\";;\n*) exit 7;;\nesac\n",
            "linkar": "#!/bin/sh\nprintf '%s\\n' called >> \"$NESTED_LINKAR_LOG\"\nexit 88\n",
        }.items():
            script = bins / name
            script.write_text(content)
            script.chmod(0o755)
        self.env = dict(os.environ, PATH=f"{bins}:{os.environ['PATH']}",
            LINKAR_EXECUTION_ID="attempt-001", LINKAR_RESULTS_DIR=str(self.workspace / "results"),
            LINKAR_EVENT_FILE=str(self.workspace / ".linkar/machine/template_events.jsonl"),
            LINKAR_PACK_ROOT=str(HERE.parents[1]), LINKAR_SAMPLESHEET_SHA256=self.digest(),
            SAMPLESHEET=str(self.manifest), BCL_DIR=str(self.raw), UPSTREAM_DIR=str(upstream),
            USE_API_SAMPLESHEET="false", THREADS="2", PLATFORM="illumina", QC_TOOL="falco",
            CONTAMINATION_TOOL="none", ALLOW_EMPTY_FASTQ="false", LAUNCH_LOG=str(self.root / "launches"),
            NESTED_LINKAR_LOG=str(self.root / "nested-linkar"))

    def digest(self):
        return hashlib.sha256(self.manifest.read_bytes()).hexdigest()

    def run_wrapper(self, **overrides):
        return subprocess.run(["bash", str(HERE / "run.sh")], cwd=self.workspace,
            env=self.env | overrides, text=True, capture_output=True, timeout=10)

    def result(self):
        return json.loads((self.workspace / "results/demultiplex_result.json").read_text())

    def test_success_and_replay_fence(self):
        completed = self.run_wrapper()
        self.assertEqual(completed.returncode, 0, completed.stderr)
        result = self.result()
        self.assertEqual(result["state"], "succeeded")
        self.assertEqual(result["processing"], "succeeded")
        self.assertEqual(result["cleanup"], "deferred_to_supervisor")
        software = json.loads((self.workspace / 'results/software_versions.json').read_text())
        actual = next(entry for entry in software['software'] if entry['name']=='demultiplexer')
        self.assertEqual(actual['source'], 'native_command_event')
        self.assertIsNone(actual['version'])
        self.assertEqual(actual['sha256'], hashlib.sha256(Path(actual['executable']).read_bytes()).hexdigest())
        self.assertFalse((self.root / "nested-linkar").exists())
        project = self.workspace / "results/output/P1/.linkar/meta.json"
        self.assertEqual(json.loads(project.read_text())["execution_id"], "attempt-001")
        events = [json.loads(line) for line in Path(self.env["LINKAR_EVENT_FILE"]).read_text().splitlines()]
        self.assertEqual([e["sequence"] for e in events], list(range(1, len(events)+1)))
        self.assertEqual({e["stage"] for e in events}, {"preflight", "pipeline", "validating_outputs", "collecting_outputs"})
        replay = self.run_wrapper()
        self.assertNotEqual(replay.returncode, 0)
        self.assertEqual((self.root / "launches").read_text().splitlines(), ["launch"])
        self.assertEqual(self.result(), result)

    def test_preflight_refuses_changed_manifest_before_launch(self):
        self.manifest.write_text(self.manifest.read_text() + "S2,P1,TTTT\n")
        completed = self.run_wrapper()
        self.assertNotEqual(completed.returncode, 0)
        self.assertFalse((self.root / "launches").exists())
        self.assertEqual(self.result()["failed_stage"], "preflight")

    def test_preflight_refuses_mutable_checkout(self):
        for overrides in ({"TEST_PIN":"bad"}, {"TEST_DIRTY":" M pipeline.py"}, {"UPSTREAM_DIR":""}, {"USE_API_SAMPLESHEET":"true"}):
            with self.subTest(overrides=overrides):
                completed = self.run_wrapper(**overrides)
                self.assertNotEqual(completed.returncode, 0)
                self.assertFalse((self.root / "launches").exists())

    def test_pipeline_failure_preserves_exit_and_does_not_collect(self):
        completed = self.run_wrapper(TEST_MODE="pipeline_failure")
        self.assertNotEqual(completed.returncode, 0)
        result = self.result()
        self.assertEqual(result["pipeline_returncode"], 9)
        self.assertEqual(result["processing"], "failed")
        self.assertEqual(result["metadata_registration"], "not_started")

    def test_missing_corrupt_or_unrelated_outputs_never_succeed(self):
        for mode in ("corrupt_contract", "missing_fastq", "corrupt_fastq", "missing_qc", "wrong_context", "escaped_fastq",
                     "wrong_project", "unexpected_sample", "duplicate_fastq", "reused_pair", "missing_project_report", "missing_converter_provenance", "index_fastq_column"):
            with self.subTest(mode=mode):
                shutil.rmtree(self.workspace / "results", ignore_errors=True)
                completed = self.run_wrapper(TEST_MODE=mode)
                self.assertNotEqual(completed.returncode, 0, completed.stderr)
                result = self.result()
                self.assertEqual(result["processing"], "succeeded")
                self.assertEqual(result["output_validation"], "failed")
                self.assertEqual(result["metadata_registration"], "not_started")

    def test_fastq_filename_must_identify_the_manifest_sample(self):
        completed = self.run_wrapper(TEST_MODE="wrong_fastq_sample")
        self.assertNotEqual(completed.returncode, 0)
        self.assertEqual(self.result()["output_validation"], "failed")

    def test_retained_four_column_table_remains_readable(self):
        completed = self.run_wrapper(TEST_MODE="legacy_four_columns")
        self.assertEqual(completed.returncode, 0, completed.stderr)

    def test_index_fastq_request_is_blocked_before_launch(self):
        self.manifest.write_text("[BCLConvert_Settings]\nCreateFastqForIndexReads,1\n[Data]\nSample_ID,Sample_Project,index\nS1,P1,ACGT\n")
        completed = self.run_wrapper(LINKAR_SAMPLESHEET_SHA256=self.digest())
        self.assertNotEqual(completed.returncode, 0)
        self.assertFalse((self.root / "launches").exists())

    def test_project_metadata_respects_shared_umask_and_existing_mode(self):
        previous = os.umask(0o002)
        try:
            completed = self.run_wrapper()
        finally:
            os.umask(previous)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        meta = self.workspace / "results/output/P1/.linkar/meta.json"
        self.assertEqual(meta.stat().st_mode & 0o777, 0o664)
        result = self.workspace / "results/demultiplex_result.json"
        self.assertEqual(result.stat().st_mode & 0o777, 0o664)
        meta.chmod(0o640)
        subprocess.run([sys.executable, str(HERE / "build_project_views.py"),
                        "--results-dir", str(self.workspace / "results")], check=True,
                       env=self.env, stdout=subprocess.DEVNULL)
        self.assertEqual(meta.stat().st_mode & 0o777, 0o640)

    def test_project_metadata_cannot_follow_external_linkar_directory(self):
        completed = self.run_wrapper()
        self.assertEqual(completed.returncode, 0, completed.stderr)
        meta_dir = self.workspace / "results/output/P1/.linkar"
        shutil.rmtree(meta_dir)
        outside = self.root / "outside"
        outside.mkdir()
        meta_dir.symlink_to(outside, target_is_directory=True)
        completed = subprocess.run([sys.executable, str(HERE / "build_project_views.py"),
                                   "--results-dir", str(self.workspace / "results")],
                                  env=self.env, text=True, capture_output=True)
        self.assertNotEqual(completed.returncode, 0)
        self.assertFalse((outside / "meta.json").exists())

    def test_paired_recipe_requires_both_reads(self):
        (self.raw / "RunInfo.xml").write_text('<RunInfo><Run><Reads><Read NumCycles="151" IsIndexedRead="N"/><Read NumCycles="151" IsIndexedRead="N"/></Reads></Run></RunInfo>')
        completed = self.run_wrapper()
        self.assertNotEqual(completed.returncode, 0)
        self.assertEqual(self.result()["output_validation"], "failed")

    def test_missing_manifest_sample_is_not_inferred_zero(self):
        self.manifest.write_text(self.manifest.read_text() + "S2,P1,TTTT\n")
        completed = self.run_wrapper(LINKAR_SAMPLESHEET_SHA256=self.digest())
        self.assertNotEqual(completed.returncode, 0)
        self.assertEqual(self.result()["processing"], "succeeded")
        self.assertEqual(self.result()["output_validation"], "failed")

    def test_same_fastq_cannot_supply_both_paired_reads(self):
        (self.raw / "RunInfo.xml").write_text('<RunInfo><Run><Reads><Read NumCycles="151" IsIndexedRead="N"/><Read NumCycles="151" IsIndexedRead="N"/></Reads></Run></RunInfo>')
        completed = self.run_wrapper(TEST_MODE="reused_pair")
        self.assertNotEqual(completed.returncode, 0)
        self.assertEqual(self.result()["output_validation"], "failed")

    def test_retained_read_override_is_blocked_before_launch(self):
        self.manifest.write_text("[BCLConvert_Settings]\nOverrideCycles,N151\n[Data]\nSample_ID,Sample_Project,index\nS1,P1,ACGT\n")
        completed = self.run_wrapper(LINKAR_SAMPLESHEET_SHA256=self.digest())
        self.assertNotEqual(completed.returncode, 0)
        self.assertFalse((self.root / "launches").exists())

    def test_untrusted_raw_xml_is_blocked_before_launch(self):
        for text in ('<!DOCTYPE RunInfo [<!ENTITY x "bad">]><RunInfo/>', "x"*(8*1024*1024+1)):
            (self.raw / "RunInfo.xml").write_text(text)
            completed = self.run_wrapper()
            self.assertNotEqual(completed.returncode, 0)
            self.assertFalse((self.root / "launches").exists())

    def test_empty_fastq_requires_explicit_policy(self):
        completed = self.run_wrapper(TEST_MODE="empty_fastq")
        self.assertNotEqual(completed.returncode, 0)
        shutil.rmtree(self.workspace / "results")
        completed = self.run_wrapper(TEST_MODE="empty_fastq", ALLOW_EMPTY_FASTQ="true")
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(self.result()["validation"]["empty_fastq_files"], 1)


if __name__ == "__main__":
    unittest.main()
