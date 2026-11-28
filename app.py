DB_HOST = "localhost"
DB_PORT = 5432
DB_NAME = "postgres"
DB_USER = "kumarkyzyajdana"
DB_PASSWORD = "0115"


"""
University Event Management System — Dashboard (Part 2)
Streamlit + Plotly + PostgreSQL

Запуск:
    pip install -r requirements.txt
    streamlit run app.py
"""
import os

import pandas as pd
import plotly.express as px
import streamlit as st
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

# ----------------------------------------------------------------------------
# 1. ПОДКЛЮЧЕНИЕ К POSTGRESQL  — поменяйте значения под свой pgAdmin
#    (можно задать через переменные окружения, чтобы не хранить пароль в коде)
# ----------------------------------------------------------------------------
DB_HOST = os.getenv("PGHOST", "localhost")
DB_PORT = int(os.getenv("PGPORT", "5432"))
DB_NAME = os.getenv("PGDATABASE", "postgres")          # база, где лежат 9 таблиц
DB_USER = os.getenv("PGUSER", "kumarkyzyajdana")       # ваш пользователь из pgAdmin
DB_PASSWORD = os.getenv("PGPASSWORD", "0115")  # <-- ваш пароль

st.set_page_config(page_title="University Events Dashboard", page_icon="🎓", layout="wide")

PALETTE = ["#1F3F66", "#2E75B6", "#6FA8DC", "#F4B183", "#70AD47", "#A5A5A5", "#C55A11"]


@st.cache_resource
def get_engine():
    url = URL.create(
        "postgresql+psycopg",
        username=DB_USER,
        password=DB_PASSWORD,
        host=DB_HOST,
        port=DB_PORT,
        database=DB_NAME,
    )
    return create_engine(url, pool_pre_ping=True)


@st.cache_data(ttl=60)
def run_query(sql: str) -> pd.DataFrame:
    with get_engine().connect() as conn:
        return pd.read_sql(text(sql), conn)


# ----------------------------------------------------------------------------
# 2. SQL-ЗАПРОСЫ (используют те же таблицы, что и в проекте)
# ----------------------------------------------------------------------------
SQL_EVENTS = """
SELECT e.event_id, e.event_name, e.event_date, e.location, e.capacity,
       o.name AS organizer,
       CASE WHEN f.organizer_id IS NOT NULL THEN 'Full-time'
            WHEN p.organizer_id IS NOT NULL THEN 'Part-time'
            ELSE 'Unassigned' END AS organizer_type,
       COUNT(r.registration_id) AS registrations
FROM Events e
JOIN Organizers o ON e.organizer_id = o.organizer_id
LEFT JOIN FullTimeOrganizer f ON o.organizer_id = f.organizer_id
LEFT JOIN PartTimeOrganizer p ON o.organizer_id = p.organizer_id
LEFT JOIN Registrations r ON e.event_id = r.event_id
GROUP BY e.event_id, o.name, f.organizer_id, p.organizer_id
"""

SQL_REGS = """
SELECT r.registration_id, r.registration_date, r.event_id, e.event_name,
       s.student_id, s.name AS student, s.age
FROM Registrations r
JOIN Students s ON r.student_id = s.student_id
JOIN Events e ON r.event_id = e.event_id
"""

SQL_PAYMENTS = """
SELECT p.payment_id, s.student_id, s.name AS student, s.age,
       p.amount, p.payment_status
FROM Payments p
JOIN Students s ON p.student_id = s.student_id
"""

SQL_STUDENTS = """
SELECT s.student_id, s.name, s.age,
       a.sport, sh.scholarship_amount,
       CASE WHEN a.student_id IS NOT NULL AND sh.student_id IS NOT NULL THEN 'Athlete + Scholarship'
            WHEN a.student_id IS NOT NULL THEN 'Athlete only'
            WHEN sh.student_id IS NOT NULL THEN 'Scholarship only'
            ELSE 'Neither' END AS segment
FROM Students s
LEFT JOIN Athlete a ON s.student_id = a.student_id
LEFT JOIN ScholarshipHolder sh ON s.student_id = sh.student_id
"""

try:
    events = run_query(SQL_EVENTS)
    regs = run_query(SQL_REGS)
    payments = run_query(SQL_PAYMENTS)
    students = run_query(SQL_STUDENTS)
except Exception as exc:  # понятное сообщение, если не подключилось
    st.error("Не удалось подключиться к PostgreSQL. Проверьте host / port / database / user / password в app.py.")
    st.code(str(exc))
    st.stop()

events["event_date"] = pd.to_datetime(events["event_date"])
regs["registration_date"] = pd.to_datetime(regs["registration_date"])

# ----------------------------------------------------------------------------
# 3. ФИЛЬТРЫ (sidebar)
# ----------------------------------------------------------------------------
st.sidebar.header("🔎 Filters")

d_min, d_max = events["event_date"].min().date(), events["event_date"].max().date()
date_range = st.sidebar.date_input("Event date range", value=(d_min, d_max), min_value=d_min, max_value=d_max)
if isinstance(date_range, tuple) and len(date_range) == 2:
    start, end = date_range
else:
    start, end = d_min, d_max

locations = st.sidebar.multiselect("Location", sorted(events["location"].unique()),
                                   default=sorted(events["location"].unique()))
organizers = st.sidebar.multiselect("Organizer", sorted(events["organizer"].unique()),
                                    default=sorted(events["organizer"].unique()))
org_types = st.sidebar.multiselect("Organizer type", sorted(events["organizer_type"].unique()),
                                   default=sorted(events["organizer_type"].unique()))
statuses = st.sidebar.multiselect("Payment status", sorted(payments["payment_status"].unique()),
                                  default=sorted(payments["payment_status"].unique()))
age_min, age_max = int(students["age"].min()), int(students["age"].max())
age_range = st.sidebar.slider("Student age", age_min, age_max, (age_min, age_max)) if age_min < age_max \
    else (age_min, age_max)

# применяем фильтры
ev = events[
    events["event_date"].between(pd.Timestamp(start), pd.Timestamp(end))
    & events["location"].isin(locations)
    & events["organizer"].isin(organizers)
    & events["organizer_type"].isin(org_types)
].copy()
rg = regs[regs["event_id"].isin(ev["event_id"]) & regs["age"].between(*age_range)]
pay = payments[payments["payment_status"].isin(statuses) & payments["age"].between(*age_range)]
stu = students[students["age"].between(*age_range)]

# ----------------------------------------------------------------------------
# 4. ЗАГОЛОВОК И KPI
# ----------------------------------------------------------------------------
st.title("🎓 University Event Management Dashboard")
st.caption("Source: PostgreSQL database · tables: Students, Organizers, Events, Registrations, Payments, "
           "Athlete, ScholarshipHolder, FullTime/PartTimeOrganizer")

k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Events", len(ev))
k2.metric("Registrations", len(rg))
k3.metric("Students", len(stu))
k4.metric("Paid amount", f"{pay.loc[pay['payment_status'] == 'Paid', 'amount'].sum():,.0f} ₸")
k5.metric("Avg. fill rate", f"{(ev['registrations'] / ev['capacity']).mean() * 100:.1f}%" if len(ev) else "—")
st.divider()

LAYOUT = dict(margin=dict(l=10, r=10, t=50, b=10), legend_title_text="")

# ----------------------------------------------------------------------------
# 5. ВИЗУАЛИЗАЦИИ (8 штук)
# ----------------------------------------------------------------------------
# Row 1 -----------------------------------------------------------------------
c1, c2 = st.columns(2)

with c1:  # 1. Registrations per event
    d = ev.sort_values("registrations", ascending=True)
    fig = px.bar(d, x="registrations", y="event_name", color="location", orientation="h",
                 title="1. Registrations per event", color_discrete_sequence=PALETTE,
                 labels={"registrations": "Registrations", "event_name": "Event", "location": "Location"})
    fig.update_layout(**LAYOUT)
    st.plotly_chart(fig, use_container_width=True)

with c2:  # 2. Capacity utilisation
    d = ev.assign(fill_rate=(ev["registrations"] / ev["capacity"] * 100).round(1)) \
          .sort_values("fill_rate", ascending=False)
    fig = px.bar(d, x="event_name", y="fill_rate", color="fill_rate",
                 title="2. Capacity utilisation (% of seats filled)",
                 color_continuous_scale="Blues",
                 labels={"fill_rate": "Fill rate, %", "event_name": "Event"},
                 hover_data=["capacity", "registrations"])
    fig.update_layout(**LAYOUT, coloraxis_showscale=False, xaxis_tickangle=-40)
    st.plotly_chart(fig, use_container_width=True)

# Row 2 -----------------------------------------------------------------------
c3, c4 = st.columns(2)

with c3:  # 3. Registrations over time
    d = rg.groupby("registration_date").size().reset_index(name="count").sort_values("registration_date")
    d["cumulative"] = d["count"].cumsum()
    fig = px.line(d, x="registration_date", y="cumulative", markers=True,
                  title="3. Cumulative registrations over time",
                  labels={"registration_date": "Registration date", "cumulative": "Total registrations"},
                  color_discrete_sequence=[PALETTE[1]])
    fig.update_layout(**LAYOUT)
    st.plotly_chart(fig, use_container_width=True)

with c4:  # 4. Events per organizer
    d = ev.groupby(["organizer", "organizer_type"]).size().reset_index(name="events") \
          .sort_values("events", ascending=False)
    fig = px.bar(d, x="organizer", y="events", color="organizer_type",
                 title="4. Events per organizer (full-time vs part-time)",
                 color_discrete_sequence=PALETTE,
                 labels={"organizer": "Organizer", "events": "Events", "organizer_type": "Type"})
    fig.update_layout(**LAYOUT, xaxis_tickangle=-30)
    st.plotly_chart(fig, use_container_width=True)

# Row 3 -----------------------------------------------------------------------
c5, c6, c7 = st.columns(3)

with c5:  # 5. Payment status
    d = pay.groupby("payment_status")["amount"].agg(["count", "sum"]).reset_index()
    fig = px.pie(d, names="payment_status", values="sum", hole=0.5,
                 title="5. Payments by status (amount)", color_discrete_sequence=PALETTE)
    fig.update_traces(textinfo="label+percent")
    fig.update_layout(**LAYOUT)
    st.plotly_chart(fig, use_container_width=True)

with c6:  # 6. Age distribution
    fig = px.histogram(stu, x="age", nbins=10, title="6. Student age distribution",
                       color_discrete_sequence=[PALETTE[0]], labels={"age": "Age"})
    fig.update_layout(**LAYOUT, yaxis_title="Students", bargap=0.1)
    st.plotly_chart(fig, use_container_width=True)

with c7:  # 7. Student segments (overlapping specialization)
    d = stu.groupby("segment").size().reset_index(name="students")
    fig = px.pie(d, names="segment", values="students", hole=0.5,
                 title="7. Students: athletes vs scholarship holders",
                 color_discrete_sequence=PALETTE)
    fig.update_traces(textinfo="label+value")
    fig.update_layout(**LAYOUT)
    st.plotly_chart(fig, use_container_width=True)

# Row 4 -----------------------------------------------------------------------
c8, c9 = st.columns(2)

with c8:  # 8. Scholarship by sport
    d = stu.dropna(subset=["sport", "scholarship_amount"]) \
           .groupby("sport")["scholarship_amount"].sum().reset_index() \
           .sort_values("scholarship_amount", ascending=False)
    fig = px.bar(d, x="sport", y="scholarship_amount", color="sport",
                 title="8. Total scholarship amount by sport (athletes with scholarship)",
                 color_discrete_sequence=PALETTE,
                 labels={"sport": "Sport", "scholarship_amount": "Scholarship, ₸"})
    fig.update_layout(**LAYOUT, showlegend=False)
    st.plotly_chart(fig, use_container_width=True)

with c9:  # 9. Events by date / location (timeline)
    fig = px.scatter(ev, x="event_date", y="location", size="registrations", color="organizer_type",
                     hover_name="event_name", title="9. Event timeline (bubble size = registrations)",
                     color_discrete_sequence=PALETTE,
                     labels={"event_date": "Date", "location": "Location", "organizer_type": "Organizer type"})
    fig.update_layout(**LAYOUT)
    st.plotly_chart(fig, use_container_width=True)

# ----------------------------------------------------------------------------
# 6. ТАБЛИЦА С ДАННЫМИ
# ----------------------------------------------------------------------------
with st.expander("📋 Show filtered data"):
    tab1, tab2, tab3 = st.tabs(["Events", "Registrations", "Payments"])
    tab1.dataframe(ev.sort_values("event_date"), use_container_width=True, hide_index=True)
    tab2.dataframe(rg, use_container_width=True, hide_index=True)
    tab3.dataframe(pay, use_container_width=True, hide_index=True)
    st.download_button("⬇️ Download events (CSV)", ev.to_csv(index=False).encode("utf-8"),
                       file_name="events_filtered.csv", mime="text/csv")