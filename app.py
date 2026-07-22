import streamlit as st
import pandas as pd

# 1. Page Configuration
st.set_page_config(page_title="Employee Late Tracking", layout="wide")
st.title("📊 Employee Late Tracking Dashboard")

# 2. Load Data (Using dummy data for setup; you can swap this for a CSV later)
@st.cache_data
def load_data():
    data = {
        'Name': ['Employee A', 'Employee B', 'Employee C', 'Employee D'],
        'Designation': ['STS', 'DPS', 'TBHV', 'STS'],
        'Zone': ['Central', 'North West', 'Central', 'South'],
        'TB Unit': ['Shahpur', 'Ghatlodia', 'Shahpur', 'Vatva'],
        'Late Duration (Mins)': [15, 0, 45, 10]
    }
    return pd.DataFrame(data)

df = load_data()

# 3. Sidebar Slicers (Filters)
st.sidebar.header("Filter Data")

# Zone Filter
selected_zone = st.sidebar.multiselect("Select Zone", df['Zone'].unique())
if not selected_zone:
    selected_zone = df['Zone'].unique()

# TB Unit Filter
selected_tb = st.sidebar.multiselect("Select TB Unit", df['TB Unit'].unique())
if not selected_tb:
    selected_tb = df['TB Unit'].unique()

# Designation Filter
selected_desig = st.sidebar.multiselect("Select Designation", df['Designation'].unique())
if not selected_desig:
    selected_desig = df['Designation'].unique()

# 4. Apply Filters to Pandas DataFrame
filtered_df = df[
    (df['Zone'].isin(selected_zone)) &
    (df['TB Unit'].isin(selected_tb)) &
    (df['Designation'].isin(selected_desig))
]

# 5. Dashboard Metrics (Scorecards)
col1, col2, col3 = st.columns(3)
total_employees = len(filtered_df)
late_employees = len(filtered_df[filtered_df['Late Duration (Mins)'] > 0])
avg_late_time = filtered_df[filtered_df['Late Duration (Mins)'] > 0]['Late Duration (Mins)'].mean()

col1.metric("Total Employees", total_employees)
col2.metric("Late Today", late_employees)
col3.metric("Avg Late Mins (of those late)", f"{avg_late_time:.1f}" if pd.notna(avg_late_time) else "0")

# 6. Display the Filtered Data Table
st.subheader("Filtered Employee Roster")
st.dataframe(filtered_df, use_container_width=True)
