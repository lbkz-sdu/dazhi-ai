# 小吱 AI Agent CLI

在 Open API 仓库中运行 `./bin/lbkz-ai`，需要 Python 3.9 或更新版本。运行时只需要 Python 标准库。分发 CLI 时保留 `bin/lbkz-ai` 和完整 `cli/` 目录的相对位置。

Open API 提供独立的 `/cli/v1` HTTP 路由组。CLI 和服务端共用命令定义文件，可通过 `schema` 查看命令、路径、方法和参数。已有 HTTP 调用方继续使用原有接口。

## 登录

分发包已配置默认服务地址，可以直接登录。

```sh
./bin/lbkz-ai login --username your-account
```

按提示输入小吱账号的密码。CLI 复用现有账户校验、会话签发和鉴权逻辑。首次登录成功后，会话写入 `~/.config/lbkz-ai/production/session.json`，文件权限为 `0600`。后续调用自动读取会话。需要隔离 Agent 会话时，可设置 `LBKZ_AI_SESSION_FILE`。会话有效期沿用 Open API 的 48 小时，失效后重新登录。

非交互登录通过 `--username` 指定账号，并通过 `--password-stdin` 从标准输入读取一行密码。登录结果只显示是否成功，密码和会话令牌不写入命令输出。

## 调用示例

```sh
./bin/lbkz-ai schema
./bin/lbkz-ai schema image generate-asset
./bin/lbkz-ai project list --page 1 --page-size 20
./bin/lbkz-ai episode list --project-id 42
./bin/lbkz-ai script storyboard-detail --project-id 42 --episode-number 2
./bin/lbkz-ai asset draft-list --project-id 42 --library-type 1
./bin/lbkz-ai asset appearance-list --project-id 42 --draft-id 17
# 用户确认以下生图参数后执行
./bin/lbkz-ai image generate --confirm --project-id 42 --library-type 2 --asset-id 231 --model-id 8 --resolution 1080p --aspect-ratio 1:1 --prompt '雨后的街景'
./bin/lbkz-ai image generate-asset --confirm --project-id 42 --model-id 8 --resolution 1080p --aspect-ratio 1:1 --library-type 1 --draft-id 17 --target face
./bin/lbkz-ai video generate --project-id 42 --curtain-id 107 --model-id 9 --resolution 1080p --aspect-ratio 16:9 --prompt '沿街缓慢推进'
./bin/lbkz-ai image status --ai-batch-key "$BATCH_KEY"
./bin/lbkz-ai video status --ai-batch-key "$BATCH_KEY"
./bin/lbkz-ai model list --model-type 2
./bin/lbkz-ai model pricing --model-id 8
./bin/lbkz-ai credits project --project-id 42
```

`--input` 支持 `@文件路径`、`@-`（标准输入）和内联 JSON 对象，字段使用下划线命名。单独提供的选项优先。生成请求的提示词较长时可以放在 JSON 文件里。通过 `project list` 选项目，通过 `model list` 选模型。提交视频前用 `episode list` 找到分集，传入该分集的 `project_id` 和 `curtain_id`。视频生成会在该分集创建一条分镜。资产分类 `library_type` 的取值为 `1` 角色、`2` 场景、`3` 道具。角色造型生图传 `target=appearance` 和一个匹配字段，例如 `--match '{"label":"校服"}'`。已有定妆脸生成成功后才可以生成相应造型。通用生成的参考图用 `image_infos` 传入，例如 `[{"ImageUrl":"https://example.com/reference.png"}]`。

## 创建和编辑制作项目

登录后可以按名称创建普通制作项目。成功响应中的 `data.project_id` 可直接用于编辑。

```sh
./bin/lbkz-ai project create --name '春日来信' --director-staff '17,26'
./bin/lbkz-ai project edit --project-id 42 --name '春日来信（第一季）' --remarks '初剪完成'
```

创建只必填 `--name`。编辑必填 `--project-id` 和至少一个要更新的字段，按现有 CLI 项目权限校验。两条命令都支持项目类型（`--ai-project-type`，1 至 4）、负责人（`--director-staff`，多个员工 ID 用英文逗号连接，传入时替换负责人名单）、预计开始和结束时间（`--stat-time-at`、`--end-time-at`）、积分额度（`--quota-integral`，正整数或 -1 表示不限额）、项目前置提示词和剧本解析提示词（`--project-prompt`、`--project-script-prompt`）。分辨率和宽高比需一起传，例如 `--resolution 1080p --radio 9:16`。创建可选生成模式（`--gen-mode`，1 基础、2 进阶，默认 2），编辑可选评级（`--rating`）和备注（`--remarks`）。

视频生成会先查询项目当前剧本批次。请先预览并确认拆解资产，再准备视频参数或提交生成；没有批次、待确认或状态查询失败时停止。已确认并进入后续分镜阶段的项目可以继续生成视频。

## 在 Codex 对话中选择生成参数

`image generate`、`image generate-asset` 和 `video generate` 默认输出待确认的问题。Agent 先定位项目、角色或分集，再运行对应命令。例如角色草稿 ID 为 17 时：

```sh
./bin/lbkz-ai image generate-asset --project-id 14911 --library-type 1 --draft-id 17 --target face
```

在支持 Visualize 的 Codex 对话中，Agent 直接给上面的命令加上 `--chat-picker DIR`。DIR 取当前对话提供的可写可视化目录。CLI 在该目录生成独立的 HTML 片段，返回绝对路径 `data.path` 和 `data.picker_id`。Agent 在最终回复原样输出 data.card_markdown，同时给出内嵌卡片和同一表单的浏览器链接，说明本次生成目标。模型下拉框包含全部已启用模型及其 ID，分辨率随模型切换。三个下拉框收起时仅显示当前选择。

重发本聊天已有的有效卡片时，可运行 `python3 cli/card_delivery.py 卡片绝对路径`，直接使用返回的 `card_markdown`。旧文件名会生成兼容副本，表单内容和业务确认编号保留。

用户点击“确认生成”后，所选参数通过后续消息回到对话。Agent 匹配选择器 ID 和原始请求，用确认的参数执行一次 `--confirm`。如果客户端不能回传，用户可以复制控件提供的确认文字。没有内嵌能力时，可以选用下面的独立下拉页，或在对话中直接回复参数。

```sh
./bin/lbkz-ai video generate --project-id 42 --curtain-id 107 --prompt '沿街缓慢推进' --window
```

`--window` 在运行 CLI 的电脑上打开临时页面，选择模型后会加载该模型的分辨率。点击“确认生成”才提交，点“取消”或等待页面会话超时则不提交。终端显示服务器返回的任务批次号。已在对话中确认参数时，Agent 用原命令带齐三个参数并加 `--confirm` 直接提交一次。既有视频生成脚本升级后也按此流程提交。

`model images`、`model videos` 默认自动翻页并返回全部已启用的图片或视频模型。Agent 在对话中逐项展示名称、版本和 #ID。显式传 `--page` 或 `--page-size` 时仅查询指定页。`model list` 继续按页查询。 图片和视频模型条目中的 `resolutions` 列出该模型计费规则配置的全部分辨率。图片生成优先展示与当前模式匹配的档位；若无匹配，展示该图片模型配置的全部档位。下拉框只选择分辨率，提交的生图模式及计费仍由服务端处理。

## 资产库生图和视频引用

`image generate` 需要 `--library-type` 和 `--asset-id`，指定当前项目的正式资产。素材写入对应库，并沿用现有素材历史记录。默认二级分类为角色「头像」、场景「主场景」、道具「主道具」。要写入指定造型等分类，可传 `--ai-media-second-type`。可从项目资产页取正式资产 ID；剧本草稿仍可通过 `image generate-asset` 提交。

用 `./bin/lbkz-ai asset image-list --project-id 42 --library-type 1` 查询完整角色图片表。类型 2 查场景，3 查道具。命令默认读完该类所有分页，指定 `--page` 可只查一页。返回的 `data.markdown` 可直接在对话中展示；角色按头像和每套造型分别列出图片数量，缺图时保留对应条目。

### 搜索素材库和角色五官

登录后可直接运行，无需项目 ID。两个命令都支持文本、HTTP(S) 图片地址或两者组合。

```bash
./bin/lbkz-ai asset search-media-list --library-type 2 --text '雨夜的老街' --page-size 10
./bin/lbkz-ai asset search-character-by-facial --query-text '浓眉、方脸' --limit 5
./bin/lbkz-ai asset search-character-by-facial --image-url 'https://example.com/face.jpg' --tag-ids 12,34
```

`search-media-list` 调用 `searchMediaList`，按登录账号可见范围搜索公共造型，`--library-type` 必填（1 角色、2 场景、3 道具）。`search-character-by-facial` 调用 `searchCharacterByFacial`，按原接口检索 casting 角色库，包含未公开角色。两者的 `--tag-ids` 均要求同时命中给出的标签，省略或传 0 表示不限标签。搜索条数默认 20，范围 1–100。返回 JSON 中的 `data.list` 按造型列出命中项，`asset_id` 对应资产，`media_id` 对应造型，`score` 为相似度，`data.total` 是本次实际返回的条数。

两种搜索和项目图片列表默认返回文字列表 `data.markdown`，表后有一个「查看图片详情」链接。点击在本机打开独立 HTML 图集，可查看缩略图并点开高清图。非空结果的 `data.path` 为图集绝对路径，默认保存到 `~/.local/share/lbkz-ai/image-previews/`；可用 `--gallery-dir DIR` 指定目录（兼容 `--chat-picker DIR`）。空结果不生成页面。图集保存列表和图片地址，浏览器打开时加载图片。

含图片或视频的业务响应通过顶层 `media_view.markdown` 返回聊天文字表和一个详情页链接，`media_view.path` 是本机 HTML 绝对路径。搜索和项目图片列表也保留原有 `data.markdown` 与 `data.path`。媒体详情页支持图片放大及手动播放视频；显式下载命令仍写入指定文件。分镜及资产确认的操作卡只展示文字状态，确认步骤和原始 JSON 字段保留。生成中的批次以及没有媒体的结果不生成媒体详情页。

角色图持久化成功后，现有回调和批处理会同步到虚拟人像库。用 `image status` 查看落到哪个资产和分类，以及国内、海外虚拟资产 ID（`ocean_assets_id`、`ocean_oversea_assets_id`）。图片生成成功后，虚拟资产 ID 可能还在写回。

视频可通过 `--asset-refs` 引用当前项目的正式资产或已关联的正式资产。引用时选择 Seedance 模型的 `model_id`。例如把下面的列表保存到 `refs.json`，并在生成命令中加上 `--asset-refs @refs.json`。

```json
[
  {"library_type": 1, "asset_id": 17},
  {"library_type": 2, "asset_id": 231},
  {"library_type": 3, "asset_id": 58, "media_id": 8078748}
]
```

默认引用资产的当前主图。用 `ai_media_second_type` 选择造型等分类，或用 `media_id` 指定该资产的一张已生成图片。角色引用使用 Seedance 实际调用账号的虚拟资产 ID，场景、道具使用图片 URL。虚拟角色资产尚未同步或素材尚未就绪时，返回 `409`，可在素材就绪后重试。请求参数不接受直接传入第三方虚拟资产 ID。

## 响应

查询和提交默认向标准输出写一条 JSON。成功退出码为 `0`，请求或参数失败退出码为 `1`。`--help` 输出命令行帮助。

生成提交成功返回下面的结构。资产生图还可能返回资产定位字段。

```json
{"code":200,"message":"ok","data":{"ai_batch_key":"AITR_example"}}
```

通过对应的 `status` 命令查询当前账号有权访问的项目批次。`data.state` 沿用现有状态，`0` 为生成中，`1` 为成功，`-1` 为失败。返回字段还包括 `media_id` 和 `media_url`。查询成功的退出码表示请求成功，生成结果由 `data.state` 表示。

实际提交图片生成后，若缺少有效的 `ai_batch_key`，CLI 返回非零退出码并在 `message` 中列出接口或模型返回的原因，提示核实受理状态、改选其他模型后重新确认。接口未提供错误详情时会明确说明。 视频生成缺少批次号时，聊天原样展示固定的 `message`，具体接口原因保存在顶层 `failure_reason`，错误码和原始回调可用于排查。

模型价格返回模型的基础计费字段和分页的配置规则。实际扣费按模型、规格、时长及业务结算结果计算。生成提交会使用现有额度和积分规则，CLI 不自动重发生成请求。若返回失败同时带有 `data.ai_batch_key`，可用该批次号查询。请求超时且没有收到批次号时，先核实任务记录再决定是否重提。

状态遇到明确的处理中结果时，Agent 可以间隔几秒继续查询，并为轮询设置总时限。

## 字幕擦除、图片超分、视频增强

在 Open API 目录运行以下命令。示例中的项目、分集、分镜和素材 ID 请替换为实际值。

```sh
# 擦除该分镜当前视频的字幕。media-id 是视频素材 ID，成功提交后分镜关联新的素材。
./bin/lbkz-ai video erase-subtitles --project-id 42 --project-storyboard-id 105 --media-id 901

# 使用项目素材库中的图片做 3 倍超分。先查询已启用的超分模型。
./bin/lbkz-ai model list --model-type 4
./bin/lbkz-ai image upscale --project-id 42 --media-id 902 --library-type 2 --model-id "$UPSCALE_MODEL_ID"

# 增强项目中已入库的视频，在指定分集新建一条分镜。
./bin/lbkz-ai video enhance --project-id 42 --curtain-id 107 --media-id 901 --definition 327001 --storyboard-name '街景'
```

超分的 `--library-type` 取值为 1（角色）、2（场景）、3（道具）。将 `UPSCALE_MODEL_ID` 设为上一步模型列表中选用的 ID。输出图片写入对应素材库的「超分」分类。

视频增强的 `--definition` 为腾讯处理模板 ID。现有配置中，327003、327004、327026、327030、327034 对应模型 35，327001、327002、327025、327029、327033 对应模型 36。`--storyboard-name` 可省略。服务端按项目视频的对象存储元数据取得时长，使用原有积分规则预扣。源视频须已入库且可读取。

三项提交都会使用项目积分。取得返回的 `data.ai_batch_key` 后，将其作为 `--ai-batch-key` 查询。超分用 `image status`，字幕擦除和视频增强用 `video status`。处理成功时，`data.state` 为 1，`data.media_url` 为结果地址。

## 从第一集原文创建自动化剧本

先用 `project create --name '剧名'` 取得项目 ID。查询项目可用模板后，按实际选择传入 ID。以下变量分别代表创建返回的项目 ID、用户选中的资产模板 ID，以及本地 UTF-8 剧本文件路径。

```sh
# 查询“拆资产格式-样本提示词”，所选记录的 id 对应 --asset-skill-id
./bin/lbkz-ai script asset-prompts --project-id "$PROJECT_ID"
# 查询“拆分镜格式-样本提示词”，所选记录的 id 对应 --skill-id
./bin/lbkz-ai script storyboard-prompts --project-id "$PROJECT_ID"
# 等用户分别选定两项，再传入已有的第一集原文
./bin/lbkz-ai script create --project-id "$PROJECT_ID" --gen-mode 2 --asset-skill-id "$ASSET_SKILL_ID" --skill-id "$STORYBOARD_SKILL_ID" --text-file "$EPISODE_FILE"
```

同时选择资产和分镜提示词对应进阶模式（2）。如明确只用基础模式，则传 1 并省略 `--skill-id`。两条查询命令都返回 `data.list` 和 `data.count`，可用 `--page` 和 `--page-size` 翻页，原有 `script skills --type 1|2` 仍可使用。剧本也可通过 --input 提供 base_text，和 --text-file 二选一。创建使用现有制作端 setProjectAuto，一次保存设置、建立首版并启动异步构建；记录返回的 data.ai_auto_batch_key。超时或返回部分创建错误时查原项目和批次再处理。

## 上传和换绑样本提示词

在 CLI 登录后执行以下命令。两个上传命令各接收一个本地 ZIP，自动设置模板类型。用 `--file` 传路径，或用 `--choose-file` 打开本机文件选择器。原通用命令 `script upload-prompt` 仍支持 `--type 2`（资产）和 `--type 1`（分镜）。文件名使用可打印 ASCII 字符。ZIP 根目录或一级子目录需有符合平台规范的 SKILL.md。项目所在 Open 服务和网关的上传大小限制也适用（仓库默认 HTTP 请求上限 10 MiB，含表单开销）。

```sh
./bin/lbkz-ai script upload-asset-prompt --project-id "$PROJECT_ID" --file ./assets.zip
./bin/lbkz-ai script upload-storyboard-prompt --project-id "$PROJECT_ID" --file ./storyboard.zip
```

上传成功后，从各自响应的 `data.id` 取得模板 ID。上传仅登记到当前公司、部门的模板列表，之后可在首次创建剧本或已有批次换绑时选用。已有批次可单独更换一类，也可同时更换。分镜模板要求进阶模式，基础模式项目可在同一次换绑中加 `--gen-mode 2`。

```sh
./bin/lbkz-ai script prompt-settings --project-id "$PROJECT_ID"
./bin/lbkz-ai script bind-prompts --project-id "$PROJECT_ID" --asset-skill-id "$ASSET_SKILL_ID"
./bin/lbkz-ai script bind-prompts --project-id "$PROJECT_ID" --gen-mode 2 --asset-skill-id "$ASSET_SKILL_ID" --skill-id "$STORYBOARD_SKILL_ID"
```

换绑沿用项目原有自动化批次和平台的分镜模板格式校验。执行后可再用 `prompt-settings` 核对 `data.ai_auto_batch_key`、`data.asset_skill_id`、`data.skill_id`。请求超时时，上传先查对应模板列表，换绑先查项目当前设置。

## 视频生成前查看逐镜参考图

`video shot-assets --project-id 42 --episode-number 1 --chat-picker "$CHAT_DIR"` 只读查询本集的角色造型、场景、道具和各分镜的实际参考图。支持用正式分集 ID 参数 `--curtain-id` 查询。安装包和 Open 服务端均需支持 GET /cli/v1/video/shot-assets。省略 --chat-picker 时返回包含图片地址、缺项和各镜 review_id 的 JSON。

有分镜的分集先列清单，使用所选镜头的 `video generate --project-id 42 --curtain-id 107 --shot-review "$REVIEW_ID" --prompt "$PROMPT" --chat-picker "$CHAT_DIR"` 选择参数。确认时原样传入 --shot-review，客户端重查参考图并自动按该镜绑定 asset_refs。缺图或清单变化时先重新核对。独立视频且分集无分镜时沿用原有流程。

## 查询项目自动化剧本、确认生成资产

单独查询当前项目的自动化资产拆解确认列表：

```sh
./bin/lbkz-ai script asset-review-list --project-id 15944
```

返回批次号、状态、三类资产数量，以及按角色服装、场景、道具分组的完整表格。指定 `--ai-auto-batch-key` 可校验当前批次；加 `--chat-picker DIR` 可生成只读对话表格。项目已确认后仍可查询。

在插件中，`script create --chat-picker DIR` 提交剧本一次并轮询本批状态。进入资产待确认时直接返回 `data.card_markdown`、项目、批次和 review_id。仍在构建时，用 `script preview --project-id ID --ai-auto-batch-key BATCH --episode-number 1 --chat-picker DIR` 续查。普通 preview 继续返回原始剧本数据。

列表先由 getScriptPreview 确认状态，再通过 `script asset-list` 调用与线上相同的 getProjectAssetList，分别取齐三类数据。旧 SIT 缺少新 CLI 路由时，插件用同批次的 asset draft-list 显示表格。只有用户核对后，才用原批次和 review_id 调用确认。


`script preview` 查看剧本和批次进度。确认资产时，CLI 分页读取三类草稿，按角色及每套服装、场景、道具展示完整清单。

```sh
# 查询项目当前自动化剧本和资产拆解结果
./bin/lbkz-ai script preview --project-id 42

# 查询指定自动化批次；批次号取查询结果 data.ai_auto_batch_key
./bin/lbkz-ai script preview --project-id 42 --ai-auto-batch-key "$AUTO_BATCH_KEY"

# 展示完整清单；省略 --chat-picker 时返回三类表格的 JSON
./bin/lbkz-ai script confirm-assets --project-id 42 --ai-auto-batch-key "$AUTO_BATCH_KEY" --chat-picker "$CHAT_DIR"

# 用户核对全部三类后，将清单返回的 review_id 传入
./bin/lbkz-ai script confirm-assets --project-id 42 --ai-auto-batch-key "$AUTO_BATCH_KEY" --confirm-review "$REVIEW_ID"
```

直接运行 confirm-assets 只读取清单。提交前会重新核对当前项目、批次、状态及三类草稿内容，发生变化时需要展示并确认新清单。

`project_id`（项目 ID）必填；`ai_auto_batch_key`（自动化批次号）可选，必须属于该项目的资产/分镜批次。省略批次号时沿用现有接口，选择项目最新资产/分镜批次。建议将查询结果中的批次号用于确认。查询历史版本时可传 `version_id`，不能与 `ai_auto_batch_key` 同时使用；确认接口不接受历史版本 ID。

查询结果 `data` 中，`characters` 为角色及造型预览，`scenes` 为场景预览，`props` 为道具预览，`episodes` 为分集信息，`stats` / `auto_stats` 为自动化任务状态。项目没有批次时返回 `data: null`。查询分集剧本时可用 `--episode-number`。

查询某集已生成的分镜用 `script storyboard-detail --project-id 42 --episode-number 1`，可加 `--ai-auto-batch-key` 指定批次。该命令通过 `GET /cli/v1/script/storyboard-detail` 调用 `getScriptStoryboardDraftDetail`，返回 `data.curtainList` 中的分集同步状态、错误信息和 `storyboardList`，每镜的引用素材在 `mediaList`。

确认对应 `POST /cli/v1/script/confirm-assets`，复用业务 `confirmScriptAssets`：只允许 `stats=2` 且 `auto_stats=4`（资产完成待确认），成功后 `auto_stats=5`，由现有 cron 推进后续分镜流程。其他状态（含重复确认）返回业务错误。此命令本身不提交模型生图、不预扣生成积分；后续生成仍按现有业务规则执行。

```json
{"code":200,"message":"确认成功","data":{"ai_auto_batch_key":"AUTO_example","stats":2,"auto_stats":5}}
```

自动化批次号 `ai_auto_batch_key` 与模型生成批次号 `ai_batch_key` 不同，确认后使用 `script preview` 查询状态，不使用 `image status` / `video status`。

## 重新生成分镜剧本

已有项目可以沿用当前分镜模板，重新拆解一集、多集或整部剧。以下示例预览并提交第 1、3 集，再查询第 1 集的进度和草稿。

```sh
./bin/lbkz-ai script regenerate --project-id 42 --episode-numbers '[1,3]'
./bin/lbkz-ai script regenerate --project-id 42 --episode-numbers '[1,3]' --confirm
./bin/lbkz-ai script storyboard-detail --project-id 42 --episode-number 1 --ai-auto-batch-key "$AUTO_BATCH_KEY"
```

整部剧用 `--all-episodes` 替换 `--episode-numbers`。可传 `--ai-auto-batch-key` 指定项目内的制作批次。提交通过 `POST /cli/v1/script/regenerate` 调用 `triggerScriptStoryboard`。从响应的 `data.ai_auto_batch_key` 取得批次号；按集提交时以 `pending_episodes` 为准，整包提交时可返回 `sb_push_mode=zip` 和队列状态。资产待确认等业务错误直接返回。

## 编辑、删除项目自动化剧本中的角色、场景、道具

这两个命令操作自动化剧本拆解草稿，复用现有 `AiMediaControllerV2::setProjectAsset`。服务端和客户端需同时更新。命令不会自动确认资产或触发生成。

先通过已有列表获取要操作的草稿 ID：

```sh
./bin/lbkz-ai asset draft-list --project-id 42 --library-type 1
./bin/lbkz-ai asset draft-list --project-id 42 --library-type 2
./bin/lbkz-ai asset draft-list --project-id 42 --library-type 3
```

`library_type` 为 1 角色、2 场景、3 道具。`draft_id` 使用列表中条目的 `id`，不是正式资产 `asset_id`；场景使用树最末级记录的 `id`。已知道 ID 时无需先查列表。

```sh
# 编辑角色名称
./bin/lbkz-ai script edit-asset --project-id 42 --library-type 1 --draft-id 17 --field name --value '温清沅'

# 编辑角色小传（查询结果中的 description 对应草稿 extra.biography）
./bin/lbkz-ai script edit-asset --project-id 42 --library-type 1 --draft-id 17 --field biography --value '糕点师，性格坚韧'

# 编辑场景二级地点；业务接口会同步重算场景名称
./bin/lbkz-ai script edit-asset --project-id 42 --library-type 2 --draft-id 23 --field location_l2 --value '前厅休息区'

# 编辑道具描述
./bin/lbkz-ai script edit-asset --project-id 42 --library-type 3 --draft-id 31 --field description --value '金色纸质宴会邀请卡'

# 编辑角色第 2 条服装的描述
./bin/lbkz-ai script edit-asset --project-id 42 --library-type 1 --draft-id 17 --outfit-id 2 --field script_description --value '宴会时穿着深蓝长裙'

# 数组、数字或布尔值通过 --input JSON 传入，保持原始类型
./bin/lbkz-ai script edit-asset --input '{"project_id":42,"library_type":3,"draft_id":31,"field":"scene_numbers","value":["1-1","2-1"]}'

# 删除角色、场景或道具（替换为实际类型和草稿 ID）
./bin/lbkz-ai script delete-asset --project-id 42 --library-type 1 --draft-id 17
./bin/lbkz-ai script delete-asset --project-id 42 --library-type 2 --draft-id 23
./bin/lbkz-ai script delete-asset --project-id 42 --library-type 3 --draft-id 31

# 仅删除角色第 2 条服装
./bin/lbkz-ai script delete-asset --project-id 42 --library-type 1 --draft-id 17 --outfit-id 2
```

编辑字段按角色、场景、道具、单套服装分别校验，允许的字段见 `script edit-asset` 的 schema 中的 `editable_fields`。角色年龄使用 `--field age`；页面“服装状态/伤妆”使用 `--outfit-id 1 --field label --value '破洞的矿工劳作装（汗湿）'`（1 替换为实际服装序号）。批次和资产状态字段（如 `stats`、`auto_stats`、`state`、`status`）禁止编辑。

编辑一次只修改 `field` 指定的一个已有字段，不整包覆盖 `extra`。字段名使用原草稿 `extra` 的字段（例如角色 `name/age/biography`，场景 `location_l1/location_l2/location_l3/atmosphere/special_requirements`，道具 `name/description/scene_numbers`），不存在的字段由原业务接口拒绝。`--value ''` 可提交空字符串；空数组用 `--input` 的 `"value":[]`。不接受 `null` 或对象值。

`outfit_id` 仅支持角色，表示 `appearances` 中第几条（从 1 开始），不是服装展示套数 `outfit_number`。删除一套服装后后续序号会前移，请重新核对序号。

删除整条草稿沿用软删除 `state=-1`，查询列表会过滤；删除单套服装会从 `extra.appearances` 移除该项。这些操作不会删除正式资产库和底层媒体文件。操作前校验项目可访问、草稿未删除及批次归属，再由原业务接口校验负责人/部门/组写权限；能查看项目不代表能编辑。

对应接口为 `POST /cli/v1/script/edit-asset`、`POST /cli/v1/script/delete-asset`。响应沿用 `code/message/data`，编辑成功返回草稿 `id`、`asset_type`、`field`、`outfit_id`，删除成功返回草稿 `id`、`asset_type`（删除服装另含 `outfit_id`）。没有模型生成批次号，不使用生图积分预扣中间件。

### 查询账号积分消耗

登录后运行 `bin/lbkz-ai credits usage`，返回可打开的本地 HTML 文件路径。报表使用白底黑字，顶部展示当前账号可见范围内累计消耗、任务数和总积分限制。明细默认查询服务端当天，每页 20 条。预扣和成功均计入消耗，表头积分为所选日期内全部匹配记录的合计。额度为 -1 时显示“不限制”，找不到额度记录时显示“未配置”。

```sh
bin/lbkz-ai credits usage --start-date 2026-11-29 --end-date 2026-11-29 --html ./积分消耗.html
bin/lbkz-ai credits usage --start-date 2026-11-29 --page 2 --page-size 20 --json
```

只传一个日期即查询该日。`--html` 指定保存位置，`--json` 返回该页原始数据。分页参数 `--page` 从 1 开始，`--page-size` 可取 1 至 100。

## 智能剪辑

```sh
./bin/lbkz-ai smartclip sources --project-id 42 --curtain-id 107 --page 1 --page-size 20
./bin/lbkz-ai smartclip create --project-id 42 --text-file episode.txt --storyboard-ids '[31,28]'
# 核对剧本与分镜顺序后，加 --confirm 提交
./bin/lbkz-ai smartclip create --project-id 42 --text-file episode.txt --storyboard-ids '[31,28]' --confirm
./bin/lbkz-ai smartclip list --project-id 42 --page 1 --page-size 20
./bin/lbkz-ai smartclip detail --project-id 42 --id 51
./bin/lbkz-ai smartclip download --project-id 42 --ids '[51,52]' --output-dir ./clips
```

从 sources 选择已有视频的分镜行 ID，数组顺序即剪辑顺序。剧本也可通过 `--script-content` 传入。提交按输入视频总时长预扣积分，返回 `data.id`。detail 按此 ID 查询，状态为 processing、success 或 failed。成功后可获取 clip_url 和可用的 zip_url。批量下载会列出已保存的文件和失败项，已有同名文件会被保留。
