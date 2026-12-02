import subprocess, json, time, sys, urllib.parse

sys.stdout.reconfigure(encoding='utf-8')

confirmed_addresses = {
    'ул. Академика Парина, 38': 'Екатеринбург Академика Парина 38',
    'ул. Академика Парина, 40': 'Екатеринбург Академика Парина 40',
    'ул. Академика Парина, 42': 'Екатеринбург Академика Парина 42',
    'ул. Академика Парина, 43': 'Екатеринбург Академика Парина 43',
    'ул. Академика Парина, 43/2': 'Екатеринбург Академика Парина 43/2',
    'ул. Академика Парина, 44': 'Екатеринбург Академика Парина 44',
    'ул. Академика Парина, 46': 'Екатеринбург Академика Парина 46',
    'ул. Академика Парина, 33': 'Екатеринбург Академика Парина 33',
    'ул. Вильгельма де Геннина, 59': 'Екатеринбург Вильгельма де Геннина 59',
    'пр-кт Академика Сахарова, 29': 'Екатеринбург Академика Сахарова 29',
    'пр-кт Академика Сахарова, 31': 'Екатеринбург Академика Сахарова 31',
    'пр-кт Академика Сахарова, 31б': 'Екатеринбург Академика Сахарова 31б',
    'пр-кт Академика Сахарова, 37': 'Екатеринбург Академика Сахарова 37',
    'пр-кт Академика Сахарова, 39': 'Екатеринбург Академика Сахарова 39',
    'пр-кт Академика Сахарова, 41': 'Екатеринбург Академика Сахарова 41',
    'пр-кт Академика Сахарова, 51': 'Екатеринбург Академика Сахарова 51',
    'пр-кт Академика Сахарова, 53': 'Екатеринбург Академика Сахарова 53',
    'пр-кт Академика Сахарова, 57': 'Екатеринбург Академика Сахарова 57',
    'пр-кт Академика Сахарова, 78': 'Екатеринбург Академика Сахарова 78',
    'пр-кт Академика Сахарова, 81': 'Екатеринбург Академика Сахарова 81',
    'пр-кт Академика Сахарова, 83': 'Екатеринбург Академика Сахарова 83',
    'ул. Павла Шаманова, 5/2': 'Екатеринбург Павла Шаманова 5/2',
}

coords = {
    'ул. Академика Парина, 38': (56.785715, 60.504795),
}

for standard_addr, query in confirmed_addresses.items():
    if standard_addr in coords:
        continue
    encoded_q = urllib.parse.quote(query)
    url = f"https://nominatim.openstreetmap.org/search?q={encoded_q}&format=json&limit=1"
    cmd = ['curl.exe', '-s', url, '-H', 'User-Agent: NIR-Geocoding-Akadem/1.0 (academic-research)']
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        data = json.loads(res.stdout)
        if data and len(data) > 0:
            lat = round(float(data[0]['lat']), 6)
            lon = round(float(data[0]['lon']), 6)
            coords[standard_addr] = (lat, lon)
            print(f"OK: {standard_addr} -> ({lat}, {lon})", flush=True)
        else:
            print(f"NOT FOUND: {standard_addr} (response: {res.stdout[:50]})", flush=True)
    except Exception as e:
        print(f"ERROR: {standard_addr} -> {e}", flush=True)
    time.sleep(1.2)

with open('data/confirmed_coords.json', 'w', encoding='utf-8') as f:
    json.dump({k: {'lat': v[0], 'lon': v[1]} for k, v in coords.items()}, f, ensure_ascii=False, indent=2)

print(f"Total geocoded: {len(coords)}/{len(confirmed_addresses)}", flush=True)
