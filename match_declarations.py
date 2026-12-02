import json, sys

sys.stdout.reconfigure(encoding='utf-8')

with open('extracted_addresses_41.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

for k, v in sorted(data.items(), key=lambda x: x[1]['decl']):
    jk_short = v.get('jk', '').replace('\n', ' ').replace('\t', ' ')[:70]
    pzus = v.get('pzus', [])
    cads = v.get('cads', [])
    street = v.get('street', '')
    house = v.get('house', '')
    print(f"Decl: {v.get('decl')} | PDF: {k}")
    print(f"  JK: {jk_short}")
    print(f"  PZU: {pzus} | Cads: {cads}")
    print(f"  Street: '{street}' | House: '{house}'")
    if 's9' in v and len(v['s9']) > 0:
        s9_clean = ' '.join(v['s9'].replace('\n', ' ').replace('\t', ' ').split())[:120]
        print(f"  S9: {s9_clean}")
    print("-" * 50)
