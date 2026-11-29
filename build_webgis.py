# -*- coding: utf-8 -*-
"""
build_webgis.py  -  IKN Tile C2 Building Inventory & 3D Modelling
Menyiapkan folder data WebGIS dari GeoPackage hasil pengolahan.
Dijalankan dengan Python biasa (VS Code / terminal), TANPA QGIS.

Install sekali:
    pip install geopandas pyogrio
Opsional (orthophoto, raster segmentasi, point cloud):
    pip install rasterio pillow "laspy[lazrs]"

Jalankan:
    python build_webgis.py
Hasil:
    <OUT_DIR>/data/*.geojson + config.json (+ png / point cloud bila ada)
    Taruh index.html di <OUT_DIR>, lalu: python -m http.server 8000
"""
import os
import json
import math
import sqlite3
import datetime

# Hindari bentrok proj.db milik PostgreSQL/PostGIS (PROJ_LIB global di Windows):
# biarkan geopandas/rasterio/pyproj memakai data PROJ bawaannya sendiri.
for _v in ("PROJ_LIB", "PROJ_DATA"):
    os.environ.pop(_v, None)

import geopandas as gpd

# =====================================================================
# KONFIGURASI  (sesuaikan bila folder berbeda)
# =====================================================================
BASE_DIR = r"D:/FINPRO SGT/HASIL/FP_IKN_C2_lengkap/proj"

SPATIAL_DB = os.path.join(BASE_DIR, "04_integration", "IKN_C2_spatial_database.gpkg")
SEG_RASTER = os.path.join(BASE_DIR, "02_segmentation", "ortho_segmentation_classes.tif")  # opsional
POINTCLOUD = os.path.join(BASE_DIR, "03_pointcloud", "IKN_C2_classified_AOI.laz")         # opsional
ORTHO      = ""                       # opsional, isi path orthophoto .tif bila ada
ORTHO_NAME = "C2_Uji_Segmentasi.tif"  # dicari otomatis di SEARCH_ROOT bila ORTHO kosong
SEARCH_ROOT = r"D:/FINPRO SGT"

OUT_DIR  = os.path.dirname(os.path.abspath(__file__))     # = folder tempat script ini disimpan
DATA_DIR = os.path.join(OUT_DIR, "data")

TITLE = "IKN Tile C2 - Building Inventory & 3D Modelling"
RASTER_SCALE = 0.5          # skala resolusi raster untuk web (0.5 = 50%)
PC_MAX_POINTS = 150000      # jumlah titik sampel point cloud untuk web

LAYERS = ["aoi", "buildings_integrated", "buildings_fused", "rejected_polygons",
          "reference_buildings", "grid_density_20m", "road_network",
          "seg_validation_points", "pc_validation_points"]

SEG_CLASSES = {1: ["B", "Bangunan", "#e63946"], 2: ["P", "Perkerasan", "#8d99ae"],
               3: ["V", "Vegetasi", "#2a9d8f"], 4: ["T", "Tanah", "#c9a227"]}
PC_STRATA = {"B": ["Bangunan", "#e63946"], "G": ["Ground", "#a47148"],
             "V": ["Vegetasi", "#2a9d8f"], "O": ["Lainnya", "#6c757d"]}
HEIGHT_COLORS = {"<4 m": "#ffe08a", "4-8 m": "#f4a261", "8-12 m": "#e76f51", ">12 m": "#9d0208"}
IHB_COLORS = {"rendah": "#e9c46a", "sedang": "#90be6d", "tinggi": "#2a9d8f"}
DENSITY_COLORS = {"tanpa bangunan": "#ffffff", "rendah (<20%)": "#fee8c8",
                  "sedang (20-40%)": "#fdbb84", "tinggi (40-60%)": "#e34a33",
                  "sangat tinggi (>60%)": "#b30000"}


# =====================================================================
def log(m):
    print(m, flush=True)


def find_file(name, root):
    if not os.path.isdir(root):
        return ""
    for d, _, files in os.walk(root):
        for f in files:
            if f.lower() == name.lower():
                return os.path.join(d, f)
    return ""


def export_layers():
    files, gdfs = {}, {}
    for name in LAYERS:
        try:
            g = gpd.read_file(SPATIAL_DB, layer=name)
        except Exception as e:
            log("  [-] {:<24} dilewati ({})".format(name, e))
            continue
        gdfs[name] = g
        out = os.path.join(DATA_DIR, name + ".geojson")
        g.to_crs(4326).to_file(out, driver="GeoJSON", COORDINATE_PRECISION=7)
        files[name] = "data/{}.geojson".format(name)
        log("  [+] {:<24} {:>4} fitur".format(name, len(g)))
    return files, gdfs


def read_tables():
    con = sqlite3.connect(SPATIAL_DB)
    q = lambda sql: con.execute(sql).fetchall()
    tables = {r[0] for r in q("select table_name from gpkg_contents")}
    acc = dict(q("select metric, value from accuracy_summary")) if "accuracy_summary" in tables else {}
    meta = dict(q("select key, value from dataset_metadata")) if "dataset_metadata" in tables else {}
    lin = ([dict(zip(["attribute", "derivation", "script"], r))
            for r in q("select attribute, derivation, script from lineage")] if "lineage" in tables else [])
    con.close()
    return acc, meta, lin


def raster_to_png(src_path, out_png, categorical=False):
    """reproject ke EPSG:4326, simpan PNG beralpha, kembalikan 4 sudut [TL,TR,BR,BL]"""
    import numpy as np
    import rasterio
    from rasterio.warp import calculate_default_transform, reproject, Resampling
    from PIL import Image

    with rasterio.open(src_path) as src:
        t, w, h = calculate_default_transform(src.crs, "EPSG:4326", src.width, src.height, *src.bounds)
        w2, h2 = max(1, int(w * RASTER_SCALE)), max(1, int(h * RASTER_SCALE))
        t = t * t.scale(w / w2, h / h2)
        rs = Resampling.nearest if categorical else Resampling.bilinear
        nb = 1 if categorical else min(3, src.count)
        dst = np.zeros((nb, h2, w2), dtype=src.dtypes[0])
        for i in range(nb):
            reproject(rasterio.band(src, i + 1), dst[i], src_transform=src.transform, src_crs=src.crs,
                      dst_transform=t, dst_crs="EPSG:4326", resampling=rs, dst_nodata=0)
    if categorical:
        rgba = np.zeros((h2, w2, 4), dtype="uint8")
        for k, (_c, _n, col) in SEG_CLASSES.items():
            m = dst[0] == k
            rgba[m] = [int(col[1:3], 16), int(col[3:5], 16), int(col[5:7], 16), 210]
    else:
        rgb = np.moveaxis(dst, 0, -1)
        if rgb.dtype != np.uint8:
            mx = float(rgb.max()) or 1.0
            rgb = (rgb / mx * 255).astype("uint8")
        if rgb.shape[2] == 1:
            rgb = np.repeat(rgb, 3, axis=2)
        alpha = (rgb.sum(axis=2) > 0).astype("uint8") * 255
        rgba = np.dstack([rgb, alpha])
    Image.fromarray(rgba, "RGBA").save(out_png, optimize=True)
    minx, maxy = t.c, t.f
    maxx, miny = t.c + t.a * w2, t.f + t.e * h2
    return [[minx, maxy], [maxx, maxy], [maxx, miny], [minx, miny]]


def pointcloud_sample(path, out_json):
    import numpy as np
    import laspy
    from pyproj import Transformer

    las = laspy.read(path)
    n = len(las.points)
    step = max(1, math.ceil(n / PC_MAX_POINTS))
    x, y, z = np.asarray(las.x)[::step], np.asarray(las.y)[::step], np.asarray(las.z)[::step]
    c = np.asarray(las.classification)[::step].astype(int)
    tr = Transformer.from_crs("EPSG:32750", "EPSG:4326", always_xy=True)
    lon, lat = tr.transform(x, y)
    flat = np.column_stack([np.round(lon, 7), np.round(lat, 7), np.round(z, 2), c]).ravel().tolist()
    with open(out_json, "w") as fh:
        json.dump({"cols": ["lon", "lat", "z", "cls"], "data": flat}, fh, separators=(",", ":"))
    g = np.sort(z[c == 2])
    gmin = float(g[int(len(g) * 0.02)]) if len(g) else None
    log("  [+] point cloud: {:,} dari {:,} titik (1 per {})".format(len(x), n, step))
    return len(x), gmin


def main():
    if not os.path.exists(SPATIAL_DB):
        raise FileNotFoundError("Database tidak ditemukan: " + SPATIAL_DB)
    os.makedirs(DATA_DIR, exist_ok=True)
    log("[1] Ekspor layer -> GeoJSON (EPSG:4326)")
    files, g = export_layers()

    log("[2] Statistik, akurasi, metadata, lineage")
    b = g["buildings_integrated"]
    rej = g.get("rejected_polygons")
    grid = g.get("grid_density_20m")
    zg = list(b["z_ground_m"].dropna()) + (list(rej["z_ground_m"].dropna()) if rej is not None else [])
    z_offset = math.floor(min(zg)) if zg else 0
    stats = {
        "n_buildings": int(len(b)),
        "n_rejected": int(len(rej)) if rej is not None else 0,
        "total_area_m2": round(float(b["area_m2"].sum()), 1),
        "total_volume_m3": round(float(b["volume_m3"].sum()), 1),
        "total_gfa_m2": round(float(b["gross_floor_area_m2"].sum()), 1),
        "mean_h_p95_m": round(float(b["h_p95_m"].mean()), 2),
        "max_h_p95_m": float(b["h_p95_m"].max()),
        "height_class": {str(k): int(v) for k, v in b["height_class"].value_counts().items()},
        "ihb_class": ({str(k): int(v) for k, v in b["IHB_class"].value_counts().items()}
                      if "IHB_class" in b else {}),
        "density_class": ({str(k): int(v) for k, v in grid["density_class"].value_counts().items()}
                          if grid is not None else {}),
    }
    acc, meta, lin = read_tables()
    cfg = {"title": TITLE, "generated": datetime.datetime.now().isoformat(timespec="seconds"),
           "crs_source": "EPSG:32750", "layers": files, "z_offset": z_offset,
           "stats": stats, "accuracy": acc, "metadata": meta, "lineage": lin,
           "seg_classes": {str(k): v for k, v in SEG_CLASSES.items()}, "pc_strata": PC_STRATA,
           "height_colors": HEIGHT_COLORS, "ihb_colors": IHB_COLORS, "density_colors": DENSITY_COLORS}

    log("[3] Raster & point cloud (opsional)")
    ortho = ORTHO if ORTHO and os.path.exists(ORTHO) else find_file(ORTHO_NAME, SEARCH_ROOT)
    for key, path, png, cat in [("ortho", ortho, "orthophoto.png", False),
                                ("seg", SEG_RASTER, "segmentasi.png", True)]:
        if not path or not os.path.exists(path):
            log("  [-] {} tidak ditemukan, dilewati".format(key))
            continue
        try:
            cfg[key] = {"url": "data/" + png,
                        "coords": raster_to_png(path, os.path.join(DATA_DIR, png), cat)}
            log("  [+] {} -> {}".format(key, png))
        except ImportError:
            log("  [!] {} dilewati: pip install rasterio pillow".format(key))
        except Exception as e:
            log("  [!] {} gagal: {}".format(key, e))
    if os.path.exists(POINTCLOUD):
        try:
            n, gmin = pointcloud_sample(POINTCLOUD, os.path.join(DATA_DIR, "pointcloud_sample.json"))
            cfg["pointcloud"] = {"url": "data/pointcloud_sample.json", "count": n}
            if gmin is not None:
                cfg["z_offset"] = math.floor(min(gmin, z_offset))
        except ImportError:
            log('  [!] point cloud dilewati: pip install "laspy[lazrs]"')
        except Exception as e:
            log("  [!] point cloud gagal: {}".format(e))

    with open(os.path.join(DATA_DIR, "config.json"), "w", encoding="utf-8") as fh:
        json.dump(cfg, fh, ensure_ascii=False, indent=1)
    open(os.path.join(OUT_DIR, ".nojekyll"), "w").close()
    log("[4] Selesai -> " + OUT_DIR)
    if not os.path.exists(os.path.join(OUT_DIR, "index.html")):
        log("    Jangan lupa taruh index.html di folder tersebut.")


if __name__ == "__main__":
    main()
