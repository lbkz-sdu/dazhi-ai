# 安装小吱 AI

正式版为 `0.1.100`，SIT 测试版为 `0.1.100-sit`。本版剧本、模板和图片 STS 直传 TOS、重置失败剧本、分镜视频详情及成片操作示例见[小吱插件 README](plugins/xiaozhi/README.md)。通过 GitHub 安装正式版可参考[安装指南](guide.md)。

维护者构建时使用 `python3 plugin/build_zip.py 输出.zip --environment production`，测试包选择 `sit`。诊断命令 `python3 plugins/xiaozhi/skills/xiaozhi/bin/lbkz-ai login --check-connection` 显示环境、构建标识、服务地址及探测结果。Windows 用户在 WSL 内安装和运行。

安装后可问“小吱，我能用哪些功能？”，在功能清单中搜索或翻页。再问“小吱，列出我的制作项目”，缩窄窗口核对项目名称与详情。两项查询均按登录权限返回结果。

## 安装步骤

收到用户的安装请求后，请把完整 ZIP 解压到用户自己的持久目录（正式版可用 `~/.local/share/lbkz-ai/marketplace/0.1.100-production`，测试版可用 `~/.local/share/lbkz-ai/marketplace/0.1.100-sit`），包括隐藏的 .agents 和 .codex-plugin。以下命令在解压根目录运行。使用装有 Codex CLI、Python 3.9+ 和桌面浏览器的 macOS、Linux 或 WSL 环境。

```sh
codex plugin marketplace add "$PWD"
codex plugin add xiaozhi@lbkz
python3 plugins/xiaozhi/skills/xiaozhi/login_dialog.py
```

每步成功再执行下一步。安装后主动启动登录窗口并等待脚本退出。窗口通过本机默认浏览器显示。用户只需输入自己的账号和密码。不要在聊天中索要密码、读取或打印会话文件。如果浏览器未自动打开，把脚本输出的本机链接提供给用户。成功、取消和超时需要分别反馈。安装成功但登录未完成时可以单独重开登录窗口。重新加载插件或新建对话后，用“小吱”调用。

## 验证版本和功能

运行 `codex plugin list --marketplace lbkz --json` 核对已启用的插件版本，与包内 `plugins/xiaozhi/skills/xiaozhi/cli/release.json` 中的版本和环境对照。切换环境后先用对应环境的账号登录。问“小吱，成片有哪些功能？”，检查成片操作是否逐项列出。账号权限齐全时共九项，包括视频拼接、视频转码、添加水印、生成背景音乐 BGM 和视频翻译与配音。只展示当前环境已开放的入口。再选一个有多个原片文件夹的项目询问成片目录，核对选项是否与工作室中的文件夹名称一致。缩窄窗口后，点击列表左上角目录选择框内的空白处或右侧箭头，检查是否能展开全部目录。选中“添加水印”后，确认当前目录和结果条数显示在同一行，顶部没有单独的原片快捷按钮。切回原片并选片后，可在下方预览操作。

用 `python3 plugins/xiaozhi/skills/xiaozhi/bin/lbkz-ai schema final transcode` 核对视频转码。选片后点「视频转码」，直接预览选片、输出数量和积分，验证时点「取消」。升级前打开的转码卡请重新预览。需 Open 提供视频批次接口，并同步更新批次消费者。

用 `python3 plugins/xiaozhi/skills/xiaozhi/bin/lbkz-ai schema episode create` 核对「创建分镜集数」。该命令需要 Open 开放 `episode list` 和 `final episode-create`。可说“小吱，给《春日来信》创建第 7 集”，请替换为有权限的项目名和缺少的集号。看到选择卡后点「暂不创建」即可完成验证。安装验证期间不创建分集、不生成视频。

从 0.1.100 起，卡片沿用 0.1.99 的字号，列表可见高度上限由 990 像素提高到 1650 像素。普通列表每页最多 6 条，项目图片和生图提示词每页 6 行，音频编辑每页 5 条。表格过宽时拖动下方滑条查看其他列，长详情在卡片内滚动。试试“小吱，查看《雨过天晴》的资产列表”。角色每个造型一行，默认行高 90 像素。长内容点「展开」，待确认时点击单元格直接编辑，保存才提交。沿用 0.1.97 的 Open 接口和权限。升级后重新查询列表，旧卡保留原布局。安装验证时只查看 `schema script asset-review-list`。

从 0.1.97 起，资产表支持交互。试试“小吱，查看《雨过天晴》的资产列表”。在完整表格点击字段编辑，按行新增服装、子套或上传造型图，也可分享资产、确认生成资产。分享会覆盖项目公开链接的内容。确认生成推进剧本流程，模型生图需另行确认。新增和分享需同步部署 Open 的 `script add-asset`、`script share-assets`，造型图需 STS 和图片入库权限。旧服务按可用命令展示，单项查询只读。升级后重新获取卡片。安装时只查 `schema script asset-action` 和 `feature list`。

从 0.1.96 起只支持网页 STS，升级前先部署配套 Open。长期密钥仅由服务端保管，插件用当前登录会话换取临时凭证。剧本、模板 ZIP、智能剪辑正文、资产图片、生图和分镜参考图使用与网页相同的 STS 入口。成片 COS 不变。需配套 Open 开放插件鉴权、项目目录授权和地址校验。升级后用 `feature list` 核对 `tos_upload=sts-url-v1`，再用 `schema asset upload-image` 和 `schema script add-reference` 查看权限。安装检查不上传。缺少接口请升级 Open，取凭证返回 503 时检查服务端 STS 配置。

从 0.1.94 起，「自动化剧本」支持重置当前初始化失败的剧本。可说“小吱，预览重置《春日来信》”。先核对原文和模板，确认后才在原项目开始新的资产拆解。需配套 Open 的重置、预览、模板查询、文档签名接口和项目重置权限。安装时只用 `schema script reset` 核对入口，旧服务仍可查询进度。

从 0.1.93 起，剧本、智能剪辑正文和样本提示词 ZIP 由小吱从本机直传 TOS。需同步更新 Open 并配置目标桶的签名和读写权限。用 `schema script create`、`schema script upload-asset-prompt` 和 `schema smartclip create` 核对入口。旧服务缺少签名时相应命令不可用，升级后重新打开会话。安装验证时只查命令，不实际上传或生成。

从 0.1.92 起，试试“小吱，查看卡 1-6-5”或“只看小林的角色图”。用 `schema smartclip sources` 查看 `--storyboard-name`，用 `schema asset image-list` 查看 `--asset-name`、`--asset-id` 和 `--media-id`。单项只展示匹配的卡片。对话内视频无法播放时，请点击下方‘在浏览器打开同一张卡片’。精确筛选需同时更新 Open 和插件，旧服务拒绝参数时不改查整集或整类。

用 `python3 plugins/xiaozhi/skills/xiaozhi/bin/lbkz-ai schema video status` 检查 `result_card`。另用 `python3 plugins/xiaozhi/skills/xiaozhi/bin/lbkz-ai schema smartclip sources` 核对整集视频分页。可说“小吱，查看第 7 集所有分镜视频”，在同一张卡里每页看 6 个分镜，试试按镜号搜索和跳页。需要已有的视频分镜查询权限，无需生成视频。

也可说“小吱，看看第 7 集已有视频的分镜详情”，逐条查看提示词和参考资产。分镜视频生成成功后直接返回本次视频单卡。可用已有的成功批次执行 `video status --ai-batch-key BATCH --result-card DIR` 验证，检查只有一张卡和对应的浏览器入口。跨会话与历史列表需配套 Open 支持，缺失信息不会触发重新生成。

## 发布自动更新

请先递增插件清单的三段式版本号，再构建 production 包，把 ZIP 完整解压后的内容（含隐藏目录）发布到 lbkz-sdu/dazhi-ai 的 main 分支根目录。0.1.53 及更早的用户需要按上面的步骤升级一次。如果旧版 lbkz 已登记在不同目录，先用 `codex plugin marketplace list` 核对路径，备份旧插件目录内需要保留的 downloads，再运行 `codex plugin marketplace remove lbkz` 后从新包目录安装。安装 0.1.54 或更高正式版后，使用小吱时会自动检查更新，检查需要可用的 git 和 codex 命令。
