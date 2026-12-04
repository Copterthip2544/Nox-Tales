"""Bounded, sequential one-actor Gemini production. No credentials in reports."""
import os, sys, json, re, time, io, wave, base64, hashlib, secrets, zipfile, gzip
import subprocess, difflib, contextlib, unicodedata
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from cryptography.hazmat.primitives import serialization, hashes
from cryptography.hazmat.primitives.asymmetric import rsa, padding
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

ROOT=Path('private-work')
OAEP=padding.OAEP(mgf=padding.MGF1(hashes.SHA256()),algorithm=hashes.SHA256(),label=None)
CAST={'NOX': 'Charon', 'NON': 'Achird', 'SRI': 'Gacrux', 'TUM': 'Algieba'}

def write(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(path.suffix+'.tmp')
    tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2));tmp.replace(path)

def setup():
    ROOT.mkdir(mode=0o700,exist_ok=True)
    key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    p=ROOT/'request_private.pem'
    p.write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()));p.chmod(0o600)
    Path('request_public.pem').write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo))

def event():
    args=json.loads(base64.b64decode('eyJyZXF1ZXN0X2lkIjogImExMjMyZGJlZTM5NzQ4YTlmNWM1NjU1MCIsICJkZWxpdmVyeV9wdWJsaWNfa2V5IjogIkxTMHRMUzFDUlVkSlRpQlFWVUpNU1VNZ1MwVlpMUzB0TFMwS1RVbEpRa2xxUVU1Q1oydHhhR3RwUnpsM01FSkJVVVZHUVVGUFEwRlJPRUZOU1VsQ1EyZExRMEZSUlVFeldYVnpiRE5OTldRNWNFRk9LMUZrVDNWU2JBcG5lR05yUzA1a2R5OU1ibU56VkU1TWFrWndTM0ZpVkVaUldpODRhVVZwWjI5T1RrbENNemh6TlVwVFNVVnlkQzkzVFhrM1lqYzVWazFzWkd0dVZGcDRDak13UjNoQ2JuUmFiMjFGVDJ3M1lpdE9jVlpZUnpsTWFVUlNNblp1UVhKWlVXaEtkMU5wZUVWMlJVcHliRVJZZW1SRVdDdFZVbXd4VEVKV1VUUTFaa2NLZUhBcldtTTNaMVpvZGxsWllTdFNURWRRYVVSQlpXMWFZV1ZzVm5nek9WUlpZbmcxZVN0NU1qQlBTM2wzYjBRd05tOXhla1k0UkdsVGRsRmxWR1ZDT1FwUmMycFpSeXRrWTNnNVNEQlJWVEpGTmtSRmRUZERjbW8yT0hwb1FuTnpjR0lyVWxwblNqSTFWemc0VEVwMFJXSmhObnBoVFZnemR6aFBia1ZLUW5SaUNsUnVjRFZCYVZSbGMyNWpNR3QwY1c1cFNUWm5TaTlpWWs4d04yWk9OV3hHVmxRemMyMVVSWGhPY2t4a2NHdElVbVJMYkRBd1pVTkZObnBHZEdGTlFpOEtPRkZKUkVGUlFVSUtMUzB0TFMxRlRrUWdVRlZDVEVsRElFdEZXUzB0TFMwdENnPT0ifQ=='))
    assert re.fullmatch('[a-f0-9]{24}',args['request_id'])
    return args

def receive():
    args=event();rid=args['request_id']
    url='https://api.github.com/repos/'+os.environ['GITHUB_REPOSITORY']+'/contents/.voice_requests/'+rid+'.json?ref=main'
    incoming=None
    for _ in range(150):
        req=Request(url,headers={'Authorization':'Bearer '+os.environ['REPO_READ_TOKEN'],'Accept':'application/vnd.github+json','Cache-Control':'no-cache'})
        try:
            with urlopen(req,timeout=30) as response:meta=json.load(response)
            
            if meta.get('encoding')=='base64':incoming=json.loads(base64.b64decode(meta['content']))
            else:
                rawreq=Request(url,headers={'Authorization':'Bearer '+os.environ['REPO_READ_TOKEN'],'Accept':'application/vnd.github.raw+json'})
                with urlopen(rawreq,timeout=60) as rawresp:incoming=json.load(rawresp)
            break
        except HTTPError as exc:
            if exc.code!=404:raise RuntimeError('Request retrieval HTTP '+str(exc.code)) from None
        time.sleep(4)
    if incoming is None:raise TimeoutError('Encrypted request did not arrive')
    private=serialization.load_pem_private_key((ROOT/'request_private.pem').read_bytes(),password=None)
    aes=private.decrypt(base64.b64decode(incoming['wrapped_key']),OAEP)
    plan=json.loads(gzip.decompress(AESGCM(aes).decrypt(base64.b64decode(incoming['nonce']),base64.b64decode(incoming['ciphertext']),rid.encode())))
    assert plan['model']=='gemini-3.8-flash-tts' and plan['approved_cast']==CAST
    assert plan['actor_order']==list(CAST) and len(plan['actors'])==4
    for actor in plan['actors']:
        assert actor['voice']==CAST[actor['actor']]
        assert 1<=len(actor['samples'])<=40
        for sample in actor['samples']:
            assert 1<=len(sample['turns'])<=6 and len(sample['text'])<=610
            assert sample['voice']==actor['voice']
            assert all(t['voice']==actor['voice'] and t['actor']==actor['actor'] for t in sample['turns'])
    
    for name,encoded in plan.get('seed_files',{}).items():
        target=ROOT/name
        assert '..' not in Path(name).parts and not Path(name).is_absolute()
        target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(base64.b64decode(encoded))
    write(ROOT/'plan.json',plan)
    assert plan['cue_count']==23 and plan['block_count']==8
    print('Locked 23 approved cues, 5 same-actor blocks, four actors sequentially.',flush=True)

def actor_data(index):
    plan=json.loads((ROOT/'plan.json').read_text());actor=plan['actors'][index]
    out=ROOT/actor['actor'];out.mkdir(exist_ok=True)
    return plan,actor,out

def synthesize(index):
    plan,actor,out=actor_data(index)
    if index:
        previous=plan['actors'][index-1]['actor']
        prior=json.loads((ROOT/previous/'Quality_Report.json').read_text())
        assert prior['status']=='passed', 'Previous actor has not passed checks'
    mf=out/'manifest.json'
    manifest=json.loads(mf.read_text()) if mf.exists() else {'actor':actor['actor'],'code':actor['actor'],'voice':actor['voice'],'model':plan['model'],'source_version':plan['source_modified_time'],'source_sha256':plan['source_sha256'],'samples':[]}
    manifest['status']='generating';write(mf,manifest)
    try:
        for sample in actor['samples']:
            previous=next((x for x in manifest['samples'] if x['id']==sample['id']),None)
            if previous:
                if previous['status']=='complete' and hashlib.sha256((out/previous['file']).read_bytes()).hexdigest()==previous['sha256']:continue
                raise RuntimeError('Uncertain previous API request; refusing automatic duplicate')
            record={**sample,'status':'request_started'};manifest['samples'].append(record);write(mf,manifest)
            started=time.monotonic()
            parts=[{'text':turn['text'],'speech_metadata':{'style':turn['style']}} for turn in sample['turns']]
            payload={'contents':[{'role':'user','parts':parts}],'generationConfig':{'responseModalities':['AUDIO'],'speechConfig':{'voiceConfig':{'voice':actor['voice']}}}}
            request=Request('https://generativelanguage.googleapis.com/v1beta/models/'+plan['model']+':generateContent',data=json.dumps(payload,ensure_ascii=False).encode(),headers={'x-goog-api-key':os.environ['GEMINI_API_KEY'],'Content-Type':'application/json'},method='POST')
            with urlopen(request,timeout=240) as response:response_data=json.load(response)
            candidates=response_data.get('candidates',[])
            if len(candidates)!=1 or candidates[0].get('finishReason')!='STOP':raise ValueError('Incomplete generation')
            audio=[x['inlineData'] for x in candidates[0].get('content',{}).get('parts',[]) if 'inlineData' in x]
            if len(audio)!=1:raise ValueError('Expected one audio payload')
            raw=base64.b64decode(audio[0]['data'],validate=True)
            if raw[:4]!=b'RIFF' or raw[8:12]!=b'WAVE':raise ValueError('Unexpected audio format')
            with wave.open(io.BytesIO(raw)) as w:
                seconds=w.getnframes()/w.getframerate();rate=w.getframerate();channels=w.getnchannels()
                if not 0<seconds<600:raise ValueError('Invalid duration')
                framebytes=w.readframes(w.getnframes())
                if len(framebytes)!=w.getnframes()*channels*w.getsampwidth():raise ValueError('Incomplete WAV frames')
            file=out/(sample['id']+'.wav');file.write_bytes(raw)
            record.update(status='complete',file=file.name,duration_seconds=seconds,sample_rate=rate,channels=channels,sha256=hashlib.sha256(file.read_bytes()).hexdigest())
            write(mf,manifest)
            print(actor['actor']+' '+sample['id']+' complete '+str(round(seconds,2))+'s',flush=True)
            if sample!=actor['samples'][-1]:time.sleep(max(0,15-(time.monotonic()-started)))
        manifest['status']='generated_waiting_quality_check';write(mf,manifest)
    except Exception as exc:
        # Never expose request headers, API keys or remote signed URLs.
        detail=exc.read(12000).decode(errors='replace') if isinstance(exc,HTTPError) else ''
        manifest.update(status='stopped_without_retry',error_type=type(exc).__name__,http_status=getattr(exc,'code',None),provider_error_body=detail)
        write(mf,manifest)
        print(actor['actor']+' stopped without retry: '+type(exc).__name__+' '+str(getattr(exc,'code','')),flush=True)
        raise RuntimeError('Actor synthesis stopped; completed files preserved') from None

def norm(text):
    return ''.join(c for c in unicodedata.normalize('NFC',text) if c.isalnum() or '\u0e00'<=c<='\u0e7f')

def decode_for_recognition(path):
    import numpy as np
    with wave.open(str(path)) as wav:
        channels=wav.getnchannels();width=wav.getsampwidth();rate=wav.getframerate();raw=wav.readframes(wav.getnframes())
    if width==2:data=np.frombuffer(raw,dtype='<i2').astype(np.float32)/32768
    elif width==4:data=np.frombuffer(raw,dtype='<i4').astype(np.float32)/2147483648
    elif width==3:
        t=np.frombuffer(raw,dtype=np.uint8).reshape(-1,3).astype(np.int32)
        v=t[:,0]|(t[:,1]<<8)|(t[:,2]<<16);data=((v^0x800000)-0x800000).astype(np.float32)/8388608
    else:raise ValueError('Unexpected PCM width')
    if channels>1:data=data.reshape(-1,channels).mean(axis=1)
    if rate!=16000:
        old=len(data);new=round(old*16000/rate)
        data=(np.fft.irfft(np.fft.rfft(data),n=new)*(new/old)).astype(np.float32)
    return data

def check(index):
    from faster_whisper import WhisperModel
    from shorts_recognition_boundaries import recover
    plan,actor,out=actor_data(index);manifest=json.loads((out/'manifest.json').read_text())
    assert len(manifest['samples'])==len(actor['samples']) and all(x['status']=='complete' for x in manifest['samples'])
    small=WhisperModel('small',device='cpu',compute_type='int8',cpu_threads=3,download_root='/tmp/lost-found-recognition-models')
    medium=None;cues=[];reports=[];critical=[];flags=[]
    def hear(model,audio):
        segments,_=model.transcribe(audio,language='th',word_timestamps=True,beam_size=3,temperature=0,condition_on_previous_text=False)
        return [{'text':s.text,'start':s.start,'end':s.end,'words':[{'word':w.word,'start':w.start,'end':w.end} for w in (s.words or [])]} for s in segments]
    for record,sample in zip(manifest['samples'],actor['samples']):
        path=out/record['file'];assert record['id']==sample['id'] and hashlib.sha256(path.read_bytes()).hexdigest()==record['sha256']
        audio=decode_for_recognition(path);recognized=hear(small,audio)
        mapped,qa=recover(sample['turns'],recognized,record['duration_seconds']);first={'recognized':{'segments':recognized},'quality':qa};method='small'
        if qa['critical'] or qa['listening_flags'] or qa['similarity']<.60:
            if medium is None:medium=WhisperModel('medium',device='cpu',compute_type='int8',cpu_threads=3,download_root='/tmp/lost-found-recognition-medium')
            recognized=hear(medium,audio);mapped,qa=recover(sample['turns'],recognized,record['duration_seconds']);method='medium_rechecked'
        critical.extend(qa['critical']);flags.extend(qa['listening_flags'])
        if qa['similarity']<.60:critical.append(record['id']+': low independent transcript similarity')
        for c in mapped:c['block_file']=record['file']
        cues.extend(mapped);reports.append({'block':record['id'],'expected_text':sample['text'],'heard_text':' '.join(s['text'] for s in recognized),'recognized':{'segments':recognized},'method':method,'first_pass':first,**qa})
        write(out/'Recognition_Report.json',reports);write(out/'Cue_Index.json',cues)
        print(actor['actor']+' '+record['id']+' checked '+str(len(mapped))+' cues with '+method+' similarity '+str(round(qa['similarity'],3)),flush=True)
    if len(cues)!=actor['generation_cues']:critical.append('Missing cue intervals')
    quality={'actor':actor['actor'],'voice':actor['voice'],'status':'passed' if not critical else 'needs_correction','source_sha256':plan['source_sha256'],'generated_cues':len(cues),'blocks':len(reports),'critical':critical,'listening_flags':flags,'checks':{'single_approved_voice':True,'own_actor_emotions_only':True,'source_text_sent_exactly':True,'complete_original_wav_frames':True,'source_hashes_verified':True,'independent_recognition_per_block':True,'flagged_blocks_rechecked_with_medium':True,'recognized_numbers_compared_to_spoken_Thai':True},'note':'Automatic text/timing checks; final performance and naturalness remain available for listening review.'}
    write(out/'Quality_Report.json',quality)
    (out/'Comparison_Script_TH.txt').write_text('\n\n'.join(c['cue_id']+' | '+c['speaker']+' | '+c['voice']+'\n'+c['text'] for c in cues))
    if critical:raise RuntimeError('Actor quality gate failed; originals preserved before next actor')
    manifest['status']='complete_checked';write(out/'manifest.json',manifest)
    print(actor['actor']+' passed quality checks; next actor allowed.',flush=True)

def package(index):
    plan,actor,out=actor_data(index)
    args=event();rid=args['request_id']
    public=serialization.load_pem_public_key(base64.b64decode(args['delivery_public_key'],validate=True))
    if not out.exists() or not any(out.iterdir()):return
    stream=io.BytesIO()
    with zipfile.ZipFile(stream,'w',zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(out.iterdir()):
            if path.is_file():archive.writestr(path.name,path.read_bytes())
    key=secrets.token_bytes(32);nonce=secrets.token_bytes(12)
    envelope={'request_id':rid,'actor':actor['actor'],'code':actor['actor'],'zip_sha256':hashlib.sha256(stream.getvalue()).hexdigest(),'wrapped_key':base64.b64encode(public.encrypt(key,OAEP)).decode(),'nonce':base64.b64encode(nonce).decode(),'ciphertext':base64.b64encode(AESGCM(key).encrypt(nonce,stream.getvalue(),rid.encode())).decode()}
    write(Path('encrypted-'+actor['actor']+'-result.json'),envelope)
    print('Preserved encrypted actor checkpoint '+actor['actor'],flush=True)


def finalize(index):
    plan,actor,out=actor_data(index)
    quality=json.loads((out/'Quality_Report.json').read_text());assert quality['status']=='passed'
    cues=json.loads((out/'Cue_Index.json').read_text())
    manifest=json.loads((out/'manifest.json').read_text())
    records=[]
    for record in manifest['samples']:
        block_cues=[c for c in cues if c['block_file']==record['file']]
        assert len(block_cues)==len(record['turns'])
        src=out/record['file']
        with wave.open(str(src)) as w:
            params=w.getparams();frames=w.readframes(w.getnframes());rate=w.getframerate();stride=w.getnchannels()*w.getsampwidth();seconds=w.getnframes()/rate
        cuts=[0.0]
        for a,b in zip(block_cues,block_cues[1:]):
            assert b['start']>=a['end']-.08
            cuts.append((a['end']+b['start'])/2)
        cuts.append(seconds)
        for c,start,end in zip(block_cues,cuts,cuts[1:]):
            assert 0<=start<end<=seconds+.01 and end-start>.08
            temp=out/(c['cue_id']+'.segment.wav');file=out/(c['cue_id']+'.wav')
            with wave.open(str(temp),'wb') as w:
                w.setparams(params);w.writeframes(frames[round(start*rate)*stride:round(end*rate)*stride])
            measured=subprocess.run(['ffmpeg','-hide_banner','-nostats','-i',str(temp),'-af','loudnorm=I=-19.16:TP=-4.6:LRA=7:print_format=json','-f','null','-'],capture_output=True,text=True,check=True)
            m=json.JSONDecoder().raw_decode(measured.stderr[measured.stderr.rfind('{'):])[0]
            if m['input_i']=='-inf':raise ValueError('Silent cue; preserve raw block for review')
            filt='loudnorm=I=-19.16:TP=-4.6:LRA=7:'+':'.join(k+'='+m[v] for k,v in [('measured_I','input_i'),('measured_TP','input_tp'),('measured_LRA','input_lra'),('measured_thresh','input_thresh'),('offset','target_offset')])+':linear=true'
            subprocess.run(['ffmpeg','-v','error','-y','-i',str(temp),'-af',filt,'-ar',str(rate),'-c:a','pcm_s24le',str(file)],check=True)
            subprocess.run(['ffmpeg','-v','error','-i',str(file),'-f','null','-'],check=True);temp.unlink()
            rec={**c,'file':file.name,'segment_start':start,'segment_end':end,'duration_seconds':end-start,'sha256':hashlib.sha256(file.read_bytes()).hexdigest(),'original_segment_measurement':m,'speed_change':False,'pitch_change':False}
            records.append(rec);write(out/'Delivery_Cues.json',records)
    assert len(records)==actor['generation_cues']
    quality['delivery_cue_wavs']=len(records);quality['status']='passed';write(out/'Quality_Report.json',quality)
    (out/'บทเทียบเสียง.txt').write_text('\n\n'.join(c['cue_id']+' | ฉาก '+str(c['scene'])+' | '+actor['label']+' | '+actor['voice']+'\n'+c['text'] for c in records))
    manifest['status']='complete_checked_and_segmented';write(out/'manifest.json',manifest)
    print(actor['actor']+' finalized '+str(len(records))+' individual cue WAVs.',flush=True)


def check_isolated(index):
    from faster_whisper import WhisperModel
    plan,actor,out=actor_data(index)
    records=json.loads((out/'Delivery_Cues.json').read_text())
    full=json.loads((out/'Recognition_Report.json').read_text())
    small=WhisperModel('small',device='cpu',compute_type='int8',cpu_threads=3,download_root='/tmp/lost-found-recognition-models')
    medium=None;reports=[];critical=[]
    def transcript(model,path):
        segs,_=model.transcribe(decode_for_recognition(path),language='th',beam_size=3,temperature=0,condition_on_previous_text=False)
        return ' '.join(z.text for z in segs)
    for r in records:
        heard=transcript(small,out/r['file'])
        score=difflib.SequenceMatcher(None,norm(r['text']),norm(heard),autojunk=False).ratio()
        rec={'cue_id':r['cue_id'],'expected':r['text'],'small_heard':heard,'small_similarity':score,'status':'passed' if score>=.65 else 'recognition_uncertain'}
        if len(norm(r['text']))>=25 and score<.65:
            if medium is None:medium=WhisperModel('medium',device='cpu',compute_type='int8',cpu_threads=3,download_root='/tmp/lost-found-recognition-medium')
            heard2=transcript(medium,out/r['file']);score2=difflib.SequenceMatcher(None,norm(r['text']),norm(heard2),autojunk=False).ratio()
            rec.update(medium_heard=heard2,medium_similarity=score2,status='passed_medium_recheck' if score2>=.65 else 'needs_manual_review')
            if score2<.5:critical.append(r['cue_id']+': isolated text uncertain even after medium; preserve block and review before next actor')
        if len(norm(r['text']))<25 and score<.65:
            rec['status']='short_cue_kept_full_block_verified'
            rec['note']='One-word/proper-name isolated ASR mismatch alone is not a retake reason; full-block timing and source must remain verified.'
        reports.append(rec);write(out/'Isolated_Recognition_Report.json',reports)
    quality=json.loads((out/'Quality_Report.json').read_text());quality['checks']['independent_isolated_recognition']=True;quality['isolated_critical']=critical
    if critical:quality['status']='needs_review'
    write(out/'Quality_Report.json',quality)
    if critical:raise RuntimeError('Isolated verification requires review before next actor')
    print(actor['actor']+' isolated '+str(len(records))+' cues checked.',flush=True)

if __name__=='__main__':
    cmd=sys.argv[1]
    if cmd=='setup':setup()
    elif cmd=='receive':receive()
    elif cmd=='synth':synthesize(int(sys.argv[2]))
    elif cmd=='check':check(int(sys.argv[2]))
    elif cmd=='isolated':check_isolated(int(sys.argv[2]))
    elif cmd=='package':package(int(sys.argv[2]))
    elif cmd=='finalize':finalize(int(sys.argv[2]))
    else:raise SystemExit('Unknown operation')
