import llm_client
import asyncio


async def main():
    history= []
    for i in range(2):
        question=input("Вопрос, надо сделать их пустыми по факту уже - ")
        history.append({"role": "user", "content" : question})
        answer = await llm_client.generate_reply(history)
        print(answer)
        history.append({"role": "assistant", "content" : answer})


    print(history)

asyncio.run(main())

