import os, glob, re, json, sys
from pypdf import PdfReader

with open('debug_decls.json', 'r', encoding='utf-8') as f:
    decls = json.load(f)

all_pdfs = {os.path.basename(p): p for p in glob.glob('data/declarations/**/*.pdf', recursive=True)}

info = {}
for i, item in enumerate(decls):
    pdf_name = item['pdf']
    if not pdf_name.endswith('.pdf'):
        pdf_name += '.pdf'
    path = all_pdfs.get(pdf_name)
    if not path:
        print(f"[{i+1}/{len(decls)}] {pdf_name}: NOT FOUND", flush=True)
        info[item['pdf']] = {'error': 'not found'}
        continue
    
    print(f"[{i+1}/{len(decls)}] {pdf_name}: reading...", flush=True)
    try:
        reader = PdfReader(path)
        text = ''
        num_pages = min(15, len(reader.pages))
        for p in range(num_pages):
            text += reader.pages[p].extract_text() or ''
        clean = re.sub(r'[\u200b\xa0]+', ' ', text)
        
        # 9.2 section
        s9 = ''
        m9 = re.search(r'9\.2\s+О местоположении строящегося[\s\S]*?(?=9\.3|10\s|$)', clean, re.IGNORECASE)
        if m9:
            s9 = m9.group(0)[:500]
        
        # Street / House
        street = ''
        m_s = re.search(r'9\.2\.9[\s\S]*?(?:Наименование|На\s*име\s*нова\s*ние)\s*улицы:?\s*([^\n]+)', clean, re.IGNORECASE)
        if m_s:
            street = m_s.group(1).strip()
        house = ''
        m_h = re.search(r'9\.2\.10[\s\S]*?(?:Дом|Номер\s*дома):?\s*([^\n]+)', clean, re.IGNORECASE)
        if m_h:
            house = m_h.group(1).strip()
            
        cads = list(set(re.findall(r'66:41:\d{7}:\d+', clean)))
        pzus = list(set(re.findall(r'(?:№|номер|блок|блок\s*№)\s*([0-9\.]+)\s*(?:по\s*ПЗУ|\(по\s*ПЗУ\))', clean, re.IGNORECASE)))
        
        info[item['pdf']] = {
            'decl': item['decl'],
            'jk': item['jk'],
            'street': street,
            'house': house,
            's9': s9.strip(),
            'cads': cads[:3],
            'pzus': pzus
        }
        print(f"   -> street='{street}', house='{house}', pzu={pzus}, cad={cads[:2]}", flush=True)
    except Exception as e:
        print(f"   -> error: {e}", flush=True)
        info[item['pdf']] = {'error': str(e)}

with open('extracted_addresses_41.json', 'w', encoding='utf-8') as f:
    json.dump(info, f, ensure_ascii=False, indent=2)

print('Done! Saved extracted_addresses_41.json', flush=True)
