from openai import OpenAI

# 请将{{your api key}}替换为你的API密钥
api_key = 'sk-nYvTXMnrs-Tl6LdnqK0URA'

if __name__ == '__main__':
    client = OpenAI(
        base_url="https://maas.yicloud.com.cn/v1",
        api_key=api_key,
    )
    completion = client.chat.completions.create(
        model="m-20261203182416-42p9p/models",
        messages=[{
            "role": "system",
            "content": "You are a helpful assistant."
        },
            {"role": "user",
             "content": "Give me a python code to print 'Hello, World!'"}]
    )
    print(completion.choices[0].message.content)


#  curl.exe --location "https://maas.yicloud.com.cn/v1/chat/completions" `
#  --header "Authorization: Bearer sk-nYvTXMnrs-Tl6LdnqK0URA" `
#  --header "Content-Type: application/json; charset=utf-8" `
#  --data "{\"model\":\"m-20261203182416-42p9p/models\",\"stream\":true,\"temperature\":0.6,\"messages\":[{\"role\":\"user\",\"content\":\"用一句话介绍你自己\"}]}"
