import streamlit as st
import google.generativeai as genai
import pandas as pd
import re
import time
import json
from google.api_core import exceptions

# -----------------------------
# CONFIGURATION
# -----------------------------
API_KEY = "AIzaSyDzTlhDnB2tZWZ3Gq39_r2PCa8dE1guNlw"

try:
    genai.configure(api_key=API_KEY)
    # Using Gemini 2.0 Flash
    model = genai.GenerativeModel("gemini-2.5-flash")
except Exception as e:
    st.error(f"API Connection Error: {e}")

st.set_page_config(page_title="PatchGuard Pro", layout="wide", page_icon="🛡️")
st.title("🛡️ PatchGuard Pro: Enterprise Scanner")

# -----------------------------
# HELPERS
# -----------------------------
def clean_query(text):
    return " ".join(text.split()).strip()

def extract_score(text):
    match = re.search(r"Risk Score:\s*(\d+)", text)
    return int(match.group(1)) if match else 5

def safe_generate_content(prompt):
    """Handles Rate Limits (429) and temporary errors (409/500)."""
    max_retries = 3
    for i in range(max_retries):
        try:
            return model.generate_content(prompt)
        except (exceptions.ResourceExhausted, exceptions.ServiceUnavailable, exceptions.InternalServerError) as e:
            if i < max_retries - 1:
                time.sleep(5)  # Wait 5 seconds before retrying
                continue
            else:
                raise e
    return None

# -----------------------------
# TAB 1 - SINGLE SEARCH
# -----------------------------
tab1, tab2 = st.tabs(["🔍 Single Search", "📁 Bulk Upload"])

with tab1:
    user_input = st.text_input("Enter Software & Version:", placeholder="e.g., macOS Sonoma 14.6")
    
    if st.button("Analyze Single"):
        software = clean_query(user_input)
        
        if software:
            # High-Precision Validation Prompt
            prompt = f"""
            SYSTEM: You are a cybersecurity database. 
            USER INPUT: "{software}"

            STRICT RULES:
            1. Verify if this software and version exist.
            2. FACT CHECK: "macOS Sonoma 14.6" IS A REAL VERSION. DO NOT MARK AS INVALID.
            3. If the input is completely fake (e.g., Windows 20), return ONLY: STATUS_INVALID

            IF VALID, return:
            Status: VALID
            Risk Score: [0-10]/10
            Criticality: [Low/Medium/High/Critical]
            Details: [Summary of vulnerabilities and patch advice]
            """

            try:
                with st.spinner("Consulting Database..."):
                    response = safe_generate_content(prompt)
                    if response:
                        res_text = response.text.strip()

                        if "STATUS_INVALID" in res_text:
                            st.error(f"❌ Invalid Entry: '{software}' not recognized.")
                        elif "Status: VALID" in res_text:
                            st.success(f"✅ Verified: {software}")
                            score = extract_score(res_text)
                            c1, c2 = st.columns([1, 3])
                            with c1:
                                st.metric("Risk Score", f"{score}/10")
                                st.progress(score * 10)
                            with c2:
                                st.info(res_text)
            except Exception as e:
                st.error(f"API is busy (Rate Limit). Please wait a moment and try again. Error: {e}")

# -----------------------------
# TAB 2 - BULK UPLOAD
# -----------------------------
with tab2:
    uploaded_file = st.file_uploader("Upload CSV", type=["csv"])
    if uploaded_file:
        df = pd.read_csv(uploaded_file)
        if 'Software' in df.columns:
            if st.button("Run Bulk Analysis"):
                results = []
                p_bar = st.progress(0)
                
                for i, row in df.iterrows():
                    item = clean_query(str(row['Software']))
                    bulk_prompt = f"Verify {item}. If real, return JSON: {{'Status': 'Valid', 'Risk': 'X/10', 'Vulnerability': '...'}}. If fake, return {{'Status': 'Invalid'}}. JSON only."
                    
                    try:
                        resp = safe_generate_content(bulk_prompt)
                        clean_json = resp.text.replace("```json", "").replace("```", "").strip()
                        results.append(json.loads(clean_json))
                    except:
                        results.append({"Status": "Error", "Reason": "Overloaded"})
                    
                    # Delay to avoid 429 Errors in Bulk
                    time.sleep(2) 
                    p_bar.progress((i + 1) / len(df))

                st.dataframe(pd.concat([df, pd.DataFrame(results)], axis=1))