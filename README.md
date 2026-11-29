# 小吱 AI CLI

小吱 AI 的 Codex 插件与命令行工具，支持短剧分镜、项目资产管理及图片和视频生成。

## 在 Codex 中安装

需要支持 `codex plugin` 命令的 Codex CLI、Git、Python 3.9 或更高版本，以及桌面浏览器。以下步骤适用于 macOS、Linux 和 WSL。

1. 克隆仓库，在仓库根目录添加插件市场并安装小吱。

   ```sh
   git clone https://github.com/lbkz-sdu/dazhi-ai.git
   cd dazhi-ai
   codex plugin marketplace add "$PWD"
   codex plugin add xiaozhi@lbkz
   ```

2. 在同一目录启动登录窗口，用你的小吱账号在浏览器中登录。

   ```sh
   python3 plugins/xiaozhi/skills/xiaozhi/login_dialog.py
   ```

3. 登录后新建 Codex 对话，输入「小吱」即可调用插件。

已下载 ZIP 的用户可查看 [ZIP 安装说明](INSTALL.md)。如果 Codex CLI 尚未安装，可参考 [Codex CLI 官方指南](https://developers.openai.com/codex/cli)。

## CLI 可调用命令

小吱 AI CLI v0.1.19 的 `schema` 列出以下 34 个命令。

| 类别 | 命令 |
| --- | --- |
| 登录 | `login` |
| 项目 | `project list`、`project create`、`project edit` |
| 分集 | `episode list` |
| 剧本与提示词 | `script skills`、`script upload-prompt`、`script bind-prompts`、`script prompt-settings`、`script create`、`script preview`、`script asset-prompts`、`script storyboard-prompts` |
| 剧本资产 | `script asset-list`、`script asset-review-list`、`script confirm-assets`、`script edit-asset`、`script delete-asset` |
| 资产查询 | `asset draft-list`、`asset appearance-list` |
| 图片 | `image generate`、`image generate-asset`、`image upscale`、`image status` |
| 视频 | `video shot-assets`、`video generate`、`video erase-subtitles`、`video enhance`、`video status` |
| 模型与积分 | `model list`、`model images`、`model videos`、`model pricing`、`credits project` |
