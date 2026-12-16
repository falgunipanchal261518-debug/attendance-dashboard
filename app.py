import streamlit as st
import pandas as pd
from datetime import datetime, time
from dateutil import parser # <-- Added this for smart date parsing

# --- 1. Page Configuration ---
st.set_page_config(page_title="Operations & Attendance Command Center", layout="wide", initial_sidebar_state="expanded")

st.markdown("""
    <style>
    .main {background-color: #f8f9fa;}
    h1 {color: #1e293b; font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;}
    </style>
""", unsafe_allow_html=True)

st.title("🏛️ Operations & Attendance Command Center")
st.markdown("---")

# --- 2. Live Data Ingestion from Google Sheets ---
@st.cache_data(ttl=600)
def load_data():
    sheet_url = "https://docs.google.com/spreadsheets/d/e/2PACX-1vSoIgjP70FdXj6tkR7WveJlaqnxOFK5RL0ecBHWqXJRMgsb_W9dFrFEbSP09MAt7Tp1bXgg6tGZu2cB/pub?output=csv" 
    return pd.read_csv(sheet_url)

try:
    df = load_data()
except Exception as e:
    st.error("Could not load data. Please verify the 'Publish to web' CSV link.")
    st.stop()

# --- 3. Standardize Time & Calculate Splitted Hours ---

# Smart Date Parser to handle mixed formats
def smart_parse_date(date_val):
    if pd.isna(date_val):
        return pd.NaT
    # Remove the word "at" from the long format to help the parser understand it
    clean_str = str(date_val).replace(' at ', ' ')
    try:
        # dayfirst=True ensures "01-07-2026" is read as July 1st, not January 7th
        return parser.parse(clean_str, dayfirst=True)
    except:
        return pd.NaT

# Apply the smart parser to get the true date
df['Real Date'] = df['Date'].apply(smart_parse_date)

df['Punch In DT'] = pd.to_datetime(df['Punch In Time'], errors='coerce')
df['Punch Out DT'] = pd.to_datetime(df['Punch Out Time'], errors='coerce')
df['Punch In Time Clean'] = df['Punch In DT'].dt.time

# Calculate raw duration in hours
df['Hours Worked'] = (df['Punch Out DT'] - df['Punch In DT']).dt.total_seconds() / 3600

# Split the hours using the TRUE DATE's day of week (0=Mon, 4=Fri, 5=Sat)
df['Weekday Hours'] = df.apply(lambda x: x['Hours Worked'] if pd.notnull(x['Real Date']) and x['Real Date'].dayofweek < 5 else None, axis=1)
df['Saturday Hours'] = df.apply(lambda x: x['Hours Worked'] if pd.notnull(x['Real Date']) and x['Real Date'].dayofweek == 5 else None, axis=1)

# Handle missing data for filtering
df['ZONE'] = df['ZONE'].fillna('#N/A')
df['TB UNIT'] = df['TB UNIT'].fillna('#N/A')
df['Designation'] = df['Designation'].fillna('#N/A')

# --- 4. Sidebar Filters ---
st.sidebar.header("Global Filters")
st.sidebar.markdown("*Leave a box empty to select ALL*")

# Detect min and max dates for the calendar
min_date = df['Real Date'].dropna().min().date()
max_date = df['Real Date'].dropna().max().date()

date_filter = st.sidebar.date_input(
    "Select Date Range",
    value=(min_date, max_date),
    min_value=min_date,
    max_value=max_date
)

all_zones = df['ZONE'].unique()
selected_zones = st.sidebar.multiselect("Select Zone", options=all_zones)

all_tb_units = df['TB UNIT'].unique()
selected_tb_units = st.sidebar.multiselect("Select TB Unit", options=all_tb_units)

all_desig = df['Designation'].unique()
selected_desig = st.sidebar.multiselect("Select Designation", options=all_desig)

# Apply Filters dynamically
filtered_df = df.copy()

# Apply Date Filter
if len(date_filter) == 2:
    start_date, end_date = date_filter
    filtered_df = filtered_df[
        (filtered_df['Real Date'].dt.date >= start_date) & 
        (filtered_df['Real Date'].dt.date <= end_date)
    ]
elif len(date_filter) == 1:
    start_date = date_filter[0]
    filtered_df = filtered_df[filtered_df['Real Date'].dt.date == start_date]

if selected_zones:
    filtered_df = filtered_df[filtered_df['ZONE'].isin(selected_zones)]
if selected_tb_units:
    filtered_df = filtered_df[filtered_df['TB UNIT'].isin(selected_tb_units)]
if selected_desig:
    filtered_df = filtered_df[filtered_df['Designation'].isin(selected_desig)]

if filtered_df.empty:
    st.warning("No data matches the selected filters.")
    st.stop()

# --- 5. Lateness Logic with 2nd/4th Saturday Leave Checks ---
def check_lateness(row):
    dt = row['Real Date'] 
    punch_time = row['Punch In Time Clean']
    
    if pd.isnull(punch_time):
        return False
    
    emp_name = str(row['Name']).strip().upper()
    
    exceptions = [
        "PADMA NILESHKUMAR SOLANKI", 
        "URVASHI KISHOR PARMAR", 
        "DR.KOMAL ANAND", 
        "DR. KOMAL ANAND", 
        "PRITESHBHAI SHAH",
        "TIRTH PATEL",
        "RUDRA PATTANI"
    ]
    
    is_exception = any(exc in emp_name for exc in exceptions)
    
    # Check for 2nd and 4th Saturday leaves using the TRUE date
    if is_exception and pd.notnull(dt) and dt.dayofweek == 5:
        is_2nd_or_4th_sat = (8 <= dt.day <= 14) or (22 <= dt.day <= 28)
        if is_2nd_or_4th_sat:
            return False 
    
    if is_exception:
        return punch_time > pd.to_datetime('10:40').time()
    else:
        return punch_time > pd.to_datetime('09:10').time()

filtered_df['Is Late'] = filtered_df.apply(check_lateness, axis=1)

# Outside Office calculation
filtered_df['In_Office_Bool'] = filtered_df['Punch In - In Office?'].astype(str).str.upper() == 'TRUE'
filtered_df['Different_Location'] = ~filtered_df['In_Office_Bool']

# --- 6. Create Employee Summary ---
employee_summary = filtered_df.groupby('Name').agg(
    Total_Days=('Name', 'count'),
    Days_Late=('Is Late', 'sum'),
    Days_Different_Location=('Different_Location', 'sum'),
    Avg_Weekday_Hours=('Weekday Hours', 'mean'),
    Avg_Saturday_Hours=('Saturday Hours', 'mean'),
    Designation=('Designation', 'first'),
    Zone=('ZONE', 'first'),
    TB_Unit=('TB UNIT', 'first')
).reset_index()

# Formatting helper to attach "hrs" and clean up empty data
def format_hrs(val):
    if pd.isna(val):
        return 'No Data'
    return f"{val:.1f} hrs"

employee_summary['Avg_Weekday_Hours'] = employee_summary['Avg_Weekday_Hours'].apply(format_hrs)
employee_summary['Avg_Saturday_Hours'] = employee_summary['Avg_Saturday_Hours'].apply(format_hrs)

# Sorting Logic: Push #N/A zones to bottom, then rank by highest late days
employee_summary['is_na_zone'] = employee_summary['Zone'] == '#N/A'
employee_summary = employee_summary.sort_values(
    by=['is_na_zone', 'Days_Late', 'Days_Different_Location'], 
    ascending=[True, False, False]
)
employee_summary = employee_summary.drop(columns=['is_na_zone'])

# --- 7. Clear & Dynamic Scorecard Numbers ---
total_unique_employees = len(employee_summary)
employees_with_late = len(employee_summary[employee_summary['Days_Late'] > 0])
employees_outside_office = len(employee_summary[employee_summary['Days_Different_Location'] > 0])
total_late_days_count = int(employee_summary['Days_Late'].sum())

col1, col2, col3, col4 = st.columns(4)
col1.metric(label="👥 Total Employees", value=total_unique_employees)
col2.metric(label="⚠️ Employees Ever Late", value=f"{employees_with_late} staff")
col3.metric(label="📌 Employees Outside Office", value=f"{employees_outside_office} staff")
col4.metric(label="⏰ Total Late Days Logged", value=f"{total_late_days_count} days")

st.markdown("<br>", unsafe_allow_html=True)

# --- 8. Display Employee Attendance Summary Table ---
st.subheader("Action Required: Employee Attendance Summary")
st.markdown("Consolidated summary per employee. Weekdays and Saturdays are split to ensure half-day shifts do not skew the main average.")

display_summary = employee_summary[['Name', 'Total_Days', 'Days_Late', 'Days_Different_Location', 'Avg_Weekday_Hours', 'Avg_Saturday_Hours', 'Designation', 'Zone', 'TB_Unit']].copy()
display_summary.columns = ['Employee Name', 'Total Days Logged', 'Days Late', 'Days at Outside Location', 'Avg Weekday Hrs', 'Avg Saturday Hrs', 'Designation', 'Zone', 'TB Unit']

st.dataframe(display_summary, use_container_width=True, hide_index=True)

# --- 9. Employee Deep Dive ---
st.markdown("---")
st.subheader("🔍 Employee Deep Dive")

employee_list = sorted(filtered_df['Name'].dropna().unique().tolist())
selected_employee = st.selectbox("Select Employee for detailed daily history:", options=["-- Select an Employee --"] + employee_list)

if selected_employee != "-- Select an Employee --":
    employee_data = filtered_df[filtered_df['Name'] == selected_employee].copy()
    
    columns_to_drop = ['In_Office_Bool', 'Different_Location', 'Punch In Time Clean', 'Punch In DT', 'Punch Out DT', 'Hours Worked', 'Weekday Hours', 'Saturday Hours', 'Real Date']
    employee_data = employee_data.drop(columns=columns_to_drop, errors='ignore')
    
    st.write(f"**Showing {len(employee_data)} attendance logs for {selected_employee}:**")
    st.dataframe(employee_data, use_container_width=True, hide_index=True)
