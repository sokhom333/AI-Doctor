import sqlite3
from datetime import date
import pandas as pd
import streamlit as st
from google import genai
from google.genai import types

DB_PATH = "health_logs.db"


def init_db():
    """បង្កើតតារាង Database សម្រាប់រក្សាទុកទិន្នន័យសុខភាពប្រចាំថ្ងៃ"""
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS daily_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                log_date TEXT NOT NULL,
                sugar_fasting REAL,
                sugar_post_meal REAL,
                bp_systolic INTEGER,
                bp_diastolic INTEGER,
                pain_level INTEGER,
                meds_taken INTEGER,
                notes TEXT
            )
        """)


def save_log(log_date, sugar_fasting, sugar_post, bp_sys, bp_dia, pain, meds, notes):
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            INSERT INTO daily_logs
            (log_date, sugar_fasting, sugar_post_meal, bp_systolic, bp_diastolic, pain_level, meds_taken, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (str(log_date), sugar_fasting, sugar_post, bp_sys, bp_dia, pain, int(meds), notes))


def load_logs(limit: int = 30) -> pd.DataFrame:
    with sqlite3.connect(DB_PATH) as conn:
        df = pd.read_sql_query(
            f"SELECT * FROM daily_logs ORDER BY log_date DESC, id DESC LIMIT {limit}",
            conn
        )
    return df


def analyze_health_trends(api_key: str, df: pd.DataFrame) -> str:
    """ឱ្យ AI វិភាគនិន្នាការសុខភាពពីកំណត់ត្រាប្រចាំថ្ងៃ"""
    client = genai.Client(api_key=api_key)
    csv_data = df.drop(columns=["id"]).to_csv(index=False)

    prompt = f"""
ខាងក្រោមជាកំណត់ត្រាសុខភាពប្រចាំថ្ងៃរបស់អ្នកជំងឺ (CSV)៖
{csv_data}

សូមវិភាគជាភាសាខ្មែរដោយសង្ខេប និងច្បាស់លាស់៖
1. និន្នាការជាតិស្ករ និងសម្ពាធឈាម (ឡើង ចុះ ឬថេរ និងចំណុចគួរប្រុងប្រយ័ត្ន)
2. និន្នាការកម្រិតឈឺចាប់ និងទម្លាប់លេបថ្នាំប្រចាំថ្ងៃ
3. គន្លឹះថែទាំរបបអាហារ និងការរស់នៅប្រចាំថ្ងៃ
4. ចំណុចសំខាន់ៗដែលគួរកត់ត្រាទុកដើម្បីពិភាក្សាជាមួយគ្រូពេទ្យពេលទៅពិនិត្យ
(ហាមផ្លាស់ប្តូរកម្រិតថ្នាំជំនួសគ្រូពេទ្យ)
"""
    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
        config=types.GenerateContentConfig(temperature=0.2)
    )
    return response.text


def render_daily_tracker(api_key: str):
    init_db()
    if "trend_result" not in st.session_state:
        st.session_state["trend_result"] = ""

    st.subheader("📅 កំណត់ត្រាតាមដានសុខភាពប្រចាំថ្ងៃ")

    with st.form("daily_health_form", clear_on_submit=True):
        c1, c2, c3 = st.columns(3)
        log_date = c1.date_input("កាលបរិច្ឆេទ", value=date.today())
        sugar_fasting = c2.number_input("ជាតិស្ករមុនអាហារ (mg/dL)", min_value=0.0, max_value=600.0, value=110.0)
        sugar_post = c3.number_input("ជាតិស្ករក្រោយអាហារ ២ ម៉ោង (mg/dL)", min_value=0.0, max_value=600.0, value=140.0)

        c4, c5, c6 = st.columns(3)
        bp_sys = c4.number_input("សម្ពាធឈាមលើ (Systolic)", min_value=0, max_value=250, value=120)
        bp_dia = c5.number_input("សម្ពាធឈាមក្រោម (Diastolic)", min_value=0, max_value=150, value=80)
        pain_level = c6.slider("កម្រិតឈឺចាប់ប្រចាំថ្ងៃ (០–១០)", 0, 10, 3)

        meds_taken = st.checkbox("✅ បានលេបថ្នាំប្រចាំថ្ងៃទៀងទាត់", value=True)
        notes = st.text_input("កំណត់ចំណាំ (អាហារ ការគេង កន្លែងឈឺ)", placeholder="ឧ. ឈឺស្មាស្តាំពេលព្រឹក, គេងបាន ៧ ម៉ោង")

        submitted = st.form_submit_button("💾 រក្សាទុកកំណត់ត្រាថ្ងៃនេះ", type="primary")
        if submitted:
            save_log(log_date, sugar_fasting, sugar_post, bp_sys, bp_dia, pain_level, meds_taken, notes)
            st.success("បានរក្សាទុកទិន្នន័យសុខភាពប្រចាំថ្ងៃដោយជោគជ័យ!")

    df = load_logs(30)
    if not df.empty:
        df_chart = df.sort_values(["log_date", "id"]).copy()
        df_chart["label"] = df_chart["log_date"] + " (#" + df_chart["id"].astype(str) + ")"
        df_chart = df_chart.set_index("label")

        col_g1, col_g2, col_g3 = st.columns(3)
        with col_g1:
            st.markdown("**📈 ក្រាហ្វជាតិស្ករ (mg/dL)**")
            st.line_chart(df_chart[["sugar_fasting", "sugar_post_meal"]])
        with col_g2:
            st.markdown("**❤️ ក្រាហ្វសម្ពាធឈាម (mmHg)**")
            st.line_chart(df_chart[["bp_systolic", "bp_diastolic"]])
        with col_g3:
            st.markdown("**📉 ក្រាហ្វកម្រិតឈឺចាប់ (០–១០)**")
            st.line_chart(df_chart[["pain_level"]])

        with st.expander("📋 មើលតារាងទិន្នន័យលម្អិត"):
            st.dataframe(df.drop(columns=["id"]), use_container_width=True)
            st.download_button(
                "⬇️ ទាញយកឯកសារ CSV",
                data=df.to_csv(index=False).encode("utf-8-sig"),
                file_name="daily_health_logs.csv",
                mime="text/csv"
            )

        if st.button("🤖 ឱ្យ AI វិភាគនិន្នាការសុខភាព (១៤ ថ្ងៃចុងក្រោយ)", type="primary", use_container_width=True):
            if not api_key:
                st.error("សូមបញ្ចូល Gemini API Key ជាមុនសិន។")
            else:
                try:
                    with st.spinner("AI កំពុងវិភាគទិន្នន័យប្រចាំថ្ងៃ..."):
                        st.session_state["trend_result"] = analyze_health_trends(api_key, df.head(14))
                except Exception as e:
                    st.error(f"មានបញ្ហាក្នុងការវិភាគនិន្នាការ៖ {e}")

        if st.session_state["trend_result"]:
            t_view, t_copy = st.tabs(["📖 អានការវិភាគនិន្នាការ", "📋 Copy អត្ថបទ (១-ចុច)"])
            with t_view:
                st.markdown(st.session_state["trend_result"])
            with t_copy:
                st.code(st.session_state["trend_result"], language=None)
    else:
        st.info("មិនទាន់មានកំណត់ត្រានៅឡើយទេ។ សូមបញ្ចូលទិន្នន័យថ្ងៃដំបូងខាងលើ។")