import openpyxl, shutil, json, sys

sys.stdout.reconfigure(encoding='utf-8')

src_file = 'data/akadem_real_commercial_lots.xlsx'
backup_file = 'data/akadem_real_commercial_lots_clean_user_before_geo.xlsx'
shutil.copyfile(src_file, backup_file)
print(f"Created safety backup: {backup_file}")

# Load coordinates
with open('data/confirmed_coords.json', 'r', encoding='utf-8') as f:
    coords_dict = json.load(f)

# Mapping of (decl, pdf_clean) -> real_address
confirmed_map = {
    ('66-001084', 'obj43837_pd66-001084.pdf'): 'ул. Академика Парина, 38',
    ('66-001057', 'obj43051_pd66-001057.pdf'): 'ул. Академика Парина, 40',
    ('66-001086', 'obj43863_pd66-001086.pdf'): 'ул. Академика Парина, 42',
    ('66-001074', 'obj43432_pd66-001074.pdf'): 'ул. Академика Парина, 43',
    ('66-001346', 'obj50512_pd66-001346.pdf'): 'ул. Академика Парина, 43/2',
    ('66-001255', 'obj47808_pd66-001255.pdf'): 'ул. Академика Парина, 44',
    ('66-001449', 'obj54358_pd66-001449.pdf'): 'ул. Академика Парина, 46',
    ('66-001506', 'obj57434_pd66-001506.pdf'): 'ул. Академика Парина, 33',
    ('66-001399', 'obj52307_pd66-001399.pdf'): 'ул. Вильгельма де Геннина, 59',
    ('66-001060', 'obj43069_pd66-001060.pdf'): 'пр-кт Академика Сахарова, 29',
    ('66-001059', 'obj43067_pd66-001059.pdf'): 'пр-кт Академика Сахарова, 31',
    ('66-001362', 'obj51111_pd66-001362.pdf'): 'пр-кт Академика Сахарова, 31б',
    ('66-001073', 'obj43429_pd66-001073.pdf'): 'пр-кт Академика Сахарова, 37',
    ('66-001064', 'obj43120_pd66-001064.pdf'): 'пр-кт Академика Сахарова, 39',
    ('66-001389', '956993.pdf'): 'пр-кт Академика Сахарова, 41',
    ('66-001391', 'obj52162_pd66-001391.pdf'): 'пр-кт Академика Сахарова, 51',
    ('66-001396', 'obj52293_pd66-001396.pdf'): 'пр-кт Академика Сахарова, 53',
    ('66-001397', 'obj52294_pd66-001397.pdf'): 'пр-кт Академика Сахарова, 57',
    ('66-000600', 'obj21776_pd66-000600.pdf'): 'пр-кт Академика Сахарова, 78',
    ('66-000374', 'obj19583_pd66-000374.pdf'): 'пр-кт Академика Сахарова, 81',
    ('66-000376', 'obj19585_pd66-000376.pdf'): 'пр-кт Академика Сахарова, 83',
    ('66-000753', '574221.pdf'): 'ул. Павла Шаманова, 5/2',
}

wb = openpyxl.load_workbook(src_file)
ws = wb.active

initial_rows = ws.max_row
initial_cols = ws.max_column
print(f"Original table: {initial_rows} rows, {initial_cols} cols")

# Setup new headers in row 1
col_addr = 11
col_lat = 12
col_lon = 13

ws.cell(row=1, column=col_addr, value='Реальный_адрес_2GIS')
ws.cell(row=1, column=col_lat, value='Широта')
ws.cell(row=1, column=col_lon, value='Долгота')

populated_count = 0
unmatched_count = 0
unmatched_decls = set()

for r in range(2, ws.max_row + 1):
    decl_val = str(ws.cell(row=r, column=2).value).strip() if ws.cell(row=r, column=2).value else ''
    pdf_val = str(ws.cell(row=r, column=3).value).strip() if ws.cell(row=r, column=3).value else ''
    
    # Normalize pdf extension if needed
    pdf_lookup = pdf_val if pdf_val.endswith('.pdf') else pdf_val + '.pdf'
    
    match_key = (decl_val, pdf_val)
    match_key_ext = (decl_val, pdf_lookup)
    
    real_addr = confirmed_map.get(match_key) or confirmed_map.get(match_key_ext)
    
    if real_addr:
        c = coords_dict.get(real_addr, {})
        ws.cell(row=r, column=col_addr, value=real_addr)
        ws.cell(row=r, column=col_lat, value=c.get('lat'))
        ws.cell(row=r, column=col_lon, value=c.get('lon'))
        populated_count += 1
    else:
        ws.cell(row=r, column=col_addr, value=None)
        ws.cell(row=r, column=col_lat, value=None)
        ws.cell(row=r, column=col_lon, value=None)
        unmatched_count += 1
        unmatched_decls.add((decl_val, pdf_val))

wb.save(src_file)
print(f"Successfully updated {src_file}!")
print(f"Final table: {ws.max_row} rows, {ws.max_column} cols")
print(f"Populated lots: {populated_count}")
print(f"Unmatched/blank lots: {unmatched_count}")
print(f"Unmatched declarations count: {len(unmatched_decls)}")

with open('data/unmatched_declarations_list.json', 'w', encoding='utf-8') as f:
    json.dump([{'decl': k[0], 'pdf': k[1]} for k in sorted(unmatched_decls)], f, ensure_ascii=False, indent=2)
