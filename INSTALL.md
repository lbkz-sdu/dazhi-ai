# 安装小吱 AI

本版更新和使用示例见[小吱插件 README](plugins/xiaozhi/README.md)。

维护者构建时使用 `python3 plugin/build_zip.py 输出.zip --environment production`，测试包选择 `sit`。诊断命令 `python3 plugins/xiaozhi/skills/xiaozhi/bin/lbkz-ai login --check-connection` 显示环境、构建标识、服务地址及探测结果。Windows 用户在 WSL 内安装和运行。

## 安装步骤

收到用户的安装请求后，请把完整 ZIP 解压到用户自己的持久目录（例如 ~/.local/share/lbkz-ai/marketplace/0.1.52-production），包括隐藏的 .agents 和 .codex-plugin。以下命令在解压根目录运行。使用装有 Codex CLI、Python 3.9+ 和桌面浏览器的 macOS、Linux 或 WSL 环境。

```sh
codex plugin marketplace add "$PWD"
codex plugin add xiaozhi@lbkz
python3 plugins/xiaozhi/skills/xiaozhi/login_dialog.py
```

每步成功再执行下一步。安装后主动启动登录窗口并等待脚本退出。窗口通过本机默认浏览器显示。用户只需输入自己的账号和密码。不要在聊天中索要密码、读取或打印会话文件。如果浏览器未自动打开，把脚本输出的本机链接提供给用户。成功、取消和超时需要分别反馈。安装成功但登录未完成时可以单独重开登录窗口。重新加载插件或新建对话后，用“小吱”调用。
