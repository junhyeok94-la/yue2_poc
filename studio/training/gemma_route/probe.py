from common import *
schema=json.loads((DATA/'manifest.json').read_text('utf8'))['schema']
def answer(msg,scale=None):
    body=dict(messages=msg,model='gemma4',temperature=0,max_tokens=48,seed=124,
        chat_template_kwargs={'enable_thinking':False},response_format={'type':'json_schema',
        'json_schema':dict(name='route',strict=True,schema=schema)})
    if scale is not None:body.update(lora=[dict(id=0,scale=scale)])
    return post('/v1/chat/completions',body)['choices'][0]['message']['content']
if __name__=="__main__":
    with server('probe',True):
        for r in read(DATA/'train.jsonl')[:4]:
            out=answer(r['messages'][:2])
            print(repr(out),tokenize(out))
        for q in ['{"route":"','{"route": "','{\n  "route": "','{ "route": "']:
            print(repr(q),tokenize(q))
