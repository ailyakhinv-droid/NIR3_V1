import subprocess, json, time, sys, urllib.parse

sys.stdout.reconfigure(encoding='utf-8')

new_addrs = [
    'пр-т Академика Сахарова, д. 79',
    'пр-т Академика Сахарова, д. 81',
    'пр-т Академика Сахарова, строение 29/4',
    'ул. Академика Ландау, д. 14',
    'ул. Академика Ландау, д. 14/3',
    'ул. Академика Ландау, д. 16',
    'ул. Академика Ландау, д. 16/2',
    'ул. Академика Ландау, д. 16/3',
    'ул. Академика Парина, д. 13',
    'ул. Академика Парина, д. 13/2',
    'ул. Академика Парина, д. 13/3',
    'ул. Академика Парина, д. 14/2',
    'ул. Академика Сахарова, д. 29/2',
    'ул. Краснолесья, 52',
    'ул. Краснолесья, 54',
    'ул. Краснолесья, д. 54/2',
    'ул. Краснолесья, д. 96',
    'ул. Павла Шаманова, 5/1а',
]

def clean_query(addr):
    # Normalize address for search
    q = addr
    q = q.replace('пр-т ', 'проспект ').replace('пр-кт ', 'проспект ')
    q = q.replace('ул. ', 'улица ')
    q = q.replace('д. ', '').replace('строение ', '')
    return f"Екатеринбург {q}"

results = {}

for addr in new_addrs:
    q_str = clean_query(addr)
    encoded = urllib.parse.quote(q_str)
    
    # 1. Try Nominatim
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
            print(f"OK (nominatim): {addr} -> ({lat}, {lon}) | {display[:60]}", flush=True)
            time.sleep(1.2)
            continue
    except Exception as e:
        pass
    
    # 2. Try Photon Komoot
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
            print(f"OK (photon): {addr} -> ({lat}, {lon}) | {display}", flush=True)
            time.sleep(1.2)
            continue
    except Exception as e:
        pass
        
    print(f"NOT FOUND: {addr} (query: {q_str})", flush=True)
    time.sleep(1.2)

with open('data/new_addrs_coords.json', 'w', encoding='utf-8') as f:
    json.dump(results, f, ensure_ascii=False, indent=2)

print(f"Geocoded: {len(results)}/{len(new_addrs)}")
