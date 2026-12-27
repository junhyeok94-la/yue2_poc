"""Three predeclared fresh seeds per engine, same UTF-8 lyrics/style, native outputs."""
import json,subprocess,time,sys,hashlib,wave,os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'outputs/rain-blind'
ref=json.loads((ROOT/'outputs/2026-09-23/220859-4c201d1a/metadata.json').read_text('utf-8'))
seeds=[716293,416862,873241]
exe=ROOT/'runtime/audio.cpp-v0.8.1/audiocpp_cli.exe'
def run(family,i):
    seed=seeds[i]
    folder=OUT/family/str(i+1)
    folder.mkdir(parents=True,exist_ok=True)
    dst=folder/'audio.wav'
    info=folder/'record.json'
    if info.exists() and dst.exists():return
    desc=ref['input']
    if family=='yue2':
        cmd=list(ref['command'])
        cmd[0]=str(exe)
        cmd[cmd.index('--model')+1]=str(ROOT/'models/yue2')
        cmd[cmd.index('--out')+1]=str(dst)
        cmd[cmd.index('seed=20260923')]='seed='+str(seed)
    else:
        cmd=[str(exe),'--task','gen','--family','minimax_music3','--model',str(ROOT/'models/minimax-music3'),'--backend','cuda','--threads','4','--text',desc['style'],'--request-option','lyrics='+desc['lyrics'],'--request-option','seed='+str(seed),'--request-option','duration_sec=300','--request-option','num_inference_steps=30','--out',str(dst),'--out-format','pcm16','--log']
        cmd+=['--session-option','minimax_music3.rvq_depth_decoder_gguf=rvq_depth_decoder_q8_0.gguf',
              '--session-option','minimax_music3.mem_saver=true']
    print('starting',family,i+1,flush=True)
    start=time.time()
    with (folder/'engine.log').open('wb') as log:
        proc=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=3600,cwd=ROOT)
    if proc.returncode or not dst.exists():
        print((folder/'engine.log').read_text('utf8',errors='replace')[-1100:])
        sys.exit(1)
    with wave.open(str(dst)) as wav:
        length=wav.getnframes()/wav.getframerate()
        assert length>5
    record=dict(family=family,seed=seed,style=desc['style'],lyrics=desc['lyrics'],command=cmd,seconds=length,wall=round(time.time()-start,1),sha256=hashlib.sha256(dst.read_bytes()).hexdigest())
    info.write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf-8')
    print('rendered',family,i+1,length,record['wall'],flush=True)
if __name__=='__main__':
    assert sys.argv[1] in ('yue2','minimax')
    for i in range(3):run(sys.argv[1],i)
