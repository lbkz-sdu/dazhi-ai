# 小吱 AI 插件 0.1.41 · 正式版

每次查看项目角色、场景和道具图片，小吱都会重新查询，按本次结果生成带图号的预览表。图片自动保存至已安装插件的 `downloads/images/`，经服务端确认未变的图片直接复用。正式服务地址为 `https://ai-api.haokanju.cn`。

资产确认表会在每套角色造型、场景和道具行内显示下载到本机的图片。缺图或下载失败时，对应条目会显示原因。

## 安装

请在自己的电脑上使用支持 `codex plugin` 的 Codex CLI、Python 3.9 或以上版本和桌面浏览器。支持 macOS、Linux 和 WSL。将 ZIP 完整解压到长期保留的目录，包括隐藏的 `.agents` 和 `.codex-plugin`。在含本 README 的目录打开终端并运行以下命令。

```sh
codex plugin marketplace add "$PWD"
codex plugin add xiaozhi@lbkz
codex plugin list --marketplace lbkz --json
```

确认插件版本为 `0.1.41` 且 `enabled` 为 `true`。如果已经登记了其他目录的 lbkz 市场，需要切换时，可先执行 `codex plugin marketplace remove lbkz` 再运行以上安装命令。

## 登录和使用

在 Codex 新开对话，输入「小吱，帮我登录」，在弹出的本机浏览器窗口输入自己的正式账号和密码。无需手动配置服务地址。会话默认保存在自己电脑上的 `~/.config/lbkz-ai/session-production.json`。

登录后可以问「小吱，我有哪些功能？」或「小吱，列出我指定项目的角色、场景和道具图片」。查询范围以账号权限为准。如果正式服务的 `/cli/v1/feature/list` 返回 HTTP 404，请联系服务端负责人核对正式 CLI 路由。
