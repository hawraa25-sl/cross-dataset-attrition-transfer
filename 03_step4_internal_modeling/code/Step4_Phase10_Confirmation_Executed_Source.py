"""Record an explicitly confirmed decision using immutable completed Phase 10 outputs."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import csv, hashlib, io, json, uuid

PRIOR_RUN = 'PHASE10_20261026T162039664509_2599dc02'
PRIOR_SHA = '0e506a5996a5ad6fca1beb5cc4d78952f5049777dda3676c80ab818b177019b4'
DECISION_NAME = 'Step4_Phase10_Shortlist_Decision_Confirmed_20261026.json'
DECISION_SHA = 'd1d4df0b131f1ecb97624a47e2a2053f886efbf4e93183d17bf681be174ab474'
EXPECTED = {'IBM_Extended_LR_PRIMARY', 'IBM_Extended_XGBoost_PRIMARY', 'HR_Primary_Core_LR_PRIMARY'}
TZ = ZoneInfo('Asia/Beirut')

def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()

def require(ok, message):
    if not ok:
        raise RuntimeError('STOPPED: ' + message + '. Original outputs have not been changed.')

def rows(path):
    with Path(path).open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream)
        return reader.fieldnames, list(reader)

def csv_bytes(columns, records):
    stream = io.StringIO(newline='')
    writer = csv.DictWriter(stream, fieldnames=columns, lineterminator='\n')
    writer.writeheader()
    writer.writerows(records)
    return stream.getvalue().encode('utf-8')

def finalize(project, executed_source, source_sha):
    project = Path(project).resolve()
    prior = project / '12_results' / PRIOR_RUN
    evidence_path = prior / 'Step4_Phase10_Run_Evidence.json'
    decision_path = project / '01_analysis_plan' / DECISION_NAME
    require(evidence_path.is_file(), 'Exact completed Phase 10 evidence is missing: ' + str(evidence_path))
    require(decision_path.is_file(), 'Uploaded decision is missing: ' + str(decision_path))
    require(digest(evidence_path) == PRIOR_SHA, 'Prior Phase 10 evidence fingerprint differs')
    require(digest(decision_path) == DECISION_SHA, 'Confirmed decision fingerprint differs')
    require(digest(executed_source) == source_sha, 'Finalization source fingerprint differs')
    evidence = json.loads(evidence_path.read_text(encoding='utf-8'))
    decision = json.loads(decision_path.read_text(encoding='utf-8'))
    require(evidence['Phase9_Readiness'] is True and evidence['Verified_Procedures'] == 20 and evidence['Verified_Outer_Evaluations'] == 300, 'Prior suite was not fully validated')
    require(evidence['Predictive_Model_Fits'] == 0 and evidence['Calibrator_Fits'] == 0 and evidence['Additional_Seeds_Used'] is False, 'Unexpected prior calculation scope')
    checks = evidence['Checks']
    require(len(checks) == 10 and sum(x['Status'] == 'PASS' for x in checks) == 9, 'Prior checks differ from reviewed report')
    pending = [x for x in checks if x['Status'] != 'PASS']
    require(len(pending) == 1 and pending[0]['Check_ID'] == 'RECORDED_SHORTLIST' and pending[0]['Status'] == 'PENDING', 'A check other than the shortlist is unresolved')
    require(decision['Status'] == 'CONFIRMED_BY_USER' and decision['Decided_By'] == 'Hawraa Slaiman' and decision['Decision_Date_Reported'] == '2026-10-26', 'Actual confirmation identity or date differs')
    require(decision['Reviewed_Phase10_Evidence_SHA256'] == PRIOR_SHA and decision['Common_Repetitions'] == [1, 2, 3], 'Decision refers to different evidence or repetitions')
    require(decision['Additional_Repetition_Results_Examined'] is False and decision['Uses_No_New_Statistical_Rule'] is True and decision['Final_Winner_Selected'] is False, 'Decision scope differs')
    stamp = datetime.fromisoformat(decision['Confirmation_Recorded_At'])
    require(stamp.tzinfo is not None and stamp <= datetime.now(TZ) and stamp >= datetime.fromisoformat(evidence['Created_At']), 'Confirmation recording timestamp conflicts with evidence')
    items = decision['Procedures']
    require(len(items) == 3 and {x['Procedure_ID'] for x in items} == EXPECTED and all(x['Disposition'] == 'INCLUDE' for x in items), 'Confirmed shortlist differs')
    for item in items:
        require(item['First_Decisive_Criterion'] in {'OUTER_AP', 'UNCERTAINTY_STABILITY', 'CALIBRATION', 'PARSIMONY'} and bool(item['Rationale'].strip()), 'Missing hierarchy rationale')
        require(set(item['Hierarchy_Assessment']) == {'Outer_AP', 'Uncertainty_Stability', 'Calibration', 'Parsimony'} and all(str(x).strip() for x in item['Hierarchy_Assessment'].values()), 'Incomplete hierarchy assessment')

    # Check all previously verified inputs and every saved output, without fitting or resampling.
    bindings = {str(evidence_path): PRIOR_SHA, str(decision_path): DECISION_SHA, str(executed_source): source_sha}
    bindings.update(evidence['Source_Paths_And_Hashes'])
    for name, entry in evidence['Output_Files'].items():
        path = (prior / name).resolve()
        require(path.is_relative_to(prior.resolve()) and path == Path(entry['Path']).resolve(), 'Output path binding conflict: ' + name)
        bindings[str(path)] = entry['SHA256']
    for name, expected_sha in bindings.items():
        path = Path(name).resolve()
        require(path.is_relative_to(project) and path.is_file() and digest(path) == expected_sha, 'Missing or changed saved input/output: ' + str(path))
    print('PASS: exact decision, completed report and all source/output fingerprints.')

    columns, old_register = rows(prior / 'Step4_Model_Selection_Register.csv')
    require(len(old_register) == 20 and len({x['Procedure_ID'] for x in old_register}) == 20, 'Expected 20 unique original register rows')
    candidates = {x['Procedure_ID'] for x in old_register if x['AP_Screening_Candidate_Status'] == 'CANDIDATE'}
    require(candidates == EXPECTED, 'Saved AP screen and confirmed procedures differ')
    p9_hashes = {x['Evidence_SHA256'] for x in old_register}
    require(p9_hashes == {decision['Phase9_Evidence_SHA256']}, 'Decision is bound to different Phase 9 evidence')
    _, intervals = rows(prior / 'Step4_Aggregated_Performance.csv')
    require(len(intervals) == 460 and all(x['CI_Status'] == 'OK' and int(x['Valid_Resamples']) == 2000 for x in intervals), 'Saved interval completeness differs')
    _, invalid = rows(prior / 'Step4_Conditional_Bootstrap_Invalid_Records.csv')
    require(not invalid, 'Prior report contains invalid bootstrap records')

    now = datetime.now(TZ)
    new_run = project / '12_results' / ('PHASE10_CONFIRMED_' + now.strftime('%Y%m%dT%H%M%S%f') + '_' + uuid.uuid4().hex[:8])
    new_run.mkdir(parents=True, exist_ok=False)
    outputs = dict(evidence['Output_Files'])  # Reused results keep their original paths and fingerprints.
    def write(name, payload):
        path = new_run / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('xb') as stream:
            stream.write(payload)
        outputs[name] = {'Path': str(path), 'SHA256': digest(path)}
    def write_json(name, value):
        write(name, (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
    write('Step4_Phase10_Confirmation_Executed_Source.py', Path(executed_source).read_bytes())
    write('Step4_Phase10_Confirmed_Decision.json', decision_path.read_bytes())
    write('Preserved_Original_Register.csv', (prior / 'Step4_Model_Selection_Register.csv').read_bytes())
    index = {item['Procedure_ID']: item for item in items}
    latest = []
    extra = ['Decided_By', 'Decision_Date_Reported']
    columns = columns + [key for key in extra if key not in columns]
    for original in old_register:
        row = dict(original)
        row['Phase10_Run_ID'] = new_run.name
        row.update(Decided_By='', Decision_Date_Reported='')
        if row['Procedure_ID'] in index:
            item = index[row['Procedure_ID']]
            row.update(Shortlist_Status='SHORTLISTED', Shortlist_Rationale=item['Rationale'], Hierarchy_Assessment=json.dumps(item['Hierarchy_Assessment'], sort_keys=True), First_Decisive_Criterion=item['First_Decisive_Criterion'], Decision_Date=decision['Decision_Date'], Shortlist_Decision_ID=decision['Decision_ID'], Decided_By=decision['Decided_By'], Decision_Date_Reported=decision['Decision_Date_Reported'])
        latest.append(row)
    require(sum(x['Shortlist_Status'] == 'SHORTLISTED' for x in latest) == 3 and all(x['Shortlist_Status'] != 'PENDING_REVIEW' for x in latest), 'Current shortlist remains unresolved')
    historical = [dict(row, **{k: row.get(k, '') for k in extra}) for row in old_register]
    write('Step4_Model_Selection_Register.csv', csv_bytes(columns, historical + latest))
    write('Step4_Current_Shortlist_Status.csv', csv_bytes(columns, latest))
    current_checks = [dict(x) for x in checks]
    for check in current_checks:
        if check['Check_ID'] == 'RECORDED_SHORTLIST':
            check.update(Status='PASS', Details='Explicit confirmation by Hawraa Slaiman, reported decision date 26 October 2026; all three candidates accounted for; source-bound hierarchy assessments recorded; no final winner.')
    current_checks.append(dict(Check_ID='CONFIRMATION_AND_REUSED_OUTPUT_IDENTITIES', Status='PASS', Critical=True, Details='Prior report, all saved outputs, original inputs and confirmed decision fingerprints rechecked; no bootstrap or predictive calculation repeated.'))
    write('Step4_Phase10_Verification.csv', csv_bytes(['Check_ID', 'Status', 'Critical', 'Details'], current_checks))
    report = ['# Phase 10: confirmed initial shortlist', '', 'Status: READY_RECORDED_SHORTLIST', '', 'Decision: Hawraa Slaiman, 26 October 2026.', 'Exact decision time was not supplied. Decision_Date stores the actual confirmation recording timestamp; Decision_Date_Reported preserves the date supplied by the user.', '', '## Current shortlist', '', '| Procedure | Mean outer-fold AP |', '|---|---:|']
    report += [f"| {r['Procedure_ID']} | {float(r['Mean_AP']):.8f} |" for r in latest if r['Shortlist_Status'] == 'SHORTLISTED']
    report += ['', 'The 0.01 AP margin is a practical screen. Retaining both IBM procedures is a documented hierarchy judgment, not a statistical equivalence claim. No final winner is selected.', '', '## Decision rationale']
    for item in items:
        report += ['', '### ' + item['Procedure_ID'], '', item['Rationale']]
        report += ['', *[f"**{key}:** {value}\n" for key, value in item['Hierarchy_Assessment'].items()]]
    report += ['', '## Preserved calculations and records', '', f'Original evaluated report: {prior}', 'All 300 outer evaluations and 460 conditional intervals are reused unchanged. No fitting, predictions, thresholds, folds, resampling or recalibration occurs in this confirmation step.', 'The versioned register contains 20 preserved historical rows followed by 20 current rows. Use Step4_Current_Shortlist_Status.csv for the current 20 procedures.', 'Mean outer-fold AP drives screening. Conditional intervals refer to mean repetition-pooled metrics, a different estimand; they exclude retraining and model-selection uncertainty.', 'Original diagnostic, warning, calibration, uncertainty and reliability details remain in the referenced Phase 10 report. Its PENDING status records the earlier pre-confirmation state.', 'Only the planned Phase 11 stability extension is now eligible; this cell does not launch it. Frozen inputs, folds, completed runs and the original Phase 10 report remain unchanged.']
    write('Step4_Phase10_Shortlist_Confirmation_Report.md', ('\n'.join(report) + '\n').encode('utf-8'))
    # Recheck immutable sources before publishing a READY evidence record.
    for name, expected_sha in bindings.items():
        require(digest(name) == expected_sha, 'A source changed during confirmation: ' + name)
    updated = dict(evidence)
    updated.update(Status='READY_RECORDED_SHORTLIST', Created_At=now.isoformat(), Phase10_Run_ID=new_run.name, Confirmation_Only=True, Prior_Phase10_Run=str(prior), Prior_Phase10_Evidence_SHA256=PRIOR_SHA, Source_Paths_And_Hashes=bindings, Output_Files=outputs, Checks=current_checks, Phase11_Allowed=True, Diagnostic_Regressions_Attempted=0, Reused_Prior_Diagnostic_Regressions_Attempted=evidence['Diagnostic_Regressions_Attempted'], Predictive_Model_Fits=0, Calibrator_Fits=0, New_Predictions=0, Bootstrap_Replicates_Calculated_In_This_Step=0, Code_SHA256=source_sha, Confirmation_Source_Path=str(executed_source), Reused_Output_Keys=[key for key, value in evidence['Output_Files'].items() if outputs.get(key) == value], Confirmation_Decision_ID=decision['Decision_ID'], Shortlisted_Procedures=sorted(EXPECTED), Register_Historical_Rows=20, Register_Current_Rows=20)
    write_json('Step4_Phase10_Run_Evidence.json', updated)
    print('\nPHASE 10: READY_RECORDED_SHORTLIST')
    print('Confirmed shortlist: 3 procedures. Existing 300 evaluations preserved.')
    print('New report folder:', new_run)
    print('No model training or bootstrap calculations repeated. Phase 11 has NOT been launched.')
    return new_run
