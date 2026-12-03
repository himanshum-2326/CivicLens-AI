# CivicLens AI 🏙️
**A Multimodal Generative AI System for Evidence-Based Civic Issue Reporting and Resolution Tracking**

> **Academic Project Prototype**  
> **Submitted by:** Himanshu Singh Mehra (Class: 2CSE24 | Roll No.: `25scs1003005142`)  
> **Submitted to:** Mr. Shantanu Bindewari  
> **Institution:** Department of Computer Science and Engineering, IILM University, Greater Noida

---

## 📌 Overview
**CivicLens AI** is a Python & Streamlit web prototype that bridges the gap between everyday citizen photographs and structured, actionable civic infrastructure records. By integrating the vision-capable **Google Gemini API** with **SQLite**, **Folium**, and **Plotly**, the system converts raw issue photos and short notes into standardized reports, flags potential duplicates, maps problem hotspots, and tracks resolution closure using before-and-after photographic evidence.

### Supported Civic Issue Categories
1. **Road Potholes & Damaged Roads**
2. **Overflowing Garbage & Waste Accumulation**
3. **Damaged Streetlights**
4. **Damaged Public Infrastructure**

---

## ✨ Key Features
- **Multimodal Gemini Vision Analysis:** Inspects uploaded photographs alongside brief user text to classify the defect, assess visible severity, generate a technical description, and flag missing contextual details.
- **Hybrid Potential Duplicate Detection:** Evaluates geographic proximity (Haversine distance within 150m), text similarity, and perceptual image hashing (`aHash`) to alert users of redundant open complaints.
- **Interactive Geospatial Map & Analytics:** Renders status-coded pins (`Open`, `In Progress`, `Resolved`) on a **Folium** map, visualizes category trends with **Plotly**, and generates AI recurring-issue summaries.
- **Human-in-the-Loop Administrator Closure:** Enables reviewers to inspect reports, update lifecycle statuses, and attach mandatory **Before & After** photographic proof upon resolution.

---

## 🛠️ Technology Stack
- **Language:** Python 3.10+
- **Frontend Web Framework:** Streamlit
- **Multimodal AI Engine:** Google Gemini API (`google-genai` SDK)
- **Database:** SQLite (`civiclens.db`)
- **Geospatial & Visual Analytics:** Folium, `streamlit-folium`, Pandas, Plotly, Pillow

---

## 🚀 Quick Start (Local Setup)

1. **Clone the repository**
   ```bash
   git clone https://github.com/<your-username>/CivicLens-AI.git
   cd CivicLens-AI
   ```

2. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

3. **Run the Streamlit application**
   ```bash
   streamlit run app.py
   ```

4. **Enter your Google Gemini API Key**
   - Obtain an API key from [Google AI Studio](https://aistudio.google.com/).
   - Paste the key into the sidebar input field when the app launches.

---

## ⚠️ Academic Disclaimer
This application is developed strictly as a second-year B.Tech CSE academic prototype for demonstration and evaluation purposes. It does not integrate directly with municipal government portals or dispatch automated field work orders.
