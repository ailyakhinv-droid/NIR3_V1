import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
import urllib.parse
import sys

sys.stdout.reconfigure(encoding='utf-8')

src_file = 'data/akadem_real_commercial_lots.xlsx'
out_file = 'data/akadem_2gis_links_collector.xlsx'

wb_src = openpyxl.load_workbook(src_file)
ws_src = wb_src.active

# Group unique addresses
blds = {}
for r in range(2, ws_src.max_row + 1):
    addr = str(ws_src.cell(r, 11).value).strip() if ws_src.cell(r, 11).value else ''
    lat = ws_src.cell(r, 12).value
    lon = ws_src.cell(r, 13).value
    
    if not addr:
        continue
        
    key = (addr, lat, lon)
    if key not in blds:
        blds[key] = {
            'count': 0,
            'addr': addr,
            'lat': lat,
            'lon': lon
        }
    blds[key]['count'] += 1

# Create new workbook
wb_new = openpyxl.Workbook()
ws_new = wb_new.active
ws_new.title = "2GIS_Ссылки_по_домам"

headers = [
    '№',
    'Реальный_адрес_2GIS',
    'Ссылка_2GIS_inside',
    'Количество_лотов',
    'Широта',
    'Долгота',
    'Открыть_в_2GIS_для_копирования'
]

# Styles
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

fill_input = PatternFill(start_color='FEF08A', end_color='FEF08A', fill_type='solid') # yellow highlight for input col
fill_ready = PatternFill(start_color='DCFCE7', end_color='DCFCE7', fill_type='solid') # soft green

ws_new.row_dimensions[1].height = 26

for col_idx, h in enumerate(headers, 1):
    cell = ws_new.cell(1, col_idx, h)
    cell.font = font_header
    cell.fill = fill_header
    cell.alignment = align_center
    cell.border = border_thin

known_inside_parina_38 = "https://2gis.ru/ekaterinburg/inside/70030076167612521?m=60.495828%2C56.78572%2F15.39"

row_num = 2
for idx, ((addr, lat, lon), info) in enumerate(sorted(blds.items(), key=lambda x: x[0][0]), 1):
    ws_new.row_dimensions[row_num].height = 22
    
    # 1. №
    c1 = ws_new.cell(row_num, 1, idx)
    c1.alignment = align_center
    c1.font = font_regular
    c1.border = border_thin
    
    # 2. Реальный адрес
    c2 = ws_new.cell(row_num, 2, addr)
    c2.alignment = align_left
    c2.font = font_bold
    c2.border = border_thin
    
    # 3. Ссылка 2GIS inside (куда пользователь вставит ссылку)
    is_parina_38 = ('Парина' in addr and '38' in addr)
    c3 = ws_new.cell(row_num, 3, known_inside_parina_38 if is_parina_38 else None)
    c3.alignment = align_left
    c3.font = font_regular
    c3.border = border_thin
    c3.fill = fill_ready if is_parina_38 else fill_input
    
    # 4. Количество лотов
    c4 = ws_new.cell(row_num, 4, info['count'])
    c4.alignment = align_center
    c4.font = font_regular
    c4.border = border_thin
    
    # 5. Широта
    c5 = ws_new.cell(row_num, 5, lat)
    c5.alignment = align_center
    c5.font = font_regular
    c5.border = border_thin
    
    # 6. Долгота
    c6 = ws_new.cell(row_num, 6, lon)
    c6.alignment = align_center
    c6.font = font_regular
    c6.border = border_thin
    
    # 7. Ссылка-помощник (открывает дом в 2GIS по клику)
    geo_url = f"https://2gis.ru/ekaterinburg/geo/{lon}%2C{lat}"
    c7 = ws_new.cell(row_num, 7, "Перейти к дому в 2GIS ↗")
    c7.hyperlink = geo_url
    c7.font = font_link
    c7.alignment = align_center
    c7.border = border_thin
    
    row_num += 1

# Auto-adjust column widths
ws_new.column_dimensions['A'].width = 6
ws_new.column_dimensions['B'].width = 38
ws_new.column_dimensions['C'].width = 85
ws_new.column_dimensions['D'].width = 18
ws_new.column_dimensions['E'].width = 14
ws_new.column_dimensions['F'].width = 14
ws_new.column_dimensions['G'].width = 32

wb_new.save(out_file)
print(f"Created collector table: {out_file} with {len(blds)} unique buildings.")
