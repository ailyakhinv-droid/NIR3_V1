import json

transcript_path = r'C:\Users\Александр\.gemini\antigravity\brain\11c7fb1d-95df-4a57-9624-38631966f914\.system_generated\logs\transcript_full.jsonl'
matches = []
with open(transcript_path, 'r', encoding='utf-8') as f:
    for line in f:
        if 'Высота потолка' in line or 'Высота_потолка' in line:
            obj = json.loads(line)
            step_idx = obj.get('step_index')
            matches.append(step_idx)

print('Steps mentioning ceiling height:', matches)
