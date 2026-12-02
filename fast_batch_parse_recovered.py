import os
import re
import sys
import pandas as pd
from concurrent.futures import ProcessPoolExecutor, as_completed
from pypdf import PdfReader

def parse_single_pdf(filename, folder="data/declarations"):
    filepath = os.path.join(folder, filename)
    try:
        reader = PdfReader(filepath)
        total_pages = len(reader.pages)
        if total_pages == 0:
            return []

        # 1. Header info from first page
        p0 = reader.pages[0].extract_text().replace('\u200b', '')
        
        # Declaration number
        decl_m = re.search(r'№\s*(\d{2}-\d{6})', p0)
        decl_num = decl_m.group(1) if decl_m else ""
        if not decl_num:
            fn_m = re.search(r'pd(\d{2}-\d{6})', filename)
            decl_num = fn_m.group(1) if fn_m else ""

        # Object ID
        obj_m = re.search(r'obj(\d+)', filename)
        obj_id = obj_m.group(1) if obj_m else filename.replace('.pdf', '')

        # Building info / complex
        bld_title = ""
        for line in p0.split('\n')[1:8]:
            l = line.strip()
            if len(l) > 15 and not l.startswith("01") and not l.startswith("Дата"):
                bld_title = l
                break

        # Search for address in first 10 pages
        address = ""
        for p in range(min(12, total_pages)):
            t = reader.pages[p].extract_text().replace('\u200b', '')
            for l in t.split('\n'):
                if any(k in l.lower() for k in ['сахарова', 'парина', 'геннина', 'рябинина', 'краснолесья', 'шаманова', 'мехренцева', 'чкалова', 'академический']):
                    address = l.strip()
                    break
            if address:
                break

        # 2. Extract commercial lots
        lots = []
        seen = set()

        for p_idx in range(total_pages):
            raw = reader.pages[p_idx].extract_text()
            if not raw:
                continue
            text = raw.replace('\u200b', '').replace('\xa0', ' ')

            # Check page relevance
            text_lower = text.lower()
            if not ('нежилое' in text_lower or 'офис' in text_lower or 'магазин' in text_lower or 'коммерческ' in text_lower):
                continue

            lines = [l.strip() for l in text.split('\n') if l.strip()]
            for i, l in enumerate(lines):
                # Header check
                if re.search(r'Нежилое\s*помещение|Офис\s*№?\s*\d+|Магазин\s*№?\s*\d+|Торгов', l, re.IGNORECASE):
                    lot_no = l
                    if i > 0 and (re.match(r'^\d+$', lines[i-1]) or 'помещ' in lines[i-1].lower()):
                        lot_no = f"Помещение № {lines[i-1]}"
                    elif re.search(r'Офис\s*№?\s*\d+', l, re.IGNORECASE):
                        m_of = re.search(r'Офис\s*№?\s*(\d+)', l, re.IGNORECASE)
                        lot_no = f"Офис № {m_of.group(1)}" if m_of else l

                    # Lookahead
                    window = lines[i:min(i+15, len(lines))]
                    floor = None
                    area = None

                    nums = []
                    for w in window:
                        m_fl = re.match(r'^(\d{1,4}[\.,]\d{1,2})$', w)
                        if m_fl:
                            nums.append(float(m_fl.group(1).replace(',', '.')))
                        elif w in ['1', '2', '3', '-1', 'первый', 'второй', 'цоколь']:
                            if floor is None:
                                floor = 1 if w in ['1', 'первый'] else (2 if w in ['2', 'второй'] else w)

                    candidates = [n for n in nums if 15.0 <= n <= 3000.0]
                    if candidates:
                        area = candidates[0]

                    # Only 1st floor commercial retail
                    if area and (floor == 1 or floor is None):
                        key = (lot_no, area)
                        if key not in seen:
                            seen.add(key)
                            lots.append({
                                'ID_Объекта': obj_id,
                                'Декларация': decl_num,
                                'Файл_PDF': filename,
                                'Строение_ЖК': bld_title,
                                'Адрес_ориентир': address,
                                'Условный_номер_лота': lot_no,
                                'Этаж': 1,
                                'Проектная_площадь_м2': area,
                                'Стр_в_PDF': p_idx + 1
                            })
        return lots
    except Exception as e:
        return []

def run_fast_batch():
    folder = "data/declarations"
    files = sorted([f for f in os.listdir(folder) if f.lower().endswith('.pdf')])
    print(f"Запуск параллельного разбора {len(files)} деклараций...")

    all_results = []
    # Use max workers based on CPU
    workers = min(os.cpu_count() or 4, 8)
    print(f"Используем ядер процессора: {workers}")

    with ProcessPoolExecutor(max_workers=workers) as executor:
        future_to_file = {executor.submit(parse_single_pdf, f, folder): f for f in files}
        count = 0
        for future in as_completed(future_to_file):
            count += 1
            f = future_to_file[future]
            res = future.result()
            all_results.extend(res)
            print(f"[{count}/{len(files)}] {f} -> {len(res)} лотов", flush=True)

    print(f"\nРазбор завершен! Всего найдено коммерческих лотов: {len(all_results)}")
    if not all_results:
        return pd.DataFrame()

    df = pd.DataFrame(all_results)
    # Deduplicate
    df = df.drop_duplicates(subset=['ID_Объекта', 'Условный_номер_лота', 'Проектная_площадь_м2'])

    # Classify by size
    def classify_lot(s):
        if s < 50.0:
            return 'S (<50 м2)'
        elif s < 100.0:
            return 'M (50-100 м2)'
        elif s < 250.0:
            return 'L (100-250 м2)'
        else:
            return 'XL (>250 м2)'

    def suggest_tenant(s):
        if s >= 250.0:
            return 'Супермаркет'
        elif 110.0 <= s < 250.0:
            return 'Ресторан / Медцентр / Фитнес'
        elif 60.0 <= s < 110.0:
            return 'Пекарня / Аптека / Алкомаркет'
        elif 35.0 <= s < 60.0:
            return 'ПВЗ (Ozon/WB) / Салон красоты'
        else:
            return 'Кофейня to-go / Бытовые услуги / Цветы'

    df['Категория_площади'] = df['Проектная_площадь_м2'].apply(classify_lot)
    df['Рекомендуемый_бизнес_BIM'] = df['Проектная_площадь_м2'].apply(suggest_tenant)

    # Save to CSV and Excel
    out_csv = "data/akadem_real_commercial_lots.csv"
    out_xlsx = "data/akadem_real_commercial_lots.xlsx"
    df.to_csv(out_csv, index=False, encoding="utf-8-sig")
    df.to_excel(out_xlsx, index=False)

    print(f"\n=======================================================")
    print(f"ИТОГОВЫЙ ДАТАСЕТ РЕАЛЬНЫХ ОБЪЕКТОВ АКАДЕМИЧЕСКОГО:")
    print(f"Всего коммерческих лотов 1-го этажа: {len(df)}")
    print(f"Всего жилых комплексов/домов: {df['ID_Объекта'].nunique()}")
    print(f"Сохранено в CSV:   {out_csv}")
    print(f"Сохранено в Excel: {out_xlsx}")
    print(f"=======================================================")
    return df

if __name__ == '__main__':
    run_fast_batch()
