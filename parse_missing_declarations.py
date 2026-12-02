import os, re, sys, glob
import openpyxl
from pypdf import PdfReader

# 1. Existing declarations in XLSX
wb = openpyxl.load_workbook('data/akadem_real_commercial_lots.xlsx')
ws = wb.active

existing_decls = set()
for r in range(2, ws.max_row + 1):
    decl = ws.cell(row=r, column=2).value
    if decl:
        existing_decls.add(str(decl).strip())

print(f"Existing declarations in XLSX: {len(existing_decls)}")

# 2. Map files to declarations
files = sorted(glob.glob('data/declarations/*.pdf'))
missing_files = []
for f in files:
    fname = os.path.basename(f)
    m = re.search(r'pd(66-\d{6})', fname)
    if m:
        decl = m.group(1)
        if decl not in existing_decls:
            missing_files.append((f, fname, decl))

print(f"Files to check (not in XLSX): {len(missing_files)}")

# 3. For each missing declaration, parse 1st floor commercial premises
# We will inspect each file
results_by_decl = {}

for fpath, fname, decl in missing_files:
    if decl in results_by_decl and len(results_by_decl[decl]) > 0:
        continue # Already found lots for this declaration
    
    try:
        reader = PdfReader(fpath)
        total_pages = len(reader.pages)
        
        # Extract metadata
        p0 = reader.pages[0].extract_text() or ''
        clean_p0 = re.sub(r'[\u200b\xa0]+', ' ', p0)
        
        # Object ID
        obj_m = re.search(r'obj(\d+)', fname)
        obj_id = obj_m.group(1) if obj_m else fname.replace('.pdf', '')
        
        # Complex title
        bld_title = ""
        for line in clean_p0.split('\n')[1:8]:
            l = line.strip()
            if len(l) > 15 and not l.startswith("01") and not l.startswith("Дата") and not l.startswith("№"):
                bld_title = l
                break
                
        # Address
        address = ""
        for p in range(min(12, total_pages)):
            t = reader.pages[p].extract_text() or ''
            clean_t = re.sub(r'[\u200b\xa0]+', ' ', t)
            for l in clean_t.split('\n'):
                if any(k in l.lower() for k in ['сахарова', 'парина', 'геннина', 'рябинина', 'краснолесья', 'шаманова', 'мехренцева', 'чкалова', 'академический']):
                    address = l.strip()
                    break
            if address:
                break
                
        # Scan pages for commercial lots
        lots = []
        seen = set()
        
        for p_idx in range(total_pages):
            raw = reader.pages[p_idx].extract_text()
            if not raw:
                continue
            text = re.sub(r'[\u200b\xa0]+', ' ', raw)
            
            # Check relevance
            if not ('нежилое' in text.lower() or 'офис' in text.lower() or 'магазин' in text.lower() or 'коммерческ' in text.lower()):
                continue
                
            # Pattern A: modern format
            # e.g.: Офис 1 \n Нежилое помещение для коммерческого использования \n 1 2 191.29 Тамбур 7.84 5.40
            matches_a = list(re.finditer(r'(Офис\s*\d+(?:\.\d+)?|Помещение\s*№?\s*\d+(?:\.\d+)?|Магазин\s*№?\s*\d+(?:\.\d+)?)[\s\n]+(Нежилое[\s\S]*?)(?=(?:Офис\s*\d+|Помещение\s*№?\s*\d+|Магазин\s*№?\s*\d+|К\d+\.\d+|1\s+Машино|\Z))', text))
            if matches_a:
                for ma in matches_a:
                    title = ma.group(1).strip()
                    body = ma.group(2).strip()
                    # floor and area
                    m_f = re.search(r'использования[\s\n]+(\d+|Подвал|-?\d+)[\s\n]+(\S+)[\s\n]+(\d+[\.,]\d+)', body)
                    if m_f:
                        fl_str = m_f.group(1)
                        if fl_str == '1':
                            fl = 1
                            ar = float(m_f.group(3).replace(',', '.'))
                            # ceiling height: look for ceiling height in body
                            # in header: "Высота потолков (м)"
                            m_h = re.search(r'(?:Тамбур|Офис|Магазин|Помещение|КУИ|С/у)[^\n]*\s+(\d+[\.,]\d{1,2})\s*$', body.split('\n')[4] if len(body.split('\n')) > 4 else '')
                            ceil = None
                            # also scan numbers between 2.4 and 7.0
                            nums_in_line = []
                            lines_b = [lb.strip() for lb in body.split('\n') if lb.strip()]
                            for lb in lines_b[:6]:
                                for token in lb.split():
                                    try:
                                        val = float(token.replace(',', '.'))
                                        if 2.4 <= val <= 8.0:
                                            nums_in_line.append(val)
                                    except:
                                        pass
                            if nums_in_line:
                                ceil = nums_in_line[-1] # typically height is at end of first row
                                
                            key = (title, ar)
                            if key not in seen:
                                seen.add(key)
                                lots.append({
                                    'ID_Объекта': obj_id,
                                    'Декларация': decl,
                                    'Файл_PDF': fname,
                                    'Строение_ЖК': bld_title,
                                    'Адрес_ориентир': address,
                                    'Условный_номер_лота': title,
                                    'Этаж': 1,
                                    'Проектная_площадь_м2': ar,
                                    'Стр_в_PDF': p_idx + 1,
                                    'Высота потолка': ceil
                                })
            else:
                # Pattern B: lines format (like in fast_batch_parse)
                lines = [l.strip() for l in text.split('\n') if l.strip()]
                for i, l in enumerate(lines):
                    if re.search(r'Нежилое\s*помещение|Офис\s*№?\s*\d+|Магазин\s*№?\s*\d+|Торгов', l, re.IGNORECASE):
                        lot_no = l
                        if i > 0 and (re.match(r'^\d+$', lines[i-1]) or 'помещ' in lines[i-1].lower()):
                            lot_no = f"Помещение № {lines[i-1]}"
                        elif re.search(r'Офис\s*№?\s*\d+', l, re.IGNORECASE):
                            m_of = re.search(r'Офис\s*№?\s*(\d+)', l, re.IGNORECASE)
                            lot_no = f"Офис № {m_of.group(1)}" if m_of else l
                            
                        window = lines[i:min(i+15, len(lines))]
                        floor = None
                        area = None
                        ceil = None
                        
                        nums = []
                        for w in window:
                            m_fl = re.match(r'^(\d{1,4}[\.,]\d{1,2})$', w)
                            if m_fl:
                                nums.append(float(m_fl.group(1).replace(',', '.')))
                            elif w in ['1', '2', '3', '-1', 'Подвал', 'цокольный', 'подземный']:
                                if floor is None:
                                    floor = 1 if w in ['1', 'цокольный'] else (2 if w in ['2'] else w)
                        
                        candidates = [n for n in nums if 15.0 <= n <= 3000.0]
                        if candidates:
                            area = candidates[0]
                        # check possible ceiling heights in window
                        height_cand = [n for n in nums if 2.4 <= n <= 8.0 and n != area]
                        if height_cand:
                            ceil = height_cand[0]
                            
                        if area and (floor == 1 or floor is None):
                            key = (lot_no, area)
                            if key not in seen:
                                seen.add(key)
                                lots.append({
                                    'ID_Объекта': obj_id,
                                    'Декларация': decl,
                                    'Файл_PDF': fname,
                                    'Строение_ЖК': bld_title,
                                    'Адрес_ориентир': address,
                                    'Условный_номер_лота': lot_no,
                                    'Этаж': 1,
                                    'Проектная_площадь_м2': area,
                                    'Стр_в_PDF': p_idx + 1,
                                    'Высота потолка': ceil
                                })
        results_by_decl.setdefault(decl, []).extend(lots)
    except Exception as e:
        print(f"Error reading {fname}: {e}")

print("\n--- RESULTS BY DECLARATION ---")
for dec, lots in sorted(results_by_decl.items()):
    print(f"Declaration {dec}: {len(lots)} lots found")
    for lt in lots:
        print(f"   {lt['Условный_номер_лота']} | Площадь: {lt['Проектная_площадь_м2']} м2 | Высота: {lt['Высота потолка']} | Файл: {lt['Файл_PDF']} | Стр: {lt['Стр_в_PDF']}")
