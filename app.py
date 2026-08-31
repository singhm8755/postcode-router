import streamlit as st
import pandas as pd
import folium
from streamlit_folium import st_folium
import requests
import time
import numpy as np

# --- PAGE CONFIGURATION ---
st.set_page_config(page_title="UK Postcode Router", page_icon="🗺️", layout="wide")

# --- ULTRA FAST MATH ---
def haversine_vectorized(lat1, lon1, lat2, lon2):
    """Calculates distance between coordinates instantly for millions of rows."""
    lat1, lon1, lat2, lon2 = map(np.radians, [lat1, lon1, lat2, lon2])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = np.sin(dlat/2.0)**2 + np.cos(lat1) * np.cos(lat2) * np.sin(dlon/2.0)**2
    c = 2 * np.arcsin(np.sqrt(a))
    return 3958.8 * c # Radius of earth in miles

# --- CACHED DATA LOADING (PARQUET UPGRADE) ---
@st.cache_data
def load_postcode_data(file_path):
    try:
        # Load the ultra-fast parquet file in less than a second!
        df = pd.read_parquet(file_path)
        
        # Clean up postcodes for searching
        df['Postcode'] = df['Postcode'].astype(str).str.replace(" ", "")
        
        return df
    except Exception as e:
        st.error(f"Error loading data: {e}")
        return None

# --- CORE LOGIC (Direct to Docker) ---
def get_osrm_route_info(origin_coords, destination_coords):
    lon1, lat1 = origin_coords[1], origin_coords[0]
    lon2, lat2 = destination_coords[1], destination_coords[0]
    url = f"http://127.0.0.1:5000/route/v1/driving/{lon1},{lat1};{lon2},{lat2}?overview=false"
    try:
        response_data = requests.get(url).json()
        if response_data.get('code') == 'Ok' and 'routes' in response_data and len(response_data['routes']) > 0:
            route = response_data['routes'][0]
            return (route['distance'] * 0.000621371), route['duration'], None
        return None, None, "no_route"
    except Exception as e:
        return None, None, str(e)

def process_search(center_postcode, road_radius_miles, postcode_df):
    center_postcode_clean = center_postcode.strip().upper().replace(" ", "")
    center_row = postcode_df[postcode_df['Postcode'] == center_postcode_clean]
    
    if center_row.empty:
        st.error(f"Postcode '{center_postcode_clean}' not found in database!")
        return None, None
        
    center_point = (center_row.iloc[0]['Latitude'], center_row.iloc[0]['Longitude'])
    geodesic_radius = road_radius_miles * 1.25 # 25% buffer

    # Instant Vectorized Geodesic Filter
    processed_df = postcode_df.dropna(subset=['Latitude', 'Longitude']).copy()
    processed_df = processed_df[(processed_df['Latitude'].between(-90, 90)) & (processed_df['Longitude'].between(-180, 180))]
    
    processed_df['geodesic_miles'] = haversine_vectorized(
        center_point[0], center_point[1], 
        processed_df['Latitude'].values, processed_df['Longitude'].values
    )
    
    geodesic_results = processed_df[processed_df['geodesic_miles'] <= geodesic_radius].reset_index(drop=True)
    
    if len(geodesic_results) == 0:
        return pd.DataFrame(), center_point

    # OSRM Refinement
    results = []
    total = len(geodesic_results)
    
    # UI Elements for progress
    st.write(f"🔍 Found {total:,} postcodes in the raw radius. Asking Docker for exact road distances...")
    progress_bar = st.progress(0)
    status_text = st.empty()

    for index, row in geodesic_results.iterrows():
        # Update UI every 20 items so we don't slow down the loop
        if index % 20 == 0:
            progress_bar.progress(index / total)
            status_text.text(f"Checking route {index} of {total}...")

        dest_point = (row['Latitude'], row['Longitude'])
        dist, dur, err = get_osrm_route_info(center_point, dest_point)

        if err is None and dist <= road_radius_miles:
            results.append({
                'Postcode': row['Postcode'],
                'Latitude': row['Latitude'],
                'Longitude': row['Longitude'],
                'Road Distance (miles)': round(dist, 2),
                'Geodesic Distance (miles)': round(row['geodesic_miles'], 2)
            })
            
    progress_bar.progress(1.0)
    status_text.text("Routing complete!")
    time.sleep(0.5) # Quick pause so user sees 100%
    
    progress_bar.empty()
    status_text.empty()

    if not results:
        return pd.DataFrame(), center_point
        
    result_df = pd.DataFrame(results).sort_values('Road Distance (miles)').reset_index(drop=True)
    return result_df, center_point

# --- UI LAYOUT ---
st.title("🗺️ Local Postcode Router")
st.markdown("Calculate true driving distances using a local Docker instance.")

# Load Data (Now pointing to the Parquet file!)
with st.spinner("Loading Optimized Postcode Database..."):
    df = load_postcode_data('postcodes_fast.parquet') 

if df is not None:
    # Sidebar for Inputs
    with st.sidebar:
        st.header("Search Parameters")
        target_postcode = st.text_input("Center Postcode", value="WS15 2EJ")
        radius = st.slider("Road Radius (Miles)", min_value=1.0, max_value=50.0, value=5.0, step=0.5)
        search_button = st.button("Calculate Routes", type="primary", use_container_width=True)

    # Main Area Action
    if search_button:
        start_time = time.time()
        
        # Make sure user knows Docker is required
        try:
            requests.get("http://127.0.0.1:5000", timeout=1)
        except requests.exceptions.ConnectionError:
            st.error("🚨 Cannot connect to Docker! Make sure your OSRM container is running in the background.")
            st.stop()
            
        results_df, center = process_search(target_postcode, radius, df)
        
        run_time = time.time() - start_time

        if results_df is not None and not results_df.empty:
            st.success(f"Found {len(results_df):,} actual drivable postcodes in {run_time:.1f} seconds!")
            
            # Split into two columns: Map on left, Data on right
            col1, col2 = st.columns([2, 1])
            
            with col1:
                st.subheader("Coverage Map")
                m = folium.Map(location=center, zoom_start=11)
                folium.Circle(location=center, radius=radius * 1609.34, color='red', fill=True, fill_opacity=0.1).add_to(m)
                folium.Marker(location=center, popup=target_postcode, icon=folium.Icon(color='red', icon='star')).add_to(m)
                
                # Plot max 500 points to keep browser fast
                for _, row in results_df.head(500).iterrows():
                    folium.CircleMarker(
                        location=[row['Latitude'], row['Longitude']],
                        radius=3, color='blue', fill=True, popup=f"{row['Postcode']} ({row['Road Distance (miles)']} mi)"
                    ).add_to(m)
                    
                st_folium(m, width=700, height=500)
                
            with col2:
                st.subheader("Results Data")
                st.dataframe(results_df, height=450, use_container_width=True)
                
                # CSV Download Button
                csv = results_df.to_csv(index=False).encode('utf-8')
                st.download_button(
                    label="Download Full CSV",
                    data=csv,
                    file_name=f"routes_{target_postcode.replace(' ', '')}_{radius}mi.csv",
                    mime="text/csv",
                    use_container_width=True
                )
        elif results_df is not None and results_df.empty:
            st.warning("No postcodes found within that driving distance.")