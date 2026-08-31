import pandas as pd

print("Loading massive CSV one last time (this will take a few minutes)...")
# Grab just the columns we need to make the file tiny
df = pd.read_csv('ONSPD_AUG_2025_UK.csv', usecols=['pcds', 'lat', 'long'], low_memory=False)

# Standardize the names
df.rename(columns={'pcds': 'Postcode', 'lat': 'Latitude', 'long': 'Longitude'}, inplace=True)

print("Converting to ultra-fast Parquet format...")
df.to_parquet('postcodes_fast.parquet', index=False)

print("✅ Done! You can now use 'postcodes_fast.parquet' in your app.")