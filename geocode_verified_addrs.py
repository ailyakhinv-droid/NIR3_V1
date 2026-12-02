import subprocess, json, time, sys, urllib.parse

sys.stdout.reconfigure(encoding='utf-8')

missing_addrs = [
    'ул. Академика Ландау, 32',
    'ул. Академика Ландау, 33',
    'ул. Академика Ландау, 34',
    'ул. Академика Ландау, 35',
    'ул. Академика Ландау, 36',
    'ул. Академика Ландау, 37',
    'ул. Академика Ландау, 38',
    'ул. Академика Ландау, 39',
    'ул. Академика Ландау, 41',
    'ул. Академика Ландау, 45',
    'ул. Академика Ландау, 47',
    'ул. Академика Ландау, 47/3',
    'ул. Академика Ландау, 49',
    'ул. Академика Ландау, 51',
    'ул. Академика Ландау, 53',
    'ул. Академика Ландау, 53/3',
    'ул. Академика Ландау, д. 14/2',
    'ул. Академика Парина, 31',
    'ул. Академика Парина, 35',
    'ул. Академика Парина, 35/2',
    'ул. Павла Шаманова, 5/5'
]

def clean_query(addr):
    q = addr.replace('пр-т ', 'проспект ').replace('пр-кт ', 'проспект ')
    q = q.replace('ул. ', 'улица ')
    q = q.replace('д. ', '')
    return f"Екатеринбург {q}"

results = {}

for addr in missing_addrs:
    q_str = clean_query(addr)
    encoded = urllib.parse.quote(q_str)
    
    # 1. Nominatim
    url = f"https://nominatim.openstreetmap.org/search?q={encoded}&format=json&limit=1"
    cmd = ['curl.exe', '-s', url, '-H', 'User-Agent: NIR-Geocoding-Akadem/1.0']
    res = subprocess.run(cmd, capture_output=True, text=True)
    try:
        data = json.loads(res.stdout)
        if data and len(data) > 0:
            lat = round(float(data[0]['lat']), 6)
            lon = round(float(data[0]['lon']), 6)
            display = data[0].get('display_name', '')
            results[addr] = {'lat': lat, 'lon': lon, 'source': 'nominatim', 'display': display}
            print(f"OK (nominatim): {addr} -> ({lat}, {lon})", flush=True)
            time.sleep(1.1)
            continue
    except Exception:
        pass
    
    # 2. Photon
    url_p = f"https://photon.komoot.io/api/?q={encoded}&limit=1"
    cmd_p = ['curl.exe', '-s', url_p, '-H', 'User-Agent: NIR-Geocoding-Akadem/1.0']
    res_p = subprocess.run(cmd_p, capture_output=True, text=True)
    try:
        data_p = json.loads(res_p.stdout)
        features = data_p.get('features', [])
        if features:
            geom = features[0]['geometry']['coordinates']
            lon = round(float(geom[0]), 6)
            lat = round(float(geom[1]), 6)
            props = features[0].get('properties', {})
            display = f"{props.get('street', '')} {props.get('housenumber', '')}"
            results[addr] = {'lat': lat, 'lon': lon, 'source': 'photon', 'display': display}
            print(f"OK (photon): {addr} -> ({lat}, {lon})", flush=True)
            time.sleep(1.1)
            continue
    except Exception:
        pass
        
    print(f"NOT FOUND: {addr} ({q_str})", flush=True)
    time.sleep(1.1)

with open('data/verified_new_coords.json', 'w', encoding='utf-8') as f:
    json.dump(results, f, ensure_ascii=False, indent=2)

print(f"Geocoded: {len(results)}/{len(missing_addrs)}", flush=True)
