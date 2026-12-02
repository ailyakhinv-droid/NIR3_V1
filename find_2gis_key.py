import urllib.request, re, sys

sys.stdout.reconfigure(encoding='utf-8')

urls = [
    'https://2gis.ru/ekaterinburg',
    'https://2gis.ru/ekaterinburg/geo/60.504795,56.785715'
]

for url in urls:
    req = urllib.request.Request(url, headers={
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
    })
    try:
        print(f"Fetching {url}...")
        with urllib.request.urlopen(req, timeout=8) as res:
            html = res.read().decode('utf-8', errors='ignore')
            print(f"Success! Length: {len(html)}")
            # Search for api keys
            keys = re.findall(r'(?:api_key|apiKey|key)[\"\'\:\= ]+([a-zA-Z0-9_\-]{8,40})', html)
            print(f"Potential keys: {set(keys)}")
            # Search for inside links or building ids
            inside = re.findall(r'/inside/(\d+)', html)
            print(f"Inside IDs found: {set(inside)}")
            # Search for scripts
            scripts = re.findall(r'src=[\"\'](https?://[^\"\']+\.js|/[^\"\']+\.js)', html)
            print(f"Scripts count: {len(scripts)}")
            with open('2gis_sample.html', 'w', encoding='utf-8') as f:
                f.write(html)
            break
    except Exception as e:
        print(f"Failed {url}: {e}")
