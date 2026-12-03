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
# Configuration & Setup
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="CivicLens AI | Multimodal Civic Issue Reporting",
    page_icon="🏙️",
    layout="wide",
    initial_sidebar_state="expanded",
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

        # Flag if within 150 meters and either text or visual similarity is elevated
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
    records_text = chr(10).join(lines)
    prompt = (
        "Summarize the recurring civic infrastructure patterns, hotspots, and priority actions "
        "from these logged reports in 4 concise bullet points:"
        + chr(10)
        + chr(10)
        + records_text
    )
    resp = client.models.generate_content(model="gemini-2.5-flash", contents=prompt)
    return resp.text


# ---------------------------------------------------------------------------
# Sidebar Navigation & API Key
# ---------------------------------------------------------------------------
with st.sidebar:
    st.title("🏙️ CivicLens AI")
    st.caption("Multimodal GenAI Civic Issue Reporting & Resolution Tracking")
    st.divider()

    default_key = os.environ.get("GEMINI_API_KEY", "")
    api_key = st.text_input(
        "Google Gemini API Key",
        value=default_key,
        type="password",
        help="Get a free API key from Google AI Studio (aistudio.google.com).",
    )

    page = st.radio(
        "Navigation",
        [
            "1. Report a Civic Issue",
            "2. Interactive Issue Map & Analytics",
            "3. Administrator Review & Closure",
        ],
    )
    st.divider()
    st.info(
        "**Academic Prototype**  "
        "Developed by Himanshu Singh Mehra (2CSE24, Roll No. 25scs1003005142), "
        "IILM University, Greater Noida."
    )


# ---------------------------------------------------------------------------
# Page 1: Citizen Multimodal Issue Reporting
# ---------------------------------------------------------------------------
if page == "1. Report a Civic Issue":
    st.header("📸 Submit Evidence-Based Civic Issue Report")
    st.write(
        "Upload a photograph of the civic issue, add a brief note, and pin the location. "
        "Gemini Vision AI will structure the report and check for nearby duplicates."
    )

    col1, col2 = st.columns([1, 1])

    with col1:
        uploaded_file = st.file_uploader(
            "Upload Civic Issue Photograph (JPG / PNG)", type=["jpg", "jpeg", "png"]
        )
        if uploaded_file:
            st.image(uploaded_file, caption="Uploaded Evidence Preview", use_container_width=True)

        user_note = st.text_area(
            "Brief Description / Observation",
            placeholder="e.g., Deep pothole near the main gate causing traffic slowdown...",
            height=100,
        )
        landmark = st.text_input(
            "Nearest Landmark (Optional)", placeholder="e.g., Knowledge Park II Metro Gate 1"
        )

    with col2:
        st.subheader("📍 Select Issue Location")
        st.caption("Click on the map to drop a pin, or adjust coordinates manually below.")
        default_lat, default_lon = 28.4744, 77.5040  # Greater Noida default
        m = folium.Map(location=[default_lat, default_lon], zoom_start=14)
        m.add_child(folium.LatLngPopup())
        map_data = st_folium(m, height=280, use_container_width=True)

        clicked_lat = default_lat
        clicked_lon = default_lon
        if map_data and map_data.get("last_clicked"):
            clicked_lat = map_data["last_clicked"]["lat"]
            clicked_lon = map_data["last_clicked"]["lng"]

        c_lat, c_lon = st.columns(2)
        lat = c_lat.number_input("Latitude", value=float(clicked_lat), format="%.6f")
        lon = c_lon.number_input("Longitude", value=float(clicked_lon), format="%.6f")

    if st.button("🔍 Analyze with Gemini AI & Check Duplicates", type="primary"):
        if not uploaded_file:
            st.error("Please upload a photograph of the civic issue first.")
        elif not api_key:
            st.error("Please enter your Google Gemini API Key in the left sidebar.")
        else:
            with st.spinner("Analyzing visual evidence with Google Gemini API..."):
                try:
                    img_bytes = uploaded_file.getvalue()
                    pil_img = Image.open(io.BytesIO(img_bytes))
                    ai_result = analyze_issue_with_gemini(
                        img_bytes, uploaded_file.type, user_note, api_key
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
        st.subheader("📋 AI-Generated Structured Civic Report")

        if dups:
            st.warning(
                f"⚠️ **Potential Duplicate Alert:** Found {len(dups)} existing open report(s) within 150m:"
            )
            for d in dups:
                st.write(
                    f"- **Report #{d['id']}**: {d['title']} ({d['category']}) — "
                    f"Distance: **{d['distance_m']}m** | Text Match: **{d['text_sim']}%** | "
                    f"Visual Match: **{d['img_sim']}%**"
                )

        with st.form("confirm_submission_form"):
            f_title = st.text_input("Report Title", value=ai.get("title", "Civic Issue"))
            cat_idx = (
                CATEGORIES.index(ai["category"])
                if ai.get("category") in CATEGORIES
                else 0
            )
            f_cat = st.selectbox("Issue Category", CATEGORIES, index=cat_idx)
            f_sev = st.selectbox(
                "Severity Level",
                ["Low", "Medium", "High"],
                index=["Low", "Medium", "High"].index(ai.get("severity", "Medium")),
            )
            f_desc = st.text_area(
                "Structured Technical Description",
                value=ai.get("structured_description", ""),
                height=110,
            )
            f_missing = st.text_input(
                "Missing Details Flagged by AI",
                value=ai.get("missing_details", "None"),
            )

            submitted = st.form_submit_button("✅ Confirm & Save Report to Database")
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
                st.success("🎉 Civic issue report verified and saved to SQLite database!")


# ---------------------------------------------------------------------------
# Page 2: Interactive Issue Map & Analytics
# ---------------------------------------------------------------------------
elif page == "2. Interactive Issue Map & Analytics":
    st.header("🗺️ Interactive Civic Issue Map & Spatial Analytics")
    conn = get_conn()
    df = pd.read_sql_query("SELECT * FROM reports ORDER BY id DESC", conn)
    conn.close()

    if df.empty:
        st.info("No civic reports logged yet. Go to **Report a Civic Issue** to add the first entry.")
    else:
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Total Reports", len(df))
        m2.metric("Open Issues", int((df["status"] == "Open").sum()))
        m3.metric("In Progress", int((df["status"] == "In Progress").sum()))
        m4.metric("Resolved (Verified)", int((df["status"] == "Resolved").sum()))

        col_map, col_chart = st.columns([1.3, 1])

        with col_map:
            st.subheader("Live Geospatial Issue Pins")
            center_lat = df["latitude"].mean()
            center_lon = df["longitude"].mean()
            issue_map = folium.Map(location=[center_lat, center_lon], zoom_start=13)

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

            st_folium(issue_map, height=400, use_container_width=True)

        with col_chart:
            st.subheader("Issues by Category & Status")
            fig = px.bar(
                df,
                x="category",
                color="status",
                barmode="group",
                color_discrete_map={"Open": "#D9534F", "In Progress": "#F0AD4E", "Resolved": "#5CB85C"},
            )
            fig.update_layout(xaxis_title="", yaxis_title="Report Count", height=400)
            st.plotly_chart(fig, use_container_width=True)

        st.divider()
        st.subheader("🤖 AI Summary of Recurring Civic Issues")
        if st.button("Generate Recurring Hotspot Summary"):
            with st.spinner("Synthesizing spatial & category trends..."):
                summary_text = generate_recurring_summary(df, api_key)
                st.markdown(summary_text)

        st.subheader("📑 Structured Civic Issue Log")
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
        )


# ---------------------------------------------------------------------------
# Page 3: Administrator Review & Before/After Resolution Tracking
# ---------------------------------------------------------------------------
elif page == "3. Administrator Review & Closure":
    st.header("🛠️ Administrator Review & Before/After Resolution Tracking")
    conn = get_conn()
    df = pd.read_sql_query("SELECT * FROM reports ORDER BY id DESC", conn)
    conn.close()

    if df.empty:
        st.info("No reports available for review.")
    else:
        options = {
            f"#{r['id']} | {r['title']} [{r['status']}]": r["id"] for _, r in df.iterrows()
        }
        selected_label = st.selectbox("Select Report to Review / Update", list(options.keys()))
        rep_id = options[selected_label]
        rep = df[df["id"] == rep_id].iloc[0]

        st.divider()
        c_info, c_photos = st.columns([1, 1.2])

        with c_info:
            st.subheader(f"Report #{rep['id']}: {rep['title']}")
            st.write(f"**Category:** {rep['category']}")
            st.write(f"**Severity:** {rep['severity']}")
            st.write(f"**Current Status:** `{rep['status']}`")
            st.write(f"**Coordinates:** `{rep['latitude']:.6f}, {rep['longitude']:.6f}`")
            if rep["landmark"]:
                st.write(f"**Landmark:** {rep['landmark']}")
            if rep["duplicate_flag"]:
                st.warning(f"Flagged as potential duplicate of Report #{rep['duplicate_of']}")
            st.write(f"**AI Description:** {rep['description']}")
            st.write(f"**Missing Info Prompt:** {rep['missing_details']}")

            new_status = st.selectbox(
                "Update Lifecycle Status",
                ["Open", "In Progress", "Resolved"],
                index=["Open", "In Progress", "Resolved"].index(rep["status"]),
            )
            admin_notes = st.text_area(
                "Administrator Inspection Notes", value=rep["admin_notes"] or ""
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
            st.subheader("📸 Before & After Visual Evidence")
            p_col1, p_col2 = st.columns(2)
            with p_col1:
                st.caption("**Before (Citizen Evidence)**")
                if rep["before_image_path"] and os.path.exists(rep["before_image_path"]):
                    st.image(rep["before_image_path"], use_container_width=True)
                else:
                    st.write("No image found.")
            with p_col2:
                st.caption("**After (Resolution Evidence)**")
                if rep["after_image_path"] and os.path.exists(rep["after_image_path"]):
                    st.image(rep["after_image_path"], use_container_width=True)
                else:
                    st.info("Pending resolution photo.")
