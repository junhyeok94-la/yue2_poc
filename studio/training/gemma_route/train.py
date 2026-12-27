"""Gemma 4 12B: conditional SFT on the single route token under the four-value JSON grammar."""
from common import *
from features import norm
import torch,gguf
import torch.nn as nn
import torch.nn.functional as F
import numpy as np
from safetensors.torch import save_file

RANK=8
ALPHA=16.
EPOCHS=20
SEED=124
TARGETS=("attn_output","ffn_down")
def export(params,metadata):
    file=OUT/"music-tools-v2.gguf"
    writer=gguf.GGUFWriter(str(file),'gemma4')
    writer.add_type('adapter')
    writer.add_name("Han Sojeol Gemma4 12B tool route")
    writer.add_string('adapter.type','lora')
    writer.add_float32('adapter.lora.alpha',ALPHA)
    for key in TARGETS:
        for suffix in ('a','b'):
            tensor=params[key+'_'+suffix]
            writer.add_tensor('blk.47.'+key+'.weight.lora_'+suffix,tensor.numpy().astype(np.float16))
    writer.write_header_to_file()
    writer.write_kv_data_to_file()
    writer.write_tensors_to_file()
    writer.close()
    save_file(params,OUT/'route-lora.safetensors',metadata={'config':json.dumps(metadata)})
    g=gguf.GGUFReader(str(file))
    assert len(g.tensors)==len(TARGETS)*2

def train():
    torch.manual_seed(SEED)
    torch.set_float32_matmul_precision("high")
    c=torch.load(OUT/'frozen.pt',map_location='cpu',weights_only=True)
    assert c['data']==check() and c['base']==weights().name
    w={k:v.cuda().float() for k,v in c['w'].items()}
    x,a,head=(c[k].cuda().float() for k in ('x','a','head'))
    labels=c['labels'].cuda()
    assert labels.numel()==256
    params=nn.ParameterDict()
    for n in TARGETS:
        o,h=w[n].shape
        params[n+'_a']=nn.Parameter(torch.randn(RANK,h,device='cuda')/h**.5)
        params[n+'_b']=nn.Parameter(torch.zeros(o,RANK,device='cuda'))
    def linear(n,z):
        y=F.linear(z,w[n])
        if n in TARGETS:
            y=y+F.linear(F.linear(z,params[n+'_a']),params[n+'_b'])*(ALPHA/RANK)
        return y
    def logits(ids):
        y=x[ids]+norm(linear("attn_output",a[ids]),w["post_attention_norm"])
        z=norm(y,w["ffn_norm"])
        hid=F.gelu(linear("ffn_gate",z),approximate="tanh")*linear("ffn_up",z)
        out=(y+norm(linear("ffn_down",hid),w["post_ffw_norm"]))*w['layer_output_scale']
        return 30*torch.tanh(F.linear(norm(out,w['output_norm']),head)/30)
    @torch.no_grad()
    def measure(ids):
        s=logits(ids)
        return dict(loss=round(F.cross_entropy(s,labels[ids]).item(),6),
                    correct=(s.argmax(-1)==labels[ids]).sum().item(),
                    counts=torch.bincount(s.argmax(-1),minlength=4).tolist())
    train_ids=torch.arange(224,device='cuda')
    val_ids=torch.arange(224,256,device='cuda')
    optim=torch.optim.AdamW(params.parameters(),lr=0.00035,weight_decay=.01)
    history=[]
    best=None
    # Fix the objective and checkpoint criterion before evaluating any held-out test prompt.
    for epoch in range(EPOCHS+1):
        if epoch:
            for ids in torch.randperm(224,device="cuda").split(32):
                optim.zero_grad(set_to_none=True)
                loss=F.cross_entropy(logits(ids),labels[ids],label_smoothing=.03)
                loss.backward()
                nn.utils.clip_grad_norm_(params.parameters(),1.0,error_if_nonfinite=True)
                optim.step()
        t,v=measure(train_ids),measure(val_ids)
        history.append(dict(epoch=epoch,train=t,validation=v))
        print(epoch,t['correct'],t['loss'],v['correct'],v['loss'],v['counts'],flush=True)
        if epoch and (best is None or v['loss']<history[best]['validation']['loss']):
            best=epoch
            state={k:p.detach().cpu().contiguous().clone() for k,p in params.items()}
    info=dict(data=check(),model=MODEL,base=c['base'],routes=ROUTES,rank=RANK,alpha=ALPHA,targets=TARGETS,
              trainable=sum(p.numel() for p in params.values()),seed=SEED,lr=0.00035,batch=32,epochs=EPOCHS,best=best,
              criterion="minimum validation conditional cross entropy",history=history)
    export(state,info)
    write(OUT/'training.json',info)
    print('selected',best,info['trainable'])
if __name__=='__main__':
    train()
