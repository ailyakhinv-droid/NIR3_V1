import glob, sys, os, re, json
from pypdf import PdfReader

sys.stdout.reconfigure(encoding='utf-8')

with open('debug_decls.json', 'r', encoding='utf-8') as f:
    decls = json.load(f)

all_pdfs = {os.path.basename(p): p for p in glob.glob('data/declarations/**/*.pdf', recursive=True)}

results = {}

for item in decls:
    pdf_name = item['pdf']
    if not pdf_name.endswith('.pdf'):
        pdf_name += '.pdf'
    decl = item['decl']
    path = all_pdfs.get(pdf_name)
    if not path:
        results[item['pdf']] = {'error': 'not found'}
        continue
    
    reader = PdfReader(path)
    full_text = ''
    # Find page with 9.2
    found_street = ''
    found_house = ''
    found_s9_raw = ''
    
    for p_idx, page in enumerate(reader.pages[:30]):
        txt = page.extract_text() or ''
        if '9.2' in txt:
            # Clean spaces between individual letters if words are broken like "у ли цы"
            lines = [l.strip() for l in txt.split('\n') if l.strip()]
            for i, line in enumerate(lines):
                # Street
                if any(x in line for x in ['9.2.9', '9.2.10']) and any(x in line.lower() for x in ['улиц', 'наименование', 'элемент']):
                    # Check next line or this line
                    candidate = line
                    if i + 1 < len(lines):
                        candidate += ' ' + lines[i+1]
                    found_street = candidate
                # House
                if any(x in line for x in ['9.2.10', '9.2.11', '9.2.12']) and any(x in line.lower() for x in ['дом', 'номер']):
                    candidate = line
                    if i + 1 < len(lines):
                        candidate += ' ' + lines[i+1]
                    found_house = candidate
            if found_street or found_house:
                found_s9_raw = txt[:500]
                break

    results[item['pdf']] = {
        'decl': decl,
        'pdf': item['pdf'],
        'count': item['count'],
        'found_street': found_street,
        'found_house': found_house,
        'jk': item['jk'][:80]
    }

with open('deep_s9_check.json', 'w', encoding='utf-8') as f:
    json.dump(results, f, ensure_ascii=False, indent=2)

print('Done deep check')
