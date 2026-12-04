"""Recover original cue boundaries from independently recognized word times."""
import difflib,unicodedata

def thai_number(n):
    if n==0:return 'ศูนย์'
    if n>=1000000:
        return thai_number(n//1000000)+'ล้าน'+(thai_number(n%1000000) if n%1000000 else '')
    digits=['ศูนย์','หนึ่ง','สอง','สาม','สี่','ห้า','หก','เจ็ด','แปด','เก้า']
    units=['','สิบ','ร้อย','พัน','หมื่น','แสน']
    parts=[]
    for place in range(5,-1,-1):
        digit=(n//(10**place))%10
        if not digit:continue
        if place==1:
            parts.append(('ยี่' if digit==2 else '' if digit==1 else digits[digit])+'สิบ')
        elif place==0:parts.append('เอ็ด' if digit==1 and n>10 else digits[digit])
        else:parts.append(digits[digit]+units[place])
    return ''.join(parts)

def expand_recognized_numbers(chars,times):
    expanded=[];bounds=[];i=0
    while i<len(chars):
        if chars[i].isascii() and chars[i].isdigit():
            end=i+1
            while end<len(chars) and chars[end].isascii() and chars[end].isdigit():end+=1
            word=thai_number(int(''.join(chars[i:end])))
            start_time,end_time=times[i][0],times[end-1][1]
            for k,c in enumerate(word):
                expanded.append(c);bounds.append((start_time+(end_time-start_time)*k/len(word),start_time+(end_time-start_time)*(k+1)/len(word)))
            i=end
        else:
            expanded.append(chars[i]);bounds.append(times[i]);i+=1
    return expanded,bounds

def normalize(text):
    return ''.join(c for c in unicodedata.normalize('NFC',text) if c.isalnum() or '\u0e00'<=c<='\u0e7f')

def recover(turns,segments,duration,ignore=None):
    ignore=set(ignore or [])
    expected_parts=[normalize(x['text']) for x in turns]
    expected=''.join(expected_parts)
    chars=[];times=[]
    for segment in segments:
        words=segment.get('words') or [{'word':segment.get('text',''),'start':segment['start'],'end':segment['end']}]
        for word in words:
            text=normalize(word.get('word',word.get('text','')))
            start,end=float(word['start']),float(word['end'])
            for n,char in enumerate(text):
                chars.append(char)
                times.append((start+(end-start)*n/max(1,len(text)),start+(end-start)*(n+1)/max(1,len(text))))
    chars,times=expand_recognized_numbers(chars,times)
    actual=''.join(chars)
    matcher=difflib.SequenceMatcher(None,expected,actual,autojunk=False)
    mapped={}
    for a,b,length in matcher.get_matching_blocks():
        for n in range(length):mapped[a+n]=b+n
    cues=[];offset=0;critical=[];flags=[]
    for turn,text in zip(turns,expected_parts):
        indices=[mapped[x] for x in range(offset,offset+len(text)) if x in mapped]
        coverage=len(indices)/max(1,len(text));cid=turn['cue_id'];missing=[];chunk=''
        for n,char in enumerate(text):
            if offset+n not in mapped:chunk+=char
            else:
                if len(chunk)>=18:missing.append(chunk)
                chunk=''
        if len(chunk)>=18:missing.append(chunk)
        if cid not in ignore:
            if not indices:
                critical.append(cid+': no confirmed spoken interval')
            else:
                start=times[indices[0]][0];end=times[indices[-1]][1]
                if not 0<=start<end<=duration+.15:critical.append(cid+': invalid recognized cue timing')
                if len(text)>=25 and (coverage<.50 or missing):critical.append(cid+': incomplete phrase requires correction')
                elif coverage<.65:flags.append(cid+': recognition uncertain; listening review recommended')
                cues.append({**turn,'start':start,'end':end,'asr_character_coverage':round(coverage,4),'boundary_method':'independent recognized words matched to original cue'})
        offset+=len(text)
    for previous,current in zip(cues,cues[1:]):
        if current['start']<previous['end']-.08:critical.append(current['cue_id']+': overlapping recognized cue intervals')
    return cues,{'similarity':matcher.ratio(),'critical':critical,'listening_flags':flags,'recognized_characters':len(actual)}
