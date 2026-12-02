import openpyxl, json, shutil, sys

sys.stdout.reconfigure(encoding='utf-8')

src_file = 'data/akadem_real_commercial_lots.xlsx'
backup_file = 'data/akadem_real_commercial_lots_backup_before_new_coords.xlsx'
shutil.copyfile(src_file, backup_file)
print(f"Created backup: {backup_file}")

with open('data/new_addrs_coords.json', 'r', encoding='utf-8') as f:
    new_coords = json.load(f)

wb = openpyxl.load_workbook(src_file)
ws = wb.active

initial_rows = ws.max_row
initial_cols = ws.max_column
print(f"Rows: {initial_rows}, Cols: {initial_cols}")

updated_rows = 0
unmatched_rows = 0

for r in range(2, ws.max_row + 1):
    addr = str(ws.cell(row=r, column=11).value).strip() if ws.cell(row=r, column=11).value else ''
    lat = ws.cell(row=r, column=12).value
    lon = ws.cell(row=r, column=13).value
    
    if addr and (lat is None or lon is None or str(lat).strip() == ''):
        # Lookup in new_coords
        if addr in new_coords:
            c = new_coords[addr]
            ws.cell(row=r, column=12, value=c['lat'])
            ws.cell(row=r, column=13, value=c['lon'])
            updated_rows += 1
        else:
            print(f"Row {r}: Address '{addr}' not found in new_coords!", flush=True)
            unmatched_rows += 1

wb.save(src_file)
print(f"Successfully saved {src_file}")
print(f"Updated rows with coordinates: {updated_rows}")
print(f"Unmatched rows: {unmatched_rows}")

# Verify final table completeness
total_valid = 0
for r in range(2, ws.max_row + 1):
    lat = ws.cell(row=r, column=12).value
    lon = ws.cell(row=r, column=13).value
    if lat is not None and lon is not None:
        total_valid += 1

print(f"Total lots with coordinates in table: {total_valid} / {ws.max_row - 1}")
