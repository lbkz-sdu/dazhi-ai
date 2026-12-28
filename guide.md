# 小吱 AI 插件安装指南

请在用户的 Codex 环境中完成以下步骤。只安装并验证小吱插件，首次安装成功后引导用户登录。不要提交创作任务或消耗积分。

## 1. 检查环境

支持 macOS、Linux 和 Windows 的 WSL 环境。需要 Python 3.9 或更高版本、支持插件命令的 Codex CLI 和本机浏览器。

```sh
python3 --version
codex plugin --help
codex plugin marketplace list --json
```

如果缺少依赖，请说明缺少的组件和解决办法。检查已有的 `lbkz` 插件市场。

- 未添加该市场时，继续第 2 步。
- 已有该市场时，核对其来源与 [小吱正式版仓库](https://github.com/lbkz-sdu/dazhi-ai) 是否一致。检查插件清单，确认 `plugins/xiaozhi/skills/xiaozhi/cli/release.json` 中的 `environment` 为 `production`。来源不明、同名冲突或已安装测试版时，先说明情况并等待用户确认。不要删除或覆盖现有市场、配置、下载文件或登录信息。
- 已确认是同一正式版来源时，直接用第 3 步的命令检查插件。若尚未安装，只需执行 `codex plugin add xiaozhi@lbkz`，再从第 3 步继续。

## 2. 安装正式版

从 [官方仓库下载 main 分支 ZIP](https://codeload.github.com/lbkz-sdu/dazhi-ai/zip/refs/heads/main)，完整解压到用户目录下独立、可长期保留的新目录。保留隐藏目录 `.agents` 和 `.codex-plugin`。不要从临时目录注册市场。

进入包含 `.agents/plugins/marketplace.json` 和 `plugins/xiaozhi/` 的仓库根目录。确认市场名为 `lbkz`，插件名为 `xiaozhi`，发行环境为 `production`。逐条执行，任一步失败就停止并报告原因。

```sh
codex plugin marketplace add "$PWD"
codex plugin add xiaozhi@lbkz
```

## 3. 验证安装

```sh
codex plugin list --marketplace lbkz --json
```

核实 `xiaozhi@lbkz` 的 `installed` 和 `enabled` 均为 `true`，向用户报告实际版本和启用状态。未通过验证时不要启动登录。本次新安装的插件继续第 4 步。安装前就已启用的插件直接进入第 5 步，保留原登录状态。

## 4. 首次安装后登录

在已注册的市场根目录运行以下命令，等待用户在本机浏览器中完成登录。

```sh
python3 plugins/xiaozhi/skills/xiaozhi/login_dialog.py
```

如果浏览器未自动打开，将脚本输出的本机登录链接提供给用户。不要在聊天中索要账号密码，不要读取或输出会话文件。根据脚本退出结果分别说明登录成功、取消、超时或失败。登录未完成时保留已安装的插件，用户可稍后发送“小吱，帮我登录”。

## 5. 开始使用

提醒用户新开 Codex 对话，发送“小吱，我能用哪些功能？”查看当前账号可用的功能。

从 0.1.91 起，聊天卡的目录选择框已加宽。点击框内任意位置即可展开目录。更新后请重新查询目录，旧卡片保留原来的显示方式。

从 0.1.90 起，在窄屏成片目录卡的列表左上角点击高亮的目录名，从下拉框切换原片文件夹或处理结果。原片文件夹不再单独占用一行。

从 0.1.89 起，选择“添加水印”后，目录下拉框会显示“添加水印”。

从 0.1.88 起，可在功能清单中搜索和翻页。试试“小吱，列出我的制作项目”。项目、资产、分镜、成片和积分报表会随窗口宽度调整布局。在成片目录卡按顺序选片后，从下方选择操作。

从 0.1.87 起，多份原片按实际文件夹名称区分。可以问“小吱，列出这部剧的原片文件夹和每集时长”，并提供有权限查看的项目名。

从 0.1.86 起，发送“小吱，成片有哪些功能？”可逐项查看当前账号的成片操作。每项单列名称和用途，权限齐全时共九项。

从 0.1.85 起，可以发送“小吱，查看《别惹妹妹2》的成片目录”打开目录卡。将剧名换成自己有权限查看的项目即可。视频拼接、视频转码和添加水印需要服务端开放相应功能。查看目录不会提交任务或消耗积分。

更多示例见[小吱使用说明](https://github.com/lbkz-sdu/dazhi-ai/blob/main/README.md)。
