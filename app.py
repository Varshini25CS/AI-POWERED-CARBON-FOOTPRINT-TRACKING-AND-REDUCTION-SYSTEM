"""
app.py

Main Streamlit application for the AI-Powered Carbon Footprint Tracker.

Currently implements the Electricity Bill module end-to-end:
    Input (manual / upload / live camera) -> OCR -> Carbon Calculation
    -> Eco-Score & Recommendation -> Storage -> History Dashboard

The sidebar lists all modules from the project roadmap so new ones
(Transportation, Fuel Usage, ML Prediction) can be dropped in later
without restructuring the app -- each just needs its own
`render_xxx_module()` function following the same pattern as
`render_electricity_module()` below.

Run with:
    streamlit run app.py
"""

import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import tempfile
import base64
import time
import os

from carbon_calculator import build_result, EMISSION_FACTOR_KG_PER_KWH
from database import init_db, save_record, get_all_records

# OCR is optional -- app still works without Tesseract installed,
# it just disables the "upload"/"live scan" input options.
try:
    from ocr_parser import extract_units_consumed
    OCR_AVAILABLE = True
except ImportError:
    OCR_AVAILABLE = False


# ---------------------------------------------------------------------------
# Page setup & styling
# ---------------------------------------------------------------------------

st.set_page_config(
    page_title="Carbon Footprint Tracker",
    page_icon="🌱",
    layout="wide",
)
init_db()

CUSTOM_CSS = """
<style>
    @import url('https://fonts.googleapis.com/css2?family=Poppins:wght@400;500;600;700&family=Inter:wght@400;500;600&display=swap');

    html, body, [class*="css"] {
        font-family: 'Inter', sans-serif;
    }

    /* Hide default Streamlit chrome for a cleaner "website" feel */
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    header {visibility: hidden;}

    .block-container {
        padding-top: 1.5rem;
        max-width: 1100px;
    }

    /* Hero banner */
    .hero-banner {
        background: linear-gradient(135deg, #1B5E20 0%, #2E7D32 45%, #66BB6A 100%);
        border-radius: 18px;
        padding: 2.2rem 2.5rem;
        color: white;
        margin-bottom: 1.8rem;
        box-shadow: 0 8px 24px rgba(27, 94, 32, 0.25);
    }
    .hero-banner h1 {
        font-family: 'Poppins', sans-serif;
        font-size: 2.2rem;
        font-weight: 700;
        margin: 0 0 0.3rem 0;
        color: white;
    }
    .hero-banner p {
        font-size: 1.05rem;
        margin: 0;
        opacity: 0.92;
    }

    .section-title {
        font-family: 'Poppins', sans-serif;
        font-weight: 600;
        color: #1B5E20;
        font-size: 1.3rem;
        margin-top: 0.5rem;
        margin-bottom: 0.8rem;
        border-left: 4px solid #66BB6A;
        padding-left: 0.6rem;
    }

    /* Cards */
    .metric-card {
        background-color: #ffffff;
        border-radius: 14px;
        padding: 1.3rem 1.5rem;
        text-align: center;
        border: 1px solid #E0E0E0;
        box-shadow: 0 2px 10px rgba(0,0,0,0.04);
        transition: transform 0.2s ease, box-shadow 0.2s ease;
    }
    .metric-card:hover {
        transform: translateY(-3px);
        box-shadow: 0 6px 18px rgba(46,125,50,0.15);
    }
    .metric-card h2 {
        margin: 0.2rem 0 0 0;
        color: #2E7D32;
        font-family: 'Poppins', sans-serif;
        font-size: 1.8rem;
    }
    .metric-card p {
        margin: 0;
        color: #757575;
        font-size: 0.88rem;
        font-weight: 500;
    }

    .recommendation-banner {
        background: linear-gradient(135deg, #FFFDE7, #FFF8E1);
        border-left: 5px solid #FBC02D;
        padding: 1.1rem 1.4rem;
        border-radius: 10px;
        font-size: 1rem;
        margin-top: 1.2rem;
        box-shadow: 0 2px 8px rgba(251,192,45,0.15);
    }

    .coming-soon-box {
        background-color: #FAFAFA;
        border: 1.5px dashed #BDBDBD;
        border-radius: 14px;
        padding: 2.5rem;
        text-align: center;
        color: #757575;
    }

    /* Buttons */
    div.stButton > button {
        background: linear-gradient(135deg, #2E7D32, #43A047);
        color: white;
        border: none;
        border-radius: 8px;
        padding: 0.55rem 1.4rem;
        font-weight: 600;
        transition: transform 0.15s ease, box-shadow 0.15s ease;
    }
    div.stButton > button:hover {
        transform: translateY(-1px);
        box-shadow: 0 4px 14px rgba(46,125,50,0.35);
        color: white;
    }

    /* Tabs */
    .stTabs [data-baseweb="tab-list"] {
        gap: 4px;
    }
    .stTabs [data-baseweb="tab"] {
        border-radius: 8px 8px 0 0;
        font-weight: 600;
        padding: 0.6rem 1.2rem;
    }

    /* Sidebar */
    section[data-testid="stSidebar"] {
        background-color: #F1F8E9;
    }

    .footer-note {
        text-align: center;
        color: #9E9E9E;
        font-size: 0.8rem;
        margin-top: 2.5rem;
        padding-top: 1rem;
        border-top: 1px solid #E0E0E0;
    }
</style>
"""
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


def render_hero(title: str, subtitle: str):
    st.markdown(
        f"""<div class="hero-banner"><h1>{title}</h1><p>{subtitle}</p></div>""",
        unsafe_allow_html=True,
    )


def render_footer():
    st.markdown(
        '<div class="footer-note">AI-Powered Carbon Footprint Tracking & Reduction System · Major Project</div>',
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

def eco_score_color(score: int) -> str:
    if score >= 75:
        return "#2E7D32"   # green
    elif score >= 50:
        return "#F9A825"   # amber
    else:
        return "#C62828"   # red


def render_eco_gauge(score: int):
    """Render a circular gauge for the eco-score using Plotly (looks much better on screen than a plain progress bar)."""
    color = eco_score_color(score)
    fig = go.Figure(
        go.Indicator(
            mode="gauge+number",
            value=score,
            number={"suffix": " / 100", "font": {"size": 34}},
            gauge={
                "axis": {"range": [0, 100], "tickwidth": 1},
                "bar": {"color": color},
                "steps": [
                    {"range": [0, 50], "color": "#FFEBEE"},
                    {"range": [50, 75], "color": "#FFF8E1"},
                    {"range": [75, 100], "color": "#E8F5E9"},
                ],
            },
            title={"text": "Eco-Score", "font": {"size": 18}},
        )
    )
    fig.update_layout(height=260, margin=dict(l=20, r=20, t=50, b=10))
    st.plotly_chart(fig, use_container_width=True)


def show_scanning_animation(image_bytes: bytes, seconds: float = 2.0):
    """
    Display the captured/uploaded image with an animated horizontal
    scan-line sweeping over it, like a real document scanner, for a
    short moment before showing the OCR result. Purely visual --
    doesn't affect the actual OCR logic.
    """
    encoded = base64.b64encode(image_bytes).decode()
    scanner_html = f"""
    <div style="position:relative; width:280px; margin:auto; overflow:hidden;
                border-radius:8px; border:2px solid #2E7D32;">
        <img src="data:image/jpeg;base64,{encoded}" style="width:100%; display:block;">
        <div style="position:absolute; left:0; width:100%; height:4px;
                    background:linear-gradient(90deg, rgba(46,125,50,0) 0%, #66BB6A 50%, rgba(46,125,50,0) 100%);
                    box-shadow:0 0 8px 2px #66BB6A;
                    animation: scanSweep {seconds}s ease-in-out infinite;"></div>
    </div>
    <style>
        @keyframes scanSweep {{
            0%   {{ top: 0%; }}
            50%  {{ top: 96%; }}
            100% {{ top: 0%; }}
        }}
    </style>
    """
    placeholder = st.empty()
    placeholder.markdown(scanner_html, unsafe_allow_html=True)
    with st.spinner("🔍 Scanning bill..."):
        time.sleep(seconds)
    placeholder.empty()


def run_ocr_on_bytes(image_bytes: bytes, caption: str, key_prefix: str):
    """
    Save uploaded/captured image bytes to a temp file, run OCR (with a
    scanning animation shown first), and return the extracted units.

    If no known bill pattern matched, but OCR still found plausible
    numbers on the bill, the user is shown those numbers to pick from
    -- instead of the system just giving up -- so it works reasonably
    well across bill layouts we haven't specifically coded for.
    """
    with tempfile.NamedTemporaryFile(delete=False, suffix=".jpg") as tmp:
        tmp.write(image_bytes)
        tmp_path = tmp.name

    show_scanning_animation(image_bytes)

    units, candidates = extract_units_consumed(tmp_path)

    st.image(image_bytes, caption=caption, width=280)

    if units is not None:
        st.success(f"✅ OCR detected **{units} units** consumed.")
        return units

    if candidates:
        st.info(
            "Couldn't automatically identify the exact field, but found these numbers "
            "on the bill. Select the correct **units consumed** value:"
        )
        choice = st.selectbox(
            "Detected numbers",
            options=["-- select --"] + candidates,
            key=f"{key_prefix}_candidates",
        )
        if choice != "-- select --":
            return float(choice)
        return None

    st.warning("⚠️ Couldn't automatically read this bill. Please enter manually.")
    return None


def render_output(units_consumed: float, user_name: str):
    """Render the styled Step 2 output: metric cards, eco-score, recommendation, save to DB."""
    st.subheader("Step 2: Output")

    if st.button("🧮 Calculate Carbon Footprint", type="primary"):
        result = build_result(units_consumed)
        score = result["ecoScore"]

        left_col, right_col = st.columns([1, 1])

        with left_col:
            st.markdown(
                f"""<div class="metric-card"><p>⚡ Units Consumed</p>
                <h2>{units_consumed}</h2></div>""",
                unsafe_allow_html=True,
            )
            st.write("")
            st.markdown(
                f"""<div class="metric-card"><p>🌍 Carbon Emission</p>
                <h2>{result['carbonEmission']}</h2></div>""",
                unsafe_allow_html=True,
            )

        with right_col:
            render_eco_gauge(score)

        st.markdown(
            f"""<div class="recommendation-banner">💡 <b>Recommendation:</b> {result['recommendation']}</div>""",
            unsafe_allow_html=True,
        )

        emission_value = float(result["carbonEmission"].split(" ")[0])
        save_record(
            user_name=user_name,
            electricity_units=units_consumed,
            carbon_emission_kg=emission_value,
            eco_score=score,
            recommendation=result["recommendation"],
        )
        st.toast("Saved to your history!")


def render_history():
    st.subheader("📊 Your History")
    records = get_all_records()
    if records:
        df = pd.DataFrame(
            records,
            columns=["ID", "User", "Units (kWh)", "Emission (kg CO2)", "Eco-Score", "Recommendation", "Date"],
        )
        st.dataframe(df, use_container_width=True, hide_index=True)
        st.line_chart(df.set_index("Date")["Emission (kg CO2)"][::-1])
    else:
        st.info("No records yet -- calculate your first footprint above.")



# ---------------------------------------------------------------------------
# Dashboard: recommendations + streak
# ---------------------------------------------------------------------------

def calculate_streak(records):
    """Count consecutive calendar days with at least one saved reading."""
    if not records:
        return 0

    dates = set()
    for record in records:
        # database.py returns the date as the last field
        try:
            dt = pd.to_datetime(record[-1]).date()
            dates.add(dt)
        except Exception:
            continue

    if not dates:
        return 0

    today = pd.Timestamp.today().date()

    # A streak can continue from today or yesterday.
    if today in dates:
        current = today
    elif (today - pd.Timedelta(days=1)) in dates:
        current = today - pd.Timedelta(days=1)
    else:
        return 0

    streak = 0
    while current in dates:
        streak += 1
        current = current - pd.Timedelta(days=1)

    return streak



# ---------------------------------------------------------------------------
# AI Carbon Coach + Appliance-Level Cause Analysis
# ---------------------------------------------------------------------------


def _get_cohere_client():
    """Create a Cohere client using your API key."""
    try:
        import cohere
    except ImportError:
        return None

    api_key = "ip0Akdzfw6004D9q9PwKZkWrd4MrooIlARPSBFiL"

    if not api_key:
        return None

    return cohere.ClientV2(api_key=api_key)



def _extract_cohere_text(response):
    """Safely extract the final text block from a Cohere V2 response."""
    try:
        content_blocks = response.message.content
    except Exception:
        return str(response)

    text_parts = []
    for block in content_blocks:
        block_type = getattr(block, "type", None)
        block_text = getattr(block, "text", None)

        # SDK objects normally expose .type/.text. The dictionary fallback
        # makes this robust if the response is represented as plain mappings.
        if isinstance(block, dict):
            block_type = block.get("type")
            block_text = block.get("text")

        if block_type == "text" and block_text:
            text_parts.append(block_text)

    if text_parts:
        return "\n".join(text_parts).strip()

    return str(response).strip()


def get_live_ai_advice(
    current_units: float,
    previous_units: float | None,
    current_emission: float,
    personal_score: int,
    selected_appliances: list[str],
    history_summary: str,
):
    """
    Generate genuinely live AI advice using Cohere.

    The model receives the latest electricity data on every request, so the
    recommendation is generated from the current dashboard state rather than
    from a fixed/canned recommendation.
    """
    client = _get_cohere_client()

    if client is None:
        return None, (
            "Cohere API is not configured. Add COHERE_API_KEY to your "
            "environment or Streamlit secrets to enable the live AI Carbon Coach."
        )

    change_text = (
        f"{current_units - previous_units:+.1f} kWh compared with the previous reading"
        if previous_units is not None
        else "No previous reading is available"
    )

    appliances_text = (
        ", ".join(selected_appliances)
        if selected_appliances
        else "No specific appliances selected"
    )

    prompt = f"""
You are the AI Carbon Coach inside an electricity-only carbon footprint tracker.

Generate a fresh, personalized recommendation using ONLY the data supplied below.

CURRENT DATA
- Latest electricity consumption: {current_units:.1f} kWh
- Estimated CO2 emission: {current_emission:.1f} kg CO2
- Personal eco-score: {personal_score}/100
- Change from previous reading: {change_text}
- Frequently used appliances selected by user: {appliances_text}
- Recent history summary: {history_summary}

IMPORTANT:
1. Give advice specifically based on these values.
2. Do not use a fixed/canned recommendation.
3. Do not claim that an appliance is definitely responsible because this system
   does not directly measure individual appliance consumption.
4. Clearly say "possible cause" or "area to check" for appliance-level advice.
5. Give 3 practical actions.
6. Mention one positive observation when appropriate.
7. If consumption increased, explain what the user should investigate.
8. If consumption decreased, acknowledge the improvement and suggest how to maintain it.
9. Keep the response easy to understand for a college project demo.
10. Do not invent electricity readings, savings, percentages or measurements.

Return exactly this structure:

COACH MESSAGE:
<2-3 sentences personalized to the current data>

POSSIBLE CAUSES:
- <cause/area 1>
- <cause/area 2>

ACTIONS:
1. <action>
2. <action>
3. <action>

TODAY'S FOCUS:
<one short sentence>
"""

    try:
        response = client.chat(
            model="command-a-plus-05-2026",
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are a concise electricity carbon-reduction coach. "
                        "Be practical, factual, personalized and easy to understand."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
        )
        advice = _extract_cohere_text(response)
        if not advice:
            return None, "Cohere returned an empty response."
        return advice, None

    except Exception as exc:
        return None, f"Live Cohere AI request failed: {exc}"


def render_carbon_coach(
    current_units: float,
    previous_units: float | None,
    current_emission: float,
    personal_score: int,
    df: pd.DataFrame | None = None,
):
    """
    Live AI Carbon Coach.
    The user can select appliances and request fresh advice based on the
    latest electricity reading and recent history.
    """

    st.markdown(
        '<p class="section-title">🤖 AI Carbon Coach — Live</p>',
        unsafe_allow_html=True,
    )

    st.write(
        "The coach analyzes your latest electricity reading and generates "
        "fresh advice instead of showing a fixed recommendation."
    )

    appliance_options = [
        "Air Conditioner",
        "Geyser / Water Heater",
        "Refrigerator",
        "Washing Machine",
        "Television / Computer",
        "Lights & Fans",
        "Other Appliances",
    ]

    selected = st.multiselect(
        "Which appliances are used frequently?",
        appliance_options,
        key="live_coach_appliances",
    )

    # Prepare a compact history summary for the model.
    history_summary = "No history available."
    if df is not None and not df.empty:
        recent = df.tail(5).copy()
        rows = []
        for _, row in recent.iterrows():
            date_value = row.get("Date")
            if pd.notna(date_value):
                date_text = pd.to_datetime(date_value).strftime("%d-%m-%Y")
            else:
                date_text = "recent"
            rows.append(
                f"{date_text}: {float(row['Units (kWh)']):.1f} kWh, "
                f"{float(row['Emission (kg CO2)']):.1f} kg CO2, "
                f"score {int(row['Eco-Score'])}/100"
            )
        history_summary = "; ".join(rows)

    c1, c2 = st.columns([1, 2])

    with c1:
        generate = st.button(
            "✨ Generate Live AI Advice",
            type="primary",
            use_container_width=True,
            key="generate_live_coach",
        )

    with c2:
        st.caption(
            "Each time you generate advice, the current dashboard data is sent "
            "to the AI model for a fresh response."
        )

    if generate:
        with st.spinner("🤖 AI Carbon Coach is analyzing your latest data..."):
            advice, error = get_live_ai_advice(
                current_units=current_units,
                previous_units=previous_units,
                current_emission=current_emission,
                personal_score=personal_score,
                selected_appliances=selected,
                history_summary=history_summary,
            )

        if error:
            st.error(error)
            st.info(
                "For local testing, set COHERE_API_KEY in your environment. "
                "For Streamlit deployment, store it in st.secrets."
            )
        elif advice:
            st.session_state["latest_live_coach_advice"] = advice
            st.success("✅ Fresh AI advice generated from your current data.")

    # Keep the last generated advice visible until the next generation.
    previous_advice = st.session_state.get("latest_live_coach_advice")
    if previous_advice:
        st.markdown(
            f"""
            <div class="recommendation-banner">
                <b>🤖 Live AI Carbon Coach</b><br><br>
                {previous_advice.replace(chr(10), "<br>")}
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.caption(
        "Appliance-level causes are suggestions based on the supplied usage "
        "information; the system does not directly measure individual appliances."
    )


def calculate_best_streak(records):
    """Find the longest sequence of consecutive days with a reading."""
    if not records:
        return 0

    dates = set()
    for record in records:
        try:
            dates.add(pd.to_datetime(record[-1]).date())
        except Exception:
            continue

    if not dates:
        return 0

    ordered = sorted(dates)
    best = current = 1

    for i in range(1, len(ordered)):
        if ordered[i] == ordered[i - 1] + pd.Timedelta(days=1):
            current += 1
        else:
            current = 1
        best = max(best, current)

    return best



def render_dashboard():
    render_hero(
        "📊 Your Carbon Dashboard",
        "Track your electricity footprint, get reduction tips, and build your eco streak.",
    )

    records = get_all_records()

    if not records:
        st.info("No electricity readings yet. Add your first reading in **Try It Live** to start your dashboard.")
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            st.markdown('<div class="metric-card"><p>🌍 Total CO₂</p><h2>0 kg</h2></div>', unsafe_allow_html=True)
        with c2:
            st.markdown('<div class="metric-card"><p>⚡ Electricity</p><h2>0 kWh</h2></div>', unsafe_allow_html=True)
        with c3:
            st.markdown('<div class="metric-card"><p>🔥 Current Streak</p><h2>0 days</h2></div>', unsafe_allow_html=True)
        with c4:
            st.markdown('<div class="metric-card"><p>🏆 Best Streak</p><h2>0 days</h2></div>', unsafe_allow_html=True)

        st.markdown('<p class="section-title">💡 Starter Recommendations</p>', unsafe_allow_html=True)
        for tip in [
            "Record your electricity usage regularly to understand your carbon trend.",
            "Switch off lights, fans and appliances when they are not needed.",
            "Prefer energy-efficient appliances and avoid unnecessary standby usage.",
        ]:
            st.markdown(f'<div class="recommendation-banner">🌿 {tip}</div>', unsafe_allow_html=True)

        render_footer()
        return

    df = pd.DataFrame(
        records,
        columns=[
            "ID", "User", "Units (kWh)", "Emission (kg CO2)",
            "Eco-Score", "Recommendation", "Date"
        ],
    )
    df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
    df["Units (kWh)"] = pd.to_numeric(df["Units (kWh)"], errors="coerce")
    df["Emission (kg CO2)"] = pd.to_numeric(df["Emission (kg CO2)"], errors="coerce")
    df["Eco-Score"] = pd.to_numeric(df["Eco-Score"], errors="coerce")

    total_units = df["Units (kWh)"].sum()
    total_emission = df["Emission (kg CO2)"].sum()
    # Personal Score:
    # A simple personal progress score based on the average eco-score
    # from the user's saved electricity readings.
    personal_score = round(df["Eco-Score"].mean())
    current_streak = calculate_streak(records)
    best_streak = calculate_best_streak(records)

    # Summary cards
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        st.markdown(
            f'<div class="metric-card"><p>⚡ Total Electricity</p><h2>{total_units:.1f} kWh</h2></div>',
            unsafe_allow_html=True,
        )
    with c2:
        st.markdown(
            f'<div class="metric-card"><p>🌍 Total CO₂</p><h2>{total_emission:.1f} kg</h2></div>',
            unsafe_allow_html=True,
        )
    with c3:
        st.markdown(
            f'<div class="metric-card"><p>🌱 Personal Score</p><h2>{personal_score}/100</h2></div>',
            unsafe_allow_html=True,
        )
    with c4:
        st.markdown(
            f'<div class="metric-card"><p>🔥 Current Streak</p><h2>{current_streak} days</h2></div>',
            unsafe_allow_html=True,
        )

    st.write("")

    # Streak section
    s1, s2, s3 = st.columns(3)
    with s1:
        st.metric("🔥 Current Streak", f"{current_streak} days")
    with s2:
        st.metric("🏆 Best Streak", f"{best_streak} days")
    with s3:
        st.metric("📅 Days Tracked", f"{df['Date'].dt.date.nunique()} days")

    if current_streak >= 7:
        st.success("🎉 Amazing! You have maintained a 7+ day eco tracking streak.")
    elif current_streak >= 3:
        st.success("🌱 Great consistency! Keep your streak going.")
    elif current_streak == 1:
        st.info("🔥 Your streak has started. Add another reading tomorrow to continue it.")

    # Trend chart
    st.markdown('<p class="section-title">📈 Carbon Emission Trend</p>', unsafe_allow_html=True)

    daily = (
        df.dropna(subset=["Date"])
        .groupby(df["Date"].dt.date, as_index=False)
        .agg({
            "Units (kWh)": "sum",
            "Emission (kg CO2)": "sum",
            "Eco-Score": "mean",
        })
    )
    daily.rename(columns={"Date": "Day"}, inplace=True)

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=daily["Date"] if "Date" in daily.columns else daily.iloc[:, 0],
            y=daily["Emission (kg CO2)"],
            mode="lines+markers",
            name="CO₂ (kg)",
        )
    )
    fig.update_layout(
        height=320,
        xaxis_title="Date",
        yaxis_title="CO₂ (kg)",
        margin=dict(l=20, r=20, t=30, b=20),
    )
    st.plotly_chart(fig, use_container_width=True)

    # Recommendations based on latest reading
    latest = df.iloc[-1]
    latest_units = float(latest["Units (kWh)"])

    st.markdown('<p class="section-title">💡 Personalized Recommendations</p>', unsafe_allow_html=True)

    tips = []
    if latest_units <= 100:
        tips.append("Your latest electricity usage is low. Keep maintaining this efficient usage.")
        tips.append("Continue switching off unused appliances and lights.")
    elif latest_units <= 250:
        tips.append("Try reducing unnecessary electricity consumption during peak hours.")
        tips.append("Use energy-efficient appliances and avoid leaving devices on standby.")
    elif latest_units <= 400:
        tips.append("Your usage is moderately high. Check which appliances consume the most electricity.")
        tips.append("Reduce unnecessary use of ACs, geysers and other high-power appliances.")
    else:
        tips.append("Your usage is high. Audit major loads such as ACs, geysers and refrigerators.")
        tips.append("Try reducing the operating time of high-power appliances.")

    # Compare with previous reading when available.
    if len(df) >= 2:
        previous_units = float(df.iloc[-2]["Units (kWh)"])
        if latest_units < previous_units:
            reduction = previous_units - latest_units
            tips.append(f"Good improvement! Your latest reading is {reduction:.1f} kWh lower than the previous reading.")
        elif latest_units > previous_units:
            increase = latest_units - previous_units
            tips.append(f"Your usage increased by {increase:.1f} kWh. Check which appliances caused the increase.")

    for tip in tips:
        st.markdown(f'<div class="recommendation-banner">🌿 {tip}</div>', unsafe_allow_html=True)

    # Latest calculation
    st.markdown('<p class="section-title">📌 Latest Reading</p>', unsafe_allow_html=True)
    latest_col1, latest_col2, latest_col3 = st.columns(3)
    latest_col1.metric("Electricity", f"{latest_units:.1f} kWh")
    latest_col2.metric("CO₂", f"{float(latest['Emission (kg CO2)']):.1f} kg")
    # -----------------------------------------------------------------------
    # 🤖 AI Carbon Coach
    # Uses current vs previous reading, current CO₂, personal score and
    # appliance information to generate dynamic, data-driven advice.
    # -----------------------------------------------------------------------
    previous_units = None
    if len(df) >= 2:
        previous_units = float(df.iloc[-2]["Units (kWh)"])

    render_carbon_coach(
        current_units=latest_units,
        previous_units=previous_units,
        current_emission=float(latest["Emission (kg CO2)"]),
        personal_score=int(latest["Eco-Score"]),
        df=df,
    )

    st.caption("The dashboard uses the same electricity-to-carbon calculation already implemented in your project.")

    render_footer()


# ---------------------------------------------------------------------------
# Electricity Bill module (fully implemented)
# ---------------------------------------------------------------------------

def render_electricity_module():
    render_hero(
        "🌱 AI-Powered Carbon Footprint Tracker",
        "Electricity Bill Module — Input to Output Pipeline",
    )

    tab_dashboard, tab_overview, tab_demo, tab_history = st.tabs(["📊 Dashboard", "📋 Overview", "🧪 Try It Live", "📊 History"])

    with tab_dashboard:
        render_dashboard()

    with tab_overview:
        render_overview()

    with tab_demo:
        render_demo()

    with tab_history:
        render_history()

    render_footer()


def render_overview():
    st.markdown('<p class="section-title">How this module works</p>', unsafe_allow_html=True)
    c1, c2, c3, c4 = st.columns(4)
    steps = [
        ("📄", "1. Input", "Bill photo, live camera scan, or manual entry"),
        ("🔍", "2. OCR Extraction", "Units consumed (kWh) is read automatically"),
        ("🧮", "3. Calculation", "Units × emission factor → kg CO2 emitted"),
        ("📊", "4. Output", "Emission, eco-score & a personalized tip"),
    ]
    for col, (icon, title, desc) in zip([c1, c2, c3, c4], steps):
        with col:
            st.markdown(
                f"""<div class="metric-card" style="min-height:150px;">
                <div style="font-size:2rem;">{icon}</div>
                <p style="font-weight:600; color:#2E7D32;">{title}</p>
                <p style="font-size:0.85rem;">{desc}</p></div>""",
                unsafe_allow_html=True,
            )

    st.write("")
    st.info(
        f"**Formula used:** Carbon Emission (kg CO2) = Units Consumed (kWh) × "
        f"{EMISSION_FACTOR_KG_PER_KWH} kg CO2/kWh"
    )
    st.caption(
        "This module works fully offline from any dataset -- OCR uses a pretrained engine, "
        "and the calculation is formula/rule-based. A dataset is only needed later, for the "
        "upcoming ML Prediction module."
    )


def render_demo():
    user_name = st.text_input("Your name", value="Guest")

    st.markdown('<p class="section-title">Step 1: Provide your electricity usage</p>', unsafe_allow_html=True)

    input_mode = st.radio(
        "How would you like to provide your data?",
        [
            "Enter units manually",
            "Upload electricity bill image (OCR)",
            "Scan live using camera (OCR)",
        ],
        horizontal=True,
    )

    units_consumed = None

    if input_mode == "Enter units manually":
        units_consumed = st.number_input("Electricity units consumed (kWh)", min_value=0.0, step=1.0)

    elif input_mode == "Upload electricity bill image (OCR)":
        if not OCR_AVAILABLE:
            st.warning(
                "OCR dependencies (pytesseract / opencv-python) or the Tesseract "
                "engine aren't installed. Falling back to manual entry below."
            )
            units_consumed = st.number_input("Electricity units consumed (kWh)", min_value=0.0, step=1.0)
        else:
            uploaded_file = st.file_uploader("Upload a photo/scan of your bill", type=["jpg", "jpeg", "png"])
            if uploaded_file is not None:
                extracted = run_ocr_on_bytes(uploaded_file.read(), "Uploaded bill", key_prefix="upload")
                units_consumed = extracted if extracted is not None else st.number_input(
                    "Electricity units consumed (kWh)", min_value=0.0, step=1.0
                )

    else:  # Scan live using camera (OCR)
        if not OCR_AVAILABLE:
            st.warning(
                "OCR dependencies (pytesseract / opencv-python) or the Tesseract "
                "engine aren't installed. Falling back to manual entry below."
            )
            units_consumed = st.number_input("Electricity units consumed (kWh)", min_value=0.0, step=1.0)
        else:
            st.caption("Point your camera at the full bill, keep it flat and well-lit, then click Take Photo.")
            camera_image = st.camera_input("Scan your electricity bill")
            if camera_image is not None:
                extracted = run_ocr_on_bytes(camera_image.getvalue(), "Live-scanned bill", key_prefix="camera")
                units_consumed = extracted if extracted is not None else st.number_input(
                    "Electricity units consumed (kWh)", min_value=0.0, step=1.0
                )

    st.caption(f"Emission factor used: {EMISSION_FACTOR_KG_PER_KWH} kg CO2 per kWh")

    if units_consumed is not None and units_consumed >= 0:
        render_output(units_consumed, user_name)


# ---------------------------------------------------------------------------
# Additional dashboard features implemented directly in app.py.
# ---------------------------------------------------------------------------

def render_placeholder(title: str, description: str):
    render_hero(title, "Coming Soon")
    st.markdown(
        f"""<div class="coming-soon-box">🚧<br><br>{description}<br><br>
        <i>Planned for a future release of this project.</i></div>""",
        unsafe_allow_html=True,
    )
    render_footer()


# ---------------------------------------------------------------------------
# Electricity-only navigation
# ---------------------------------------------------------------------------

st.sidebar.title("🌍 Carbon Tracker")
st.sidebar.caption("Electricity-based Carbon Footprint Tracking & Reduction")

module = "⚡ Electricity Bill"

st.sidebar.divider()
st.sidebar.markdown("### 📌 Dashboard Features")
st.sidebar.markdown(
    "- 📊 Personal Dashboard\n"
    "- ⚡ Electricity Usage\n"
    "- 🌍 CO₂ Emission\n"
    "- 🌱 Personal Eco-Score\n"
    "- 🔥 Daily Streak\n"
    "- 💡 Smart Recommendations\n"
    "- 📈 Progress Tracking\n"
    "- 🤖 AI Carbon Coach\n"
    "- 🔎 Appliance-Level Analysis"
)

# Electricity is the only implemented module.
render_electricity_module()
