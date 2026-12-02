import openpyxl, json, sys

sys.stdout.reconfigure(encoding='utf-8')

wb = openpyxl.load_workbook('data/akadem_real_commercial_lots.xlsx')
ws = wb.active

with open('debug_decls.json', 'r', encoding='utf-8') as f:
    decls_list = { (item['decl'], item['pdf']): item for item in json.load(f) }

with open('extracted_addresses_41.json', 'r', encoding='utf-8') as f:
    ext_data = json.load(f)

# Group rows by (decl, pdf)
groups = {}
for r in range(2, ws.max_row + 1):
    decl = str(ws.cell(r, 2).value).strip() if ws.cell(r, 2).value else ''
    pdf = str(ws.cell(r, 3).value).strip() if ws.cell(r, 3).value else ''
    real_addr = str(ws.cell(r, 11).value).strip() if ws.cell(r, 11).value else ''
    lat = ws.cell(r, 12).value
    lon = ws.cell(r, 13).value
    
    key = (decl, pdf)
    if key not in groups:
        groups[key] = {
            'count': 0,
            'real_addr': real_addr,
            'lat': lat,
            'lon': lon
        }
    groups[key]['count'] += 1

wb_out = openpyxl.Workbook()
ws_out = wb_out.active
ws_out.title = "Сверка_Декларация_Адрес"

headers = [
    '№',
    'Декларация',
    'PDF_файл',
    'Лотов',
    'Реальный_адрес_2GIS',
    'ПЗУ_из_PDF',
    'Наименование_ЖК_из_PDF',
    'Ориентир_из_декларации',
    'Широта',
    'Долгота'
]
ws_out.append(headers)

rows_summary = []

for idx, ((decl, pdf), info) in enumerate(sorted(groups.items(), key=lambda x: (x[1]['real_addr'], x[0][0])), 1):
    base_info = decls_list.get((decl, pdf), {})
    ext_info = ext_data.get(pdf, ext_data.get(pdf + '.pdf', {}))
    
    pzus = ', '.join(ext_info.get('pzus', [])) if ext_info.get('pzus') else ''
    jk = base_info.get('jk', '').replace('\t', ' ').replace('\n', ' ')
    orig = base_info.get('addr_orig', '').replace('\t', ' ').replace('\n', ' ')
    
    ws_out.append([
        idx,
        decl,
        pdf,
        info['count'],
        info['real_addr'],
        pzus,
        jk,
        orig,
        info['lat'],
        info['lon']
    ])
    
    rows_summary.append({
        'idx': idx,
        'decl': decl,
        'pdf': pdf,
        'lots': info['count'],
        'addr': info['real_addr'],
        'pzu': pzus,
        'jk': jk[:40]
    })

# Format column widths
for col in ws_out.columns:
    max_len = max(len(str(cell.value or '')) for cell in col)
    col_letter = openpyxl.utils.get_column_letter(col[0].column)
    ws_out.column_dimensions[col_letter].width = min(40, max(max_len + 2, 10))

out_path = 'data/audit_declarations_to_addresses.xlsx'
wb_out.save(out_path)
print(f"Created audit table: {out_path} with {len(rows_summary)} declarations.")
