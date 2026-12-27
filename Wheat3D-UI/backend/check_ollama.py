from __future__ import annotations
import json
import urllib.request

BASE = "http://127.0.0.1:11434"
MODEL = "qwen3:8b"

print("[1/3] 检查 Ollama 服务...")
try:
    with urllib.request.urlopen(BASE + "/api/tags", timeout=3) as r:
        data = json.loads(r.read().decode("utf-8"))
except Exception as exc:
    raise SystemExit(f"失败：无法连接 {BASE}。请先启动 Ollama。\n{exc}")

models = [str(x.get("name") or x.get("model") or "") for x in data.get("models", [])]
print("已安装模型：", models or "无")
if MODEL not in models and MODEL + ":latest" not in models:
    raise SystemExit(f"[2/3] 未找到 {MODEL}。请运行：ollama pull {MODEL}")
print(f"[2/3] 已找到 {MODEL}")

payload = json.dumps({
    "model": MODEL,
    "messages": [{"role": "user", "content": "只回复：Wheat3D 本地模型测试成功"}],
    "stream": False,
    "think": False,
    "keep_alive": "5m",
    "options": {"temperature": 0.1, "num_ctx": 4096},
}, ensure_ascii=False).encode("utf-8")
req = urllib.request.Request(BASE + "/api/chat", data=payload, headers={"Content-Type": "application/json"}, method="POST")
print("[3/3] 正在调用本地模型，首次加载可能需要几秒...")
try:
    with urllib.request.urlopen(req, timeout=120) as r:
        data = json.loads(r.read().decode("utf-8"))
    print((data.get("message") or {}).get("content") or "模型返回为空")
except Exception as exc:
    raise SystemExit(f"模型调用失败：{exc}")
