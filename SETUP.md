# 飞书产品需求识别助手 — 启动指南

## 第一步：安装依赖

```bash
cd ~/claude-projects/飞书-产品需求识别助手
python3.14 -m pip install -r requirements.txt
```

## 第二步：启动服务

```bash
python3.14 -m uvicorn app.main:app --reload
```

看到 `Uvicorn running on http://127.0.0.1:8000` 即成功。

## 第三步：内网穿透（让飞书能访问你的本地服务）

新开一个终端窗口，运行：

```bash
ngrok http 8000
```

复制 `https://xxxx.ngrok-free.app` 这个地址（后续要填到飞书开放平台）。

## 第四步：配置飞书开放平台

1. 进入 [飞书开放平台](https://open.feishu.cn/app) → 找到你的应用
2. **事件订阅** → 请求地址填：`https://xxxx.ngrok-free.app/webhook/feishu`
3. 订阅事件：`im.message.receive_v1`（接收消息）
4. **机器人** → 确保已开启机器人能力
5. **权限管理** → 申请以下权限：
   - `im:message`
   - `im:message:send_as_bot`
   - `im:resource`（下载文件）
   - `bitable:app`（多维表格）
   - `drive:drive`（云盘）
   - `docx:document`（飞书文档）

## 第五步：测试

在飞书里找到你的机器人，发送任意消息，应该收到欢迎卡片。
上传一个录音文件（m4a/mp3，< 25MB），等待转文字结果。

## 修改 AI 判断标准（无需改代码）

- **有效需求标准**：编辑 `config/criteria/valid_requirements.yaml`
- **提示词调整**：编辑 `config/prompts/` 目录下的 `.txt` 文件
- 修改后重启服务即生效：`Ctrl+C` 后重新运行启动命令

## 生产部署（Zeabur）

1. 注册 [Zeabur](https://zeabur.com)，连接 GitHub 仓库
2. 创建服务，导入此项目
3. 在 Zeabur 环境变量中填写 `.env` 里的所有内容
4. Zeabur 会自动给你一个 HTTPS 域名，填到飞书开放平台的 Webhook 地址
