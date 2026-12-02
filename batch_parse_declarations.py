import os
import re
import sys
import pandas as pd
from pypdf import PdfReader

# Ensure UTF-8 console output
if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

def parse_all_declarations(folder="data/declarations"):
    pdf_files = sorted([f for f in os.listdir(folder) if f.lower().endswith('.pdf')])
    print(f"Всего PDF файлов обнаружено: {len(pdf_files)}")

    all_lots = []

    for file_idx, f in enumerate(pdf_files, 1):
        path = os.path.join(folder, f)
        print(f"[{file_idx}/{len(pdf_files)}] Обработка: {f}...", end="\r", flush=True)
        
        try:
            reader = PdfReader(path)
            num_pages = len(reader.pages)
            
            # Extract header info from first page
            p0 = reader.pages[0].extract_text()
            decl_num_m = re.search(r'№\s*(\d{2}-\d{6})', p0)
            decl_num = decl_num_m.group(1) if decl_num_m else ""
            if not decl_num:
                # try extracting from filename
                fn_m = re.search(r'pd(\d{2}-\d{6})', f)
                decl_num = fn_m.group(1) if fn_m else ""

            # Extract objId from filename
            obj_id_m = re.search(r'obj(\d+)', f)
            obj_id = obj_id_m.group(1) if obj_id_m else f.replace('.pdf', '')

            # Extract building commercial name / description
            building_title = ""
            lines_p0 = p0.split('\n')
            for l in lines_p0[1:6]:
                l_s = l.strip()
                if len(l_s) > 10 and not l_s.startswith("01") and not l_s.startswith("Дата"):
                    building_title = l_s
                    break

            # Search non-residential premises (Раздел 19 / 15)
            # Typically located in the last 40% of the document
            start_p = max(0, int(num_pages * 0.4))
            
            seen_lots_in_file = set()

            for p_idx in range(start_p, num_pages):
                page_text = reader.pages[p_idx].extract_text()
                
                # Fast check if page contains keywords
                if not ('нежилое' in page_text.lower() or 'офис' in page_text.lower() or 'магазин' in page_text.lower()):
                    continue

                lines = [l.strip() for l in page_text.split('\n') if l.strip()]
                for i, l in enumerate(lines):
                    # Check for lot header: "Офис №...", "Магазин №...", "Помещение...", or standalone number
                    m_lot = re.match(r'^(Офис\s*№?\s*\d+|Магазин\s*№?\s*\d+|Помещение\s*№?\s*[\d\w\-]+|[\d\-]+[Нн]|\d+)\b', l, re.IGNORECASE)
                    if m_lot:
                        lot_name = m_lot.group(1)
                        # Check lookahead window
                        window = lines[i:min(i+12, len(lines))]
                        is_nonres = any('нежилое' in w.lower() or 'офис' in w.lower() or 'магазин' in w.lower() for w in window)
                        
                        if is_nonres:
                            floor = None
                            area = None
                            for w in window[1:]:
                                if floor is None and w in ['1', '2', '3', '-1', 'Подвал', 'Цоколь', 'первый']:
                                    floor = 1 if w in ['1', 'первый'] else (2 if w == '2' else w)
                                m_num = re.match(r'^(\d{2,4}[\.,]\d{1,2})$', w)
                                if m_num and area is None:
                                    a = float(m_num.group(1).replace(',', '.'))
                                    if 15.0 <= a <= 2500.0:
                                        area = a
                                        break
                                        
                            if area and floor:
                                # Avoid duplicate entries on same page
                                lot_key = (lot_name, floor, area)
                                if lot_key not in seen_lots_in_file:
                                    seen_lots_in_file.add(lot_key)
                                    all_lots.append({
                                        'ID_Объекта': obj_id,
                                        'Декларация': decl_num,
                                        'Файл': f,
                                        'Название_строения': building_title,
                                        'Условный_номер_лота': lot_name,
                                        'Этаж': floor,
                                        'Площадь_м2': area,
                                        'Стр': p_idx + 1
                                    })
        except Exception as e:
            # Skip corrupted/unreadable PDF gracefully
            continue

    print(f"\nСбор завершен! Всего извлечено записей лотов: {len(all_lots)}")
    
    if not all_lots:
        print("Не удалось извлечь лоты.")
        return pd.DataFrame()

    df = pd.DataFrame(all_lots)
    
    # Filter only 1st floor premises (стрит-ритейл)
    df_first = df[df['Этаж'] == 1].copy()
    
    # Deduplicate repeated identical records
    df_first = df_first.drop_duplicates(subset=['ID_Объекта', 'Условный_номер_лота', 'Площадь_м2'])
    
    # Add classification features aligned with our research ML model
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
        elif 100.0 <= s < 250.0:
            return 'Кафе / Ресторан / Медцентр'
        elif 55.0 <= s < 100.0:
            return 'Пекарня / Аптека / Алкомаркет'
        elif 35.0 <= s < 55.0:
            return 'ПВЗ (Ozon/WB) / Салон красоты'
        else:
            return 'Кофейня to-go / Бытовые услуги / Цветы'

    df_first['Категория_площади'] = df_first['Площадь_м2'].apply(classify_lot)
    df_first['Рекомендуемый_профиль_бизнеса'] = df_first['Площадь_м2'].apply(suggest_tenant)

    # Save to CSV and Excel
    out_csv = "data/real_akadem_commercial_lots.csv"
    out_xlsx = "data/real_akadem_commercial_lots.xlsx"
    df_first.to_csv(out_csv, index=False, encoding="utf-8-sig")
    df_first.to_excel(out_xlsx, index=False)

    print(f"Итоговая таблица сохранена:")
    print(f"  CSV:   {out_csv}")
    print(f"  Excel: {out_xlsx}")
    print(f"\nВсего коммерческих лотов 1 этажа: {len(df_first)}")
    print(f"Охвачено уникальных объектов/домов: {df_first['ID_Объекта'].nunique()}")

    return df_first

if __name__ == '__main__':
    df = parse_all_declarations()
    if not df.empty:
        print("\nРаспределение лотов по размерным группам:")
        print(df['Категория_площади'].value_counts())
        print("\nПервые 10 лотов:")
        print(df[['ID_Объекта', 'Условный_номер_лота', 'Этаж', 'Площадь_м2', 'Категория_площади', 'Рекомендуемый_профиль_бизнеса']].head(10))
