# AI 聊天壳（手机可用）

一个单文件的 AI 聊天网页，部署到 Cloudflare Worker（免费）后，用 iPhone Safari 打开即可，
可「添加到主屏幕」当 App 用。支持流式打字、多模型切换、深色 iMessage 风格界面、
DeepSeek 等模型的「思考过程」展示、系统提示词与温度设置、对话本地保存。

接口走 `https://cavoti.com/v1`（OpenAI 兼容）。**密钥藏在 Worker 服务器端，网页源码里看不到。**

## 为什么用 Worker 而不是纯 GitHub Pages

cavoti 接口不返回 CORS 头，浏览器会拦截「网页 → 接口」的跨域直连，
所以纯静态页（GitHub Pages）打不开。Worker 既当网页、又在服务器端转发接口，
浏览器只和自己同源通信，绕开 CORS，同时把密钥留在服务器端，更安全。

## 部署步骤（约 5 分钟，一次搞定）

1. 注册并登录 Cloudflare（免费）：https://dash.cloudflare.com
2. 左侧 **Workers & Pages** → **Create** → **Create Worker** → 起个名字 → **Deploy**。
3. 点 **Edit code**，把本目录 `worker.js` 的**全部内容**粘贴进去，覆盖原有代码。
4. 把代码里这一行的 `PUT_YOUR_KEY_HERE` 换成你的密钥：
   ```js
   const DEFAULT_KEY = "PUT_YOUR_KEY_HERE";
   ```
   （更安全的做法：留空不填，改到 Worker 的 **Settings → Variables and Secrets**，
   新建一个 Secret，名字填 `CAVOTI_KEY`，值填密钥。代码会优先读它。）
5. **Deploy**。你会得到一个网址，形如 `https://你的名字.你的账号.workers.dev`。
6. iPhone Safari 打开这个网址 → 分享按钮 → **添加到主屏幕**。完成。

## 换密钥 / 换接口

- 换密钥：改 `DEFAULT_KEY` 或那个 `CAVOTI_KEY` Secret，重新 Deploy。
- 换接口地址：改文件顶部的 `UPSTREAM`。

## 可选模型

下拉里已内置：gpt-5.6 系列、claude-sonnet-5 / opus-4-8、deepseek-v4-pro/flash、
glm-5.2、kimi-k2.7-code、qwen3.7-plus、minimax-m3 等。想加删改，编辑 `worker.js`
里 `MODELS` 那个数组即可。
