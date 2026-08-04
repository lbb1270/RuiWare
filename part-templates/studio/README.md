# Part Template Studio

独立的零部件模板代码生成与实例测试工具，所有模板、实例和测试产物均直接写入上级 `part-templates/` 目录。

```powershell
cd part-templates\studio
$env:OPENAI_API_KEY = "你的 OpenAI API Key" # 使用 Codex 生成时需要
# 可选：$env:RUIWARE_CODEX_MODEL = "你的可用代码模型"
python server.py
```

打开 <http://127.0.0.1:4260>。

未设置 `OPENAI_API_KEY` 时，模板编辑和实例生成仍可用。也可以在页面右上角点击“API 配置”，输入 Responses API 地址、API Key 和模型名称后测试连接；密钥仅保存在当前 Studio 服务进程内，不写入文件。
