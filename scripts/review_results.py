"""Audit evidence after a container run; does not substitute for a passing run."""
import argparse,hashlib,json,re,statistics,struct
from pathlib import Path

def elf_text(binary):
    data=binary.read_bytes()
    assert data[:6]==b'\x7fELF\x02\x01', 'Expected ELF64 little endian'
    header=struct.unpack_from('<16sHHIQQQIHHHHHH',data)
    offset,entry_size,count,names_index=header[6],header[11],header[12],header[13]
    sections=[struct.unpack_from('<IIQQQQIIQQ',data,offset+i*entry_size) for i in range(count)]
    names_section=sections[names_index]
    names=data[names_section[4]:names_section[4]+names_section[5]]
    for section in sections:
        name=names[section[0]:].split(b'\0',1)[0]
        if name==b'.text':
            content=data[section[4]:section[4]+section[5]]
            return section[3],section[5],hashlib.sha256(content).hexdigest()
    raise AssertionError('Missing .text')

def main():
    p=argparse.ArgumentParser();p.add_argument('results',type=Path);a=p.parse_args();root=a.results
    raw=[json.loads(x) for x in (root/'raw.jsonl').read_text().splitlines()]
    summary=json.loads((root/'summary.json').read_text())
    checks=json.loads((root/'verification.json').read_text())
    assert len(raw)==132 and len(summary)==12
    assert len({(x['case'],x['variant']) for x in summary})==12
    assert all(x['verified'] for x in raw) and all(x['passed'] for x in checks)
    for row in summary:
        samples=[x['wall_s'] for x in raw if x['case']==row['case'] and x['variant']==row['variant']]
        assert len(samples)==row['repeats']==11
        assert abs(statistics.median(samples)-row['median_s'])<1e-12
        assert min(samples)==row['min_s'] and max(samples)==row['max_s']
        stock=next(x for x in summary if x['case']==row['case'] and x['variant']=='stock')
        assert abs(stock['median_s']/row['median_s']-row['speedup'])<1e-12
        assert elf_text(root/'work'/f"{row['case']}.{row['variant']}")[1]==row['text_bytes']
    identities=[]
    for case in ['skew','uniform','single','shifted_uniform','no_profile','alignment_off','under_budget','small_function']:
        variants=['stock','disabled'] if case in ['skew','uniform','single','shifted_uniform'] else ['stock','budget']
        info=[]
        for variant in variants:
            binary=root/'work'/f'{case}.{variant}'
            details=elf_text(binary)
            assert details[2]==hashlib.sha256((root/'work'/f'{case}.{variant}.text').read_bytes()).hexdigest()
            info.append(details)
        assert info[0]==info[1],(case,info)
        identities.append(dict(case=case,address=info[0][0],size=info[0][1],sha256=info[0][2],passed=True))
    effects=[]
    for case in ['skew','uniform','single']:
        pruned=[int(x) for x in re.findall(r'budget pruned (\d+) candidates', (root/f'{case}-budget.log').read_text())]
        original=elf_text(root/'work'/f'{case}.stock')
        budget=elf_text(root/'work'/f'{case}.budget')
        effects.append(dict(case=case,functions_with_pruning=sum(x>0 for x in pruned),
                            candidates_pruned=sum(pruned),text_changed=original!=budget,
                            stock_text_bytes=original[1],budget_text_bytes=budget[1]))
    assert effects[0]['text_changed'] and effects[0]['candidates_pruned']>0
    output=dict(raw_count=len(raw),summary_groups=len(summary),layout_identities=identities,strategy_effects=effects,
                checksum_scope='stock vs disabled for measured cases; stock vs enabled for no-profile/align-off/under-budget/small-function',
                note='Identical text bytes, address and size; not whole-file identity or universal semantic proof.')
    (root/'audit.json').write_text(json.dumps(output,indent=2),newline='\n')
    print(json.dumps(output,indent=2))

if __name__=='__main__':main()
