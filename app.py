import streamlit as st
import pandas as pd
from datetime import datetime, time

# 1. Page Configuration (Wide layout for MNC look)
st.set_page_config(page_title="Operations & Attendance Command Center", layout="wide", initial_sidebar_state="expanded")

# 2. Custom CSS for a cleaner interface
st.markdown("""
    <style>
    .main {background-color: #f8f9fa;}
    h1 {color: #1e293b; font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;}
    .stTabs [data-baseweb="tab-list"] {gap: 24px;}
    .stTabs [data-baseweb="tab"] {height: 50px; white-space: pre-wrap; font-size: 16px; font-weight: 600;}
    </style>
""", unsafe_allow_html=True)

st.title("🏛️ Operations & Attendance Command Center")
st.markdown("---")

# 3. Data Ingestion via Sidebar
st.sidebar.header("1. Upload Data")
st.sidebar.markdown("Export your master Google Sheet as a **.csv** and upload it here.")
uploaded_file = st.sidebar.file_uploader("", type=['csv'])

if uploaded_file is not None:
    # Load the data
    df = pd.read_csv(uploaded_file)

    # Standardize Time Format (Converts '10:33 AM' to readable time object)
    df['Punch In Time Clean'] = pd.to_datetime(df['Punch In Time'], errors='coerce').dt.time

    # 4. Sidebar Global Filters
    st.sidebar.header("2. Global Filters")
    
    # Dynamic Expected Time (Allows you to change the late cutoff on the fly)
    expected_time_input = st.sidebar.time_input("Set Expected Arrival Time", pd.to_datetime('09:30').time())

    # Filter Multiselects
    all_zones = df['ZONE'].dropna().unique()
    selected_zones = st.sidebar.multiselect("Select Zone", options=all_zones, default=all_zones)
    
    all_tb_units = df['TB UNIT'].dropna().unique()
    selected_tb_units = st.sidebar.multiselect("Select TB Unit", options=all_tb_units, default=all_tb_units)
    
    selected_desig = st.sidebar.multiselect("Select Designation", options=df['Designation'].dropna().unique())

    # Apply Filters to Dataframe
    filtered_df = df[df['ZONE'].isin(selected_zones) & df['TB UNIT'].isin(selected_tb_units)]
    if selected_desig:
         filtered_df = filtered_df[filtered_df['Designation'].isin(selected_desig)]

    # 5. Calculate Lateness
    def is_late(punch_time):
        if pd.isnull(punch_time):
            return False
        return punch_time > expected_time_input

    filtered_df['Is Late'] = filtered_df['Punch In Time Clean'].apply(is_late)

    # 6. Top Level Metric Scorecards
    total_staff = len(filtered_df)
    total_late = filtered_df['Is Late'].sum()
    in_office = len(filtered_df[filtered_df['Punch In - In Office?'] == True])
    in_field = len(filtered_df[filtered_df['Punch In - In Office?'] == False])

    col1, col2, col3, col4 = st.columns(4)
    col1.metric(label="Total Logged Today", value=total_staff)
    
    # Show percentage of late employees dynamically
    late_percent = f"{(total_late/total_staff)*100:.1f}%" if total_staff else "0%"
    col2.metric(label="🚨 Employees Late", value=total_late, delta=late_percent, delta_color="inverse")
    
    col3.metric(label="🏢 In Office", value=in_office)
    col4.metric(label="📍 In Field", value=in_field)

    st.markdown("<br>", unsafe_allow_html=True)

    # 7. Tabbed Interface for One-Click Viewing
    tab1, tab2, tab3 = st.tabs(["🚨 Late Arrivals", "📍 Field vs Office Tracking", "📋 Complete Raw Data"])

    with tab1:
        st.subheader("Action Required: Late Employee Roster")
        late_df = filtered_df[filtered_df['Is Late'] == True]
        if not late_df.empty:
            # Reorder columns to show the most important data first
            display_late = late_df[['Date', 'Name', 'Designation', 'ZONE', 'TB UNIT', 'Punch In Time']]
            st.dataframe(display_late, use_container_width=True, hide_index=True)
        else:
            st.success("No employees are currently late based on the selected criteria.")

    with tab2:
        st.subheader("Location & Address Verification")
        # Shows exact addresses and if they are marked as in-office or in-field
        display_loc = filtered_df[['Name', 'Punch In - In Office?', 'Punch In - Attendance Address', 'Punch In - Latitude', 'Punch In - Longitude']]
        st.dataframe(display_loc, use_container_width=True, hide_index=True)

    with tab3:
        st.subheader("Master Database Review")
        # Shows all 30 columns
        st.dataframe(filtered_df, use_container_width=True, hide_index=True)

else:
    # What to show before a file is uploaded
    st.info("👈 Please upload your daily attendance CSV in the sidebar to generate the command center.")
