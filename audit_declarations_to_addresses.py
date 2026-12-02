import openpyxl, json, glob, os, re, sys
from pypdf import PdfReader

sys.stdout.reconfigure(encoding='utf-8')

wb = openpyxl.load_workbook('data/akadem_real_commercial_lots.xlsx')
ws = wb.active

# 1. Group rows by (Декларация, Файл_PDF)
groups = {}
for r in range(2, ws.max_row + 1):
    decl = str(ws.cell(r, 2).value).strip() if ws.cell(r, 2).value else ''
    pdf = str(ws.cell(r, 3).value).strip() if ws.cell(r, 3).value else ''
    jk = str(ws.cell(r, 4).value).strip() if ws.cell(r, 4).value else ''
    addr_orig = str(ws.cell(r, 5).value).strip() if ws.cell(r, 5).value else ''
    real_addr = str(ws.cell(r, 11).value).strip() if ws.cell(r, 11).value else ''
    lat = ws.cell(r, 12).value
    lon = ws.cell(r, 13).value
    
    key = (decl, pdf)
    if key not in groups:
        groups[key] = {
            'count': 0,
            'jk': jk.replace('\t', ' ').replace('\n', ' '),
            'addr_orig': addr_orig.replace('\t', ' ').replace('\n', ' '),
            'real_addr': real_addr,
            'lat': lat,
            'lon': lon
        }
    groups[key]['count'] += 1

all_pdfs = {os.path.basename(p): p for p in glob.glob('data/declarations/**/*.pdf', recursive=True)}

audit_rows = []
for (decl, pdf), info in sorted(groups.items(), key=lambda x: (x[1]['real_addr'], x[0][0])):
    pdf_clean = pdf if pdf.endswith('.pdf') else pdf + '.pdf'
    pdf_path = all_pdfs.get(pdf_clean)
    
    pzu = ''
    s9_text = ''
    if pdf_path:
        try:
            reader = PdfReader(pdf_path)
            # Sample first 20 pages
            text = ''
            for p in range(min(20, len(reader.pages))):
                text += reader.pages[p].extract_text() or ''
            clean = re.sub(r'[\u200b\xa0]+', ' ', text)
            
            # Find PZU
            m_pzu = re.findall(r'(?:№|номер|блок)\s*([0-9\.]+)\s*(?:по\s*ПЗУ|\(по\s*ПЗУ\))', clean, re.IGNORECASE)
            if m_pzu:
                pzu = ', '.join(sorted(list(set(m_pzu))))
            
            # Find 9.2 snippet
            m9 = re.search(r'9\.2\s+О местоположении[\s\S]*?(?=9\.3|10\s|$)', clean, re.IGNORECASE)
            if m9:
                s9_text = ' '.join(m9.group(0).split())[:120]
        except Exception as e:
            pzu = f'err: {e}'
            
    audit_rows.append({
        'decl': decl,
        'pdf': pdf,
        'lots': info['count'],
        'jk': info['jk'][:50],
        'pzu': pzu,
        'orig': info['addr_orig'][:50],
        'real_addr': info['real_addr'],
        'lat': info['lat'],
        'lon': info['lon']
    })

print(f"Total declaration groups: {len(audit_rows)}")

# Save to audit HTML and Excel for easy review
wb_out = openpyxl.Workbook()
ws_out = wb_out.active
ws_out.title = "Сверка_Декларация_Адрес"

headers = [
    '№',
    'Реальный_адрес_2GIS',
    'Декларация',
    'PDF_файл',
    'ПЗУ / Блок из PDF',
    'Наименование_ЖК_из_PDF',
    'Ориентир_из_декларации',
    'Лотов',
    'Широта',
    'Долгота'
]
ws_out.append(headers)

for i, r in enumerate(audit_rows, 1):
    ws_out.append([
        i,
        r['real_addr'],
        r['decl'],
        r['pdf'],
        r['pzu'],
        r['jk'],
        r['orig'],
        r['lots'],
        r['lat'],
        r['lon']
    ])

# Adjust widths
for col in ws_out.columns:
    max_len = max(len(str(cell.value or '')) for cell in col)
    col_letter = openpyxl.utils.get_column_letter(col[0].column)
    ws_out.column_dimensions[col_letter].width = min(40, max(max_len + 2, 10))

out_audit_xlsx = 'data/audit_declarations_to_addresses.xlsx'
wb_out.save(out_audit_xlsx)
print(f"Saved audit table: {out_audit_xlsx}")
