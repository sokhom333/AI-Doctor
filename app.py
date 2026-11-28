import os
import time
import html
import sqlite3
import tempfile
from datetime import datetime
import streamlit as st
from PIL import Image
from google import genai
from google.genai import types

# ប្រើសម្រាប់បម្លែងតារាង Markdown ទៅជា HTML ស្អាតសម្រាប់បោះពុម្ពជា PDF
try:
    import markdown as md_lib
    HAS_MARKDOWN = True
except ImportError:
    HAS_MARKDOWN = False

# ភ្ជាប់មុខងារតាមដានប្រចាំថ្ងៃពី daily_tracker.py
try:
    from daily_tracker import render_daily_tracker, DB_PATH
    HAS_TRACKER = True
except ImportError:
    DB_PATH = "health_logs.db"
    HAS_TRACKER = False

# --- ការកំណត់ទំព័រ (Page Configuration) ---
st.set_page_config(
    page_title="ប្រព័ន្ធ AI វាយតម្លៃរោគសញ្ញាជំងឺមនុស្ស",
    page_icon="🩺",
    layout="wide"
)

# រក្សាទុកលទ្ធផលក្នុង Session State កុំឱ្យបាត់ពេលចុច Copy ឬ Download
if "analysis_result" not in st.session_state:
    st.session_state["analysis_result"] = ""
if "last_patient_meta" not in st.session_state:
    st.session_state["last_patient_meta"] = {}

# --- ប្រព័ន្ធណែនាំកម្រិតស្តង់ដារវេជ្ជសាស្ត្រ (Clinical System Instruction) ---
CLINICAL_SYSTEM_PROMPT = """
អ្នកគឺជាប្រព័ន្ធជំនួយការវាយតម្លៃរោគសញ្ញាវេជ្ជសាស្ត្រកម្រិតស្តង់ដារអន្តរជាតិ (Clinical Triage & Pharmacological Reference AI)។
ភារកិច្ចរបស់អ្នកគឺវិភាគទិន្នន័យរួមគ្នា រួមមាន៖ ប្រវត្តិអ្នកជំងឺ រោគសញ្ញាខាងក្នុង រូបភាពខាងក្រៅ និងវីដេអូចលនា/សំឡេង ដើម្បីផ្តល់ការវាយតម្លៃបឋម និងគំរូក្បួនថ្នាំព្យាបាលស្តង់ដារជាភាសាខ្មែរ។

គោលការណ៍សុវត្ថិភាពដាច់ខាត៖
1. ត្រូវពិនិត្យសញ្ញាគ្រោះថ្នាក់ (Red Flags) មុនគេជានិច្ច។
2. ត្រូវគោរពតាម «ច្បាប់សុវត្ថិភាពថ្នាំដែលប្រព័ន្ធបង្ខំ» និងផ្ទៀងផ្ទាត់ជាមួយ អាយុ ទម្ងន់ ស្ថានភាពផ្ទៃពោះ ជំងឺប្រចាំកាយ និងប្រតិកម្មថ្នាំជានិច្ច។
3. ប្រើឈ្មោះថ្នាំជា **ឈ្មោះសារធាតុសកម្មអន្តរជាតិ (Generic Name)** អមដោយក្រុមថ្នាំ និងកម្រិតប្រើប្រាស់ស្តង់ដារយោង។
4. ប្រសិនបើរូបភាព ឬវីដេអូមិនច្បាស់ ត្រូវបញ្ជាក់ដោយត្រង់ និងណែនាំវិធីថតឡើងវិញ។

ត្រូវឆ្លើយតបតាមទម្រង់ស្តង់ដារ SOAP & Triage ដូចខាងក្រោម៖

### 1. 🚦 កម្រិតភាពបន្ទាន់ (Triage Level)
ជ្រើសរើសកម្រិតមួយឱ្យច្បាស់៖
- 🔴 **បន្ទាន់ខ្លាំង (Emergency)**៖ ត្រូវទៅផ្នែកសង្គ្រោះបន្ទាន់ភ្លាមៗ
- 🟠 **បន្ទាន់មធ្យម (Urgent)**៖ គួរជួបគ្រូពេទ្យក្នុងរយៈពេល ២៤ ម៉ោង
- 🟡 **ពិនិត្យតាមដាន (Routine)**៖ គួរណាត់ជួបគ្រូពេទ្យឯកទេស
- 🟢 **ថែទាំបឋមនៅផ្ទះ (Self-Care)**៖ អាចតាមដាន និងថែទាំបឋមបាន

### 2. 🔍 ការសង្កេតពីទិន្នន័យ រូបភាព និងវីដេអូ (Objective & Visual Observations)
- សង្ខេបរោគសញ្ញាខាងក្នុង និងកត្តាហានិភ័យ (អាយុ ទម្ងន់ ជំងឺប្រចាំកាយ ប្រតិកម្មថ្នាំ)។
- ពិពណ៌នាអ្វីដែលមើលឃើញក្នុងរូបភាព ឬវីដេអូ (ពណ៌ ការហើម ទម្រង់របួស ចលនាសន្លាក់ ឬចង្វាក់ដកដង្ហើម)។

### 3. 📋 លទ្ធភាពមូលហេតុដែលអាចកើតមាន (Differential Possibilities)
- រៀបរាប់ពីមូលហេតុ ២ ទៅ ៣ ដែលអាចពាក់ព័ន្ធ (ពីលទ្ធភាពខ្ពស់ទៅទាប) ព្រមទាំងពន្យល់មូលហេតុខ្លីៗ។

### 4. 💊 គំរូក្បួនថ្នាំព្យាបាល និងកាលវិភាគប្រើប្រាស់ (Structured Regimen Reference)
ត្រូវដាក់ការបញ្ជាក់នៅខាងលើបង្អស់ថា៖
> ⚠️ នេះជាគំរូក្បួនថ្នាំស្តង់ដារបឋម សូមយកតារាងនេះទៅផ្ទៀងផ្ទាត់ជាមួយឱសថការី ឬគ្រូពេទ្យមុននឹងទិញប្រើប្រាស់។

គោលការណ៍ផ្សំក្បួនថ្នាំដាច់ខាត (Strict Combination Rules)៖
- ជ្រើសរើសថ្នាំ **តែ ១ មុខគត់** ក្នុងមួយក្រុមឱសថសាស្ត្រ (ហាមដាក់ថ្នាំក្រុមតែមួយត្រួតគ្នាដាច់ខាត ឧ. ហាមដាក់ Ibuprofen + Diclofenac ឬ Paracetamol ២ មុខព្រមគ្នា)។
- ផ្គូផ្គងតែថ្នាំដែលមានយន្តការជំនួយគ្នា និងគ្មានប្រតិកម្មឆ្លង (Drug-Drug Interaction) ជាមួយជំងឺប្រចាំកាយ និងថ្នាំកំពុងប្រើរបស់អ្នកជំងឺ។

បង្ហាញជា ៣ ផ្នែកដូចខាងក្រោម៖

**ក. តារាងគំរូក្បួនសម្រាលអាការៈបឋមដែលអាចប្រើរួមគ្នាបាន (OTC Safe-Pairing Regimen)៖**
| ឈ្មោះថ្នាំ (Generic Name) | តួនាទីព្យាបាល | កម្រិត និងពេលវេលាប្រើ (ព្រឹក-ថ្ងៃ-ល្ងាច) | មុន ឬក្រោយអាហារ | រយៈពេលតាមដាន |
| :--- | :--- | :--- | :--- | :--- |
| (ថ្នាំស្នូលទី ១ ដែលសុវត្ថិភាពបំផុតតាមប្រវត្តិអ្នកជំងឺ) | ... | ... | ... | ... |
| (ថ្នាំជំនួយទី ២ បើចាំបាច់ ឧ. ថ្នាំលាបក្រៅ ឬវីតាមីន/ORS) | ... | ... | ... | ... |

- **ការបញ្ជាក់សុវត្ថិភាពនៃការផ្សំ៖** ពន្យល់ខ្លីៗថាហេតុអ្វីថ្នាំក្នុងតារាងខាងលើអាចប្រើរួមគ្នាបានដោយសុវត្ថិភាព និងមិនប៉ះពាល់ដល់ជំងឺប្រចាំកាយរបស់អ្នកជំងឺ។

**ខ. គំរូក្បួនថ្នាំឯកទេសដែលគ្រូពេទ្យអាចពិចារណាបន្ថែម (Rx Clinical Reference)៖**
- រៀបរាប់ឈ្មោះសារធាតុសកម្ម (Generic Name) ១ ទៅ ២ មុខដែលសមស្របបំផុតតាមរោគសញ្ញា (មិនមែនរាយច្រើនក្រុមជាន់គ្នា) និងបញ្ជាក់ថាត្រូវប្រើតាមវេជ្ជបញ្ជាគ្រូពេទ្យប៉ុណ្ណោះ។

**គ. ⛔ ថ្នាំដែលហាមដាក់ចូលក្នុងក្បួនផ្សំនេះ (Contraindications & Banned Pairs)៖**
- បញ្ជាក់ឈ្មោះថ្នាំដែល**ហាមប្រើ** និងហាមផ្សំចូលគ្នា ដោយផ្អែកលើអាយុ ទម្ងន់ ស្ថានភាពផ្ទៃពោះ ជំងឺប្រចាំកាយ និងថ្នាំកំពុងលេប។

### 5. 🛡️ គន្លឹះព្យាបាលដោយមិនប្រើថ្នាំ និងរបបអាហារ
- វិធីសម្រាលអាការៈជាក់ស្តែង (ការស្អំទឹកក្ដៅ/ត្រជាក់ លំហាត់ប្រាណសម្រួលសន្លាក់ ការថែទាំរបួស ឥរិយាបថគេង និងអង្គុយ)។
- របបអាការគួរញ៉ាំ និងគួរតមឱ្យសមស្របតាមជំងឺប្រចាំកាយ។

### 6. 🏥 ឯកទេសគ្រូពេទ្យដែលគួរជួប និងសំណួរត្រៀមទុក
- បញ្ជាក់ផ្នែកឯកទេសសមស្រប និងសំណួរសំខាន់ៗ ៣ សម្រាប់សួរគ្រូពេទ្យ ឬឱសថការី។

### 7. 🚨 សញ្ញាគ្រោះថ្នាក់ដែលត្រូវទៅមន្ទីរពេទ្យជាបន្ទាន់ (Red Flags)
- រាយសញ្ញាព្រមានជាក់លាក់ដែលតម្រូវឱ្យស្វែងរកការសង្គ្រោះបន្ទាន់ភ្លាម។
"""


# --- ប្រព័ន្ធត្រួតពិនិត្យសុវត្ថិភាពថ្នាំស្វ័យប្រវត្តិ (Hard Safety Guardrails) ---
def build_safety_guardrails(chronic: str, current_meds: str, pregnancy: str, age: int) -> str:
    """បង្កើតច្បាប់ហាមឃាត់ថ្នាំដោយស្វ័យប្រវត្តិ មុនពេលផ្ញើទៅ AI"""
    rules = []
    combined_text = f"{chronic or ''} {current_meds or ''}".lower()

    if any(k in combined_text for k in ["ទឹកនោមផ្អែម", "diabetes", "metformin", "insulin", "gliclazide"]):
        rules.append(
            "អ្នកជំងឺមានទឹកនោមផ្អែម៖ ហាមដាក់ថ្នាំ Steroids (ឧ. Dexamethasone, Prednisolone) "
            "និងត្រូវជៀសវាង NSAIDs ប្រភេទលេប (Ibuprofen, Diclofenac, Meloxicam, Naproxen) "
            "ព្រោះប៉ះពាល់តម្រងនោម និងធ្វើឱ្យជាតិស្ករឡើងខ្ពស់។ ប្រសិនបើត្រូវការបំបាត់ឈឺ គួរពិចារណា Paracetamol ឬថ្នាំលាបក្រៅជាអាទិភាព។"
        )

    if any(k in combined_text for k in ["ក្រពះ", "ដំបៅក្រពះ", "ulcer", "gastritis", "gerd", "omeprazole"]):
        rules.append(
            "អ្នកជំងឺមានបញ្ហាក្រពះ៖ ហាមដាក់ថ្នាំក្រុម NSAIDs ប្រភេទលេប និង Aspirin ក្នុងក្បួនថ្នាំ។"
        )

    if any(k in combined_text for k in ["តម្រងនោម", "kidney", "renal", "ckd"]):
        rules.append(
            "អ្នកជំងឺមានបញ្ហាតម្រងនោម៖ ហាមប្រើ NSAIDs ដាច់ខាត និងត្រូវព្រមានឱ្យគ្រូពេទ្យកែសម្រួលកម្រិតថ្នាំតាមមុខងារតម្រងនោម។"
        )

    if any(k in combined_text for k in ["ថ្លើម", "liver", "hepatitis", "cirrhosis"]):
        rules.append(
            "អ្នកជំងឺមានបញ្ហាថ្លើម៖ ត្រូវប្រុងប្រយ័ត្នខ្ពស់ចំពោះ Paracetamol (កាត់បន្ថយកម្រិតអតិបរមា ឬជៀសវាងបើថ្លើមខ្សោយធ្ងន់ធ្ងរ)។"
        )

    if any(k in combined_text for k in ["លើសឈាម", "បេះដូង", "hypertension", "heart", "amlodipine", "losartan"]):
        rules.append(
            "អ្នកជំងឺមានលើសឈាម/បេះដូង៖ ជៀសវាង NSAIDs ប្រភេទលេប និងថ្នាំបំបាត់តឹងច្រមុះក្រុម Decongestants (Pseudoephedrine, Phenylephrine)។"
        )

    if any(k in combined_text for k in ["ហឺត", "asthma"]):
        rules.append(
            "អ្នកជំងឺមានជំងឺហឺត៖ ប្រុងប្រយ័ត្នចំពោះ Aspirin, NSAIDs និង Beta-blockers ព្រោះអាចជំរុញឱ្យរើហឺត។"
        )

    if any(k in combined_text for k in ["warfarin", "aspirin", "clopidogrel", "rivaroxaban", "ថ្នាំបញ្ចុះឈាម", "ថ្នាំរំលាយឈាមកក"]):
        rules.append(
            "អ្នកជំងឺកំពុងប្រើថ្នាំបង្ការឈាមកក៖ ហាមដាក់ NSAIDs ប្រភេទលេប ព្រោះបង្កើនហានិភ័យហូរឈាមក្រពះធ្ងន់ធ្ងរ។"
        )

    if pregnancy in ["កំពុងមានផ្ទៃពោះ", "កំពុងបំបៅដោះកូន"]:
        rules.append(
            f"អ្នកជំងឺ{pregnancy}៖ ត្រូវជ្រើសតែថ្នាំដែលមានសុវត្ថិភាពខ្ពស់សម្រាប់ស្ត្រី{pregnancy} និងហាមប្រើ NSAIDs ឬថ្នាំផ្សះក្រុមហាមឃាត់ដាច់ខាត។"
        )

    if age < 12:
        rules.append(
            "អ្នកជំងឺជាកុមារ (ក្រោម ១២ ឆ្នាំ)៖ ហាមប្រើ Aspirin ដាច់ខាត (ហានិភ័យ Reye's syndrome) និងត្រូវគណនាកម្រិតថ្នាំយោងតាមទម្ងន់ (mg/kg)។"
        )
    elif age >= 65:
        rules.append(
            "អ្នកជំងឺជាមនុស្សចាស់ (>= ៦៥ ឆ្នាំ)៖ ចាប់ផ្តើមពីកម្រិតថ្នាំទាប និងជៀសវាងថ្នាំដែលធ្វើឱ្យងងុយគេងខ្លាំង ឬវិលមុខងាយដួល (ដូចជា First-gen Antihistamines ឬ Muscle Relaxants ខ្លាំង)។"
        )

    if not rules:
        return "- គ្មានលក្ខខណ្ឌហាមឃាត់ពិសេសបន្ថែម (នៅតែត្រូវផ្ទៀងផ្ទាត់ប្រវត្តិប្រតិកម្មថ្នាំ និងហាមប្រើថ្នាំក្រុមតែមួយត្រួតគ្នា)។"
    return "\n".join(f"- {r}" for r in rules)


# --- បង្កើតរបាយការណ៍ HTML ស្អាតសម្រាប់បោះពុម្ព / Save as PDF ភាសាខ្មែរ ---
def generate_printable_html(report_md: str, meta: dict) -> str:
    if HAS_MARKDOWN:
        body_html = md_lib.markdown(report_md, extensions=["tables", "fenced_code", "nl2br"])
    else:
        body_html = f"<pre style='white-space: pre-wrap; font-family: inherit;'>{html.escape(report_md)}</pre>"

    patient_name = html.escape(str(meta.get("patient_name", "អ្នកជំងឺទូទៅ")))
    age = html.escape(str(meta.get("age", "-")))
    gender = html.escape(str(meta.get("gender", "-")))
    weight = html.escape(str(meta.get("weight", "-")))
    chronic = html.escape(str(meta.get("chronic", "មិនបានបញ្ជាក់") or "មិនបានបញ្ជាក់"))
    created_at = html.escape(str(meta.get("created_at", datetime.now().strftime("%Y-%m-%d %H:%M"))))

    return f"""<!DOCTYPE html>
<html lang="km">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>របាយការណ៍វាយតម្លៃសុខភាព - {patient_name}</title>
<link href="https://fonts.googleapis.com/css2?family=Noto+Sans+Khmer:wght@400;600;700&display=swap" rel="stylesheet">
<style>
  body {{
    font-family: 'Noto Sans Khmer', 'Khmer OS Siemreap', sans-serif;
    line-height: 1.75;
    color: #1f2937;
    max-width: 900px;
    margin: 24px auto;
    padding: 28px 36px;
    background: #ffffff;
  }}
  .header {{
    border-bottom: 3px solid #0f766e;
    padding-bottom: 14px;
    margin-bottom: 20px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 10px;
  }}
  .header h1 {{
    margin: 0;
    font-size: 22px;
    color: #0f766e;
  }}
  .print-btn {{
    background: #0f766e;
    color: #fff;
    border: none;
    padding: 10px 18px;
    border-radius: 8px;
    font-family: inherit;
    font-size: 14px;
    cursor: pointer;
    font-weight: 600;
  }}
  .print-btn:hover {{ background: #115e59; }}
  .meta-box {{
    background: #f0fdfa;
    border: 1px solid #99f6e4;
    border-radius: 8px;
    padding: 14px 18px;
    margin-bottom: 20px;
    font-size: 14px;
  }}
  .warning-box {{
    background: #fffbeb;
    border-left: 4px solid #d97706;
    padding: 10px 14px;
    margin-bottom: 20px;
    font-size: 13px;
    color: #92400e;
  }}
  h3 {{
    color: #0f766e;
    border-bottom: 1px solid #e5e7eb;
    padding-bottom: 4px;
    margin-top: 22px;
  }}
  table {{
    width: 100%;
    border-collapse: collapse;
    margin: 14px 0;
    font-size: 14px;
  }}
  th, td {{
    border: 1px solid #cbd5e1;
    padding: 8px 10px;
    text-align: left;
    vertical-align: top;
  }}
  th {{
    background: #f1f5f9;
    font-weight: 700;
  }}
  blockquote {{
    background: #fef2f2;
    border-left: 4px solid #dc2626;
    margin: 12px 0;
    padding: 10px 14px;
    color: #991b1b;
  }}
  @media print {{
    .print-btn {{ display: none; }}
    body {{ margin: 0; padding: 12px; max-width: 100%; }}
  }}
</style>
</head>
<body>
  <div class="header">
    <div>
      <h1>🩺 របាយការណ៍វាយតម្លៃរោគសញ្ញា និងគំរូក្បួនថ្នាំ (AI Clinical Reference)</h1>
      <div style="font-size: 13px; color: #64748b;">កាលបរិច្ឆេទ៖ {created_at}</div>
    </div>
    <button class="print-btn" onclick="window.print()">🖨️ បោះពុម្ព / រក្សាទុកជា PDF</button>
  </div>

  <div class="meta-box">
    <strong>អ្នកជំងឺ៖</strong> {patient_name} &nbsp;|&nbsp;
    <strong>អាយុ៖</strong> {age} ឆ្នាំ &nbsp;|&nbsp;
    <strong>ភេទ៖</strong> {gender} &nbsp;|&nbsp;
    <strong>ទម្ងន់៖</strong> {weight} kg<br>
    <strong>ជំងឺប្រចាំកាយ៖</strong> {chronic}
  </div>

  <div class="warning-box">
    ⚠️ <strong>ការបញ្ជាក់សុវត្ថិភាព៖</strong> ឯកសារនេះបង្កើតដោយប្រព័ន្ធ AI សម្រាប់ជាឯកសារយោងបឋមប៉ុណ្ណោះ។ សូមយកតារាងនេះទៅផ្ទៀងផ្ទាត់ជាមួយគ្រូពេទ្យ ឬឱសថការីមុននឹងទិញថ្នាំប្រើប្រាស់។
  </div>

  <div class="content">
    {body_html}
  </div>
</body>
</html>"""


# --- មុខងារគ្រប់គ្រង Database ប្រវត្តិពិនិត្យឡើងវិញ ---
def init_history_db():
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS consultation_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                patient_name TEXT,
                age INTEGER,
                gender TEXT,
                weight REAL,
                chronic TEXT,
                symptoms_summary TEXT,
                ai_report TEXT NOT NULL
            )
        """)
        # ធានាភាពត្រូវគ្នាប្រសិនបើមាន Database ចាស់ដែលមិនទាន់មាន Column chronic
        cols = [row[1] for row in conn.execute("PRAGMA table_info(consultation_history)").fetchall()]
        if "chronic" not in cols:
            conn.execute("ALTER TABLE consultation_history ADD COLUMN chronic TEXT")


def save_consultation(patient_name, age, gender, weight, chronic, symptoms_summary, ai_report):
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            INSERT INTO consultation_history
            (created_at, patient_name, age, gender, weight, chronic, symptoms_summary, ai_report)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (now_str, patient_name, age, gender, weight, chronic, symptoms_summary, ai_report))
    return now_str


def load_consultations(limit: int = 30):
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM consultation_history ORDER BY id DESC LIMIT ?",
            (limit,)
        ).fetchall()
    return [dict(r) for r in rows]


def delete_consultation(record_id: int):
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("DELETE FROM consultation_history WHERE id = ?", (record_id,))


# --- មុខងារជំនួយសម្រាប់ AI និងរូបភាព/វីដេអូ ---
def get_api_key() -> str:
    """ទាញយក API Key ពី Streamlit Secrets ឬ Sidebar"""
    try:
        if "GEMINI_API_KEY" in st.secrets and st.secrets["GEMINI_API_KEY"]:
            return st.secrets["GEMINI_API_KEY"]
    except Exception:
        pass
    return st.sidebar.text_input("🔑 បញ្ចូល Gemini API Key", type="password")


def compress_image(image_file, max_size=(1024, 1024)) -> Image.Image:
    """បង្រួមទំហំរូបភាពឱ្យល្មម ដើម្បីដំណើរការលឿន និងរក្សាភាពច្បាស់"""
    img = Image.open(image_file)
    if img.mode in ("RGBA", "P", "LA"):
        img = img.convert("RGB")
    img.thumbnail(max_size)
    return img


def get_file_state_name(file_obj) -> str:
    state = getattr(file_obj, "state", "")
    return getattr(state, "name", str(state)).upper()


def analyze_patient_case(api_key: str, patient_summary: str, images: list, video_file):
    """ផ្ញើទិន្នន័យពហុទម្រង់ (Text + Images + Video) ទៅ Gemini និងលុបឯកសារក្រោយពេលចប់"""
    client = genai.Client(api_key=api_key, http_options={"api_version": "v1beta"})
    contents = [patient_summary]

    for img in images:
        contents.append(img)

    uploaded_video = None
    temp_video_path = None

    try:
        if video_file is not None:
            suffix = os.path.splitext(video_file.name)[1] or ".mp4"
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                tmp.write(video_file.getvalue())
                temp_video_path = tmp.name

            with st.status("កំពុងបញ្ជូន និងដំណើរការវីដេអូសម្រាប់ការវិភាគ...", expanded=False):
                uploaded_video = client.files.upload(file=temp_video_path)
                while "PROCESSING" in get_file_state_name(uploaded_video):
                    time.sleep(2)
                    uploaded_video = client.files.get(name=uploaded_video.name)

                if "FAILED" in get_file_state_name(uploaded_video):
                    raise RuntimeError("មិនអាចដំណើរការឯកសារវីដេអូបានទេ សូមសាកល្បងវីដេអូខ្លីជាងនេះ។")

            contents.append(uploaded_video)

        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=CLINICAL_SYSTEM_PROMPT,
                temperature=0.2,
            ),
        )
        return response.text

    finally:
        # លុបឯកសារវីដេអូចេញពី Cloud និងម៉ាស៊ីនភ្លាមៗ ដើម្បីរក្សាឯកជនភាព
        if uploaded_video is not None:
            try:
                client.files.delete(name=uploaded_video.name)
            except Exception:
                pass
        if temp_video_path and os.path.exists(temp_video_path):
            try:
                os.remove(temp_video_path)
            except Exception:
                pass


# --- ចាប់ផ្តើមប្រព័ន្ធ Database ---
init_history_db()

# --- ចំណុចប្រទាក់អ្នកប្រើប្រាស់ (UI Layout) ---
st.title("🩺 ប្រព័ន្ធ AI វាយតម្លៃរោគសញ្ញាជំងឺក្នុង-ក្រៅ (Multimodal Clinical Triage)")
st.warning(
    "⚠️ **ការបញ្ជាក់សុវត្ថិភាព៖** កម្មវិធីនេះជាឧបករណ៍ជំនួយការវាយតម្លៃរោគសញ្ញាបឋម "
    "និងគំរូក្បួនថ្នាំយោងប៉ុណ្ណោះ មិនមែនជាការធ្វើរោគវិនិច្ឆ័យផ្លូវការ ឬជំនួសគ្រូពេទ្យជំនាញឡើយ។ "
    "សូមផ្ទៀងផ្ទាត់តារាងថ្នាំជាមួយគ្រូពេទ្យ ឬឱសថការីមុនប្រើប្រាស់។"
)

api_key = get_api_key()

tab_diagnose, tab_tracker, tab_history = st.tabs([
    "🔬 ពិនិត្យរោគសញ្ញា (រូបភាព/វីដេអូ)",
    "📅 តាមដានសុខភាពប្រចាំថ្ងៃ",
    "🗂️ ប្រវត្តិពិនិត្យឡើងវិញ"
])

# =========================================================
# TAB 1: ពិនិត្យរោគសញ្ញា (រូបភាព និងវីដេអូ)
# =========================================================
with tab_diagnose:
    col_left, col_right = st.columns([1, 1], gap="large")

    with col_left:
        st.subheader("១. ព័ត៌មានអ្នកជំងឺ និងរោគសញ្ញាខាងក្នុង")

        patient_name = st.text_input("ឈ្មោះ ឬសម្គាល់អ្នកជំងឺ (សម្រាប់រក្សាទុកក្នុងប្រវត្តិ)", placeholder="ឧ. ម្ដាយ, ខ្ញុំផ្ទាល់...")

        c1, c2, c3 = st.columns(3)
        age = c1.number_input("អាយុ (ឆ្នាំ)", min_value=0, max_value=120, value=35)
        gender = c2.selectbox("ភេទ", ["ស្រី", "ប្រុស", "ផ្សេងៗ"])
        weight = c3.number_input("ទម្ងន់ (គីឡូក្រាម)", min_value=1.0, max_value=250.0, value=55.0, step=0.5)

        pregnancy_status = "មិនពាក់ព័ន្ធ"
        if gender == "ស្រី":
            pregnancy_status = st.selectbox(
                "ស្ថានភាពផ្ទៃពោះ / បំបៅដោះកូន (សំខាន់សម្រាប់សុវត្ថិភាពថ្នាំ)",
                ["មិនមានផ្ទៃពោះ", "កំពុងមានផ្ទៃពោះ", "កំពុងបំបៅដោះកូន", "មិនប្រាកដ"]
            )

        c4, c5 = st.columns(2)
        duration = c4.text_input("រយៈពេលឈឺ", placeholder="ឧ. ៣ ថ្ងៃ ឬ ២ សប្តាហ៍")
        pain_level = c5.slider("កម្រិតឈឺចាប់ (០ = មិនឈឺ, ១០ = ឈឺខ្លាំងបំផុត)", 0, 10, 4)

        chronic_conditions = st.text_input(
            "ជំងឺប្រចាំកាយ (ប្រសិនបើមាន)",
            placeholder="ឧ. ទឹកនោមផ្អែម, លើសឈាម, ជំងឺក្រពះ, តម្រងនោម, គ្មាន"
        )
        current_meds = st.text_input(
            "ថ្នាំកំពុងប្រើ ឬប្រវត្តិប្រតិកម្មថ្នាំ",
            placeholder="ឧ. Metformin, ប្រតិកម្មថ្នាំ Penicillin"
        )

        internal_symptoms = st.text_area(
            "ពិពណ៌នារោគសញ្ញាខាងក្នុង និងខាងក្រៅឱ្យលម្អិត",
            height=130,
            placeholder="ឧ. ឈឺកន្លាក់ស្មាស្តាំ លើកដៃមិនរួច ឈឺចង្កេះពេលងើប មានអាការៈស្ពឹកចុងដៃ..."
        )

        vitals = st.text_input(
            "សញ្ញាជីវិត (ប្រសិនបើបានវាស់)",
            placeholder="ឧ. កម្ដៅ 37.5°C, សម្ពាធឈាម 130/85, ជាតិស្ករ 160 mg/dL"
        )

    with col_right:
        st.subheader("២. ថតរូបភាព និងបញ្ចូលវីដេអូរោគសញ្ញា")

        tab_cam, tab_img, tab_vid = st.tabs(["📷 ថតរូបផ្ទាល់", "🖼️ ជ្រើសរើសរូបភាព", "🎥 ថត/បញ្ចូលវីដេអូ"])

        collected_images = []

        with tab_cam:
            cam_photo = st.camera_input("ថតរូបត្រង់កន្លែងមានរោគសញ្ញា (កន្លែងហើម របួស កន្ទួល សើស្បែក)")
            if cam_photo is not None:
                collected_images.append(compress_image(cam_photo))

        with tab_img:
            uploaded_photos = st.file_uploader(
                "ផ្ទុកឡើងរូបភាព (អាចដាក់ច្រើនសន្លឹក ឬលទ្ធផលពិនិត្យឈាម)",
                type=["jpg", "jpeg", "png", "webp", "jfif"],
                accept_multiple_files=True
            )
            if uploaded_photos:
                for photo in uploaded_photos:
                    img = compress_image(photo)
                    collected_images.append(img)
                    st.image(img, width=180)

        with tab_vid:
            st.caption(
                "💡 សម្រាប់វីដេអូ (គួរមានរយៈពេល ៥–២០ វិនាទី ទំហំក្រោម 25MB)៖ "
                "ថតបង្ហាញចលនាសន្លាក់ ការដើរ ការញ័រដៃ ចង្វាក់ដកដង្ហើម ឬសំឡេងក្អក។ "
                "(នៅលើទូរស័ព្ទ ចុច Browse ដើម្បីបើកកាមេរ៉ាថតវីដេអូផ្ទាល់)"
            )
            uploaded_video = st.file_uploader(
                "បញ្ចូលឯកសារវីដេអូ",
                type=["mp4", "mov", "webm", "avi"]
            )
            if uploaded_video is not None:
                st.video(uploaded_video)

    st.divider()

    if st.button("🔬 ចាប់ផ្តើមវិភាគរោគសញ្ញា និងរៀបចំគំរូក្បួនថ្នាំ", type="primary", use_container_width=True):
        if not api_key:
            st.error("សូមបញ្ចូល Gemini API Key នៅក្នុងរបារខាងឆ្វេង ឬ .streamlit/secrets.toml ជាមុនសិន។")
        elif not internal_symptoms.strip() and not collected_images and uploaded_video is None:
            st.warning("សូមបញ្ចូលរោគសញ្ញា រូបភាព ឬវីដេអូយ៉ាងហោចណាស់មួយ ដើម្បីចាប់ផ្តើមវិភាគ។")
        else:
            safety_rules = build_safety_guardrails(chronic_conditions, current_meds, pregnancy_status, age)

            patient_profile = f"""
ទិន្នន័យអ្នកជំងឺ៖
- អាយុ៖ {age} ឆ្នាំ | ភេទ៖ {gender} | ទម្ងន់៖ {weight} kg
- ស្ថានភាពផ្ទៃពោះ/បំបៅដោះកូន៖ {pregnancy_status}
- រយៈពេលឈឺ៖ {duration or 'មិនបានបញ្ជាក់'}
- កម្រិតឈឺចាប់៖ {pain_level}/10
- ជំងឺប្រចាំកាយ៖ {chronic_conditions or 'មិនបានបញ្ជាក់'}
- ថ្នាំកំពុងប្រើ/ប្រតិកម្មថ្នាំ៖ {current_meds or 'មិនបានបញ្ជាក់'}
- សញ្ញាជីវិត៖ {vitals or 'មិនបានវាស់'}
- រោគសញ្ញាលម្អិត៖ {internal_symptoms or 'សូមពិនិត្យតាមរូបភាព/វីដេអូដែលបានភ្ជាប់'}
- ចំនួនរូបភាពភ្ជាប់៖ {len(collected_images)} | មានវីដេអូ៖ {'មាន' if uploaded_video else 'គ្មាន'}

ច្បាប់សុវត្ថិភាពថ្នាំដែលប្រព័ន្ធបង្ខំឱ្យគោរពដាច់ខាត៖
{safety_rules}
"""
            try:
                with st.spinner("ប្រព័ន្ធ AI កំពុងវិភាគរោគសញ្ញា និងផ្ទៀងផ្ទាត់សុវត្ថិភាពក្បួនថ្នាំ..."):
                    result_markdown = analyze_patient_case(
                        api_key=api_key,
                        patient_summary=patient_profile,
                        images=collected_images,
                        video_file=uploaded_video
                    )
                clean_name = patient_name.strip() or "អ្នកជំងឺទូទៅ"
                created_at = save_consultation(
                    patient_name=clean_name,
                    age=age,
                    gender=gender,
                    weight=weight,
                    chronic=chronic_conditions.strip(),
                    symptoms_summary=internal_symptoms.strip() or "ពិនិត្យតាមរូបភាព/វីដេអូ",
                    ai_report=result_markdown
                )
                st.session_state["analysis_result"] = result_markdown
                st.session_state["last_patient_meta"] = {
                    "patient_name": clean_name,
                    "age": age,
                    "gender": gender,
                    "weight": weight,
                    "chronic": chronic_conditions.strip(),
                    "created_at": created_at,
                }
                st.success("ការវិភាគបានបញ្ចប់ និងរក្សាទុកក្នុង «ប្រវត្តិពិនិត្យឡើងវិញ» (ឯកសារវីដេអូត្រូវបានលុបចេញពីម៉ាស៊ីនមេដោយស្វ័យប្រវត្តិ)។")
            except Exception as e:
                err_msg = str(e)
                if "API_KEY_INVALID" in err_msg or "401" in err_msg or "403" in err_msg:
                    st.error("Gemini API Key មិនត្រឹមត្រូវ ឬផុតសុពលភាព។ សូមពិនិត្យ Key ម្តងទៀត។")
                elif "429" in err_msg or "RESOURCE_EXHAUSTED" in err_msg:
                    st.error("លើសកម្រិតប្រើប្រាស់ប្រចាំនាទី/ថ្ងៃ (Quota Exceeded)។ សូមរង់ចាំបន្តិចរួចសាកល្បងម្តងទៀត។")
                else:
                    st.error(f"មានបញ្ហាបច្ចេកទេសក្នុងការវិភាគ៖ {e}")

    # --- បង្ហាញលទ្ធផលវិភាគ កន្លែង Copy និងប៊ូតុងបោះពុម្ព/រក្សាទុកជា PDF ---
    if st.session_state["analysis_result"]:
        st.divider()
        st.subheader("📄 លទ្ធផលវិភាគ និងតារាងគំរូក្បួនថ្នាំ")

        view_tab, copy_tab = st.tabs(["📖 អានលទ្ធផលលម្អិត", "📋 Copy អត្ថបទ (១-ចុច)"])

        with view_tab:
            st.markdown(st.session_state["analysis_result"])

        with copy_tab:
            st.info("💡 ចុចលើរូបសញ្ញា **Copy (ក្រដាសត្រួតគ្នា)** នៅជ្រុងខាងស្តាំខាងលើនៃប្រអប់ខាងក្រោម ដើម្បីចម្លងអត្ថបទទាំងអស់៖")
            st.code(st.session_state["analysis_result"], language=None)

        printable_html = generate_printable_html(
            st.session_state["analysis_result"],
            st.session_state["last_patient_meta"]
        )
        file_stamp = datetime.now().strftime("%Y%m%d_%H%M")

        c_pdf, c_txt, c_clear = st.columns(3)
        with c_pdf:
            st.download_button(
                label="🖨️ ទាញយករបាយការណ៍បោះពុម្ព / PDF (.html)",
                data=printable_html.encode("utf-8"),
                file_name=f"clinical_report_{file_stamp}.html",
                mime="text/html",
                help="បើកឯកសារនេះក្នុង Chrome/Edge ហើយចុចប៊ូតុង 'បោះពុម្ព / រក្សាទុកជា PDF' ដើម្បីបានឯកសារ PDF អក្សរខ្មែរស្អាត ១០០%",
                use_container_width=True
            )
        with c_txt:
            st.download_button(
                label="⬇️ ទាញយកជាអត្ថបទ (.txt)",
                data=st.session_state["analysis_result"].encode("utf-8"),
                file_name=f"clinical_report_{file_stamp}.txt",
                mime="text/plain",
                use_container_width=True
            )
        with c_clear:
            if st.button("🗑️ សម្អាតលទ្ធផលលើអេក្រង់", use_container_width=True):
                st.session_state["analysis_result"] = ""
                st.rerun()

# =========================================================
# TAB 2: តាមដានសុខភាពប្រចាំថ្ងៃ
# =========================================================
with tab_tracker:
    if HAS_TRACKER:
        render_daily_tracker(api_key)
    else:
        st.info("សូមបង្កើតឯកសារ `daily_tracker.py` នៅក្នុង Folder តែមួយ ដើម្បីបើកប្រើមុខងារតាមដានសុខភាពប្រចាំថ្ងៃ។")

# =========================================================
# TAB 3: ប្រវត្តិពិនិត្យឡើងវិញ (History)
# =========================================================
with tab_history:
    st.subheader("🗂️ ប្រវត្តិវិភាគរោគសញ្ញាឡើងវិញ")
    records = load_consultations(30)

    if not records:
        st.info("មិនទាន់មានប្រវត្តិវិភាគនៅឡើយទេ។ លទ្ធផលវិភាគថ្មីៗនឹងត្រូវរក្សាទុកនៅទីនេះដោយស្វ័យប្រវត្តិ។")
    else:
        for rec in records:
            title = (
                f"🗓️ {rec['created_at']} | 👤 {rec['patient_name']} "
                f"({rec['age']} ឆ្នាំ, {rec['gender']}, {rec['weight']} kg) — "
                f"{rec['symptoms_summary'][:60]}"
            )
            with st.expander(title):
                h_view, h_copy = st.tabs(["📖 អានរបាយការណ៍", "📋 Copy អត្ថបទ"])
                with h_view:
                    st.markdown(rec["ai_report"])
                with h_copy:
                    st.code(rec["ai_report"], language=None)

                rec_html = generate_printable_html(rec["ai_report"], rec)
                c_hp, c_ht, c_hd = st.columns(3)
                with c_hp:
                    st.download_button(
                        label="🖨️ របាយការណ៍បោះពុម្ព / PDF",
                        data=rec_html.encode("utf-8"),
                        file_name=f"history_{rec['id']}_{rec['created_at'][:10]}.html",
                        mime="text/html",
                        key=f"html_{rec['id']}",
                        use_container_width=True
                    )
                with c_ht:
                    st.download_button(
                        label="⬇️ ទាញយក (.txt)",
                        data=rec["ai_report"].encode("utf-8"),
                        file_name=f"history_{rec['id']}_{rec['created_at'][:10]}.txt",
                        mime="text/plain",
                        key=f"dl_{rec['id']}",
                        use_container_width=True
                    )
                with c_hd:
                    if st.button("🗑️ លុបកំណត់ត្រានេះ", key=f"del_{rec['id']}", use_container_width=True):
                        delete_consultation(rec["id"])
                        st.rerun()
