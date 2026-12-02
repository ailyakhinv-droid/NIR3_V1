import urllib.request, urllib.parse, json, sys
sys.stdout.reconfigure(encoding='utf-8')

query = """
[out:json][timeout:35];
(
  way["building"]["addr:street"]["addr:housenumber"](56.760, 60.480, 56.820, 60.570);
  relation["building"]["addr:street"]["addr:housenumber"](56.760, 60.480, 56.820, 60.570);
);
out center tags;
"""

servers = [
    'https://overpass-api.de/api/interpreter',
    'https://lz4.overpass-api.de/api/interpreter',
    'https://overpass.kumi.systems/api/interpreter',
    'https://maps.mail.ru/osm/tools/overpass/api/interpreter'
]

data = None
for s in servers:
    try:
        print(f"Testing {s}...")
        req = urllib.request.Request(
            s,
            data=urllib.parse.urlencode({'data': query}).encode('utf-8'),
            headers={'User-Agent': 'NIR-Research/1.0'}
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode('utf-8'))
            print("Elements count:", len(data.get('elements', [])))
            with open('data/osm_akadem_buildings.json', 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            print("Successfully saved data/osm_akadem_buildings.json")
            break
    except Exception as e:
        print(f"Error {s}: {e}")

if not data:
    print("Could not fetch OSM buildings.")
