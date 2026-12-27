import sqlite3
from pathlib import Path
import pandas as pd
import streamlit as st

# 1. Connect database
st.set_page_config(page_title="Reel Insights", layout="wide")
st.title("🎬 Reel Insights")

db = Path(__file__).parent / "tmdb.db"

if not db.exists():
    st.error("Database not found!")
    st.stop()

con = sqlite3.connect(db)

movies = pd.read_sql("SELECT * FROM movies", con)
genres = pd.read_sql("SELECT * FROM genres", con)
mg = pd.read_sql("SELECT * FROM movie_genres", con)
cast = pd.read_sql('SELECT * FROM "cast"', con)

# 2. Prepare data
movies["year"] = pd.to_datetime(movies["release_date"], errors="coerce").dt.year

for col in ["budget", "revenue", "vote_average"]:
    movies[col] = pd.to_numeric(movies[col], errors="coerce")

movies["original_language"] = movies["original_language"].fillna("Unknown")
mg = mg.merge(genres, on="genre_id")

# 3. Sidebar filters
page = st.sidebar.radio("Page", ["Dashboard", "SQL Query Explorer"])

genre = st.sidebar.selectbox(
    "Genre", ["All"] + sorted(genres["genre_name"].dropna().unique().tolist())
)

language = st.sidebar.selectbox(
    "Language", ["All"] + sorted(movies["original_language"].unique().tolist())
)

rating = st.sidebar.slider("Minimum Rating", 0.0, 10.0, 0.0)

valid_years = movies["year"].dropna()
year_min = int(valid_years.min()) if not valid_years.empty else 1900
year_max = int(valid_years.max()) if not valid_years.empty else 2026
year_max = max(year_max, year_min + 1)

years = st.sidebar.slider(
    "Release Year", year_min, year_max, (year_min, year_max)
)

# 4. Apply filters
df = movies.copy()

if genre != "All":
    ids = mg[mg["genre_name"] == genre]["movie_id"]
    df = df[df["movie_id"].isin(ids)]

if language != "All":
    df = df[df["original_language"] == language]

if rating > 0:
    df = df[df["vote_average"] >= rating]

if years != (year_min, year_max):
    df = df[df["year"].between(years[0], years[1])]

gdf = df.merge(mg, on="movie_id")
st.sidebar.metric("Matching Movies", len(df))

# 5. Dashboard
if page == "Dashboard":

    st.header("Movie Dashboard")

    a, b, c, d = st.columns(4)

    a.metric("Movies", len(df))
    b.metric("Genres", gdf["genre_name"].nunique())
    c.metric("Actors", cast[cast["movie_id"].isin(df["movie_id"])]["person_id"].nunique())
    d.metric("Average Rating", f"{df['vote_average'].mean():.2f}" if not df.empty else "N/A")

    st.subheader("Top 10 Movies by Revenue")
    top = df[df["revenue"] > 0].nlargest(10, "revenue")
    if not top.empty:
        st.bar_chart(top.set_index("title")["revenue"])

    st.subheader("Movies by Genre")
    if not gdf.empty:
        st.bar_chart(gdf["genre_name"].value_counts())

    st.subheader("Budget vs Revenue")
    financial = df[(df["budget"] > 0) & (df["revenue"] > 0)]
    if not financial.empty:
        st.scatter_chart(financial, x="budget", y="revenue")

    st.info(f"Showing {len(df)} movies across {gdf['genre_name'].nunique()} genres.")

# 6. SQL Query Explorer
else:
    st.header("SQL Query Explorer")

    questions = [
        "1. Action Movies After 2015",
        "2. Top 10 Highest Grossing Movies",
        "3. Average Budget and Revenue by Genre",
        "4. Top 10 Actors",
        "5. Directors With More Than 3 Movies",
        "6. Top 10 Keywords",
        "7. Above Average Budget and Below Average Revenue",
        "8. Actors by Director",
        "9. Highest Rated Genre",
        "10. Movies With Most Keywords"
    ]

    question = st.selectbox("Choose SQL Question", questions)

    # Question 1
    if question == questions[0]:
        query = """
        SELECT DISTINCT m.title, m.release_date
        FROM movies m
        JOIN movie_genres mg ON m.movie_id = mg.movie_id
        JOIN genres g ON mg.genre_id = g.genre_id
        WHERE g.genre_name = 'Action'
        AND m.release_date > '2015-12-31'
        ORDER BY m.release_date DESC;
        """

    # Question 2
    elif question == questions[1]:
        query = """
        SELECT m.title, m.revenue,
        GROUP_CONCAT(g.genre_name, ', ') AS genres
        FROM movies m
        JOIN movie_genres mg ON m.movie_id = mg.movie_id
        JOIN genres g ON mg.genre_id = g.genre_id
        GROUP BY m.movie_id
        ORDER BY m.revenue DESC
        LIMIT 10;
        """

    # Question 3
    elif question == questions[2]:
        query = """
        SELECT g.genre_name,
        AVG(NULLIF(m.budget, 0)) AS avg_budget,
        AVG(NULLIF(m.revenue, 0)) AS avg_revenue,
        COUNT(*) AS movie_count
        FROM genres g
        JOIN movie_genres mg ON g.genre_id = mg.genre_id
        JOIN movies m ON mg.movie_id = m.movie_id
        GROUP BY g.genre_name
        ORDER BY avg_revenue DESC;
        """

    # Question 4
    elif question == questions[3]:
        query = """
        SELECT actor_name,
        COUNT(DISTINCT movie_id) AS movie_count
        FROM "cast"
        GROUP BY person_id, actor_name
        ORDER BY movie_count DESC
        LIMIT 10;
        """

    # Question 5
    elif question == questions[4]:
        query = """
        SELECT person_name AS director_name,
        COUNT(DISTINCT movie_id) AS movie_count
        FROM crew
        WHERE LOWER(TRIM(job)) = 'director'
        GROUP BY person_id, person_name
        HAVING COUNT(DISTINCT movie_id) > 3
        ORDER BY movie_count DESC;
        """

    # Question 6
    elif question == questions[5]:
        query = """
        SELECT keyword_name,
        COUNT(DISTINCT movie_id) AS movie_count
        FROM movie_keywords
        GROUP BY keyword_name
        ORDER BY movie_count DESC
        LIMIT 10;
        """

    # Question 7
    elif question == questions[6]:
        query = """
        SELECT title, release_date, budget, revenue,
        revenue - budget AS profit
        FROM movies
        WHERE budget > (
            SELECT AVG(NULLIF(budget, 0)) FROM movies
        )
        AND revenue < (
            SELECT AVG(NULLIF(revenue, 0)) FROM movies
        )
        AND revenue > 0
        ORDER BY budget DESC;
        """

    # Question 8
    elif question == questions[7]:
        director = st.text_input("Enter Director Name", "Christopher Nolan")
        query = """
        SELECT DISTINCT ca.actor_name,
        m.title AS movie_title,
        m.release_date,
        ca.character_name
        FROM "cast" ca
        JOIN crew cr ON ca.movie_id = cr.movie_id
        JOIN movies m ON ca.movie_id = m.movie_id
        WHERE LOWER(TRIM(cr.job)) = 'director'
        AND LOWER(TRIM(cr.person_name)) = LOWER(TRIM(?))
        ORDER BY m.release_date DESC;
        """

    # Question 9
    elif question == questions[8]:
        query = """
        SELECT g.genre_name,
        AVG(m.vote_average) AS avg_rating,
        COUNT(DISTINCT m.movie_id) AS movie_count
        FROM genres g
        JOIN movie_genres mg ON g.genre_id = mg.genre_id
        JOIN movies m ON mg.movie_id = m.movie_id
        WHERE m.vote_average > 0
        GROUP BY g.genre_name
        HAVING COUNT(DISTINCT m.movie_id) >= 20
        ORDER BY avg_rating DESC
        LIMIT 1;
        """

    # Question 10
    else:
        query = """
        SELECT m.title, m.release_date,
        COUNT(DISTINCT mk.keyword_id) AS keyword_count
        FROM movies m
        JOIN movie_keywords mk ON m.movie_id = mk.movie_id
        GROUP BY m.movie_id
        ORDER BY keyword_count DESC
        LIMIT 10;
        """

    # Run query
    if question == questions[7]:
        answer = pd.read_sql_query(query, con, params=(director,))
    else:
        answer = pd.read_sql_query(query, con)

    # Show results
    st.subheader("Query Results")
    st.dataframe(answer, use_container_width=True, hide_index=True)

    # Simple chart
    numbers = answer.select_dtypes(include="number").columns.tolist()

    if not answer.empty and numbers:
        x = answer.columns[0]
        y = numbers[-1]
        if x != y:
            st.bar_chart(answer.set_index(x)[y])

    st.info(f"This query returned {len(answer)} records.")

con.close()