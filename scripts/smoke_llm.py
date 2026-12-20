"""One minimal synthetic capability call; no Telegram connection or customer data."""
import asyncio
import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from openai import AsyncOpenAI as AsyncClient
from app.config import Config

async def main():
    c=Config.from_env()
    async with AsyncClient(api_key=c.api_key,base_url=c.base_url,timeout=45,max_retries=0) as client:
        try:
            response=await client.chat.completions.create(model=c.model,messages=[{'role':'user','content':'Call ping with value ok.'}],tools=[{'type':'function','function':{'name':'ping','parameters':{'type':'object','properties':{'value':{'type':'string'}},'required':['value']}}}],max_completion_tokens=80)
            m=response.choices[0].message
            print(json.dumps({'model':c.model,'endpoint':'chat.completions','success':True,'native_tool_calls':bool(m.tool_calls),'finish_reason':response.choices[0].finish_reason}))
        except Exception as exc:
            print(json.dumps({'model':c.model,'success':False,'error_type':type(exc).__name__,'status_code':getattr(exc,'status_code',None)}))
            raise SystemExit(1)

if __name__=='__main__': asyncio.run(main())
