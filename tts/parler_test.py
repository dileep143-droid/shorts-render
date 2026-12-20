# 20 Dec: free Indic Parler-TTS test (CPU) - lines from R2, WAVs to R2
import os,json,boto3,torch,soundfile as sf,time
from parler_tts import ParlerTTSForConditionalGeneration
from transformers import AutoTokenizer
s3=boto3.client('s3',endpoint_url=os.environ['EP'],aws_access_key_id=os.environ['AK'],aws_secret_access_key=os.environ['SK'],region_name='auto'); B=os.environ['BK']
job=json.loads(s3.get_object(Bucket=B,Key=os.environ['JOB'])['Body'].read())
M='ai4bharat/indic-parler-tts'; torch.set_num_threads(os.cpu_count())
model=ParlerTTSForConditionalGeneration.from_pretrained(M).eval()
tok=AutoTokenizer.from_pretrained(M); dtok=AutoTokenizer.from_pretrained(model.config.text_encoder._name_or_path)
print('loaded',flush=True)
for n,(text,desc) in enumerate(job['lines'],1):
    t0=time.time(); d=dtok(desc,return_tensors='pt'); p=tok(text,return_tensors='pt')
    torch.manual_seed(7)
    with torch.no_grad():
        g=model.generate(input_ids=d.input_ids,attention_mask=d.attention_mask,prompt_input_ids=p.input_ids,prompt_attention_mask=p.attention_mask)
    a=g.cpu().numpy().squeeze(); f=f'c{n:02d}.wav'; sf.write(f,a,model.config.sampling_rate)
    s3.upload_file(f,B,job['out']+f); print(n,'ok seconds',round(len(a)/model.config.sampling_rate,1),'took',round(time.time()-t0),flush=True)
print('DONE',flush=True)
