# ==== IMPORTS AND SETUP ====
import pandas as pd
from geopy.distance import geodesic
import folium
import os
import requests
import time
import numpy as np
from tqdm import tqdm

# Suppress warnings for cleaner output
import warnings
warnings.filterwarnings('ignore')

print("\n--- LOCAL OSRM ENVIRONMENT ---")
print("✓ Connecting directly to local host: http://127.0.0.1:5000")
print("⚡️ Expect significant speed improvement! Remember to keep your Docker server running.")
print("------------------------------\n")

# ==== LOAD ONS POSTCODE DATASET FUNCTION ====
def load_postcode_data(csv_path):
    """Loads the ONS postcode CSV file, cleans it, and standardizes column names."""
    print("Loading postcode dataset...")
    try:
        # Assuming the CSV is local now
        df = pd.read_csv(csv_path, low_memory=False)
        
        # Identify and standardize column names
        postcode_col = [col for col in df.columns if 'pcds' in col.lower() or 'pcd' in col.lower()][0]
        lat_col = [col for col in df.columns if 'lat' in col.lower()][0]
        lon_col = [col for col in df.columns if 'lon' in col.lower() or 'long' in col.lower()][0]

        df.rename(columns={
            postcode_col: 'Postcode',
            lat_col: 'Latitude',
            lon_col: 'Longitude'
        }, inplace=True)
        
        # Clean Postcodes and ensure coordinate types
        df['Postcode'] = df['Postcode'].astype(str).str.replace(" ", "")
        df['Latitude'] = pd.to_numeric(df['Latitude'], errors='coerce')
        df['Longitude'] = pd.to_numeric(df['Longitude'], errors='coerce')
            
        print(f"✔ Loaded {len(df):,} postcodes")
        print(f"Columns: {list(df.columns)}\n")
        return df
    except FileNotFoundError:
        print(f"ERROR: File '{csv_path}' not found!")
        return None
    except IndexError:
        print(f"ERROR: Could not find required columns (e.g., pcds, lat, long) in {list(df.columns)}")
        return None
    except Exception as e:
        print(f"ERROR loading data from '{csv_path}': {e}")
        return None

# ==== DIRECT HTTP REQUEST HELPER FUNCTION ====
def get_osrm_route_info(origin_coords, destination_coords):
    """
    Fetches road distance and duration between two points using direct HTTP requests
    to the local OSRM Docker container.
    """
    lon1, lat1 = origin_coords[1], origin_coords[0]
    lon2, lat2 = destination_coords[1], destination_coords[0]
    
    url = f"http://127.0.0.1:5000/route/v1/driving/{lon1},{lat1};{lon2},{lat2}?overview=false"

    try:
        response_data = requests.get(url).json()

        if response_data.get('code') == 'Ok' and 'routes' in response_data and len(response_data['routes']) > 0:
            route = response_data['routes'][0]
            distance_meters = route['distance']
            duration_seconds = route['duration']

            distance_miles = distance_meters * 0.000621371 # Convert meters to miles
            return distance_miles, duration_seconds, None
        else:
            return None, None, "no_route_found"
    except requests.exceptions.RequestException as e:
        return None, None, f"request_error: {e}"
    except Exception as e:
        return None, None, f"general_osrm_error: {e}"


# ==== GEODESIC FILTER FUNCTION (Pre-filter Step) ====
def find_postcodes_geodesic_filter(center_point, radius_miles, postcode_df):
    """
    Calculates geodesic distance and returns postcodes within the radius.
    This is the fast pre-filter step.
    """
    lat_col, lon_col = 'Latitude', 'Longitude'
    
    # Pre-filter for valid coordinates
    processed_df = postcode_df.dropna(subset=[lat_col, lon_col]).copy()
    processed_df = processed_df[
        (processed_df[lat_col].between(-90, 90)) & 
        (processed_df[lon_col].between(-180, 180))
    ].copy()

    print("Step 1: Calculating geodesic distances (Fast pre-filter)...")
    
    # Calculate distances (only takes a few seconds for millions of rows)
    processed_df['geodesic_miles'] = processed_df.apply(
        lambda row: geodesic(center_point, (row[lat_col], row[lon_col])).miles,
        axis=1
    )

    # Filter within the expanded radius
    in_radius = processed_df[processed_df['geodesic_miles'] <= radius_miles]
    
    return in_radius.reset_index(drop=True)


# ==== HYBRID EXECUTION FUNCTION (Main Logic) ====
def find_postcodes_hybrid(center_postcode, road_radius_miles, postcode_df):
    """
    Finds postcodes using a Geodesic pre-filter followed by OSRM refinement.
    """
    # 1. Setup Center Point
    center_postcode_clean = center_postcode.strip().upper().replace(" ", "")
    
    center_row = postcode_df[postcode_df['Postcode'] == center_postcode_clean]
    if center_row.empty:
        print(f"ERROR: Postcode '{center_postcode_clean}' not found in database!")
        return None, None
        
    center_lat = center_row.iloc[0]['Latitude']
    center_lon = center_row.iloc[0]['Longitude']
    center_point = (center_lat, center_lon)
    
    # 2. Geodesic Pre-filter
    # Use 25% buffer (BUFFER_FACTOR = 1.25) to catch all postcodes whose road distance is within radius
    BUFFER_FACTOR = 1.25
    geodesic_radius = road_radius_miles * BUFFER_FACTOR

    print(f"\n✓ Center Postcode: {center_postcode_clean} ({center_lat:.4f}, {center_lon:.4f})")
    print(f"✓ Target Road Radius: {road_radius_miles} miles")
    print(f"✓ Geodesic Pre-filter Radius: {geodesic_radius:.2f} miles (x{BUFFER_FACTOR} buffer)")

    geodesic_results_df = find_postcodes_geodesic_filter(center_point, geodesic_radius, postcode_df)
    
    # 3. OSRM Refinement
    total_to_check = len(geodesic_results_df)
    
    print(f"  --> Filtered to {total_to_check:,} postcodes in geodesic buffer.")
    
    if total_to_check == 0:
        print("No postcodes found in the geodesic buffer. Exiting.")
        return pd.DataFrame(), center_point
        
    print(f"\nStep 2: Refining {total_to_check:,} postcodes with local OSRM road distance...")
    
    results = []
    successful_calls = 0
    failed_calls = 0
    
    # Iterate through the pre-filtered subset
    for index, row in tqdm(geodesic_results_df.iterrows(), total=total_to_check, desc="Fetching Local OSRM routes"):
        dest_point = (row['Latitude'], row['Longitude'])
        distance_miles, duration_seconds, error_msg = get_osrm_route_info(center_point, dest_point)

        if error_msg is None:
            successful_calls += 1
            # Final check against the actual road radius
            if distance_miles <= road_radius_miles:
                results.append({
                    'Postcode': row['Postcode'],
                    'Latitude': row['Latitude'],
                    'Longitude': row['Longitude'],
                    'Road Distance (miles)': round(distance_miles, 2),
                    'Road Duration (seconds)': round(duration_seconds, 0) if duration_seconds is not None else np.nan,
                    'Geodesic Distance (miles)': round(row['geodesic_miles'], 2)
                })
        else:
            failed_calls += 1

    # 4. Summary and Final Output
    print(f"\n\nRouting Process Summary:")
    print(f"  Successful OSRM API calls: {successful_calls:,}")
    print(f"  Failed OSRM API calls: {failed_calls:,}")

    if not results:
        return pd.DataFrame(), center_point

    result_df = pd.DataFrame(results)
    result_df = result_df.sort_values('Road Distance (miles)').reset_index(drop=True)

    return result_df, center_point


# ==== MAP AND EXPORT FUNCTIONS ====
def create_map(center_coords, results_df, radius_miles, center_postcode):
    """Creates an interactive Folium map with search results"""
    m = folium.Map(location=center_coords, zoom_start=12)

    # Use the road radius for the circle
    folium.Circle(
        location=center_coords,
        radius=radius_miles * 1609.34, 
        color='red', fill=True, fill_color='red', fill_opacity=0.1, weight=2,
        popup=f'{radius_miles} mile road search radius'
    ).add_to(m)

    folium.Marker(
        location=center_coords,
        popup=f'<b>Center: {center_postcode}</b>',
        icon=folium.Icon(color='red', icon='star', prefix='fa')
    ).add_to(m)

    sample_df = results_df.head(1000)

    for idx, row in sample_df.iterrows():
        folium.CircleMarker(
            location=[row['Latitude'], row['Longitude']],
            radius=3, color='blue', fill=True, fill_color='blue', fill_opacity=0.6, weight=1,
            popup=f"<b>{row['Postcode']}</b><br>Road Distance: {row['Road Distance (miles)']:.2f} mi"
        ).add_to(m)

    return m

def export_to_csv(results_df, center_postcode, radius_miles):
    """Saves results to CSV file"""
    filename = f"postcodes_ROAD_{center_postcode.replace(' ', '')}_{radius_miles}mi.csv"
    results_df.to_csv(filename, index=False)
    file_size_mb = os.path.getsize(filename) / (1024 * 1024)
    print(f"✔ Saved {len(results_df):,} postcodes to: {filename}")
    print(f"  File size: {file_size_mb:.2f} MB")
    return filename


# ==== MAIN EXECUTION BLOCK ====
if __name__ == "__main__":
    
    # ⚠️ ADJUST THIS PATH to your local ONS postcode CSV file in your project folder
    csv_path = 'ONSPD_AUG_2025_UK.csv' # Example: Change this if your file name is different
    
    print("=" * 60)
    print("UK POSTCODE FINDER - HYBRID ROAD DISTANCE")
    print("=" * 60 + "\n")

    postcode_data = load_postcode_data(csv_path)

    if postcode_data is None:
        print("Exiting due to data loading error.")
    else:
        # STEP 1: Get user input
        print("\n" + "=" * 60)
        center_postcode = input("Enter center UK postcode (e.g., WS15 2EJ): ").strip().upper()
        
        while True:
            try:
                radius_miles = float(input("Enter search radius in miles (e.g., 9): "))
                if radius_miles > 0:
                    break
                else:
                    print("Radius must be a positive number.")
            except ValueError:
                print("Invalid input. Please enter a number for the radius.")
                
        print("=" * 60 + "\n")

        # STEP 2: Find postcodes using the HYBRID method
        start_time = time.time()
        results_df, center_coords = find_postcodes_hybrid(
            center_postcode,
            radius_miles,
            postcode_data
        )
        end_time = time.time()
        
        if results_df is None or results_df.empty:
            print("No postcodes found within that radius.")
        else:
            # STEP 3: Display results summary
            print("\n" + "=" * 60)
            print("RESULTS SUMMARY")
            print("=" * 60)
            print(f"Total Run Time: {(end_time - start_time):.2f} seconds")
            print(f"✓ Found {len(results_df):,} postcodes within {radius_miles} road miles")
            print(f"  Road Distance range: {results_df['Road Distance (miles)'].min():.2f} - {results_df['Road Distance (miles)'].max():.2f} miles\n")

            # Show first 20 results
            print("First 20 postcodes:")
            print(results_df.head(20).to_string(index=False))

            # STEP 4: Create and save map (will be saved as HTML in your project folder)
            print("\n" + "=" * 60)
            print("GENERATING MAP")
            print("=" * 60)
            map_filename = f"map_ROAD_{center_postcode.replace(' ', '')}_{radius_miles}mi.html"
            m = create_map(center_coords, results_df, radius_miles, center_postcode)
            m.save(map_filename)
            print(f"✔ Map saved and can be viewed in your browser: {map_filename}")

            # STEP 5: Export to CSV
            print("\n" + "=" * 60)
            print("EXPORT OPTIONS")
            print("=" * 60)
            save_csv = input("Save all postcodes to CSV? (yes/no): ").strip().lower()

            if save_csv == "yes":
                export_to_csv(results_df, center_postcode, radius_miles)
            else:
                print("Skipped CSV export")
            
            print("\n" + "=" * 60)
            print("✓ COMPLETE")
            print("=" * 60)