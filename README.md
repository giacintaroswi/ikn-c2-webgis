# WebGIS 2D–3D IKN Tile C2 — Building Inventory & 3D Modelling

Prototipe WebGIS hasil integrasi **segmentasi orthophoto UAV** (geometri 2D bangunan) dan
**klasifikasi point cloud LiDAR UAV** (atribut 3D: tinggi, volume, estimasi lantai).

**Demo:** https://giacintaroswi.github.io/ikn-c2-webgis/

## Fitur
- Peta 2D/3D (MapLibre GL) dengan ekstrusi bangunan LoD1 dari tinggi `h_p95_m`
- Layer control: AOI, jalan, bangunan terintegrasi, footprint terfusi, poligon ditolak,
  bangunan referensi, grid kepadatan 20 m, raster segmentasi, titik validasi
- Identifikasi objek: klik bangunan/objek untuk melihat atribut
- Tabel inventaris bangunan (klik baris = zoom ke bangunan)
- Analisis spasial: IHB buffer 10 m, jarak ke jalan, kepadatan grid 20 m (BCR/KLB)
- Evaluasi akurasi: OA & Kappa, IoU/Precision/Recall/F1, confusion matrix
- Metadata dataset dan lineage (asal setiap atribut)

## Struktur
```
index.html          halaman dashboard
data/               data web (GeoJSON EPSG:4326, config.json, segmentasi.png)
build_webgis.py     script pembuat folder data/ dari GeoPackage
```

## Data sumber
`IKN_C2_spatial_database.gpkg` (EPSG:32750) — hasil integrasi segmentasi orthophoto
(OBIA SLIC + Random Forest) dan point cloud LiDAR terklasifikasi (kelas 6 bangunan, DTM CSF).

## Cara menjalankan
1. Install library:
   ```
   py -m pip install geopandas pyogrio rasterio pillow "laspy[lazrs]"
   ```
2. Sesuaikan path di bagian KONFIGURASI pada `build_webgis.py`, lalu jalankan:
   ```
   py build_webgis.py
   ```
3. Jalankan server lokal di folder ini dan buka http://localhost:8000
   ```
   py -m http.server 8000
   ```
   (Jangan membuka `index.html` dengan double-click; data dimuat lewat `fetch`.)
4. Publikasi: upload `index.html` dan folder `data/` ke GitHub, lalu aktifkan
   Settings → Pages → Branch `main` / root.

## Library
MapLibre GL JS 4.7, Chart.js 4.4, deck.gl 9 (point cloud), geopandas, rasterio, laspy.
