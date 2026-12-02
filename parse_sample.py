import os
import re
import sys
from pypdf import PdfReader

if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

def analyze_declaration(pdf_name):
    path = os.path.join('data/declarations', pdf_name)
    reader = PdfReader(path)
    total_pages = len(reader.pages)
    
    # 1. Header info
    p0_text = reader.pages[0].extract_text()
    title = p0_text.split('\n')[1:4]
    
    # 2. Address / building info
    building_info = ""
    for p in range(min(15, total_pages)):
        t = reader.pages[p].extract_text()
        for line in t.split('\n'):
            if any(k in line.lower() for k in ['академик', 'сахаров', 'парин', 'геннин', 'рябинин', 'краснолес', 'шаманов', 'мехренцев', 'чкалов', 'пусковой комплекс', 'блок']):
                building_info = line.strip()
                break
        if building_info:
            break
            
    # 3. Find non-residential lots
    lots = []
    # In standard declarations, non-residential premises are in section 15 or 19
    # Let's check all pages for "Нежилое" or "нежилых"
    for p_idx in range(total_pages):
        t = reader.pages[p_idx].extract_text()
        if 'нежилое' in t.lower() or 'нежилых' in t.lower() or 'офис' in t.lower() or 'магазин' in t.lower() or 'встроенны' in t.lower():
            lines = [l.strip() for l in t.split('\n') if l.strip()]
            for i, l in enumerate(lines):
                # Pattern 1: 'Офис №...', 'Магазин №...', 'Помещение №...'
                # followed by 'Нежилое помещение' / '1' (этаж) / area (float)
                m_lot = re.match(r'^(Офис\s*№?\s*\d+|Магазин\s*№?\s*\d+|Помещение\s*№?\s*[\d\w\-]+|[\d\-]+[Нн]|\d+)\b', l, re.IGNORECASE)
                if m_lot:
                    # Look ahead 10 lines
                    window = lines[i:i+10]
                    # Check if 'нежилое' or 'офис' is in window
                    is_nonres = any('нежилое' in w.lower() or 'офис' in w.lower() or 'магазин' in w.lower() for w in window)
                    if is_nonres:
                        # Find floor and area
                        floor = None
                        area = None
                        for w in window[1:]:
                            if floor is None and w in ['1', '2', '-1', 'Подвал', 'Цоколь', 'первый']:
                                floor = w
                            m_num = re.match(r'^(\d{2,4}[\.,]\d{1,2})$', w)
                            if m_num and area is None:
                                a = float(m_num.group(1).replace(',', '.'))
                                if 15.0 <= a <= 3000.0:
                                    area = a
                                    break
                        if area and floor:
                            lots.append({
                                'lot_name': m_lot.group(1),
                                'floor': floor,
                                'area': area,
                                'page': p_idx + 1
                            })

    return title, building_info, lots

if __name__ == '__main__':
    for f in ['obj19583_pd66-000374.pdf', 'obj21280_pd66-000584.pdf', 'obj41093_pd66-001020.pdf']:
        t, b, lots = analyze_declaration(f)
        print(f"\n==================== {f} ====================")
        print(f"Здание: {b}")
        print(f"Найдено нежилых лотов: {len(lots)}")
        for l in lots[:5]:
            print(f"  {l['lot_name']} | Этаж: {l['floor']} | Площадь: {l['area']} м2 (стр. {l['page']})")
