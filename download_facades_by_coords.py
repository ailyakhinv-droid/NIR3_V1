"""
Скрипт автоматизированной выгрузки панорам фасадов зданий через Яндекс.Панорамы
с калиброванной перспективной проекцией (Pinhole / Gnomonic Projection).

Реализует правильный пересчет:
1. Поддержка сферических и цилиндрических панорам Яндекса (с учетом Origin X и Pitch Y).
2. Направление виртуальной камеры строго на здание и первый этаж (витрины, стилобат, входы).
3. Устранение сферических искажений: прямые вертикальные стены и окна без изгибов.
4. Выходные изображения 640x640 px в идеальном качестве для инференса YOLOv8.
"""

import os
import math
import json
import io
import urllib.request
import numpy as np
from PIL import Image
from scipy.ndimage import map_coordinates

def project_pano_to_perspective(pano_arr, heading_deg, pitch_deg, origin_pitch, fov_deg=80, out_hw=(640, 640)):
    """
    Преобразует развертку панорамы Яндекс в плоский кадр виртуальной камеры.
    """
    H, W = pano_arr.shape[:2]
    out_h, out_w = out_hw
    
    f = 0.5 * out_w / math.tan(0.5 * math.radians(fov_deg))
    cx = (out_w - 1) / 2.0
    cy = (out_h - 1) / 2.0
    
    u, v = np.meshgrid(np.arange(out_w), np.arange(out_h))
    x_c = (u - cx) / f
    y_c = (v - cy) / f
    z_c = np.ones_like(x_c)
    norm = np.sqrt(x_c**2 + y_c**2 + z_c**2)
    x_c /= norm
    y_c /= norm
    z_c /= norm
    
    pitch = math.radians(pitch_deg)
    yaw = math.radians(heading_deg)
    
    Rx = np.array([
        [1, 0, 0],
        [0, math.cos(pitch), -math.sin(pitch)],
        [0, math.sin(pitch), math.cos(pitch)]
    ])
    Ry = np.array([
        [math.cos(yaw), 0, math.sin(yaw)],
        [0, 1, 0],
        [-math.sin(yaw), 0, math.cos(yaw)]
    ])
    R = Ry @ Rx
    world_rays = np.stack([x_c, y_c, z_c], axis=-1) @ R.T
    
    ray_lon = np.degrees(np.arctan2(world_rays[..., 0], world_rays[..., 2]))
    ray_lat = np.degrees(np.arcsin(np.clip(-world_rays[..., 1], -1.0, 1.0)))
    
    # 360 градусов отображаются на ширину W
    px = ((ray_lon / 360.0 + 0.5) * W) % W
    
    # Вертикальная ось: центр панорамы сдвинут на origin_pitch градусов вверх
    deg_per_px = 360.0 / W
    cy_pano = H / 2.0
    py = cy_pano - (ray_lat - origin_pitch) / deg_per_px
    py = np.clip(py, 0, H - 1)
    
    channels = [map_coordinates(pano_arr[..., c], [py, px], order=1, mode='wrap') for c in range(3)]
    return np.stack(channels, axis=-1).astype(np.uint8)

def get_building_facade(lat, lon, fov_deg=80, out_size=(640, 640)):
    """
    Загружает фасад дома по координатам здания (lat, lon).
    """
    api_url = f"https://api-maps.yandex.ru/services/panoramas/1.x/?l=stv&lang=ru_RU&ll={lon},{lat}&origin=userAction"
    req = urllib.request.Request(api_url, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'})
    
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode('utf-8-sig'))
    except Exception as e:
        print(f"Ошибка запроса: {e}")
        return None

    try:
        pano_data = data['data']['Data']
        image_id = pano_data['Images']['imageId']
        cam_lon, cam_lat = pano_data['Point']['coordinates'][0], pano_data['Point']['coordinates'][1]
        
        origin_proj = pano_data['EquirectangularProjection']['Origin']
        origin_lon = origin_proj[0]
        origin_lat = origin_proj[1] if len(origin_proj) > 1 else 0.0

        # Выбираем оптимальный zoom (уровень с шириной около 1792 или 3584)
        zooms = pano_data['Images']['Zooms']
        selected_zoom = None
        for z in zooms:
            if z['width'] <= 3600 and z['width'] >= 1700:
                selected_zoom = z
                break
        if not selected_zoom:
            selected_zoom = zooms[-2] if len(zooms) >= 2 else zooms[0]

        level = selected_zoom['level']
        w = selected_zoom['width']
        h = selected_zoom['height']
    except (KeyError, IndexError) as e:
        print(f"Панорама рядом с ({lat}, {lon}) не найдена")
        return None

    # Скачивание тайлов нужного масштаба
    w_tiles = math.ceil(w / 256)
    h_tiles = math.ceil(h / 256)
    full_pano = Image.new('RGB', (w_tiles * 256, h_tiles * 256))

    for y in range(h_tiles):
        for x in range(w_tiles):
            tile_url = f"https://pano.maps.yandex.net/{image_id}/{level}.{x}.{y}"
            tile_req = urllib.request.Request(tile_url, headers={'User-Agent': 'Mozilla/5.0'})
            try:
                with urllib.request.urlopen(tile_req, timeout=5) as t_resp:
                    tile = Image.open(io.BytesIO(t_resp.read()))
                    full_pano.paste(tile, (x * 256, y * 256))
            except Exception:
                pass

    pano_arr = np.array(full_pano.crop((0, 0, w, h)))

    # Расчет угла взгляда на дом
    d_lon = lon - cam_lon
    d_lat = lat - cam_lat
    bearing = (math.degrees(math.atan2(d_lon, d_lat)) + 360) % 360
    rel_heading = (bearing - origin_lon) % 360

    # Виртуальная камера: угол pitch=+5° (чуть вверх на фасад первого этажа)
    projected = project_pano_to_perspective(
        pano_arr,
        heading_deg=rel_heading,
        pitch_deg=5.0,
        origin_pitch=origin_lat,
        fov_deg=fov_deg,
        out_hw=out_size
    )

    return Image.fromarray(projected)

def batch_download_facades(addresses_coords, output_dir="data/facades"):
    """
    Массовая выгрузка снимков фасадов.
    """
    os.makedirs(output_dir, exist_ok=True)
    success = 0
    total = len(addresses_coords)

    print(f"Запуск выгрузки фасадов ({total} объектов)...")

    for i, (addr, (lat, lon)) in enumerate(addresses_coords.items(), start=1):
        safe_name = addr.replace(' ', '_').replace('.', '').replace('/', '_').replace(',', '')
        save_path = os.path.join(output_dir, f"{safe_name}.jpg")

        print(f"[{i}/{total}] {addr}...", end=" ")
        img = get_building_facade(lat, lon)
        if img:
            img.save(save_path, "JPEG", quality=92)
            print("OK ✓")
            success += 1
        else:
            print("ПРОПУСК ✗")

    print(f"\nГотово! Сохранено: {success}/{total} снимков в '{output_dir}'.")

if __name__ == "__main__":
    test_sample = {
        'ул. Академика Парина, 38': (56.785715, 60.504795),
        'пр-кт Академика Сахарова, 29': (56.789100, 60.512200),
    }
    batch_download_facades(test_sample)
