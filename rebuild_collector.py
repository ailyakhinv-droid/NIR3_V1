import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
import json, sys

sys.stdout.reconfigure(encoding='utf-8')

# 1. Load all coordinates
all_coords = {}
with open('data/confirmed_coords.json', 'r', encoding='utf-8') as f:
    for k, v in json.load(f).items():
        all_coords[k] = (v['lat'], v['lon'])
with open('data/new_addrs_coords.json', 'r', encoding='utf-8') as f:
    for k, v in json.load(f).items():
        all_coords[k] = (v['lat'], v['lon'])
with open('data/verified_new_coords.json', 'r', encoding='utf-8') as f:
    for k, v in json.load(f).items():
        all_coords[k] = (v['lat'], v['lon'])

# 2. Read audit table with user's verified Column F
audit_wb = openpyxl.load_workbook('data/audit_declarations_to_addresses.xlsx')
audit_ws = audit_wb.active

# Map declaration/pdf -> verified address(es)
decl_to_real_addr = {}
bld_stats = {}

for r in range(2, audit_ws.max_row + 1):
    decl = str(audit_ws.cell(r, 2).value).strip()
    pdf = str(audit_ws.cell(r, 3).value).strip()
    lots = int(audit_ws.cell(r, 4).value or 0)
    real_f = str(audit_ws.cell(r, 6).value or '').strip()
    
    decl_to_real_addr[(decl, pdf)] = real_f
    
    # Split by semicolon if multiple addresses
    parts = [p.strip() for p in real_f.split(';') if p.strip()]
    if not parts:
        parts = [real_f]
        
    for p in parts:
        if p not in bld_stats:
            bld_stats[p] = {
                'addr': p,
                'lots': 0,
                'decls': set(),
                'pdfs': set()
            }
        bld_stats[p]['lots'] += lots // len(parts) if len(parts) > 1 else lots
        bld_stats[p]['decls'].add(decl)
        bld_stats[p]['pdfs'].add(pdf)

print(f"Total unique building addresses: {len(bld_stats)}")

# 3. Create updated akadem_2gis_links_collector.xlsx
wb_new = openpyxl.Workbook()
ws_new = wb_new.active
ws_new.title = "2GIS_Ссылки_по_домам"

headers = [
    '№',
    'Реальный_адрес_2GIS',
    'Ссылка_2GIS_inside',
    'Количество_лотов',
    'Декларации',
    'Широта',
    'Долгота',
    'Открыть_в_2GIS_для_копирования'
]

font_header = Font(name='Segoe UI', size=11, bold=True, color='FFFFFF')
fill_header = PatternFill(start_color='1E40AF', end_color='1E40AF', fill_type='solid')

font_bold = Font(name='Segoe UI', size=10, bold=True)
font_regular = Font(name='Segoe UI', size=10)
font_link = Font(name='Segoe UI', size=10, color='2563EB', underline='single')

align_center = Alignment(horizontal='center', vertical='center')
align_left = Alignment(horizontal='left', vertical='center')

border_thin = Border(
    left=Side(style='thin', color='CBD5E1'),
    right=Side(style='thin', color='CBD5E1'),
    top=Side(style='thin', color='CBD5E1'),
    bottom=Side(style='thin', color='CBD5E1')
)

fill_input = PatternFill(start_color='FEF08A', end_color='FEF08A', fill_type='solid') # yellow input
fill_ready = PatternFill(start_color='DCFCE7', end_color='DCFCE7', fill_type='solid') # green ready

ws_new.row_dimensions[1].height = 26

for col_idx, h in enumerate(headers, 1):
    cell = ws_new.cell(1, col_idx, h)
    cell.font = font_header
    cell.fill = fill_header
    cell.alignment = align_center
    cell.border = border_thin

row_num = 2
for idx, (addr, info) in enumerate(sorted(bld_stats.items(), key=lambda x: x[0]), 1):
    ws_new.row_dimensions[row_num].height = 22
    
    # Coords lookup
    c = all_coords.get(addr, (None, None))
    lat, lon = c[0], c[1]
    
    # 1. №
    c1 = ws_new.cell(row_num, 1, idx)
    c1.alignment = align_center
    c1.font = font_regular
    c1.border = border_thin
    
    # 2. Реальный адрес 2GIS
    c2 = ws_new.cell(row_num, 2, addr)
    c2.alignment = align_left
    c2.font = font_bold
    c2.border = border_thin
    
    # 3. Ссылка 2GIS inside (для ввода)
    c3 = ws_new.cell(row_num, 3, None)
    c3.alignment = align_left
    c3.font = font_regular
    c3.border = border_thin
    c3.fill = fill_input
    
    # 4. Количество лотов
    c4 = ws_new.cell(row_num, 4, info['lots'])
    c4.alignment = align_center
    c4.font = font_regular
    c4.border = border_thin
    
    # 5. Декларации
    c5 = ws_new.cell(row_num, 5, ', '.join(sorted(list(info['decls']))))
    c5.alignment = align_center
    c5.font = font_regular
    c5.border = border_thin
    
    # 6. Широта
    c6 = ws_new.cell(row_num, 6, lat)
    c6.alignment = align_center
    c6.font = font_regular
    c6.border = border_thin
    
    # 7. Долгота
    c7 = ws_new.cell(row_num, 7, lon)
    c7.alignment = align_center
    c7.font = font_regular
    c7.border = border_thin
    
    # 8. Кликабельная ссылка для быстрого перехода в 2GIS
    if lon and lat:
        geo_url = f"https://2gis.ru/ekaterinburg/geo/{lon}%2C{lat}"
        c8 = ws_new.cell(row_num, 8, "Открыть дом в 2GIS ↗")
        c8.hyperlink = geo_url
        c8.font = font_link
    else:
        # Search query fallback
        q_enc = addr.replace(' ', '%20')
        geo_url = f"https://2gis.ru/ekaterinburg/search/{q_enc}"
        c8 = ws_new.cell(row_num, 8, "Найти дом в 2GIS ↗")
        c8.hyperlink = geo_url
        c8.font = font_link
    c8.alignment = align_center
    c8.border = border_thin
    
    row_num += 1

# Widths
ws_new.column_dimensions['A'].width = 6
ws_new.column_dimensions['B'].width = 38
ws_new.column_dimensions['C'].width = 80
ws_new.column_dimensions['D'].width = 16
ws_new.column_dimensions['E'].width = 18
ws_new.column_dimensions['F'].width = 14
ws_new.column_dimensions['G'].width = 14
ws_new.column_dimensions['H'].width = 28

out_collector = 'data/akadem_2gis_links_collector.xlsx'
wb_new.save(out_collector)
print(f"Successfully saved {out_collector}!")

# 4. Also update akadem_real_commercial_lots.xlsx with verified Column F addresses
lots_wb = openpyxl.load_workbook('data/akadem_real_commercial_lots.xlsx')
lots_ws = lots_wb.active

updated_lots = 0
for r in range(2, lots_ws.max_row + 1):
    decl = str(lots_ws.cell(r, 2).value).strip() if lots_ws.cell(r, 2).value else ''
    pdf = str(lots_ws.cell(r, 3).value).strip() if lots_ws.cell(r, 3).value else ''
    
    verified_addr = decl_to_real_addr.get((decl, pdf))
    if verified_addr:
        lots_ws.cell(r, 11, value=verified_addr)
        
        # Primary address for coordinates
        first_addr = verified_addr.split(';')[0].strip()
        c = all_coords.get(first_addr, (None, None))
        if c[0] and c[1]:
            lots_ws.cell(r, 12, value=c[0])
            lots_ws.cell(r, 13, value=c[1])
        updated_lots += 1

lots_wb.save('data/akadem_real_commercial_lots.xlsx')
print(f"Updated {updated_lots} lots in data/akadem_real_commercial_lots.xlsx with verified Column F addresses!")

# Export updated CSV
with open('data/akadem_real_commercial_lots.csv', 'w', encoding='utf-8-sig', newline='') as f:
    import csv
    writer = csv.writer(f)
    for row in lots_ws.iter_rows(values_only=True):
        writer.writerow(row)
print("Synchronized data/akadem_real_commercial_lots.csv!")
