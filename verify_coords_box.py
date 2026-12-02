import json, sys

sys.stdout.reconfigure(encoding='utf-8')

with open('data/confirmed_coords.json', 'r', encoding='utf-8') as f:
    coords = json.load(f)

print(f"Total entries: {len(coords)}")
for addr, c in sorted(coords.items()):
    lat = c['lat']
    lon = c['lon']
    in_box = (56.765 <= lat <= 56.815) and (60.485 <= lon <= 60.550)
    flag = "VALID" if in_box else "OUT_OF_BOUNDS"
    print(f"{flag:14} | {addr:32} -> ({lat}, {lon})")
