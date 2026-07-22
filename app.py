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
    sheet_url = "https://docs.google.com/spreadsheets/d/e/2PACX-1vSoIgjP70FdXj6tkR7WveJlaqnxOFK5RL0ecBHWqXJRMgsb_W9dFrFEbSP09MAt7Tp1bXgg6tGZu2cB/pub?output=csv" 
    return pd.read_csv(sheet_url)

try:
    df = load_data()
except Exception as e:
    st.error("Could not load data. Please verify the 'Publish to web' CSV link.")
    st.stop()

# Standardize Time Format
df['Punch In Time Clean'] = pd.to_datetime(df['Punch In Time'], errors='coerce').dt.time

# --- 3. Sidebar Filters (Clean & Fixed) ---
st.sidebar.header("Global Filters")

# Zone Filter
all_zones = df['ZONE'].dropna().unique()
selected_zones = st.sidebar.multiselect("Select Zone", options=all_zones, default=all_zones)

# TB Unit Filter
all_tb_units = df['TB UNIT'].dropna().unique()
selected_tb_units = st.sidebar.multiselect("Select TB Unit", options=all_tb_units, default=all_tb_units)

# Designation Filter
all_desig = df['Designation'].dropna().unique()
selected_desig = st.sidebar.multiselect("Select Designation", options=all_desig, default=all_desig)

# Apply Filters to Dataframe
filtered_df = df[
    df['ZONE'].isin(selected_zones) & 
    df['TB UNIT'].isin(selected_tb_units) &
    df['Designation'].isin(selected_desig)
].copy()

if filtered_df.empty:
    st.warning("No data matches the selected filters.")
    st.stop()

# --- 4. Fixed Lateness Logic (9:10 AM Standard, 10:40 AM Exceptions) ---
def check_lateness(row):
    punch_time = row['Punch In Time Clean']
    if pd.isnull(punch_time):
        return False
    
    emp_name = str(row['Name']).strip().upper()
    
    # 10:40 AM Exceptions list
    exceptions = [
        "PADMA NILESHKUMAR SOLANKI", 
        "URVASHI KISHOR PARMAR", 
        "DR.KOMAL ANAND", 
        "DR. KOMAL ANAND", 
        "PRITESHBHAI SHAH"
    ]
    
    if any(exc in emp_name for exc in exceptions):
        return punch_time > pd.to_datetime('10:40').time()
    else:
        # Fixed standard time: 09:10 AM
        return punch_time > pd.to_datetime('09:10').time()

filtered_df['Is Late'] = filtered_df.apply(check_lateness, axis=1)

# Outside Office calculation
filtered_df['In_Office_Bool'] = filtered_df['Punch In - In Office?'].astype(str).str.upper() == 'TRUE'
filtered_df['Different_Location'] = ~filtered_df['In_Office_Bool']

# --- 5. Create Employee Summary ---
employee_summary = filtered_df.groupby('Name').agg(
    Total_Days=('Name', 'count'),
    Days_Late=('Is Late', 'sum'),
    Days_Different_Location=('Different_Location', 'sum'),
    Designation=('Designation', 'first'),
    Zone=('ZONE', 'first'),
    TB_Unit=('TB UNIT', 'first')
).reset_index()

# Sort to show highest late counts first
employee_summary = employee_summary.sort_values(by=['Days_Late', 'Days_Different_Location'], ascending=[False, False])

# --- 6. Clear & Dynamic Scorecard Numbers ---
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

# --- 7. Display Employee Attendance Summary Table ---
st.subheader("Action Required: Employee Attendance Summary")
st.markdown("Consolidated summary per employee showing total logged days, late days, and days punching in from outside office.")

display_summary = employee_summary.copy()
display_summary.columns = ['Employee Name', 'Total Days Logged', 'Days Late', 'Days at Outside Location', 'Designation', 'Zone', 'TB Unit']
st.dataframe(display_summary, use_container_width=True, hide_index=True)

# --- 8. Employee Deep Dive ---
st.markdown("---")
st.subheader("🔍 Employee Deep Dive")

employee_list = sorted(filtered_df['Name'].dropna().unique().tolist())
selected_employee = st.selectbox("Select Employee for detailed daily history:", options=["-- Select an Employee --"] + employee_list)

if selected_employee != "-- Select an Employee --":
    employee_data = filtered_df[filtered_df['Name'] == selected_employee].copy()
    columns_to_drop = ['In_Office_Bool', 'Different_Location', 'Punch In Time Clean']
    employee_data = employee_data.drop(columns=columns_to_drop, errors='ignore')
    
    st.write(f"**Showing {len(employee_data)} attendance logs for {selected_employee}:**")
    st.dataframe(employee_data, use_container_width=True, hide_index=True)
