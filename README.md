# 小吱 AI CLI

小吱 AI 的 Codex 插件与命令行工具，支持短剧项目管理、剧本与分镜拆解、素材搜索、图片和视频生成、智能剪辑及积分查询。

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

## 最新功能

- **搜索公共素材和相似角色**。用文字、HTTP(S) 参考图或两者组合搜索角色造型、场景、道具，也可按五官描述或参考图在 casting 角色库找相似角色。两种搜索都支持按标签筛选，登录后即可使用，无需项目 ID。
- **查看项目图片与媒体详情**。按类别查询项目的角色头像、服装造型、场景或道具图片，默认读取该类别的全部分页。搜索和图片列表在聊天中显示文字清单，并提供本地浏览器图集链接。含视频的结果可在浏览器详情页播放。
- **上传资产与分镜提示词模板**。分别上传拆资产和拆分镜的 ZIP 模板，可传 `--file` 指定文件，或用 `--choose-file` 打开本机文件选择器。Codex 中的模板选择、资产核对和生成参数等交互卡也提供浏览器入口。
- **查看和重新生成分镜剧本**。按集查看分镜草稿、同步状态和逐镜引用素材。可沿用已有模板重新生成指定集或整部剧，先预览范围，再加 `--confirm` 提交。
- **智能剪辑**。按剧本和指定顺序的视频分镜生成成片，支持查询进度、查看原剧本和分镜、批量下载成片及可用的 ZIP 文件。提交按输入视频总时长计费。
- **查询账户积分消耗**。查看当前账号可见范围内的累计消耗、任务数和积分上限，按日期查看消费明细。默认生成本地 HTML 报表，也可用 `--json` 获取明细数据。

### CLI 示例

登录后，在仓库根目录运行以下命令。示例中的项目 ID `42` 请替换为实际项目 ID。

```sh
CLI=./plugins/xiaozhi/skills/xiaozhi/bin/lbkz-ai

# 搜索场景和相似角色
"$CLI" asset search-media-list --library-type 2 --text '雨夜的老街' --page-size 10
"$CLI" asset search-character-by-facial --query-text '浓眉、方脸' --limit 5

# 查看项目角色图片，以及第 1 集的分镜草稿
"$CLI" asset image-list --project-id 42 --library-type 1
"$CLI" script storyboard-detail --project-id 42 --episode-number 1

# 预览重新生成第 1、3 集分镜的范围
"$CLI" script regenerate --project-id 42 --episode-numbers '[1,3]'

# 查看智能剪辑可用的视频分镜与已有成片
"$CLI" smartclip sources --project-id 42
"$CLI" smartclip list --project-id 42

# 查看账户积分消耗报表
"$CLI" credits usage
```

用 `"$CLI" schema` 查看命令参数，或在 `schema` 后加命令名，例如 `"$CLI" schema smartclip create`。完整流程见 [CLI 使用手册](plugins/xiaozhi/skills/xiaozhi/cli/README.md)。

## CLI 可调用命令

小吱 AI CLI v0.1.19 的 `schema` 列出以下 47 个命令。

| 类别 | 功能 | 命令 |
| --- | --- | --- |
| 登录 | 登录小吱账号 | `login` |
| 项目 | 查询、创建和编辑制作项目 | `project list`、`project create`、`project edit` |
| 分集 | 查询项目分集列表 | `episode list` |
| 剧本与提示词 | 查看可用模板和绑定设置、上传通用模板、换绑模板、创建及预览自动化剧本 | `script skills`、`script upload-prompt`、`script bind-prompts`、`script prompt-settings`、`script create`、`script preview`、`script asset-prompts`、`script storyboard-prompts` |
| 提示词模板上传 | 分别上传拆资产和拆分镜的 ZIP，支持本机文件选择器 | `script upload-asset-prompt`、`script upload-storyboard-prompt` |
| 剧本资产 | 查看、核对、确认、编辑和删除资产草稿 | `script asset-list`、`script asset-review-list`、`script confirm-assets`、`script edit-asset`、`script delete-asset` |
| 分镜 | 按集查看分镜草稿和逐镜引用素材，重新生成指定集或整部剧的分镜 | `script storyboard-detail`、`script regenerate` |
| 资产查询 | 查看项目资产草稿和角色造型 | `asset draft-list`、`asset appearance-list` |
| 项目图片 | 查看角色头像、服装造型、场景及道具图片，打开本地浏览器图集 | `asset image-list` |
| 素材搜索 | 用文字或参考图搜索公共角色造型、场景和道具，或按五官搜索相似角色 | `asset search-media-list`、`asset search-character-by-facial` |
| 图片 | 生成项目或草稿资产图片、做 3 倍超分、查询生成状态 | `image generate`、`image generate-asset`、`image upscale`、`image status` |
| 视频 | 核对分镜引用素材、生成视频、擦除字幕、增强画质、查询生成状态 | `video shot-assets`、`video generate`、`video erase-subtitles`、`video enhance`、`video status` |
| 智能剪辑 | 查看可用视频分镜，按剧本和分镜顺序提交剪辑，查询成片列表及详情，批量下载成片和可用的 ZIP | `smartclip sources`、`smartclip create`、`smartclip list`、`smartclip detail`、`smartclip download` |
| 模型 | 查看可用图片和视频模型及积分定价 | `model list`、`model images`、`model videos`、`model pricing` |
| 积分 | 查询项目积分额度与用量，按日期查看账户积分消耗明细并生成 HTML 报表 | `credits project`、`credits usage` |
