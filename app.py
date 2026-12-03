import os
import io
import json
import math
import sqlite3
from datetime import datetime
from difflib import SequenceMatcher

import streamlit as st
import pandas as pd
import plotly.express as px
import folium
from streamlit_folium import st_folium
from PIL import Image
from google import genai
from google.genai import types

# ---------------------------------------------------------------------------
# Page Configuration
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="CivicLens AI | Multimodal Civic Issue Intelligence",
    page_icon="🏙️",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ---------------------------------------------------------------------------
# Custom Modern Glassmorphism & Civic Tech CSS
# ---------------------------------------------------------------------------
st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

    html, body, [class*="css"] {
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
    }

    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    .block-container {
        padding-top: 1.5rem;
        padding-bottom: 3rem;
        max-width: 1240px;
    }

    /* Hero Banner */
    .hero-card {
        background: linear-gradient(135deg, #0f172a 0%, #1e3a8a 55%, #0284c7 100%);
        border: 1px solid rgba(56, 189, 248, 0.35);
        border-radius: 18px;
        padding: 1.75rem 2rem;
        margin-bottom: 1.5rem;
        box-shadow: 0 12px 32px rgba(2, 132, 199, 0.22);
        color: #f8fafc;
    }
    .hero-badge {
        display: inline-block;
        background: rgba(56, 189, 248, 0.18);
        border: 1px solid rgba(56, 189, 248, 0.45);
        color: #7dd3fc;
        font-size: 0.75rem;
        font-weight: 700;
        letter-spacing: 0.08em;
        text-transform: uppercase;
        padding: 0.28rem 0.75rem;
        border-radius: 999px;
        margin-bottom: 0.75rem;
    }
    .hero-title {
        font-size: 2.1rem;
        font-weight: 800;
        margin: 0 0 0.4rem 0;
        letter-spacing: -0.02em;
        color: #ffffff;
    }
    .hero-subtitle {
        font-size: 1rem;
        color: #cbd5e1;
        margin: 0;
        line-height: 1.5;
    }

    /* Section Card Wrapper */
    .glass-panel {
        background: rgba(30, 41, 59, 0.55);
        border: 1px solid rgba(148, 163, 184, 0.18);
        border-radius: 16px;
        padding: 1.25rem 1.4rem;
        margin-bottom: 1rem;
        backdrop-filter: blur(10px);
    }

    /* KPI Metric Cards */
    .kpi-card {
        background: linear-gradient(180deg, rgba(30, 41, 59, 0.85) 0%, rgba(15, 23, 42, 0.95) 100%);
        border: 1px solid rgba(148, 163, 184, 0.2);
        border-radius: 14px;
        padding: 1.1rem 1.25rem;
        text-align: left;
        box-shadow: 0 4px 16px rgba(0, 0, 0, 0.18);
    }
    .kpi-label {
        font-size: 0.78rem;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.05em;
        color: #94a3b8;
        margin-bottom: 0.35rem;
    }
    .kpi-value {
        font-size: 1.85rem;
        font-weight: 800;
        color: #f8fafc;
        line-height: 1.1;
    }
    .kpi-accent-blue { border-left: 4px solid #38bdf8; }
    .kpi-accent-red { border-left: 4px solid #f43f5e; }
    .kpi-accent-amber { border-left: 4px solid #f59e0b; }
    .kpi-accent-green { border-left: 4px solid #10b981; }

    /* Status & Severity Pills */
    .pill {
        display: inline-block;
        padding: 0.22rem 0.65rem;
        border-radius: 999px;
        font-size: 0.78rem;
        font-weight: 700;
        margin-right: 0.4rem;
    }
    .pill-open { background: rgba(244, 63, 94, 0.18); color: #fda4af; border: 1px solid rgba(244, 63, 94, 0.4); }
    .pill-progress { background: rgba(245, 158, 11, 0.18); color: #fcd34d; border: 1px solid rgba(245, 158, 11, 0.4); }
    .pill-resolved { background: rgba(16, 185, 129, 0.18); color: #6ee7b7; border: 1px solid rgba(16, 185, 129, 0.4); }
    .pill-sev { background: rgba(56, 189, 248, 0.18); color: #7dd3fc; border: 1px solid rgba(56, 189, 248, 0.4); }

    /* Styled Primary Buttons */
    div.stButton > button[kind="primary"] {
        background: linear-gradient(135deg, #0284c7 0%, #2563eb 100%);
        color: white;
        border: none;
        border-radius: 12px;
        padding: 0.65rem 1.35rem;
        font-weight: 600;
        box-shadow: 0 6px 18px rgba(37, 99, 235, 0.35);
        transition: all 0.2s ease;
        width: 100%;
    }
    div.stButton > button[kind="primary"]:hover {
        transform: translateY(-1px);
        box-shadow: 0 8px 22px rgba(37, 99, 235, 0.5);
    }

    /* Modern Top Tabs */
    .stTabs [data-baseweb="tab-list"] {
        gap: 8px;
        background-color: rgba(15, 23, 42, 0.6);
        padding: 6px;
        border-radius: 14px;
        border: 1px solid rgba(148, 163, 184, 0.16);
    }
    .stTabs [data-baseweb="tab"] {
        border-radius: 10px;
        padding: 8px 16px;
        font-weight: 600;
    }
    .stTabs [aria-selected="true"] {
        background-color: #1e3a8a !important;
        color: #ffffff !important;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

DB_PATH = "civiclens.db"
UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

CATEGORIES = [
    "Road Potholes & Damaged Roads",
    "Overflowing Garbage & Waste Accumulation",
    "Damaged Streetlights",
    "Damaged Public Infrastructure",
]


# ---------------------------------------------------------------------------
# Secure API Key Resolution (Hidden from UI when stored in Secrets/Env)
# ---------------------------------------------------------------------------
def get_configured_api_key() -> str:
    try:
        if "GEMINI_API_KEY" in st.secrets and st.secrets["GEMINI_API_KEY"].strip():
            return st.secrets["GEMINI_API_KEY"].strip()
    except Exception:
        pass
    env_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if env_key:
        return env_key
    return st.session_state.get("manual_gemini_key", "").strip()


# ---------------------------------------------------------------------------
# Database Layer (SQLite)
# ---------------------------------------------------------------------------
def get_conn():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            category TEXT NOT NULL,
            severity TEXT NOT NULL,
            description TEXT NOT NULL,
            user_note TEXT,
            missing_details TEXT,
            latitude REAL NOT NULL,
            longitude REAL NOT NULL,
            landmark TEXT,
            status TEXT DEFAULT 'Open',
            before_image_path TEXT NOT NULL,
            after_image_path TEXT,
            duplicate_flag INTEGER DEFAULT 0,
            duplicate_of INTEGER,
            admin_notes TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    conn.commit()
    conn.close()


init_db()


# ---------------------------------------------------------------------------
# Geospatial & Duplicate Detection Utilities
# ---------------------------------------------------------------------------
def haversine_meters(lat1, lon1, lat2, lon2):
    r = 6371000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    )
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def compute_image_ahash(image: Image.Image, hash_size: int = 8) -> int:
    img = image.convert("L").resize((hash_size, hash_size), Image.Resampling.LANCZOS)
    pixels = list(img.getdata())
    avg = sum(pixels) / len(pixels)
    bits = 0
    for idx, px in enumerate(pixels):
        if px >= avg:
            bits |= 1 << idx
    return bits


def hamming_similarity(hash1: int, hash2: int, bits: int = 64) -> float:
    xor = hash1 ^ hash2
    dist = bin(xor).count("1")
    return 1.0 - (dist / float(bits))


def check_potential_duplicates(new_text: str, lat: float, lon: float, new_img: Image.Image):
    conn = get_conn()
    rows = conn.execute("SELECT * FROM reports WHERE status != 'Resolved'").fetchall()
    conn.close()

    matches = []
    new_hash = compute_image_ahash(new_img)

    for r in rows:
        dist_m = haversine_meters(lat, lon, r["latitude"], r["longitude"])
        existing_text = f"{r['title']} {r['description']} {r['user_note'] or ''}"
        text_sim = SequenceMatcher(None, new_text.lower(), existing_text.lower()).ratio()

        img_sim = 0.0
        if r["before_image_path"] and os.path.exists(r["before_image_path"]):
            try:
                with Image.open(r["before_image_path"]) as ex_im:
                    ex_hash = compute_image_ahash(ex_im)
                    img_sim = hamming_similarity(new_hash, ex_hash)
            except Exception:
                img_sim = 0.0

        if dist_m <= 150.0 and (text_sim >= 0.45 or img_sim >= 0.72):
            matches.append(
                {
                    "id": r["id"],
                    "title": r["title"],
                    "category": r["category"],
                    "distance_m": round(dist_m, 1),
                    "text_sim": round(text_sim * 100, 1),
                    "img_sim": round(img_sim * 100, 1),
                    "status": r["status"],
                }
            )
    return matches


# ---------------------------------------------------------------------------
# Multimodal Gemini AI Analysis
# ---------------------------------------------------------------------------
def analyze_issue_with_gemini(image_bytes: bytes, mime_type: str, user_note: str, api_key: str):
    client = genai.Client(api_key=api_key)
    prompt = f"""
    You are CivicLens AI, an evidence-based urban civic issue inspection assistant.
    Examine the attached photograph and the citizen's note carefully.
    Citizen note: "{user_note}"

    Return ONLY a valid JSON object with the following keys:
    - "title": Short, clear title of the visible civic issue (max 12 words).
    - "category": Must be strictly one of:
        1. "Road Potholes & Damaged Roads"
        2. "Overflowing Garbage & Waste Accumulation"
        3. "Damaged Streetlights"
        4. "Damaged Public Infrastructure"
    - "severity": One of "Low", "Medium", or "High" based strictly on visible safety/health impact.
    - "structured_description": Objective, factual 2-3 sentence technical description grounded strictly in visible evidence from the image and citizen note. Do not invent unseen details.
    - "missing_details": Concise note on any missing context (e.g., exact landmark, scale/depth, or visibility conditions) that would help field verification, or "None" if sufficient.
    """

    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=[
            types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
            prompt,
        ],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.2,
        ),
    )
    return json.loads(response.text)


def generate_recurring_summary(df: pd.DataFrame, api_key: str) -> str:
    if df.empty:
        return "No reports available yet to summarize."
    if not api_key:
        top_cat = df["category"].value_counts().idxmax()
        return (
            f"Summary (Rule-Based): {len(df)} total civic reports logged. "
            f"Most frequent category: {top_cat} ({df['category'].value_counts().max()} reports)."
        )

    client = genai.Client(api_key=api_key)
    lines = [
        f"- [#{row['id']}] ({row['category']} | {row['status']} | {row['severity']}) "
        f"{row['title']} at ({row['latitude']:.4f}, {row['longitude']:.4f})"
        for _, row in df.head(30).iterrows()
    ]
    records_text = "\n".join(lines)
    prompt = (
        "Summarize the recurring civic infrastructure patterns, hotspots, and priority actions "
        "from these logged reports in 4 concise bullet points:\n\n" + records_text
    )
    resp = client.models.generate_content(model="gemini-2.5-flash", contents=prompt)
    return resp.text


# ---------------------------------------------------------------------------
# Sidebar (Clean Metadata & Optional Fallback Key Only If Missing)
# ---------------------------------------------------------------------------
api_key = get_configured_api_key()

with st.sidebar:
    st.markdown("### 🏙️ CivicLens AI")
    st.caption("Evidence-Based Civic Issue Intelligence")
    st.divider()

    if api_key:
        st.success("🔒 Gemini AI Engine: Connected")
    else:
        st.warning("⚠️ API Key Not Configured")
        manual_input = st.text_input(
            "Enter Gemini API Key",
            type="password",
            placeholder="AIza...",
            help="Stored only in your current browser session and never displayed.",
        )
        if manual_input:
            st.session_state["manual_gemini_key"] = manual_input
            st.rerun()

    st.divider()
    st.markdown(
        "**Academic Prototype**\n\n"
        "Himanshu Singh Mehra  \n"
        "B.Tech CSE (2CSE24) • `25scs1003005142`  \n"
        "IILM University, Greater Noida"
    )


# ---------------------------------------------------------------------------
# Hero Header
# ---------------------------------------------------------------------------
st.markdown(
    """
    <div class="hero-card">
        <div class="hero-badge">Multimodal GenAI • Geospatial Civic Intelligence</div>
        <h1 class="hero-title">🏙️ CivicLens AI</h1>
        <p class="hero-subtitle">
            Transform street-level photographs into structured civic infrastructure reports,
            detect nearby duplicate complaints, and verify closures with before-and-after visual proof.
        </p>
    </div>
    """,
    unsafe_allow_html=True,
)


# ---------------------------------------------------------------------------
# Top Navigation Tabs (Modern Mobile-Friendly UX)
# ---------------------------------------------------------------------------
tab_report, tab_map, tab_admin = st.tabs(
    [
        "📸 Report Civic Issue",
        "🗺️ Live Map & Analytics",
        "🛠️ Admin Review & Closure",
    ]
)


# ===========================================================================
# TAB 1: Citizen Multimodal Issue Reporting
# ===========================================================================
with tab_report:
    col_left, col_right = st.columns([1, 1], gap="large")

    with col_left:
        st.markdown("#### 1️⃣ Visual Evidence & Field Notes")
        uploaded_file = st.file_uploader(
            "Upload Civic Issue Photograph (JPG / PNG)",
            type=["jpg", "jpeg", "png"],
            label_visibility="collapsed",
        )
        if uploaded_file:
            st.image(uploaded_file, caption="Uploaded Evidence Preview", use_container_width=True)
        else:
            st.info("📷 Upload or capture a clear photo of a pothole, garbage pile, broken streetlight, or damaged public asset.")

        user_note = st.text_area(
            "Citizen Observation",
            placeholder="Describe what is damaged, safety risks, or traffic impact...",
            height=95,
        )
        landmark = st.text_input(
            "Nearest Landmark (Optional)",
            placeholder="e.g., Near Knowledge Park II Metro Gate 1",
        )

    with col_right:
        st.markdown("#### 2️⃣ Pinpoint Exact Location")
        st.caption("Tap anywhere on the map to drop a pin, or refine coordinates below.")
        default_lat, default_lon = 28.4744, 77.5040
        m = folium.Map(location=[default_lat, default_lon], zoom_start=14, tiles="CartoDB positron")
        m.add_child(folium.LatLngPopup())
        map_data = st_folium(m, height=270, use_container_width=True)

        clicked_lat = default_lat
        clicked_lon = default_lon
        if map_data and map_data.get("last_clicked"):
            clicked_lat = map_data["last_clicked"]["lat"]
            clicked_lon = map_data["last_clicked"]["lng"]

        c_lat, c_lon = st.columns(2)
        lat = c_lat.number_input("Latitude", value=float(clicked_lat), format="%.6f")
        lon = c_lon.number_input("Longitude", value=float(clicked_lon), format="%.6f")

    st.markdown("")
    if st.button("✨ Analyze with Gemini Vision AI & Check Duplicates", type="primary"):
        active_key = get_configured_api_key()
        if not uploaded_file:
            st.error("Please upload or take a photograph of the civic issue first.")
        elif not active_key:
            st.error("Gemini API Key is missing. Add GEMINI_API_KEY in Streamlit App Settings -> Secrets.")
        else:
            with st.spinner("Inspecting visual evidence & scanning nearby reports..."):
                try:
                    img_bytes = uploaded_file.getvalue()
                    pil_img = Image.open(io.BytesIO(img_bytes))
                    ai_result = analyze_issue_with_gemini(
                        img_bytes, uploaded_file.type, user_note, active_key
                    )
                    dup_matches = check_potential_duplicates(
                        f"{ai_result.get('title', '')} {user_note}", lat, lon, pil_img
                    )
                    st.session_state["draft_report"] = {
                        "ai": ai_result,
                        "dups": dup_matches,
                        "lat": lat,
                        "lon": lon,
                        "landmark": landmark,
                        "user_note": user_note,
                        "img_bytes": img_bytes,
                        "filename": uploaded_file.name,
                    }
                except Exception as exc:
                    st.error(f"AI Analysis failed: {exc}")

    if "draft_report" in st.session_state:
        draft = st.session_state["draft_report"]
        ai = draft["ai"]
        dups = draft["dups"]

        st.divider()
        st.markdown("### 📋 AI-Structured Inspection Draft")

        if dups:
            st.warning(
                f"⚠️ **Potential Duplicate Detected:** {len(dups)} active report(s) found within 150 meters:"
            )
            for d in dups:
                st.write(
                    f"- **Report #{d['id']}**: {d['title']} ({d['category']}) — "
                    f"**{d['distance_m']}m away** | Text Match: **{d['text_sim']}%** | Visual Match: **{d['img_sim']}%**"
                )

        with st.form("confirm_submission_form"):
            f_title = st.text_input("Structured Issue Title", value=ai.get("title", "Civic Issue"))
            col_a, col_b = st.columns(2)
            cat_idx = (
                CATEGORIES.index(ai["category"])
                if ai.get("category") in CATEGORIES
                else 0
            )
            f_cat = col_a.selectbox("Issue Category", CATEGORIES, index=cat_idx)
            f_sev = col_b.selectbox(
                "Assessed Severity",
                ["Low", "Medium", "High"],
                index=["Low", "Medium", "High"].index(ai.get("severity", "Medium")),
            )
            f_desc = st.text_area(
                "Evidence-Grounded Technical Description",
                value=ai.get("structured_description", ""),
                height=105,
            )
            f_missing = st.text_input(
                "Missing Context Flagged by AI",
                value=ai.get("missing_details", "None"),
            )

            submitted = st.form_submit_button("✅ Confirm & Publish Report", type="primary")
            if submitted:
                ts = datetime.now().strftime("%Y-%m-%d_%H%M%S")
                safe_name = f"{ts}_{os.path.basename(draft['filename'])}"
                save_path = os.path.join(UPLOAD_DIR, safe_name)
                with open(save_path, "wb") as f:
                    f.write(draft["img_bytes"])

                now_iso = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                dup_flag = 1 if dups else 0
                dup_of = dups[0]["id"] if dups else None

                conn = get_conn()
                conn.execute(
                    """
                    INSERT INTO reports (
                        title, category, severity, description, user_note, missing_details,
                        latitude, longitude, landmark, status, before_image_path,
                        duplicate_flag, duplicate_of, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'Open', ?, ?, ?, ?, ?)
                    """,
                    (
                        f_title,
                        f_cat,
                        f_sev,
                        f_desc,
                        draft["user_note"],
                        f_missing,
                        draft["lat"],
                        draft["lon"],
                        draft["landmark"],
                        save_path,
                        dup_flag,
                        dup_of,
                        now_iso,
                        now_iso,
                    ),
                )
                conn.commit()
                conn.close()
                del st.session_state["draft_report"]
                st.success("🎉 Report verified and saved! Switch to 'Live Map & Analytics' to view it.")


# ===========================================================================
# TAB 2: Interactive Issue Map & Spatial Analytics
# ===========================================================================
with tab_map:
    conn = get_conn()
    df = pd.read_sql_query("SELECT * FROM reports ORDER BY id DESC", conn)
    conn.close()

    if df.empty:
        st.info("No civic reports logged yet. Submit your first photo report in the **Report Civic Issue** tab.")
    else:
        total_cnt = len(df)
        open_cnt = int((df["status"] == "Open").sum())
        prog_cnt = int((df["status"] == "In Progress").sum())
        res_cnt = int((df["status"] == "Resolved").sum())

        k1, k2, k3, k4 = st.columns(4)
        k1.markdown(
            f'<div class="kpi-card kpi-accent-blue"><div class="kpi-label">Total Logged</div><div class="kpi-value">{total_cnt}</div></div>',
            unsafe_allow_html=True,
        )
        k2.markdown(
            f'<div class="kpi-card kpi-accent-red"><div class="kpi-label">Open Issues</div><div class="kpi-value">{open_cnt}</div></div>',
            unsafe_allow_html=True,
        )
        k3.markdown(
            f'<div class="kpi-card kpi-accent-amber"><div class="kpi-label">In Progress</div><div class="kpi-value">{prog_cnt}</div></div>',
            unsafe_allow_html=True,
        )
        k4.markdown(
            f'<div class="kpi-card kpi-accent-green"><div class="kpi-label">Verified Resolved</div><div class="kpi-value">{res_cnt}</div></div>',
            unsafe_allow_html=True,
        )

        st.markdown("")
        col_map, col_chart = st.columns([1.3, 1], gap="large")

        with col_map:
            st.markdown("#### 📍 Geospatial Issue Distribution")
            center_lat = df["latitude"].mean()
            center_lon = df["longitude"].mean()
            issue_map = folium.Map(location=[center_lat, center_lon], zoom_start=13, tiles="CartoDB positron")

            color_map = {"Open": "red", "In Progress": "orange", "Resolved": "green"}
            for _, row in df.iterrows():
                popup_html = (
                    f"<b>#{row['id']} {row['title']}</b><br>"
                    f"Category: {row['category']}<br>"
                    f"Severity: {row['severity']} | Status: <b>{row['status']}</b><br>"
                    f"Logged: {row['created_at']}"
                )
                folium.Marker(
                    location=[row["latitude"], row["longitude"]],
                    popup=folium.Popup(popup_html, max_width=260),
                    tooltip=f"#{row['id']} - {row['title']} ({row['status']})",
                    icon=folium.Icon(color=color_map.get(row["status"], "blue"), icon="info-sign"),
                ).add_to(issue_map)

            st_folium(issue_map, height=390, use_container_width=True)

        with col_chart:
            st.markdown("#### 📊 Breakdown by Category & Status")
            fig = px.bar(
                df,
                x="category",
                color="status",
                barmode="group",
                color_discrete_map={"Open": "#f43f5e", "In Progress": "#f59e0b", "Resolved": "#10b981"},
            )
            fig.update_layout(
                xaxis_title="",
                yaxis_title="Reports",
                height=390,
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                legend_title_text="Status",
                margin=dict(l=10, r=10, t=20, b=10),
            )
            st.plotly_chart(fig, use_container_width=True)

        st.divider()
        st.markdown("#### 🤖 AI Recurring Hotspot Synthesis")
        if st.button("Generate AI Hotspot & Trend Summary"):
            with st.spinner("Synthesizing spatial & category trends..."):
                summary_text = generate_recurring_summary(df, get_configured_api_key())
                st.info(summary_text)

        st.markdown("#### 📑 Structured Civic Report Ledger")
        st.dataframe(
            df[
                [
                    "id",
                    "title",
                    "category",
                    "severity",
                    "status",
                    "latitude",
                    "longitude",
                    "duplicate_flag",
                    "created_at",
                ]
            ],
            use_container_width=True,
            hide_index=True,
        )


# ===========================================================================
# TAB 3: Administrator Review & Before/After Resolution Closure
# ===========================================================================
with tab_admin:
    conn = get_conn()
    df = pd.read_sql_query("SELECT * FROM reports ORDER BY id DESC", conn)
    conn.close()

    if df.empty:
        st.info("No civic reports available for administrator review yet.")
    else:
        options = {
            f"#{r['id']} • {r['title']} [{r['status']}]": r["id"] for _, r in df.iterrows()
        }
        selected_label = st.selectbox("Select Civic Report to Inspect / Close", list(options.keys()))
        rep_id = options[selected_label]
        rep = df[df["id"] == rep_id].iloc[0]

        st.divider()
        c_info, c_photos = st.columns([1, 1.25], gap="large")

        with c_info:
            status_cls = (
                "pill-open"
                if rep["status"] == "Open"
                else "pill-progress"
                if rep["status"] == "In Progress"
                else "pill-resolved"
            )
            st.markdown(
                f"""
                <div class="glass-panel">
                    <span class="pill {status_cls}">{rep['status']}</span>
                    <span class="pill pill-sev">Severity: {rep['severity']}</span>
                    <h3 style="margin: 0.6rem 0 0.35rem 0;">#{rep['id']}: {rep['title']}</h3>
                    <p style="color:#94a3b8; font-size:0.9rem; margin-bottom:0.8rem;">
                        <strong>Category:</strong> {rep['category']}<br>
                        <strong>Coordinates:</strong> {rep['latitude']:.6f}, {rep['longitude']:.6f}
                        {f" • <strong>Landmark:</strong> {rep['landmark']}" if rep['landmark'] else ""}
                    </p>
                    <p style="font-size:0.95rem; line-height:1.5;">{rep['description']}</p>
                    <p style="color:#cbd5e1; font-size:0.85rem; margin-bottom:0;">
                        <strong>AI Missing Info Check:</strong> {rep['missing_details']}
                    </p>
                </div>
                """,
                unsafe_allow_html=True,
            )

            if rep["duplicate_flag"]:
                st.warning(f"⚠️ Flagged as potential duplicate of Report #{rep['duplicate_of']}")

            new_status = st.selectbox(
                "Update Lifecycle Status",
                ["Open", "In Progress", "Resolved"],
                index=["Open", "In Progress", "Resolved"].index(rep["status"]),
            )
            admin_notes = st.text_area(
                "Administrator Inspection Notes",
                value=rep["admin_notes"] or "",
                placeholder="Log field verification remarks or contractor notes...",
            )
            after_file = st.file_uploader(
                "Upload 'After' Resolution Photo Evidence (Required for Resolved closure)",
                type=["jpg", "jpeg", "png"],
            )

            if st.button("💾 Save Status & Resolution Evidence", type="primary"):
                after_path = rep["after_image_path"]
                if after_file:
                    ts = datetime.now().strftime("%Y-%m-%d_%H%M%S")
                    after_path = os.path.join(
                        UPLOAD_DIR, f"AFTER_{rep_id}_{ts}_{os.path.basename(after_file.name)}"
                    )
                    with open(after_path, "wb") as f:
                        f.write(after_file.getvalue())

                if new_status == "Resolved" and not after_path:
                    st.error("Please attach an 'After' resolution photograph before marking as Resolved.")
                else:
                    conn = get_conn()
                    conn.execute(
                        """
                        UPDATE reports
                        SET status = ?, admin_notes = ?, after_image_path = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (
                            new_status,
                            admin_notes,
                            after_path,
                            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                            int(rep_id),
                        ),
                    )
                    conn.commit()
                    conn.close()
                    st.success(f"Report #{rep_id} updated to '{new_status}'!")
                    st.rerun()

        with c_photos:
            st.markdown("#### 📸 Before & After Visual Verification")
            p_col1, p_col2 = st.columns(2)
            with p_col1:
                st.caption("**BEFORE (Citizen Evidence)**")
                if rep["before_image_path"] and os.path.exists(rep["before_image_path"]):
                    st.image(rep["before_image_path"], use_container_width=True)
                else:
                    st.write("No image found.")
            with p_col2:
                st.caption("**AFTER (Resolution Proof)**")
                if rep["after_image_path"] and os.path.exists(rep["after_image_path"]):
                    st.image(rep["after_image_path"], use_container_width=True)
                else:
                    st.info("Pending resolution photo.")
