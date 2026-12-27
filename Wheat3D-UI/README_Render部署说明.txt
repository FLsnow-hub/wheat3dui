麦穗智维 Wheat3D —— Render 可部署版
====================================

一、这个包已经替你处理好了什么

【本次修正】
Render 首次构建若出现 “No matching distribution found for numpy==2.5.1”，原因是容器使用 Python 3.11，而 NumPy 2.5.1 要求 Python >=3.12。
本修正版已将 NumPy 固定为 1.26.4，与 Python 3.11 和 Open3D 0.19.0 更稳妥兼容；同时限制 BLAS/OpenMP 线程数，尽量降低 512MB 免费实例的内存压力。

1. 增加 Dockerfile，可直接用 Render 的 Docker Web Service 部署。
2. 前端和 FastAPI 后端合并为“同一个 Render 服务、同一个网址”。
3. 所有前端 API 地址已由 http://127.0.0.1:8000 改成同源 /api/...，无需再改网址。
4. FastAPI 已增加前端静态页面托管：首页访问 / 就直接显示 Wheat3D 网站。
5. 删除了原工程里的真实 .env，避免把 API Key 上传到 GitHub。
6. 清空了历史 uploads / outputs / exports 和旧 wheat3d.db，首次启动会自动创建干净数据库。
7. 默认关闭 Render 上不可用的本地 Ollama 和未配置的在线模型，AI 助手会立即使用“任务感知规则兜底”，不会卡在本地模型连接。
8. WheatPC 工程代码保留，但未打包 PyTorch 和训练权重；当前 Open3D 主流程可独立运行。

二、上传 GitHub 时最重要的一点
解压本压缩包后，进入解压出来的文件夹，Ctrl+A 选中“里面的内容”上传到 GitHub 仓库根目录。

GitHub 仓库首页必须直接看到：

Dockerfile
render.yaml
.dockerignore
README_Render部署说明.txt
backend/
frontend/

不要让 GitHub 首页只看到一个“Wheat3D_Render可部署版”文件夹，否则 Render 找不到 Dockerfile。

三、Render 创建方式
1. Render -> New -> Web Service
2. 连接刚才的 GitHub 仓库
3. Runtime / Language 选择 Docker
4. Plan 选择 Free
5. Environment Variables 暂时全部不填
6. 点击 Deploy Web Service

部署完成后网址类似：
https://wheat3d.onrender.com

健康检查：
https://你的Render网址/api/health

四、AI 助手
当前 Render 版默认：
- Ollama：关闭（Render 免费实例没有本地 Ollama）
- OpenAI 在线模型：关闭（没有把任何真实 Key 打进代码）
- 任务感知规则助手：可用

如果以后你自己要启用在线模型，在 Render -> Environment 中设置：
OPENAI_ENABLED=true
AI_PROVIDER_PRIORITY=openai
AI_API_KEY=你自己的API Key
AI_BASE_URL=对应API地址
AI_MODEL=对应模型名

不要把真实 API Key 写进 GitHub。

五、Render Free 必须知道的限制
1. 空闲后服务会休眠，第一次重新访问可能等待几十秒。
2. 免费实例的本地磁盘不是永久存储。
3. 因此 Render 重启/重新部署/实例重建后：
   - SQLite 中历史任务可能丢失；
   - 用户上传的点云可能丢失；
   - outputs / exports 文件可能丢失。
4. 对比赛“打开网站 -> 上传样本 -> 当次分析 -> 查看结果/导出”的演示流程没有问题；
   不适合把 Render Free 当作长期科研数据仓库。

六、如果部署时报错
重点看 Render Logs 最后 30~50 行。
如果出现 Out of memory / exceeded memory：Open3D 在 512MB 免费实例上可能偏紧，需减小点云规模或升级实例。

七、当前目录说明
backend/   FastAPI + SQLite + Open3D + AI/补全框架
frontend/  Web 页面和示例点云
Dockerfile Render 容器构建与启动配置
render.yaml 可选的 Render Blueprint 配置
