
import streamlit as st
import pandas as pd
import numpy as np
from datetime import datetime, date, timedelta
from dateutil import parser
import re

# --- 1. Page Configuration ---
st.set_page_config(
    page_title="Operations & Attendance Command Center",
    layout="wide",
    initial_sidebar_state="expanded"
)

st.markdown("""
    <style>
    .main {background-color: #f8f9fa;}
    h1 {color: #1e293b; font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;}
    </style>
""", unsafe_allow_html=True)

st.title("🏛️ Operations & Attendance Command Center")
st.markdown("---")


# --- 2. Live Data Ingestion ---
@st.cache_data(ttl=600)
def load_data():
    sheet_url = "https://docs.google.com/spreadsheets/d/e/2PACX-1vSoIgjP70FdXj6tkR7WveJlaqnxOFK5RL0ecBHWqXJRMgsb_W9dFrFEbSP09MAt7Tp1bXgg6tGZu2cB/pub?output=csv"
    return pd.read_csv(sheet_url)


try:
    df = load_data()
except Exception as e:
    st.error(f"Could not load Google Sheets data: {e}")
    st.stop()


# --- 3. SMART DATE STANDARDIZATION ---

def smart_parse_date(value):

    if pd.isna(value):
        return pd.NaT

    # Already a valid datetime
    if isinstance(value, (pd.Timestamp, datetime)):
        return pd.Timestamp(value)

    if isinstance(value, date):
        return pd.Timestamp(value)

    raw = str(value).strip()

    if not raw:
        return pd.NaT

    # Handle Google Sheets / Excel serial dates
    try:
        numeric = float(raw)

        if 20000 <= numeric <= 80000:
            return pd.Timestamp("1899-12-30") + pd.to_timedelta(
                numeric, unit="D"
            )
    except (ValueError, TypeError):
        pass

    # Remove weekday names and the word "at"
    clean = re.sub(
        r'^(Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday),?\s*',
        '',
        raw,
        flags=re.IGNORECASE
    )

    clean = clean.replace(" at ", " ").strip()

    # Explicitly recognize common date formats
    formats = [
        "%B %d, %Y %I:%M:%S %p",
        "%B %d, %Y %I:%M %p",
        "%B %d, %Y",

        "%d-%m-%Y %H:%M:%S",
        "%d-%m-%Y %H:%M",
        "%d-%m-%Y",

        "%d/%m/%Y %H:%M:%S",
        "%d/%m/%Y %H:%M",
        "%d/%m/%Y",

        "%d.%m.%Y %H:%M:%S",
        "%d.%m.%Y %H:%M",
        "%d.%m.%Y",

        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d",

        "%Y/%m/%d %H:%M:%S",
        "%Y/%m/%d",
    ]

    for fmt in formats:
        try:
            return pd.to_datetime(clean, format=fmt)
        except (ValueError, TypeError):
            continue

    # Flexible fallback:
    # Indian date convention = DD/MM/YYYY
    try:
        return pd.Timestamp(
            parser.parse(clean, dayfirst=True, fuzzy=False)
        )
    except (ValueError, TypeError, OverflowError):
        return pd.NaT


df["Real Date"] = df["Date"].apply(smart_parse_date)


# Date conversion statistics
total_records = len(df)
valid_dates = df["Real Date"].notna().sum()
invalid_dates = total_records - valid_dates

col1, col2 = st.columns(2)

col1.metric(
    "Successfully Recognized Dates",
    f"{valid_dates:,}"
)

col2.metric(
    "Unrecognized Dates",
    f"{invalid_dates:,}"
)

if invalid_dates > 0:
    st.warning(
        f"{invalid_dates} records have dates that could not be recognized. "
        "These records will not appear in date-filtered attendance reports."
    )

    with st.expander("View Unrecognized Date Values"):
        st.dataframe(
            df.loc[df["Real Date"].isna(), ["Date", "Name"]],
            use_container_width=True,
            hide_index=True
        )

if valid_dates == 0:
    st.error("No valid attendance dates were found. Please check the Date column.")
    st.stop()


# --- 4. SMART TIME STANDARDIZATION ---

def smart_parse_time(value):

    if pd.isna(value):
        return np.nan

    if isinstance(value, (datetime, pd.Timestamp)):
        return (
            value.hour * 3600 +
            value.minute * 60 +
            value.second
        )

    if isinstance(value, (datetime.time,)):
        return (
            value.hour * 3600 +
            value.minute * 60 +
            value.second
        )

    raw = str(value).strip()

    if not raw:
        return np.nan

    # Handle Google Sheets time serials (fraction of a day)
    try:
        numeric = float(raw)

        if 0 <= numeric < 1:
            return numeric * 86400
    except ValueError:
        pass

    # Parse time, including strings containing a date
    try:
        parsed = parser.parse(
            raw,
            default=datetime(2000, 1, 1),
            fuzzy=False
        )

        return (
            parsed.hour * 3600 +
            parsed.minute * 60 +
            parsed.second
        )

    except (ValueError, TypeError, OverflowError):
        return np.nan


df["Punch In Seconds"] = df["Punch In Time"].apply(smart_parse_time)
df["Punch Out Seconds"] = df["Punch Out Time"].apply(smart_parse_time)

# Convert punch-in time to minutes for lateness calculation
df["Punch In Minutes"] = df["Punch In Seconds"] / 60

# Calculate hours worked
df["Hours Worked"] = (
    df["Punch Out Seconds"] - df["Punch In Seconds"]
) / 3600

# Handle overnight shifts
df.loc[
    df["Hours Worked"] < 0,
    "Hours Worked"
] += 24

# If either punch time is missing, do not calculate duration
df.loc[
    df["Punch In Seconds"].isna() |
    df["Punch Out Seconds"].isna(),
    "Hours Worked"
] = np.nan


# --- 5. WEEKDAY AND SATURDAY HOURS ---

df["Weekday Hours"] = np.where(
    df["Real Date"].notna() &
    (df["Real Date"].dt.dayofweek < 5),
    df["Hours Worked"],
    np.nan
)

df["Saturday Hours"] = np.where(
    df["Real Date"].notna() &
    (df["Real Date"].dt.dayofweek == 5),
    df["Hours Worked"],
    np.nan
)


# --- 6. CLEAN MISSING DATA ---

df["ZONE"] = df["ZONE"].fillna("#N/A")
df["TB UNIT"] = df["TB UNIT"].fillna("#N/A")
df["Designation"] = df["Designation"].fillna("#N/A")


# --- 7. SIDEBAR FILTERS ---

st.sidebar.header("Global Filters")
st.sidebar.markdown("*Leave a box empty to select ALL*")

min_date = df["Real Date"].dropna().min().date()
max_date = df["Real Date"].dropna().max().date()

date_filter = st.sidebar.date_input(
    "Select Date Range",
    value=(min_date, max_date),
    min_value=min_date,
    max_value=max_date
)

all_zones = sorted(df["ZONE"].unique().tolist())
selected_zones = st.sidebar.multiselect(
    "Select Zone",
    options=all_zones
)

all_tb_units = sorted(df["TB UNIT"].unique().tolist())
selected_tb_units = st.sidebar.multiselect(
    "Select TB Unit",
    options=all_tb_units
)

all_desig = sorted(df["Designation"].unique().tolist())
selected_desig = st.sidebar.multiselect(
    "Select Designation",
    options=all_desig
)


# --- 8. APPLY FILTERS ---

filtered_df = df.copy()

if len(date_filter) == 2:

    start_date, end_date = date_filter

    filtered_df = filtered_df[
        filtered_df["Real Date"].dt.date.between(
            start_date,
            end_date
        )
    ]

elif len(date_filter) == 1:

    start_date = date_filter[0]

    filtered_df = filtered_df[
        filtered_df["Real Date"].dt.date == start_date
    ]


if selected_zones:
    filtered_df = filtered_df[
        filtered_df["ZONE"].isin(selected_zones)
    ]

if selected_tb_units:
    filtered_df = filtered_df[
        filtered_df["TB UNIT"].isin(selected_tb_units)
    ]

if selected_desig:
    filtered_df = filtered_df[
        filtered_df["Designation"].isin(selected_desig)
    ]


if filtered_df.empty:
    st.warning("No data matches the selected filters.")
    st.stop()


# --- 9. LATENESS LOGIC ---

def check_lateness(row):

    dt = row["Real Date"]
    punch_minutes = row["Punch In Minutes"]

    if pd.isna(punch_minutes):
        return False

    emp_name = str(row["Name"]).strip().upper()

    exceptions = [
        "PADMA NILESHKUMAR SOLANKI",
        "URVASHI KISHOR PARMAR",
        "DR.KOMAL ANAND",
        "DR. KOMAL ANAND",
        "PRITESHBHAI SHAH",
        "TIRTH PATEL",
        "RUDRA PATTANI"
    ]

    is_exception = any(
        exc in emp_name for exc in exceptions
    )

    # 2nd and 4th Saturday leave for exception employees
    if (
        is_exception and
        pd.notnull(dt) and
        dt.dayofweek == 5
    ):

        is_2nd_or_4th_sat = (
            (8 <= dt.day <= 14) or
            (22 <= dt.day <= 28)
        )

        if is_2nd_or_4th_sat:
            return False

    # Exception employees: 10:40 AM
    if is_exception:
        return punch_minutes > (10 * 60 + 40)

    # Other employees: 09:10 AM
    return punch_minutes > (9 * 60 + 10)


filtered_df["Is Late"] = filtered_df.apply(
    check_lateness,
    axis=1
)


# --- 10. OUTSIDE OFFICE CALCULATION ---

filtered_df["In_Office_Bool"] = (
    filtered_df["Punch In - In Office?"]
    .astype(str)
    .str.strip()
    .str.upper()
    .isin(["TRUE", "1", "YES"])
)

filtered_df["Different_Location"] = (
    ~filtered_df["In_Office_Bool"]
)


# --- 11. EMPLOYEE SUMMARY ---

employee_summary = filtered_df.groupby("Name").agg(

    Total_Days=("Name", "count"),

    Days_Late=("Is Late", "sum"),

    Days_Different_Location=("Different_Location", "sum"),

    Avg_Weekday_Hours=("Weekday Hours", "mean"),

    Avg_Saturday_Hours=("Saturday Hours", "mean"),

    Designation=("Designation", "first"),

    Zone=("ZONE", "first"),

    TB_Unit=("TB UNIT", "first")

).reset_index()


# Formatting helper
def format_hrs(val):

    if pd.isna(val):
        return "No Data"

    return f"{val:.1f} hrs"


employee_summary["Avg_Weekday_Hours"] = (
    employee_summary["Avg_Weekday_Hours"].apply(format_hrs)
)

employee_summary["Avg_Saturday_Hours"] = (
    employee_summary["Avg_Saturday_Hours"].apply(format_hrs)
)


# Sorting: #N/A zones at bottom
employee_summary["is_na_zone"] = (
    employee_summary["Zone"] == "#N/A"
)

employee_summary = employee_summary.sort_values(
    by=[
        "is_na_zone",
        "Days_Late",
        "Days_Different_Location"
    ],
    ascending=[True, False, False]
)

employee_summary = employee_summary.drop(
    columns=["is_na_zone"]
)


# --- 12. SCORECARD ---

total_unique_employees = len(employee_summary)

employees_with_late = len(
    employee_summary[
        employee_summary["Days_Late"] > 0
    ]
)

employees_outside_office = len(
    employee_summary[
        employee_summary["Days_Different_Location"] > 0
    ]
)

total_late_days_count = int(
    employee_summary["Days_Late"].sum()
)


col1, col2, col3, col4 = st.columns(4)

col1.metric(
    label="👥 Total Employees",
    value=total_unique_employees
)

col2.metric(
    label="⚠️ Employees Ever Late",
    value=f"{employees_with_late} staff"
)

col3.metric(
    label="📌 Employees Outside Office",
    value=f"{employees_outside_office} staff"
)

col4.metric(
    label="⏰ Total Late Days Logged",
    value=f"{total_late_days_count} days"
)

st.markdown("<br>", unsafe_allow_html=True)


# --- 13. ATTENDANCE SUMMARY TABLE ---

st.subheader("Action Required: Employee Attendance Summary")

st.markdown(
    "Consolidated summary per employee. Weekdays and Saturdays "
    "are split to ensure half-day shifts do not skew the main average."
)

display_summary = employee_summary[
    [
        "Name",
        "Total_Days",
        "Days_Late",
        "Days_Different_Location",
        "Avg_Weekday_Hours",
        "Avg_Saturday_Hours",
        "Designation",
        "Zone",
        "TB_Unit"
    ]
].copy()

display_summary.columns = [
    "Employee Name",
    "Total Days Logged",
    "Days Late",
    "Days at Outside Location",
    "Avg Weekday Hrs",
    "Avg Saturday Hrs",
    "Designation",
    "Zone",
    "TB Unit"
]

st.dataframe(
    display_summary,
    use_container_width=True,
    hide_index=True
)


# --- 14. EMPLOYEE DEEP DIVE ---

st.markdown("---")
st.subheader("🔍 Employee Deep Dive")

employee_list = sorted(
    filtered_df["Name"].dropna().unique().tolist()
)

selected_employee = st.selectbox(
    "Select Employee for detailed daily history:",
    options=["-- Select an Employee --"] + employee_list
)

if selected_employee != "-- Select an Employee --":

    employee_data = filtered_df[
        filtered_df["Name"] == selected_employee
    ].copy()

    # Display one standardized date format in daily history
    employee_data["Attendance Date"] = (
        employee_data["Real Date"].dt.strftime("%d-%m-%Y")
    )

    columns_to_drop = [
        "In_Office_Bool",
        "Different_Location",
        "Punch In Seconds",
        "Punch Out Seconds",
        "Punch In Minutes",
        "Hours Worked",
        "Weekday Hours",
        "Saturday Hours",
        "Real Date"
    ]

    employee_data = employee_data.drop(
        columns=columns_to_drop,
        errors="ignore"
    )

    # Sort daily history chronologically
    employee_data = employee_data.sort_values(
        by="Attendance Date",
        ascending=False
    )

    st.write(
        f"**Showing {len(employee_data)} attendance logs "
        f"for {selected_employee}:**"
    )

    st.dataframe(
        employee_data,
        use_container_width=True,
        hide_index=True
    )
