import json
import time
import urllib.request

url = "https://maas.yicloud.com.cn/v1/chat/completions"
api_key = "sk-nYvTXMnrs-Tl6LdnqK0URA"
payload = {
    "model": "m-20261203182416-42p9p/models",
    "messages": [{"role": "user", "content": "用三句话解释什么是 Kubernetes 调度器。"}],
    "max_tokens": 256,
    "temperature": 0.6,
    "stream": True,
}
request = urllib.request.Request(
    url,
    data=json.dumps(payload).encode("utf-8"),
    headers={
        "Content-Type": "application/json; charset=utf-8",
        "Authorization": f"Bearer {api_key}",
        "Accept": "text/event-stream",
    },
    method="POST",
)
start = time.perf_counter()
first_content = None

with urllib.request.urlopen(request, timeout=600) as response:
    for raw_line in response:
        line = raw_line.decode("utf-8").strip()
        if not line.startswith("data: ") or line == "data: [DONE]":
            continue
        event = json.loads(line[6:])
        choices = event.get("choices", [])
        if not choices:
            continue
        content = choices[0].get("delta", {}).get("content", "")
        if content:
            now = time.perf_counter()
            if first_content is None:
                first_content = now
                print(f"\nTTFT (首段文本): {first_content - start:.3f} 秒")
            print(content, end="", flush=True)

end = time.perf_counter()
print(f"\n总耗时: {end - start:.3f} 秒")
if first_content is None:
    print("本次响应没有收到文本内容；请检查服务日志和响应格式。")
