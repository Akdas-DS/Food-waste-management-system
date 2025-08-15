# app.py
import os
import sqlite3
from pathlib import Path
import pandas as pd
import streamlit as st
import matplotlib.pyplot as plt

# -----------------------------
# PAGE SETUP
# -----------------------------
st.set_page_config(page_title="Local Food Wastage Management - All-in-One", layout="wide")
st.title("🍽 Local Food Wastage Management System")
st.caption("Single-file app: data → SQLite DB → visualizations → 15 SQL queries")

DATA_DIR = Path(".")
DB_PATH = DATA_DIR / "food_waste.db"

# -----------------------------
# LOAD CSVs
# -----------------------------
@st.cache_data
def load_csvs():
    providers = pd.read_csv(DATA_DIR / "providers_data.csv")
    receivers = pd.read_csv(DATA_DIR / "receivers_data.csv")
    food_listings = pd.read_csv(DATA_DIR / "food_listings_data.csv")
    claims = pd.read_csv(DATA_DIR / "claims_data.csv")

    food_listings["Expiry_Date"] = pd.to_datetime(food_listings["Expiry_Date"], errors="coerce")
    claims["Timestamp"] = pd.to_datetime(claims["Timestamp"], errors="coerce")
    return providers, receivers, food_listings, claims

providers, receivers, food_listings, claims = load_csvs()

# -----------------------------
# SQLITE INIT
# -----------------------------
def init_sqlite(db_path: Path):
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS Providers (
            Provider_ID INTEGER PRIMARY KEY,
            Name TEXT,
            Type TEXT,
            Address TEXT,
            City TEXT,
            Contact TEXT
        );
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS Receivers (
            Receiver_ID INTEGER PRIMARY KEY,
            Name TEXT,
            Type TEXT,
            City TEXT,
            Contact TEXT
        );
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS Food_Listings (
            Food_ID INTEGER PRIMARY KEY,
            Food_Name TEXT,
            Quantity INTEGER,
            Expiry_Date TEXT,
            Provider_ID INTEGER,
            Provider_Type TEXT,
            Location TEXT,
            Food_Type TEXT,
            Meal_Type TEXT,
            FOREIGN KEY (Provider_ID) REFERENCES Providers(Provider_ID)
        );
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS Claims (
            Claim_ID INTEGER PRIMARY KEY,
            Food_ID INTEGER,
            Receiver_ID INTEGER,
            Status TEXT,
            Timestamp TEXT,
            FOREIGN KEY (Food_ID) REFERENCES Food_Listings(Food_ID),
            FOREIGN KEY (Receiver_ID) REFERENCES Receivers(Receiver_ID)
        );
    """)

    def table_empty(name):
        cur.execute(f"SELECT COUNT(*) FROM {name}")
        return cur.fetchone()[0] == 0

    if table_empty("Providers"):
        providers.to_sql("Providers", conn, if_exists="append", index=False)
    if table_empty("Receivers"):
        receivers.to_sql("Receivers", conn, if_exists="append", index=False)
    if table_empty("Food_Listings"):
        fl = food_listings.copy()
        fl["Expiry_Date"] = fl["Expiry_Date"].dt.strftime("%Y-%m-%d")
        fl.to_sql("Food_Listings", conn, if_exists="append", index=False)
    if table_empty("Claims"):
        cl = claims.copy()
        cl["Timestamp"] = cl["Timestamp"].dt.strftime("%Y-%m-%d %H:%M:%S")
        cl.to_sql("Claims", conn, if_exists="append", index=False)

    conn.commit()
    return conn

conn = init_sqlite(DB_PATH)

def run_sql(query, params=None):
    return pd.read_sql_query(query, conn, params=params or [])

# -----------------------------
# SIDEBAR FILTERS
# -----------------------------
st.sidebar.header("Filters")
all_cities = ["All"] + sorted(food_listings["Location"].dropna().unique().tolist())
city_filter = st.sidebar.selectbox("City (Listings)", all_cities)
meal_options = ["All"] + sorted(food_listings["Meal_Type"].dropna().unique().tolist())
meal_filter = st.sidebar.selectbox("Meal Type", meal_options)
food_type_options = ["All"] + sorted(food_listings["Food_Type"].dropna().unique().tolist())
food_type_filter = st.sidebar.selectbox("Food Type", food_type_options)

# -----------------------------
# FLEXIBLE FILTERING FUNCTION
# -----------------------------
def flexible_filter(df, city, meal, food_type):
    filtered = df.copy()
    if city != "All":
        filtered = filtered[filtered["Location"] == city]
    if meal != "All":
        filtered = filtered[filtered["Meal_Type"] == meal]
    if food_type != "All":
        filtered = filtered[filtered["Food_Type"] == food_type]

    # If empty, relax filters in order: Food Type -> Meal Type -> City
    if filtered.empty:
        if food_type != "All":
            filtered = df[df["Food_Type"] == food_type]
    if filtered.empty:
        if meal != "All":
            filtered = df[df["Meal_Type"] == meal]
    if filtered.empty:
        if city != "All":
            filtered = df[df["Location"] == city]
    return filtered

fl_plot = flexible_filter(food_listings, city_filter, meal_filter, food_type_filter)
claims_plot = claims.merge(food_listings[["Food_ID", "Meal_Type", "Location", "Food_Type"]],
                           on="Food_ID", how="left")
claims_plot = flexible_filter(claims_plot, city_filter, meal_filter, food_type_filter)

# -----------------------------
# VISUALIZATIONS
# -----------------------------
tab1, tab2 = st.tabs(["📊 Visualizations", "🔎 SQL Explorer (15 queries)"])

with tab1:
    st.subheader("1) Total Quantity Donated by Provider Type")
    qty_by_ptype = fl_plot.groupby("Provider_Type")["Quantity"].sum().sort_values()
    if not qty_by_ptype.empty:
        fig1, ax1 = plt.subplots()
        qty_by_ptype.plot(kind="barh", ax=ax1)
        st.pyplot(fig1, clear_figure=True)
    else:
        st.info("No data to display.")

    st.subheader("2) Distribution of Food Types")
    type_counts = fl_plot["Food_Type"].value_counts()
    if not type_counts.empty:
        fig2, ax2 = plt.subplots()
        ax2.pie(type_counts, labels=type_counts.index, autopct="%1.1f%%", startangle=140)
        st.pyplot(fig2, clear_figure=True)
    else:
        st.info("No data to display.")

    st.subheader("3) Top Cities by Number of Food Listings")
    city_counts = food_listings["Location"].value_counts().head(10)
    if not city_counts.empty:
        fig3, ax3 = plt.subplots()
        city_counts.plot(kind="barh", ax=ax3)
        st.pyplot(fig3, clear_figure=True)
    else:
        st.info("No data to display.")

    st.subheader("4) Claims Status Distribution")
    status_counts = claims_plot["Status"].value_counts()
    if not status_counts.empty:
        fig4, ax4 = plt.subplots()
        wedges, texts, autotexts = ax4.pie(status_counts, labels=status_counts.index,
                                           autopct="%1.1f%%", wedgeprops={"width":0.4})
        st.pyplot(fig4, clear_figure=True)
    else:
        st.info("No data to display.")

    st.subheader("5) Claims Count by Meal Type")
    meal_claims = claims_plot.groupby("Meal_Type").size().sort_values(ascending=False)
    if not meal_claims.empty:
        fig5, ax5 = plt.subplots()
        meal_claims.plot(kind="bar", ax=ax5)
        st.pyplot(fig5, clear_figure=True)
    else:
        st.info("No data to display.")

    st.subheader("6) Provider vs Claim Status (Heatmap)")
    prov_claims = claims.merge(food_listings, on="Food_ID", how="left") \
                        .merge(providers, on="Provider_ID", how="left")
    heat = pd.crosstab(prov_claims["Name"], prov_claims["Status"])
    if not heat.empty:
        fig6, ax6 = plt.subplots()
        im = ax6.imshow(heat.values, aspect="auto")
        ax6.set_yticks(range(len(heat.index)))
        ax6.set_yticklabels(heat.index)
        ax6.set_xticks(range(len(heat.columns)))
        ax6.set_xticklabels(heat.columns)
        for i in range(heat.shape[0]):
            for j in range(heat.shape[1]):
                ax6.text(j, i, str(heat.values[i, j]), ha="center", va="center")
        st.pyplot(fig6, clear_figure=True)
    else:
        st.info("No data to display.")

    st.subheader("7) Number of Listings by Expiry Date")
    if fl_plot["Expiry_Date"].notna().any():
        exp_counts = fl_plot.groupby(fl_plot["Expiry_Date"].dt.date).size()
        fig7, ax7 = plt.subplots()
        exp_counts.plot(kind="line", marker="o", ax=ax7)
        st.pyplot(fig7, clear_figure=True)
    else:
        st.info("No data to display.")

# -----------------------------
# SQL QUERIES
# -----------------------------
QUERIES = {
    "1. Providers per city":
        "SELECT City, COUNT(*) AS num_providers FROM Providers GROUP BY City ORDER BY num_providers DESC;",
    "2. Receivers per city":
        "SELECT City, COUNT(*) AS num_receivers FROM Receivers GROUP BY City ORDER BY num_receivers DESC;",
    "3. Provider type by total quantity":
        """
        SELECT P.Type, SUM(F.Quantity) AS total_quantity
        FROM Providers P
        JOIN Food_Listings F ON P.Provider_ID = F.Provider_ID
        GROUP BY P.Type
        ORDER BY total_quantity DESC;
        """,
    "4. Provider contacts in a specific city (uses sidebar city)":
        """
        SELECT Name, Contact
        FROM Providers
        WHERE (? = 'All' OR City = ?)
        ORDER BY Name;
        """,
    "5. Total quantity available":
        "SELECT SUM(Quantity) AS total_available FROM Food_Listings;",
    "6. City with most food listings":
        """
        SELECT Location AS City, COUNT(*) AS listings_count
        FROM Food_Listings
        GROUP BY Location
        ORDER BY listings_count DESC
        LIMIT 1;
        """,
    "7. Most common food types":
        """
        SELECT Food_Type, COUNT(*) AS cnt
        FROM Food_Listings
        GROUP BY Food_Type
        ORDER BY cnt DESC;
        """,
    "8. Claims per food item":
        """
        SELECT F.Food_Name, COUNT(*) AS claims_made
        FROM Claims C
        JOIN Food_Listings F ON C.Food_ID = F.Food_ID
        GROUP BY F.Food_ID
        ORDER BY claims_made DESC;
        """,
    "9. Provider with highest completed claims":
        """
        SELECT P.Name, COUNT(*) AS completed_claims
        FROM Claims C
        JOIN Food_Listings F ON C.Food_ID = F.Food_ID
        JOIN Providers P ON F.Provider_ID = P.Provider_ID
        WHERE C.Status = 'Completed'
        GROUP BY P.Provider_ID
        ORDER BY completed_claims DESC
        LIMIT 1;
        """,
    "10. Claims status percentages":
        """
        SELECT Status,
               ROUND(100.0*COUNT(*)/(SELECT COUNT(*) FROM Claims), 2) AS pct
        FROM Claims
        GROUP BY Status
        ORDER BY pct DESC;
        """,
    "11. Average claims per receiver":
        """
        SELECT ROUND(AVG(claims_per_receiver), 2) AS avg_claims
        FROM (
          SELECT Receiver_ID, COUNT(*) AS claims_per_receiver
          FROM Claims
          GROUP BY Receiver_ID
        );
        """,
    "12. Most claimed meal type":
        """
        SELECT F.Meal_Type, COUNT(*) AS cnt
        FROM Claims C
        JOIN Food_Listings F ON C.Food_ID = F.Food_ID
        GROUP BY F.Meal_Type
        ORDER BY cnt DESC;
        """,
    "13. Total donated quantity per provider":
        """
        SELECT P.Name, SUM(F.Quantity) AS total_donated
        FROM Providers P
        JOIN Food_Listings F ON P.Provider_ID = F.Provider_ID
        GROUP BY P.Provider_ID
        ORDER BY total_donated DESC;
        """,
    "14. Number of providers by type":
        "SELECT Type, COUNT(*) AS num_providers FROM Providers GROUP BY Type ORDER BY num_providers DESC;",
    "15. Number of receivers by type":
        "SELECT Type, COUNT(*) AS num_receivers FROM Receivers GROUP BY Type ORDER BY num_receivers DESC;"
}

with tab2:
    st.write("Use the dropdown to run a predefined query. Query 4 uses the sidebar city filter if set.")
    choice = st.selectbox("Select a query", list(QUERIES.keys()))
    sql_text = QUERIES[choice]

    params = [city_filter, city_filter] if choice.startswith("4.") else None

    try:
        df = run_sql(sql_text, params=params)
        st.dataframe(df, use_container_width=True)
    except Exception as e:
        st.error(f"Query failed: {e}")
