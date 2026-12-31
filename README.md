# 🗺️ UK Postcode Router

**Streamlit web app for delivery route optimization using OSRM (Open Source Routing Machine)**

## 🎯 Features

- **Vectorised Distance Calculation** – Filter 40,000+ postcodes instantly using NumPy Haversine formula
- **OSRM Docker Integration** – Calculate true road distances (not straight-line)
- **Interactive Folium Maps** – Visualize service coverage areas
- **Real-time Progress Tracking** – See filtering progress in real-time
- **CSV Export** – Download results for driver routing
- **Sub-second Performance** – Cached Parquet data loading

## 🛠️ Tech Stack

- **Streamlit** – Web UI
- **Pandas & NumPy** – Data processing (vectorised)
- **Folium** – Interactive mapping
- **OSRM Docker** – Routing engine
- **Parquet** – Fast data loading

## 🚀 Quick Start

```bash
git clone https://github.com/singhm8755/postcode-router.git
cd postcode-router
pip install -r requirements.txt
streamlit run app.py
```

Visit `http://localhost:8501`

### Data you need to supply

The postcode dataset is **not committed to this repository** (it is large and operational data is private; `*.csv` and `postcodes_fast.parquet` are git-ignored). To run the app you need your own copy:

1. Download the ONS Postcode Directory (ONSPD) CSV from the ONS Open Geography Portal.
2. Save it as `ONSPD_AUG_2025_UK.csv` in the repo root (or edit the filename in `convert_data.py`).
3. Run `python convert_data.py` — it keeps only `pcds`, `lat`, `long`, renames them to `Postcode`, `Latitude`, `Longitude`, and writes `postcodes_fast.parquet`, which is the file `app.py` loads.

So the app expects a Parquet file with exactly three columns: `Postcode`, `Latitude`, `Longitude`. The "40,000+ postcodes" figure refers to the operational dataset this was used with; your ONSPD extract will contain however many postcodes you include.

### OSRM routing service

Road distances come from a local OSRM server expected at `http://127.0.0.1:5000`. Run OSRM (e.g. via Docker with a UK extract from Geofabrik) before searching; without it, the app stops with a "Cannot connect to Docker" error. There is no committed `docker-compose.yml` yet — adding one is on the to-do list.

## 📖 How It Works

1. Enter a center postcode (e.g., WS15 2EJ)
2. Set search radius in miles
3. App calculates true road distances using OSRM
4. View interactive map & download CSV results

## ⚡ Performance

- 40,000+ postcodes in < 1 second
- Vectorised NumPy calculations
- Cached Parquet loading

## 📝 License

MIT (LICENSE file to be added — see to-do list)

## 🧭 To do

- [ ] Add a screenshot/GIF of the map UI
- [ ] Commit a `docker-compose.yml` for the OSRM service
- [ ] Add a LICENSE file
- [ ] Provide a small synthetic sample dataset so the app can be demoed without ONSPD

## 👤 Author

Manthan Singh Jantwal | [GitHub](https://github.com/singhm8755)
