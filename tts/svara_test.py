# 20 Dec: free Svara TTS test (CPU) - reads job lines from R2, writes WAVs to R2
import os,json,boto3,torch,soundfile as sf,time
from transformers import AutoTokenizer, AutoModelForCausalLM
from snac import SNAC
s3=boto3.client('s3',endpoint_url=os.environ['EP'],aws_access_key_id=os.environ['AK'],aws_secret_access_key=os.environ['SK'],region_name='auto'); B=os.environ['BK']
job=json.loads(s3.get_object(Bucket=B,Key=os.environ['JOB'])['Body'].read())
M='kenpath/svara-tts-v1'; torch.set_num_threads(os.cpu_count())
tok=AutoTokenizer.from_pretrained(M); model=AutoModelForCausalLM.from_pretrained(M,torch_dtype=torch.float32).eval()
snac=SNAC.from_pretrained('hubertsiuzdak/snac_24khz').eval()
print('loaded',flush=True)
for n,(text,tag) in enumerate(job['lines'],1):
    t0=time.time()
    ids=tok(f"{job['speaker']}: {text} {tag}".strip(),return_tensors='pt').input_ids
    inp=torch.cat([torch.tensor([[128259]]),ids,torch.tensor([[128009,128260]])],1)
    with torch.no_grad():
        out=model.generate(inp,attention_mask=torch.ones_like(inp),max_new_tokens=1200,do_sample=True,temperature=0.6,top_p=0.95,repetition_penalty=1.1,eos_token_id=128258)
    gen=out[0,inp.shape[1]:]
    idx=(gen==128257).nonzero()
    if len(idx): gen=gen[idx[-1].item()+1:]
    codes=[t-128266 for t in gen.tolist() if t!=128258]; codes=codes[:len(codes)//7*7]
    if not codes: print(n,'no audio tokens',flush=True); continue
    l1,l2,l3=[],[],[]
    for i in range(len(codes)//7):
        c=codes[7*i:7*i+7]
        l1.append(c[0]); l2.append(c[1]-4096); l3+= [c[2]-2*4096,c[3]-3*4096]; l2.append(c[4]-4*4096); l3+=[c[5]-5*4096,c[6]-6*4096]
    try:
        with torch.no_grad(): a=snac.decode([torch.tensor(l1).unsqueeze(0),torch.tensor(l2).unsqueeze(0),torch.tensor(l3).unsqueeze(0)])
    except Exception as e: print(n,'decode error',str(e)[:100],flush=True); continue
    f=f'c{n:02d}.wav'; sf.write(f,a.squeeze().numpy(),24000)
    s3.upload_file(f,B,job['out']+f); print(n,'ok seconds',round(len(a.squeeze())/24000,1),'took',round(time.time()-t0),flush=True)
print('DONE',flush=True)
