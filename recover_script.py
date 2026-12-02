import json

transcript_path = r'C:\Users\Александр\.gemini\antigravity\brain\11c7fb1d-95df-4a57-9624-38631966f914\.system_generated\logs\transcript_full.jsonl'
with open(transcript_path, 'r', encoding='utf-8') as f:
    for line in f:
        if '"step_index":478' in line:
            obj = json.loads(line)
            tool_calls = obj.get('tool_calls', [])
            for tc in tool_calls:
                if tc.get('name') == 'write_file':
                    content = tc['args']['Content']
                    with open('fast_batch_parse_recovered.py', 'w', encoding='utf-8') as out:
                        out.write(content)
                    print('Recovered successfully! Length:', len(content))
            break
