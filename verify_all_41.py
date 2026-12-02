import openpyxl, json, sys

sys.stdout.reconfigure(encoding='utf-8')

wb = openpyxl.load_workbook('data/akadem_real_commercial_lots.xlsx')
ws = wb.active

decls_info = {}
for r in range(2, ws.max_row + 1):
    decl = str(ws.cell(r, 2).value).strip()
    pdf = str(ws.cell(r, 3).value).strip()
    jk = str(ws.cell(r, 4).value).strip()
    addr_orig = str(ws.cell(r, 5).value).strip()
    key = (decl, pdf)
    if key not in decls_info:
        decls_info[key] = {'count': 0, 'jk': jk, 'addr_orig': addr_orig, 'rows': []}
    decls_info[key]['count'] += 1
    decls_info[key]['rows'].append(r)

with open('extracted_addresses_41.json', 'r', encoding='utf-8') as f:
    ext_data = json.load(f)

print(f"Total pairs: {len(decls_info)}")

for (decl, pdf), v in sorted(decls_info.items()):
    ext = ext_data.get(pdf, ext_data.get(pdf + '.pdf', {}))
    print(f"DECL: {decl} | PDF: {pdf} | Lots: {v['count']}")
    print(f"  Orig JK: {v['jk'][:60]}")
    print(f"  Orig Addr: {v['addr_orig'][:60]}")
    print(f"  Extracted PZU: {ext.get('pzus')}")
    print(f"  Extracted House/Street: '{ext.get('house')}' / '{ext.get('street')}'")
    print("=" * 60)
