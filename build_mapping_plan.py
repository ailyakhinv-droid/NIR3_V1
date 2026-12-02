import json, sys

sys.stdout.reconfigure(encoding='utf-8')

with open('debug_decls.json', 'r', encoding='utf-8') as f:
    decls = json.load(f)

with open('extracted_addresses_41.json', 'r', encoding='utf-8') as f:
    ext_data = json.load(f)

print(f"Total declarations in table: {len(decls)}")

for item in decls:
    pdf = item['pdf']
    decl = item['decl']
    count = item['count']
    ext = ext_data.get(pdf, ext_data.get(pdf + '.pdf', {}))
    pzus = ext.get('pzus', [])
    house = ext.get('house', '')
    jk = item['jk'].replace('\n', ' ').replace('\t', ' ')
    addr_orig = item['addr_orig'].replace('\n', ' ').replace('\t', ' ')
    print(f"DECL: {decl} | PDF: {pdf} | Lots: {count}")
    print(f"   PZU: {pzus} | Extracted House: {house}")
    print(f"   JK: {jk[:80]}")
    print(f"   Orig: {addr_orig[:80]}")
    print("-" * 60)
