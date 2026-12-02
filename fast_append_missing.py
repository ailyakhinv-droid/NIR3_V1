import os, re, sys, glob
import openpyxl
from concurrent.futures import ProcessPoolExecutor, as_completed
from pypdf import PdfReader

def parse_pdf_worker(item):
    fpath, fname, decl = item
    try:
        reader = PdfReader(fpath)
        total_pages = len(reader.pages)
        if total_pages == 0:
            return decl, []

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

        # Address in first 12 pages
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

        # Check section 15.3 across all pages
        lots = []
        seen = set()

        for p_idx in range(total_pages):
            raw = reader.pages[p_idx].extract_text()
            if not raw:
                continue
            text = re.sub(r'[\u200b\xa0]+', ' ', raw)

            if not ('нежилое' in text.lower() or 'офис' in text.lower() or 'магазин' in text.lower() or 'коммерческ' in text.lower()):
                continue

            # Pattern A: modern format
            matches_a = list(re.finditer(r'(Офис\s*\d+(?:\.\d+)?|Помещение\s*№?\s*\d+(?:\.\d+)?|Магазин\s*№?\s*\d+(?:\.\d+)?)[\s\n]+(Нежилое[\s\S]*?)(?=(?:Офис\s*\d+|Помещение\s*№?\s*\d+|Магазин\s*№?\s*\d+|К\d+\.\d+|1\s+Машино|\Z))', text))
            if matches_a:
                for ma in matches_a:
                    title = ma.group(1).strip()
                    body = ma.group(2).strip()
                    m_f = re.search(r'использования[\s\n]+(\d+|Подвал|-?\d+)[\s\n]+(\S+)[\s\n]+(\d+[\.,]\d+)', body)
                    if m_f:
                        fl_str = m_f.group(1)
                        if fl_str == '1':
                            ar = float(m_f.group(3).replace(',', '.'))
                            # ceiling height
                            ceil = None
                            lines_b = [lb.strip() for lb in body.split('\n') if lb.strip()]
                            for lb in lines_b[:6]:
                                for token in lb.split():
                                    try:
                                        val = float(token.replace(',', '.'))
                                        if 2.4 <= val <= 8.0:
                                            ceil = val
                                    except:
                                        pass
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
                # Pattern B: table rows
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
                            elif w in ['1', '2', '3', '-1', 'Подвал', 'цокольный']:
                                if floor is None:
                                    floor = 1 if w in ['1', 'цокольный'] else (2 if w in ['2'] else w)

                        candidates = [n for n in nums if 15.0 <= n <= 3000.0]
                        if candidates:
                            area = candidates[0]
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
        return decl, lots
    except Exception as e:
        return decl, []

def main():
    # 1. Existing declarations in XLSX
    wb = openpyxl.load_workbook('data/akadem_real_commercial_lots.xlsx')
    ws = wb.active

    existing_decls = set()
    for r in range(2, ws.max_row + 1):
        decl = ws.cell(row=r, column=2).value
        if decl:
            existing_decls.add(str(decl).strip())

    print(f"Существующих деклараций в файле: {len(existing_decls)}")

    # 2. Files to check (one representative file per missing declaration)
    files = sorted(glob.glob('data/declarations/*.pdf'))
    missing_items = {}
    for f in files:
        fname = os.path.basename(f)
        m = re.search(r'pd(66-\d{6})', fname)
        if m:
            decl = m.group(1)
            if decl not in existing_decls:
                if decl not in missing_items:
                    missing_items[decl] = (f, fname, decl)

    items = list(missing_items.values())
    print(f"Деклараций для проверки: {len(items)}")

    # 3. Parallel parsing with 8 workers
    all_new_lots = []
    found_by_decl = {}

    with ProcessPoolExecutor(max_workers=8) as executor:
        futures = {executor.submit(parse_pdf_worker, it): it for it in items}
        for future in as_completed(futures):
            decl, lots = future.result()
            it = futures[future]
            print(f"[{decl}] {it[1]}: найдено {len(lots)} коммерческих помещений 1-го этажа", flush=True)
            if lots:
                found_by_decl[decl] = lots
                all_new_lots.extend(lots)

    print(f"\nИТОГО НАЙДЕНО НОВЫХ ПОМЕЩЕНИЙ: {len(all_new_lots)} по {len(found_by_decl)} декларациям")

    if all_new_lots:
        # Append to Excel without deleting or breaking anything
        max_row = ws.max_row
        print(f"Текущая последняя строка Excel: {max_row}")

        for lot in all_new_lots:
            max_row += 1
            ws.cell(row=max_row, column=1, value=lot['ID_Объекта'])
            ws.cell(row=max_row, column=2, value=lot['Декларация'])
            ws.cell(row=max_row, column=3, value=lot['Файл_PDF'])
            ws.cell(row=max_row, column=4, value=lot['Строение_ЖК'])
            ws.cell(row=max_row, column=5, value=lot['Адрес_ориентир'])
            ws.cell(row=max_row, column=6, value=lot['Условный_номер_лота'])
            ws.cell(row=max_row, column=7, value=lot['Этаж'])
            ws.cell(row=max_row, column=8, value=lot['Проектная_площадь_м2'])
            ws.cell(row=max_row, column=9, value=lot['Стр_в_PDF'])
            ws.cell(row=max_row, column=10, value=lot['Высота потолка'])

        wb.save('data/akadem_real_commercial_lots.xlsx')
        print(f"Успешно сохранено в data/akadem_real_commercial_lots.xlsx! Новая последняя строка: {ws.max_row}")

if __name__ == '__main__':
    main()
