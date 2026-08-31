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
git clone https://github.com/singhm8555/postcode-router.git
cd postcode-router
pip install -r requirements.txt
docker-compose up -d
streamlit run app.py
```

Visit `http://localhost:8501`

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

MIT

## 👤 Author

Manthan Singh Jantwal | [GitHub](https://github.com/singhm8555)
