"""Official 12 Business Questions (Q1-Q12) with live DuckDB SQL verification."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from data import load_answers, query_df

st.title("Official 12 business questions (Q1–Q12)", icon=":material/data_object:", anchor=False)
st.caption(
    "Every answer is computed directly by standalone SQL files in `sql/questions/` against the "
    "validated DuckDB warehouse. Global sidebar filters do **not** alter these official whole-dataset answers."
)

answers = load_answers()

summary_df = pd.DataFrame(
    [
        {
            "Q#": f"Q{r['q_num']:02d}",
            "Question": r["question"],
            "Answer": r["answer"],
            "SQL file": r["sql_file"],
        }
        for r in answers
    ]
)

with st.container(horizontal=True, vertical_alignment="center"):
    st.markdown("**Summary table**")
    csv_bytes = summary_df.to_csv(index=False).encode("utf-8")
    st.download_button(
        "Download CSV",
        data=csv_bytes,
        file_name="zippto_night_owl_answer_table.csv",
        mime="text/csv",
        icon=":material/download:",
    )

st.dataframe(
    summary_df,
    hide_index=True,
    width="stretch",
    alt="Official answers to all 12 Zippto Night Owl business questions with SQL file references",
    column_config={
        "Q#": st.column_config.TextColumn("Q#", width="small"),
        "Question": st.column_config.TextColumn("Question", width="large"),
        "Answer": st.column_config.TextColumn("Verified answer", width="large"),
        "SQL file": st.column_config.TextColumn("SQL file", width="medium"),
    },
)

st.divider()
st.subheader("Inspect individual SQL query & live result", anchor=False)
selected_q = st.selectbox(
    "Select question",
    options=answers,
    format_func=lambda r: f"Q{r['q_num']:02d}: {r['question']}",
    key="selected_sql_q",
)

with st.container(border=True):
    st.markdown(f"**Q{selected_q['q_num']:02d} — Verified answer:** {selected_q['answer']}")
    st.code(selected_q["sql"], language="sql")
    st.caption(f"Live result from `{selected_q['sql_file']}`:")
    live_df = query_df(selected_q["sql"])
    st.dataframe(
        live_df,
        hide_index=True,
        width="stretch",
        alt=f"Live SQL query output table for question Q{selected_q['q_num']}",
    )
