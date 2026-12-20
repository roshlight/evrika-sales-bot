import os
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()


client = OpenAI(api_key=os.getenv("China_KEY"), base_url=os.getenv("China_URL"))



ans=input("Что хотите спрсоить у гптшки?")

response = client.responses.create(

    model=os.getenv("LLM_MODEL"),
    input=ans,

)

print(response.output_text)
