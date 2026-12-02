import os, re, sys, glob
import openpyxl
from concurrent.futures import ProcessPoolExecutor, as_completed
from pypdf import PdfReader

def extract_addr_info(fname):
    all_pdf_paths = {os.path.basename(p): p for p in glob.glob('data/declarations/**/*.pdf', recursive=True)}
    fname_clean = fname if fname.endswith('.pdf') else fname + '.pdf'
    path = all_pdf_paths.get(fname_clean)
    if not path:
        return fname, {'error': 'not found'}
    try:
        reader = PdfReader(path)
        text = ''
        for p in range(min(25, len(reader.pages))):
            text += reader.pages[p].extract_text() or ''
        clean = re.sub(r'[\u200b\xa0]+', ' ', text)
        
        street = ''
        house = ''
        m_s = re.search(r'9\.2\.9[\s\S]*?(?:Наименование|На\s*име\s*нова\s*ние)\s*улицы:?\s*([^\n]+)', clean, re.IGNORECASE)
        if m_s:
            street = m_s.group(1).strip()
        m_h = re.search(r'9\.2\.10[\s\S]*?(?:Дом|Номер\s*дома):?\s*([^\n]+)', clean, re.IGNORECASE)
        if m_h:
            house = m_h.group(1).strip()
            
        m_pzu = re.search(r'(?:№|номер)\s*([0-9\.]+)\s*по\s*ПЗУ', clean, re.IGNORECASE)
        pzu = m_pzu.group(1).strip() if m_pzu else ''
        
        # Look for cadastral numbers
        cad = list(set(re.findall(r'66:41:\d{7}:\d+', clean)))
        
        addrs = []
        for line in clean.split('\n'):
            line_str = line.strip()
            if any(k in line_str.lower() for k in ['парина', 'сахарова', 'геннина', 'рябинина', 'краснолесья', 'шаманова', 'мехренцева', 'чкалова']):
                if len(line_str) > 8 and not line_str.startswith('01'):
                    addrs.append(line_str)
                    
        return fname, {'street': street, 'house': house, 'pzu': pzu, 'cad': cad[:2], 'mentions': addrs[:3]}
    except Exception as e:
        return fname, {'error': str(e)}

def main():
    wb = openpyxl.load_workbook('data/akadem_real_commercial_lots.xlsx')
    ws = wb.active

    pdf_files = sorted(list(set([str(ws.cell(row=r, column=3).value).strip() for r in range(2, ws.max_row+1) if ws.cell(row=r, column=3).value])))
    print(f"Total PDFs in table: {len(pdf_files)}")

    results = {}
    with ProcessPoolExecutor(max_workers=8) as executor:
        futures = {executor.submit(extract_addr_info, fn): fn for fn in pdf_files}
        for f in as_completed(futures):
            fn, res = f.result()
            results[fn] = res
            print(f"[{fn}] -> street: {res.get('street')} | house: {res.get('house')} | pzu: {res.get('pzu')} | cad: {res.get('cad')} | mentions: {res.get('mentions')}", flush=True)

if __name__ == '__main__':
    main()
