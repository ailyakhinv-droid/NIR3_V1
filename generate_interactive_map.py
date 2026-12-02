import openpyxl, json, sys

sys.stdout.reconfigure(encoding='utf-8')

wb = openpyxl.load_workbook('data/akadem_real_commercial_lots.xlsx')
ws = wb.active

buildings = {}

for r in range(2, ws.max_row + 1):
    decl = ws.cell(r, 2).value
    pdf = ws.cell(r, 3).value
    jk = ws.cell(r, 4).value
    lot_num = ws.cell(r, 6).value
    area = ws.cell(r, 8).value
    ceiling = ws.cell(r, 10).value
    addr = ws.cell(r, 11).value
    lat = ws.cell(r, 12).value
    lon = ws.cell(r, 13).value
    
    if not addr or lat is None or lon is None:
        continue
        
    key = (addr, float(lat), float(lon))
    if key not in buildings:
        buildings[key] = {
            'addr': addr,
            'lat': float(lat),
            'lon': float(lon),
            'lots_count': 0,
            'total_area': 0.0,
            'decls': set(),
            'lots': []
        }
    
    buildings[key]['lots_count'] += 1
    try:
        a_val = float(area) if area else 0.0
        buildings[key]['total_area'] += a_val
    except Exception:
        a_val = 0.0
    
    buildings[key]['decls'].add(str(decl))
    buildings[key]['lots'].append({
        'lot': str(lot_num),
        'area': round(a_val, 1),
        'ceiling': str(ceiling) if ceiling else '-'
    })

bld_list = []
for (addr, lat, lon), b in buildings.items():
    bld_list.append({
        'addr': addr,
        'lat': lat,
        'lon': lon,
        'lots_count': b['lots_count'],
        'total_area': round(b['total_area'], 1),
        'decls': sorted(list(b['decls'])),
        'lots': b['lots']
    })

html_content = f"""<!DOCTYPE html>
<html lang="ru">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Карта коммерческих лотов Академического района</title>
    <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />
    <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
    <style>
        body, html {{ margin: 0; padding: 0; height: 100%; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; }}
        #map {{ height: 100vh; width: 100%; }}
        .info-panel {{
            position: absolute; top: 15px; right: 15px; z-index: 1000;
            background: white; padding: 15px 20px; border-radius: 8px;
            box-shadow: 0 4px 15px rgba(0,0,0,0.15); max-width: 320px;
        }}
        .info-panel h3 {{ margin: 0 0 8px 0; font-size: 16px; color: #1e293b; }}
        .info-panel p {{ margin: 4px 0; font-size: 13px; color: #475569; }}
        .stat-badge {{ display: inline-block; background: #e0f2fe; color: #0369a1; font-weight: bold; padding: 2px 8px; border-radius: 4px; }}
        .leaflet-popup-content-wrapper {{ border-radius: 8px; }}
        .popup-title {{ font-weight: bold; font-size: 14px; margin-bottom: 5px; color: #0f172a; }}
        .popup-info {{ font-size: 12px; line-height: 1.5; color: #334155; }}
        .lot-table {{ width: 100%; border-collapse: collapse; margin-top: 8px; font-size: 11px; max-height: 150px; overflow-y: auto; display: block; }}
        .lot-table th, .lot-table td {{ border: 1px solid #e2e8f0; padding: 3px 6px; text-align: left; }}
        .lot-table th {{ background: #f8fafc; font-weight: 600; }}
        .btn-2gis {{ display: inline-block; margin-top: 8px; font-size: 11px; color: #2563eb; text-decoration: none; font-weight: 600; }}
        .btn-2gis:hover {{ text-decoration: underline; }}
    </style>
</head>
<body>
    <div id="map"></div>
    <div class="info-panel">
        <h3>Академический: Коммерция 1 этажей</h3>
        <p>Всего объектов (домов): <span class="stat-badge">{len(bld_list)}</span></p>
        <p>Всего лотов: <span class="stat-badge">{sum(b['lots_count'] for b in bld_list)}</span></p>
        <p>Суммарная площадь: <span class="stat-badge">{round(sum(b['total_area'] for b in bld_list), 1):,} м²</span></p>
        <p style="font-size: 11px; color: #94a3b8; margin-top: 8px;">Кликните на маркер любого дома для просмотра лотов и проверки в 2GIS.</p>
    </div>

    <script>
        const buildings = {json.dumps(bld_list, ensure_ascii=False)};

        const map = L.map('map').setView([56.784, 60.515], 14);

        L.tileLayer('https://{{s}}.tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png', {{
            maxZoom: 19,
            attribution: '&copy; OpenStreetMap contributors'
        }}).addTo(map);

        buildings.forEach(b => {{
            const marker = L.circleMarker([b.lat, b.lon], {{
                radius: Math.min(18, Math.max(7, Math.sqrt(b.lots_count) * 4.5)),
                fillColor: '#2563eb',
                color: '#1d4ed8',
                weight: 2,
                opacity: 1,
                fillOpacity: 0.75
            }}).addTo(map);

            let lotsHtml = '<table class="lot-table"><thead><tr><th>№</th><th>Площадь</th><th>Потолок</th></tr></thead><tbody>';
            b.lots.forEach(l => {{
                lotsHtml += `<tr><td>${{l.lot}}</td><td>${{l.area}} м²</td><td>${{l.ceiling}}</td></tr>`;
            }});
            lotsHtml += '</tbody></table>';

            const url2gis = `https://2gis.ru/ekaterinburg/geo/${{b.lon}}%2C${{b.lat}}`;

            const popupContent = `
                <div class="popup-title">${{b.addr}}</div>
                <div class="popup-info">
                    <b>Лотов:</b> ${{b.lots_count}} шт.<br>
                    <b>Общая площадь:</b> ${{b.total_area}} м²<br>
                    <b>Декларации:</b> ${{b.decls.join(', ')}}<br>
                    <a href="${{url2gis}}" target="_blank" class="btn-2gis">🔍 Открыть в 2GIS ↗</a>
                </div>
                ${{lotsHtml}}
            `;

            marker.bindPopup(popupContent);
        }});
    </script>
</body>
</html>
"""

out_html = 'data/akadem_commercial_map.html'
with open(out_html, 'w', encoding='utf-8') as f:
    f.write(html_content)

print(f"Created interactive map: {out_html}")
