import openpyxl, json, sys

sys.stdout.reconfigure(encoding='utf-8')

wb = openpyxl.load_workbook('data/akadem_real_commercial_lots.xlsx')
ws = wb.active

unmatched = {}
for r in range(2, ws.max_row+1):
    addr = ws.cell(r, 11).value
    if not addr:
        decl = str(ws.cell(r, 2).value).strip()
        pdf = str(ws.cell(r, 3).value).strip()
        jk = str(ws.cell(r, 4).value).strip().replace('\t', ' ').replace('\n', ' ')
        addr_orig = str(ws.cell(r, 5).value).strip().replace('\t', ' ').replace('\n', ' ')
        key = (decl, pdf)
        if key not in unmatched:
            unmatched[key] = {'count': 0, 'jk': jk, 'addr_orig': addr_orig}
        unmatched[key]['count'] += 1

print(f"Total unmatched declarations: {len(unmatched)}")
for (d, p), v in sorted(unmatched.items()):
    print(f"* Декларация `{d}` ({p}, лотов: {v['count']}): ЖК: «{v['jk'][:45]}...» | Адрес в PDF: «{v['addr_orig'][:45]}...»")
