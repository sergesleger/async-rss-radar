import os
import subprocess
import sys

# Ajouter le dossier parent au PYTHONPATH pour les imports internes
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from datetime import datetime
import pandas as pd
import streamlit as st

from src.db import init_db, get_entries

# Configuration de la page Streamlit
st.set_page_config(
    page_title="Async RSS Radar",
    page_icon="📡",
    layout="wide",
    initial_sidebar_state="expanded",
)

DB_PATH = "radar.db"

# Initialiser la base si elle n'existe pas
init_db(DB_PATH)


def run_aggregation():
    """Déclenche le script d'agrégation asynchrone."""
    try:
        result = subprocess.run(
            [sys.executable, "-m", "src.aggregator", "--db", DB_PATH],
            capture_output=True,
            text=True,
            check=True,
        )
        return True, result.stdout
    except subprocess.CalledProcessError as e:
        return False, e.stderr


# --- STYLING ET CSS CUSTOM ---
st.markdown(
    """
    <style>
    .metric-card {
        background-color: #f0f2f6;
        padding: 15px;
        border-radius: 8px;
        border: 1px solid #e6e9ef;
        text-align: center;
    }
    .entry-card {
        background-color: #ffffff;
        padding: 20px;
        border-radius: 8px;
        border-left: 5px solid #4F8BF9;
        box-shadow: 0 1px 3px rgba(0,0,0,0.1);
        margin-bottom: 15px;
    }
    .badge {
        background-color: #e8f0fe;
        color: #1a73e8;
        padding: 3px 8px;
        border-radius: 4px;
        font-weight: bold;
        font-size: 0.8em;
    }
    </style>
    """,
    unsafe_style_allowed=True,
)

# --- ENTÊTE ---
st.title("📡 Async RSS Radar")
st.markdown(
    "*Real-time, high-performance tech RSS aggregation, relevance scoring, and deduplication.*"
)

# --- SIDEBAR FILTRES ---
st.sidebar.header("⚙️ Configuration & Filtres")

# Bouton de synchronisation manuelle
if st.sidebar.button("🔄 Sync Feeds Now", use_container_width=True):
    with st.spinner("Fetching and scoring feeds asynchronously..."):
        success, log = run_aggregation()
        if success:
            st.sidebar.success("Database synchronized successfully!")
            st.rerun()
        else:
            st.sidebar.error("Error during synchronization.")
            with st.sidebar.expander("Show error details"):
                st.code(log)

st.sidebar.write("---")

# Filtre de temps
time_options = {
    "1 hour": 1,
    "12 hours": 12,
    "24 hours": 24,
    "48 hours": 48,
    "72 hours": 72,
    "All time": None,
}
selected_time_label = st.sidebar.selectbox(
    "⏰ Time range limit", list(time_options.keys()), index=2
)
since_hours = time_options[selected_time_label]

# Filtre de score
min_score = st.sidebar.slider("🎯 Minimum Score", min_value=0, max_value=10, value=0)

# Recherche textuelle
search_query = st.sidebar.text_input("🔍 Search keywords", "").strip().lower()

# Chargement initial des données
entries = get_entries(since_hours=since_hours, min_score=min_score, db_path=DB_PATH)

# Extraction des flux uniques pour le filtre multiselection
all_feeds = sorted(list({entry["feed_url"] for entry in entries}))
selected_feeds = st.sidebar.multiselect(
    "📡 Filter by RSS Feeds",
    options=all_feeds,
    default=all_feeds,
    placeholder="Choose feeds...",
)

# --- FILTRAGE FINAL ---
filtered_entries = [
    e for e in entries
    if e["feed_url"] in selected_feeds
    and (not search_query or search_query in e["title"].lower() or search_query in e.get("summary", "").lower())
]

# --- METRICS PANEL ---
col1, col2, col3 = st.columns(3)
with col1:
    st.metric("Total Articles", len(filtered_entries))
with col2:
    high_relevance_count = sum(1 for e in filtered_entries if e["score"] > 0)
    st.metric("High Relevance (Score > 0)", high_relevance_count)
with col3:
    st.metric("Active Sources", len(selected_feeds))

st.write("---")

# --- PANELS & TABS ---
tab_cards, tab_table = st.tabs(["🎴 Radar Feed View", "📊 Interactive Table"])

# TAB 1 : VUE EN CARTES
with tab_cards:
    if not filtered_entries:
        st.info("No articles match the current filters.")
    else:
        for entry in filtered_entries[:100]:
            pub_date = entry["published"]
            try:
                dt = datetime.fromisoformat(pub_date)
                pub_date = dt.strftime("%b %d, %Y - %H:%M")
            except Exception:
                pass

            st.markdown(
                f"""
                <div class="entry-card">
                    <h4><a href="{entry['link']}" target="_blank" style="text-decoration:none; color:#1a73e8;">{entry['title']}</a></h4>
                    <p style="font-size:0.85em; color:#666;">
                        🌐 {entry['feed_url']} &nbsp;|&nbsp; 📅 {pub_date} &nbsp;|&nbsp; 
                        <span class="badge">Score: {entry['score']}</span>
                    </p>
                </div>
                """,
                unsafe_style_allowed=True,
            )

# TAB 2 : VUE TABLEAU INTERACTIF + EXPORT CSV
with tab_table:
    if not filtered_entries:
        st.info("No articles match the current filters.")
    else:
        df = pd.DataFrame(filtered_entries)
        display_columns = ["title", "feed_url", "published", "score", "link"]
        df_display = df[display_columns].copy()
        df_display.columns = ["Title", "Feed Source", "Published", "Score", "Link"]

        st.dataframe(
            df_display,
            use_container_width=True,
            hide_index=True,
        )

        # Export CSV
        csv_data = df.to_csv(index=False).encode("utf-8")
        st.download_button(
            label="📥 Export Current Feed to CSV",
            data=csv_data,
            file_name=f"rss_radar_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
            mime="text/csv",
            use_container_width=True,
        )
