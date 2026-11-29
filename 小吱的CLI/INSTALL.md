# 安装小吱 AI

把这个 ZIP 发给 Codex，并输入「请安装这个小吱插件」。在弹出的登录窗口中输入你自己的小吱账号和密码。

收到用户的安装请求后，请把完整 ZIP 解压到用户自己的持久目录（例如 ~/.local/share/lbkz-ai/marketplace/0.1.19-production），包括隐藏的 .agents 和 .codex-plugin。以下命令在解压根目录运行。使用装有 Codex CLI、Python 3.9+ 和桌面浏览器的 macOS、Linux 或 WSL 环境。

```sh
codex plugin marketplace add "$PWD"
codex plugin add xiaozhi@lbkz
python3 plugins/xiaozhi/skills/xiaozhi/login_dialog.py
```

每步成功再执行下一步。安装后主动启动登录窗口并等待脚本退出。窗口通过本机默认浏览器显示。默认服务地址为 https://ai-api.haokanju.cn，使用该环境时只需输入账号和密码。显式设置 LBKZ_AI_BASE_URL 时优先使用该变量。不要在聊天中索要密码、读取或打印会话文件。如果浏览器未自动打开，把脚本输出的本机链接提供给用户。成功、取消和超时需要分别反馈。安装成功但登录未完成时可以单独重开登录窗口。重新加载插件或新建对话后，用“小吱”调用。
