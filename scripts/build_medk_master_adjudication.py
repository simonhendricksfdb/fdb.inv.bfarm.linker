from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

INPUTS = [
    {
        'path': Path('output/medknowledge_mapping/assessment/representative_2360_validation/completed_reviews/review_light_27_completed.xlsx'),
        'sheet': 'Review',
        'tranche': 'REVIEW_LIGHT',
        'framework': 'CDS_CONCEPT_EQUIVALENCE',
        'version': 'revised_27',
    },
    {
        'path': Path('output/medknowledge_mapping/assessment/representative_2360_validation/completed_reviews/straight_through_150_completed.xlsx'),
        'sheet': 'Manual validation',
        'tranche': 'PROVISIONAL_STRAIGHT_THROUGH',
        'framework': 'CDS_CONCEPT_EQUIVALENCE',
        'version': 'straight_through_150',
    },
    {
        'path': Path('output/medknowledge_mapping/assessment/representative_2360_validation/completed_reviews/confident_no_link_150_completed.xlsx'),
        'sheet': 'Confident no-link',
        'tranche': 'PROVISIONAL_CONFIDENT_NO_LINK',
        'framework': 'CDS_CONCEPT_EQUIVALENCE',
        'version': 'confident_no_link_150',
    },
    {
        'path': Path(
            'output/medknowledge_mapping/assessment/'
            'representative_2360_validation/completed_reviews/'
            'medk_representative_unvalidated_baseline_high_completed.xlsx'
        ),
        'sheet': 'Baseline high',
        'tranche': 'UNVALIDATED_BASELINE_HIGH',
        'framework': 'CDS_CONCEPT_EQUIVALENCE',
        'version': 'baseline_high_150',
    },
    {
        'path': Path(
            'output/medknowledge_mapping/assessment/'
            'representative_2360_validation/completed_reviews/'
            'medk_representative_substantive_review_completed.xlsx'
        ),
        'sheet': 'Manual validation',
        'tranche': 'SUBSTANTIVE_REVIEW',
        'framework': 'CDS_CONCEPT_EQUIVALENCE',
        'version': 'substantive_review_75',
    },
]

OUT_DIR = Path(
    'output/medknowledge_mapping/assessment/'
    'representative_2360_validation/master'
)
JSONL = OUT_DIR / 'medk_representative_2360_master_adjudication.jsonl'
CSV = OUT_DIR / 'medk_representative_2360_master_adjudication.csv'
XLSX = OUT_DIR / 'medk_representative_2360_master_adjudication.xlsx'
SUMMARY_JSON = OUT_DIR / 'medk_representative_2360_master_summary.json'

IMPORTED_AT = datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def slug(text: str) -> str:
    out=[]
    for ch in text.strip().lower():
        if ch.isalnum(): out.append(ch)
        else: out.append('_')
    s=''.join(out)
    while '__' in s: s=s.replace('__','_')
    return s.strip('_')


def read_sheet(spec: dict[str, Any]) -> list[dict[str, Any]]:
    wb = load_workbook(spec['path'], data_only=True, read_only=True, keep_links=False)
    ws = wb[spec['sheet']]
    worksheet_rows = list(ws.iter_rows(values_only=True))

    header_index = None
    headers = None

    for index, values in enumerate(worksheet_rows[:10]):
        candidate_headers = [
            str(value or '').strip()
            for value in values
        ]
        candidate_keys = [
            slug(header)
            for header in candidate_headers
        ]

        if (
            'pzn' in candidate_keys
            and 'reviewer_overall_conclusion' in candidate_keys
        ):
            header_index = index
            headers = candidate_headers
            break

    if header_index is None or headers is None:
        raise SystemExit(
            f"{spec['path']}: could not locate the header row "
            f"in worksheet {spec['sheet']!r}"
        )

    keys = [slug(header) for header in headers]
    iterator = iter(worksheet_rows[header_index + 1:])
    rows=[]
    for values in iterator:
        values=list(values)
        if all(v is None or str(v).strip()=='' for v in values):
            continue
        row={k:v for k,v in zip(keys,values)}
        conclusion=str(row.get('reviewer_overall_conclusion') or '').strip()
        if not conclusion:
            continue
        row.update({
            'review_source_file': spec['path'].name,
            'review_source_sheet': spec['sheet'],
            'review_imported_at_utc': IMPORTED_AT,
            'review_tranche': spec['tranche'],
            'review_framework': spec['framework'],
            'review_version': spec['version'],
        })
        # normalise PZN as zero-padded text where possible
        pzn=str(row.get('pzn') or '').strip()
        if pzn.isdigit():
            pzn=pzn.zfill(8)
        row['pzn']=pzn
        rows.append(row)
    return rows

all_rows=[]
for spec in INPUTS:
    rows=read_sheet(spec)
    print(spec['path'].name, len(rows))
    all_rows.extend(rows)

# integrity
expected_counts={
    'REVIEW_LIGHT':27,
    'PROVISIONAL_STRAIGHT_THROUGH':150,
    'PROVISIONAL_CONFIDENT_NO_LINK':150,
    'UNVALIDATED_BASELINE_HIGH':150,

    'SUBSTANTIVE_REVIEW':75,
}
actual_counts=Counter(r['review_tranche'] for r in all_rows)
if actual_counts != Counter(expected_counts):
    raise SystemExit(f'Tranche counts mismatch: {actual_counts}')

by_key={}
conflicts=[]
for row in all_rows:
    key=(row['pzn'], str(row.get('operational_tier') or ''))
    if key in by_key:
        if by_key[key].get('reviewer_overall_conclusion') != row.get('reviewer_overall_conclusion'):
            conflicts.append((key, by_key[key].get('reviewer_overall_conclusion'), row.get('reviewer_overall_conclusion')))
        else:
            raise SystemExit(f'Duplicate review row: {key}')
    by_key[key]=row
if conflicts:
    raise SystemExit(f'Conflicting duplicate reviews: {conflicts[:10]}')
if len(all_rows)!=552 or len(by_key)!=552:
    raise SystemExit(f'Expected 552 unique reviews, got {len(all_rows)} rows / {len(by_key)} unique')

# consistent field order: provenance, identity, source, baseline, hybrid, llm, reviewer
preferred=[
'review_source_file','review_source_sheet','review_imported_at_utc','review_tranche','review_framework','review_version',
'pzn','german_product','assessment_cohort','operational_tier','source_ingredients','source_strengths','source_dose_forms','source_routes',
'baseline_decision','baseline_gcn','baseline_generic_name','baseline_ingredients','baseline_strength','baseline_dose_form','baseline_route',
'hybrid_decision','hybrid_changed_top','hybrid_gcn','hybrid_generic_name','hybrid_ingredients','hybrid_strength','hybrid_dose_form','hybrid_route','hybrid_origin',
'llm_review_id','llm_judgement','llm_confidence','llm_requires_review','llm_selected_gcn','llm_generic_name','llm_ingredients','llm_strength','llm_dose_form','llm_route','llm_candidate_origin','llm_issues','llm_evidence_summary','llm_review_reason','alternative_gcns','alternative_details',
'reviewer_ingredient','reviewer_strength','reviewer_dose_form','reviewer_route','reviewer_overall_conclusion','reviewer_confidence','reviewer_notes'
]
all_keys=set().union(*(r.keys() for r in all_rows))
fields=[f for f in preferred if f in all_keys] + sorted(all_keys-set(preferred))

OUT_DIR.mkdir(parents=True, exist_ok=True)
with JSONL.open('w',encoding='utf-8') as f:
    for row in all_rows:
        f.write(json.dumps(row,ensure_ascii=False,separators=(',',':'),default=str)+'\n')
with CSV.open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore')
    w.writeheader(); w.writerows(all_rows)

summary={
    'total_reviewed_records':len(all_rows),
    'unique_pzn_operational_tier_pairs':len(by_key),
    'review_imported_at_utc':IMPORTED_AT,
    'by_tranche':dict(Counter(r['review_tranche'] for r in all_rows)),
    'by_operational_tier':dict(Counter(str(r.get('operational_tier') or '') for r in all_rows)),
    'by_overall_conclusion':dict(Counter(str(r.get('reviewer_overall_conclusion') or '') for r in all_rows)),
    'by_reviewer_confidence':dict(Counter(str(r.get('reviewer_confidence') or '') for r in all_rows)),
    'by_assessment_cohort':dict(Counter(str(r.get('assessment_cohort') or '') for r in all_rows)),
    'sources':[{'file':s['path'].name,'sheet':s['sheet'],'tranche':s['tranche'],'version':s['version']} for s in INPUTS],
}
SUMMARY_JSON.write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

# workbook
wb=Workbook()
ws=wb.active; ws.title='Master adjudication'; ws.sheet_view.showGridLines=False
# title row
ws.merge_cells(start_row=1,start_column=1,end_row=1,end_column=len(fields))
ws.cell(1,1,'MedKnowledge representative 2,360 — master manual adjudication')
ws.cell(1,1).fill=PatternFill('solid',fgColor='1F4E78'); ws.cell(1,1).font=Font(color='FFFFFF',bold=True,size=13)
ws.cell(1,1).alignment=Alignment(vertical='center')
# headers
for c,field in enumerate(fields,1):
    cell=ws.cell(2,c,field)
    cell.fill=PatternFill('solid',fgColor='D9EAF7'); cell.font=Font(bold=True); cell.alignment=Alignment(wrap_text=True,vertical='center')
for r_idx,row in enumerate(all_rows,3):
    for c,field in enumerate(fields,1):
        val=row.get(field)
        cell=ws.cell(r_idx,c,val)
        cell.alignment=Alignment(wrap_text=True,vertical='top')
        if field.startswith('reviewer_'):
            cell.font=Font(color='0000FF')
        elif field.startswith('review_'):
            cell.font=Font(color='666666')
        else:
            cell.font=Font(color='008000')
ws.freeze_panes='G3'; ws.auto_filter.ref=f'A2:{get_column_letter(len(fields))}{len(all_rows)+2}'
ws.row_dimensions[1].height=24; ws.row_dimensions[2].height=38
widths={
'review_source_file':42,'review_source_sheet':24,'review_imported_at_utc':24,'review_tranche':32,'review_framework':28,'review_version':24,
'pzn':12,'german_product':38,'assessment_cohort':20,'operational_tier':32,
'source_ingredients':45,'source_strengths':34,'source_dose_forms':25,'source_routes':22,
'baseline_decision':31,'baseline_gcn':12,'baseline_generic_name':36,'baseline_ingredients':40,'baseline_strength':22,'baseline_dose_form':26,'baseline_route':20,
'hybrid_decision':31,'hybrid_changed_top':18,'hybrid_gcn':12,'hybrid_generic_name':36,'hybrid_ingredients':40,'hybrid_strength':22,'hybrid_dose_form':26,'hybrid_route':20,'hybrid_origin':24,
'llm_review_id':16,'llm_judgement':30,'llm_confidence':15,'llm_requires_review':18,'llm_selected_gcn':14,'llm_generic_name':36,'llm_ingredients':40,'llm_strength':22,'llm_dose_form':26,'llm_route':20,'llm_candidate_origin':24,'llm_issues':45,'llm_evidence_summary':70,'llm_review_reason':55,'alternative_gcns':20,'alternative_details':60,
'reviewer_ingredient':34,'reviewer_strength':34,'reviewer_dose_form':34,'reviewer_route':34,'reviewer_overall_conclusion':36,'reviewer_confidence':20,'reviewer_notes':70,
}
for c,field in enumerate(fields,1): ws.column_dimensions[get_column_letter(c)].width=widths.get(field,18)

# Summary sheet
ss=wb.create_sheet('Summary'); ss.sheet_view.showGridLines=False
ss['A1']='Master adjudication summary'; ss['A1'].fill=PatternFill('solid',fgColor='1F4E78'); ss['A1'].font=Font(color='FFFFFF',bold=True,size=13)
ss.merge_cells('A1:D1')
ss['A3']='Total reviewed'; ss['B3']=len(all_rows)
sections=[('By tranche',summary['by_tranche']),('By conclusion',summary['by_overall_conclusion']),('By reviewer confidence',summary['by_reviewer_confidence']),('By assessment cohort',summary['by_assessment_cohort'])]
row=5
for title,data in sections:
    ss.cell(row,1,title); ss.cell(row,1).fill=PatternFill('solid',fgColor='D9EAF7'); ss.cell(row,1).font=Font(bold=True)
    ss.cell(row,2,'Count'); ss.cell(row,2).fill=PatternFill('solid',fgColor='D9EAF7'); ss.cell(row,2).font=Font(bold=True)
    row+=1
    for k,v in sorted(data.items(),key=lambda kv:(-kv[1],kv[0])):
        ss.cell(row,1,k); ss.cell(row,2,v); row+=1
    row+=1
ss.column_dimensions['A'].width=48; ss.column_dimensions['B'].width=14

# provenance sheet
ps=wb.create_sheet('Provenance'); ps.sheet_view.showGridLines=False
headers=['Source file','Sheet','Tranche','Framework','Version','Imported at (UTC)','Rows imported']
for c,h in enumerate(headers,1):
    ps.cell(1,c,h).fill=PatternFill('solid',fgColor='D9EAF7'); ps.cell(1,c).font=Font(bold=True)
for r,spec in enumerate(INPUTS,2):
    count=sum(1 for row in all_rows if row['review_source_file']==spec['path'].name)
    vals=[spec['path'].name,spec['sheet'],spec['tranche'],spec['framework'],spec['version'],IMPORTED_AT,count]
    for c,v in enumerate(vals,1): ps.cell(r,c,v)
for c,w in enumerate([48,24,34,30,26,26,14],1): ps.column_dimensions[get_column_letter(c)].width=w

wb.save(XLSX)
print('WROTE',JSONL)
print('WROTE',CSV)
print('WROTE',XLSX)
print('WROTE',SUMMARY_JSON)
print(json.dumps(summary,indent=2))
