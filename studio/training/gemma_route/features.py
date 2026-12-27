"""Layer-streamed Gemma 4 12B text forward, through the last attention heads.
Frozen Q4_K_M tensors are expanded a block at a time. No evaluation prompts in the cache.
"""
from common import *
import gguf, torch
import numpy as np
import torch.nn.functional as F

D='cuda'
def norm(x,w=1.):
    x=x.float()
    return (x*torch.rsqrt(x.square().mean(-1,keepdim=True)+1e-6))*w

def matrix(t):
    kind=t.tensor_type.name
    if kind not in ('Q4_K','Q6_K'):
        return torch.from_numpy(gguf.dequantize(t.data,t.tensor_type).copy()).to(D)
    x=torch.tensor(t.data,device=D).view(-1,144 if kind=='Q4_K' else 210)
    def unpack(x,width,n):
        s=torch.arange(n,device=D,dtype=torch.uint8)*(8//n)
        return ((x.reshape(x.shape[0],-1,1,width)>>s[:,None]) & ((1<<(8//n))-1)).flatten(1)
    if kind=='Q4_K':
        d=x[:,:4].contiguous().view(torch.float16).float()
        a,b,c=x[:,4:16].chunk(3,1)
        sc=torch.cat((a&63,(c&15)|((a>>2)&48)),dim=1)
        mn=torch.cat((b&63,(c>>4)|((b>>2)&48)),dim=1)
        q=unpack(x[:,16:],32,2).view(-1,8,32)
        y=q*(d[:,0:1]*sc).unsqueeze(-1)-(d[:,1:2]*mn).unsqueeze(-1)
    else:
        sc=x[:,192:208].view(torch.int8).float()
        d=x[:,208:].contiguous().view(torch.float16).float()
        q=(unpack(x[:,:128],64,2)|(unpack(x[:,128:192],32,4)<<4)).to(torch.int8)-32
        y=q.view(-1,16,16)*(d*sc).unsqueeze(-1)
    val=y.reshape(int(t.shape[1]),int(t.shape[0])).half()
    ref=gguf.dequantize(t.data[:1],t.tensor_type).astype('float16')
    assert np.allclose(ref,val[:1].cpu().numpy(),atol=1e-6),t.name
    return val

def rotate(x,sc):
    a,b=x.float().chunk(2,-1)
    s,c=sc
    return torch.cat((a*c-b*s,b*c+a*s),-1).half()

def attention(x,w,sc):
    b,n,_=x.shape
    h=w['attn_q_norm'].numel()
    y=norm(x,w['attn_norm']).half()
    def proj(name):
        return F.linear(y,w['attn_'+name]).view(b,n,-1,h).transpose(1,2)
    q=rotate(norm(proj('q'),w['attn_q_norm']),sc)
    k=proj('k')
    v=norm(proj('v') if 'attn_v' in w else k).half()
    k=rotate(norm(k,w['attn_k_norm']),sc)
    repeat=q.shape[1]//k.shape[1]
    out=F.scaled_dot_product_attention(q,k.repeat_interleave(repeat,1),v.repeat_interleave(repeat,1),
                                       is_causal=True,scale=1.)
    return out.transpose(1,2).reshape(b,n,-1)

def forward(x,a,w):
    y=x+norm(F.linear(a,w['attn_output']),w['post_attention_norm'])
    z=norm(y,w['ffn_norm']).half()
    hidden=F.gelu(F.linear(z,w['ffn_gate']),approximate='tanh')*F.linear(z,w['ffn_up'])
    down=F.linear(hidden,w['ffn_down'])
    return (y+norm(down,w['post_ffw_norm']))*w['layer_output_scale']

@torch.no_grad()
def cache():
    start=time.time()
    meta=json.loads((OUT/'tokenizer.json').read_text())
    assert check()==meta['data'] and meta['base']==weights().name
    data=[];labels=[]
    prefix=meta['labels']['both'][:-2]
    for split in ['train','validation']:
        rows=read(DATA/(split+'.jsonl'))
        tokens=json.loads((OUT/(split+'.tokens.json')).read_text())
        assert len(rows)==len(tokens)
        for seq,row in zip(tokens,rows):
            label=json.loads(row['messages'][2]['content'])['route']
            assert prefix==meta['labels'][label][:-2]
            # /apply-template omits the tokenizer's automatic BOS.
            data.append(([] if seq[0]==2 else [2])+seq+prefix)
            labels.append(ROUTES.index(label))
    print('Reading',len(data),'examples',prefix,flush=True)
    g=gguf.GGUFReader(str(weights()))
    assert g.get_field("tokenizer.ggml.bos_token_id").contents()==2
    ts={t.name:t for t in g.tensors}
    assert len([k for k in ts if k.endswith('.ffn_down.weight')])==48
    pos=torch.tensor([len(r)-1 for r in data],device=D)
    L=int(pos.max())+1
    ids=np.array([r+[0]*(L-len(r)) for r in data])
    assert L<=1024
    t=ts['token_embd.weight']
    voc,ix=np.unique(ids.flatten(),return_inverse=True)
    def emb(i):
        return torch.from_numpy(gguf.dequantize(t.data[i],t.tensor_type)).to(D)
    x=emb(voc)[torch.tensor(ix.reshape(ids.shape),device=D)]*(3840**.5)
    head=emb([meta['labels'][r][-2] for r in ROUTES])
    scales=matrix(ts['rope_freqs.weight'])
    print('Input',x.shape,'Time',round(time.time()-start,2),flush=True)
    for i in range(48):
        prefix=f'blk.{i}.'
        w={k[len(prefix):-7]:matrix(t) for k,t in ts.items() if k.startswith(prefix)}
        h=w['attn_q_norm'].numel()
        base=10000 if h==256 else 1000000
        omega=base**(-torch.arange(0,h,2,device=D).float()/h)
        if h==512:omega/=scales
        phase=torch.arange(L,device=D).float()[:,None]*omega
        sc=phase.sin(),phase.cos()
        chunks=[]
        for j,batch in enumerate(x.split(8)):
            attn=attention(batch,w,sc)
            if i==47:
                chunks.append(attn[torch.arange(len(batch),device=D),pos[8*j:8*j+len(batch)]])
            else:batch.copy_(forward(batch,attn,w))
        assert torch.isfinite(x).all(),i
        print(i,round(time.time()-start,2),'s',round(x.std().item(),4),'maxGB',round(torch.cuda.max_memory_allocated()/1e9,2),flush=True)
    w['output_norm']=matrix(ts['output_norm.weight'])
    result={'x':x[torch.arange(len(data),device=D),pos].cpu(),'a':torch.cat(chunks).cpu(),
            'head':head.cpu(),'labels':torch.tensor(labels),'w':{k:v.cpu() for k,v in w.items() if k in {
            'attn_output','post_attention_norm','ffn_norm','ffn_down','ffn_up','ffn_gate','post_ffw_norm','layer_output_scale','output_norm'}},
            'base':meta['base'],'data':meta['data']}
    torch.save(result,OUT/'frozen.pt')

if __name__=='__main__':
    cache()
