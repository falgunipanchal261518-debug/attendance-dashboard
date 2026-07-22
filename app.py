import streamlit as st
import pandas as pd
from datetime import datetime, time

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
@st.cache_data(ttl=600) # Refreshes data every 10 minutes
def load_data():
    # Integrated your exact published Google Sheets CSV link
    sheet_url = "https://docs.google.com/spreadsheets/d/e/2PACX-1vSoIgjP70FdXj6tkR7WveJlaqnxOFK5RL0ecBHWqXJRMgsb_W9dFrFEbSP09MAt7Tp1bXgg6tGZu2cB/pub?output=csv" 
    return pd.read_csv(sheet_url)

try:
    df = load_data()
except Exception as e:
    st.error("Could not load data. Please verify the 'Publish to web' CSV link.")
    st.stop()

# Standardize Time Format
df['Punch In Time Clean'] = pd.to_datetime(df['Punch In Time'], errors='coerce').dt.time

# --- 3. Sidebar Global Filters ---
st.sidebar.header("Global Filters")
# Default expected time changed to 9:10 AM
expected_time_input = st.sidebar.time_input("Set Default Expected Arrival Time", pd.to_datetime('09:10').time())
st.sidebar.info("Exceptions: Padma Nileshkumar Solanki, Urvashi Kishor Parmar, Dr. Komal Anand, and Priteshbhai Shah are automatically calculated with a 10:30 AM expected time.")

# Ensure we drop empty values before creating filter options
all_zones = df['ZONE'].dropna().unique()
selected_zones = st.sidebar.multiselect("Select Zone", options=all_zones, default=all_zones)

all_tb_units = df['TB UNIT'].dropna().unique()
selected_tb_units = st.sidebar.multiselect("Select TB Unit", options=all_tb_units, default=all_tb_units)

# Apply Filters
filtered_df = df[df['ZONE'].isin(selected_zones) & df['TB UNIT'].isin(selected_tb_units)].copy()

if filtered_df.empty:
    st.warning("No data matches the selected filters.")
    st.stop()

# --- 4. Process Lateness and Location (With Exceptions) ---
def check_lateness(row, default_time):
    punch_time = row['Punch In Time Clean']
    if pd.isnull(punch_time):
        return False
    
    # Get employee name and clean it up for accurate matching
    emp_name = str(row['Name']).strip().upper()
    
    # Exception List
    exceptions = [
        "PADMA NILESHKUMAR SOLANKI", 
        "URVASHI KISHOR PARMAR", 
        "DR.KOMAL ANAND", 
        "DR. KOMAL ANAND", # Added a variation with a space just in case
        "PRITESHBHAI SHAH"
    ]
    
    # If the employee is in the exception list, use 10:30 AM as the cutoff
    if any(exc in emp_name for exc in exceptions):
        return punch_time > pd.to_datetime('10:30').time()
    else:
        # Otherwise, use the default time set in the sidebar (9:10 AM)
        return punch_time > default_time

# Apply the logic row-by-row
filtered_df['Is Late'] = filtered_df.apply(lambda row: check_lateness(row, expected_time_input), axis=1)

# Convert "In Office?" column to strict True/False to catch different locations (Field work)
filtered_df['In_Office_Bool'] = filtered_df['Punch In - In Office?'].astype(str).str.upper() == 'TRUE'
filtered_df['Different_Location'] = ~filtered_df['In_Office_Bool']

# --- 5. Create the Employee Summary (Grouping the data) ---
employee_summary = filtered_df.groupby('Name').agg(
    Total_Days=('Name', 'count'),
    Days_Late=('Is Late', 'sum'),
    Days_Different_Location=('Different_Location', 'sum'),
    Designation=('Designation', 'first'),
    Zone=('ZONE', 'first'),
    TB_Unit=('TB UNIT', 'first')
).reset_index()

# Sort to show the worst offenders at the top
employee_summary = employee_summary.sort_values(by=['Days_Late', 'Days_Different_Location'], ascending=[False, False])

# --- 6. Top Level Metric Scorecards ---
col1, col2, col3 = st.columns(3)
col1.metric(label="Total Employees Displayed", value=len(employee_summary))
col2.metric(label="Total Late Incidents", value=int(employee_summary['Days_Late'].sum()))
col3.metric(label="Total Outside Office Incidents", value=int(employee_summary['Days_Different_Location'].sum()))

st.markdown("<br>", unsafe_allow_html=True)

# --- 7. Display the Consolidated Data ---
st.subheader("Action Required: Employee Attendance Summary")
st.markdown("This table groups all records by employee. Use this to easily see who consistently arrives late or punches in from outside the office.")

# Format column names for display
employee_summary.columns = ['Employee Name', 'Total Days Logged', 'Days Late', 'Days at Different Location', 'Designation', 'Zone', 'TB Unit']
st.dataframe(employee_summary, use_container_width=True, hide_index=True)

# --- 8. Employee Deep Dive (Full Details) ---
st.markdown("---")
st.subheader("🔍 Employee Deep Dive")
st.markdown("Select a specific employee below to view their complete, day-by-day attendance history, including GPS locations and exact punch-in times.")

# Get a sorted list of all unique employees
employee_list = sorted(filtered_df['Name'].dropna().unique().tolist())
selected_employee = st.selectbox("Select Employee:", options=["-- Select an Employee --"] + employee_list)

if selected_employee != "-- Select an Employee --":
    # Filter the raw data for just this employee
    employee_data = filtered_df[filtered_df['Name'] == selected_employee].copy()
    
    # Clean up the output by dropping background calculation columns
    columns_to_drop = ['In_Office_Bool', 'Different_Location', 'Punch In Time Clean']
    employee_data = employee_data.drop(columns=columns_to_drop, errors='ignore')
    
    st.write(f"**Showing {len(employee_data)} records for {selected_employee}:**")
    st.dataframe(employee_data, use_container_width=True, hide_index=True)
