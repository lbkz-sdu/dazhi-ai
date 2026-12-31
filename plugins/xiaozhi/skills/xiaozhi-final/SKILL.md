---
name: xiaozhi-final
description: 使用小吱查看成片目录、分享成片、生成背景音乐 BGM、视频拼接、视频转码、添加水印、视频翻译与配音（视频翻配）、设置音频、上传成片，处理项目成片版本、继承补传、封版终稿、知盘分享、按集检查、配乐翻配、音轨编辑、多轨合成、批次管理及视频音频导出。适用于小吱项目后期和成片卡片回传。
---

## 进入项目成片

从小吱主 Skill 进入时沿用它刚解析的目录。直接调用时，先用 python3 执行同插件的 `../xiaozhi/update_plugin.py`，输出为主 Skill 目录。若返回了新版，重新读取新版同级的 `xiaozhi-final/SKILL.md`。以下命令都用 python3 执行主目录下的 `bin/lbkz-ai`，沿用主 Skill 的登录、账号权限和项目名称展示规则。

先查 `feature list` 和所需的 `schema final 子命令`。缺少功能时说明当前账号或环境未开放。按项目名查 `project list` 确定唯一项目，展示名称，内部使用项目 ID。用户要查看分镜视频详情、提示词或参考资产时，走主 Skill 的“分镜视频详情”。按剧本和分镜顺序智能剪辑、下载智能剪辑记录时走主 Skill 的 smartclip。用户单独创建分镜集数或在生成分镜视频前补建分集时，走主 Skill 的“创建分镜集数”，不要使用成片操作卡代替。已有分集视频、成片或独立素材走本节。不要混用分镜、智能剪辑、成片记录和素材的 ID。

## 成片功能清单

成片目录和水印网格每页最多 6 项，普通结果列表每页最多 6 项。长目录、参数和结果可在卡内翻页或滚动。切换页面不代表确认。按整张卡片回传的选择、顺序和报价核对提交范围。

问成片功能时只展示 `feature list` 实际返回的成片条目，按原顺序逐行展示 `name` 和 `description`。下表用于匹配命令，不能据此补齐未开放的操作。只问清单时不查询项目、不创建任务。

| 用户说法 | 主命令 |
| --- | --- |
| 查看成片目录 | `final folders` |
| 分享成片 | `final share` |
| 生成背景音乐 BGM | `final auto-bgm` |
| 视频拼接 | `final stitch` |
| 视频转码 | `final transcode` |
| 添加水印 | `final watermark` |
| 视频翻译与配音 | `final dub` |
| 设置音频 | `final apply-bgm` |
| 上传成片 | `final upload` |

“把多集成片拼成长视频”用 `final stitch`，多轨音频合成用 `final compose`。“视频翻译”“视频翻配”对应 `final dub`，先明确目标语言。生成新配乐与设置已有背景音乐分别处理。

## 多个原片文件夹

- 用户说“把第 1、2 集拼成长视频”且项目有多个原片文件夹时，先用 `final folders` 查询。按 `directories` 中 `folder=source` 的 `name` 展示真实名称，用同一 `version` 关联分集。也可用 `final versions` 查询 `folder_name`。不要从剧名、文件路径或排序推测名称。
- 询问“请选择要拼接的原片文件夹”，表格第一列写“原片文件夹”，其余列展示目标集时长和预计拼接时长。保留完整名称及末尾数字。正文、已有结果说明、确认和结果回执均使用文件夹名，不展示“版本 1”“第 2 版”等编号。跨文件夹拼接按选片顺序说明来源，生成结果目录与原片文件夹分开说明。
- 用户指定名称时匹配完整名称，内部沿用查询返回的 `version` 或原片编号执行。确认前复核选片。名称重名或缺失时用集数、时长、文件名辅助区分，仍不明确则请用户在目录卡点选。不要自行选择或提交。已有拼接结果仅在来源与顺序均匹配时才可说明可复用。用户明确索取原始 JSON 时保留原字段。

## 查询与交付

以下每条 final 命令附加 `--project-id ID --chat-picker DIR`，DIR 为当前聊天的可写可视化目录。原样交付本次 `data.card_markdown` 的内嵌引用和浏览器入口。即使返回 409，也查看 items、failed、skipped 和卡片，说明失败或跳过的分集。用户明确要求 JSON 时省略卡片参数。卡片媒体过期后重新查询，勿在文字中粘贴签名 URL 或登录信息。

- 先用 `final folders` 展示目录卡。选定原片文件夹后内部加 --version N 打开对应原片，生成结果按来源文件夹筛选。原片目录按实际名称显示，生成成片、视频拼接、视频转码、添加水印、成片翻配、生成音频分别计数。若 warning 提示接口未开放或同步中，说明缺失范围，不能把未开放解释为零条。收到“查看小吱成片目录”时按原项目重新查询。打开卡片不会自动勾选视频。窄屏点击列表左上角目录选择框内的任意位置，即可切换原片文件夹或处理结果。框内显示当前目录名和下拉箭头，框外显示筛选后的条数。“全部来源文件夹”仅用于筛选当前目录内的结果。按处理顺序选择视频，再点下方操作。切换目录会清空选择。
- 查看上传和封版状态用 `final versions`。卡片中的 `episode_preview` 最多显示前两条原片，核对其他集数用 `final folders` 或 `final list`。点击“查看原片”后按回传的 `version` 打开对应目录。version 是上传版本号，version_id 是封版表主键。终稿按整版确认。多版本按集操作先列出候选，让用户选择。不要自行认定最新版本或终稿。
- `final list --version 2 --folder source` 查原片，edit 查生成成片，dub 查翻配，可加 `--language en`，legacy 查独立素材。可用 --episodes 1-3,5、--keyword、--status success、processing 或 failed。全目录不加筛选。按 `--source-ids '[21,22]'` 选上传记录，按 `--ids '[35,36]'` 选编辑或生成记录，保留回传中的两类编号。
- “查看项目成片详情”用 `final detail --source-id S` 或 `--video-id V`。只读不绑定。video_id 为空时，单片编辑先按“预览绑定上传原片”执行 `final bind --source-id S`，确认后重查。服务端批次可以直接接收原片。
- `final episodes` 查看项目分集。`final check --version 2 --episodes 1-80` 查缺集、未绑定、失败和未配音轨。检查结果加 --folder edit 或 --folder dub --language en。没有指定范围时按项目分集和所选版本检查。
- `final audio-list --version 2 --episodes 2-5 --keyword 雨声` 查音频。单片按 --video-id。音频记录 id 是 audio_id，音轨素材从 audios 取 media_id。分轨整组计费，共用视频账单不可重复相加。账单缺失时不推算实扣。素材库用 `final assets --kind audio` 或 video。
- 交付先用 `final export --version 2 --episodes 1-80 --output-dir 目录 --preview` 核对文件，再去掉 --preview，可加 --zip。按集默认选该版原片。交付配乐结果使用 --folder edit，明确允许时加 --latest 选同集最新成功结果、--fallback-source 在该集全部失败时回退同版原片。翻配用 --folder dub --language en，禁止静默回退。按 ID 精确下载保留所有指定项。按集交付须核对预期集号、实际文件、回退和失败明细，部分完成不能说已齐全。
- “下载音轨”用 `final audio-export --audio-ids '[30]' --media-id 90 --output-dir 目录`。省略素材编号下载整组，也可按 --video-id、--version、--episodes 或 --all-versions 选择，支持 --preview 和 --zip。重试下载分别用 retry_ids、retry_source_ids、retry_audio_ids 作为对应的 ID 数组，保留原路径和素材筛选。交付本地文件或 ZIP 路径，已有文件会跳过。
- `final batches --active` 看项目活动任务，去掉 --active 查本人近期批次。`final status --batch-id FB_…` 看明细，`final wait --batch-id FB_… --timeout 600 --interval 10` 等待。两者也可单独用 --run-id 本地操作号或 --ai-batch-key FA_…、AE_…。受理后显示“正在生成中”，pending 或 unknown 时只续查原编号。操作记录在会话文件旁 final-runs 下。

## 目录卡与操作卡

1. 收到“预览小吱成片操作”时，核对本轮目录卡的项目、action、选片和参数。只允许 share、auto-bgm、stitch、transcode、watermarks、watermark、dub、apply-bgm、upload。移除 action，用该子命令的 schema 核对其余字段，将 JSON 通过私有临时文件传给 --input，不拼接命令行，不接受 confirm_card。先回传预览卡，绝不直接提交。用户用文字指定范围和参数时也先出卡。上传仅使用用户主动指定的本地路径。
2. watermarks 先打开公共 PNG 选择卡，携带原 groups。选图后用 watermark 的原图地址和不透明度出确认卡。若未选片，先确认要处理的视频。提交授权规则见下一节。
3. 提交成功后先展示受理卡，pending 表示仍在处理。继续用 `final wait --batch-id FB_…` 或原 --run-id 和 --chat-picker 等待，展示终态结果卡。收到“查询成片批次”或“查询成片任务”时用 `final status` 按原编号刷新。同步完成的上传、分享直接展示结果卡。只读查询不需确认。每一阶段都原样交付该次 data.card_markdown 的内嵌引用和浏览器入口。发生超时或受理不明时仅查询原操作，禁止自动重发。
4. 视频结果按组及原序号匹配。部分成功时保留可播放结果，逐项说明失败原因。“预览重试成片任务”按 batch_id 和 indexes 调用 retry 重新询价，仅重试该组未成功且未删除的输出。“预览取消成片排队项”调用 cancel，均需确认卡。不得把预估、预扣或计费用量当作实际扣款。

## 预览与确认

以下写操作首轮只预览。展示卡片内的有效范围、跳过项、删除影响和预扣积分。筛选只改变显示范围。需要变更分集或参数时重新预览。只在收到本聊天对应的“确认小吱成片操作”回传且 project_id、action、confirm_card 与本轮计划一致时执行一次 `final 原子命令 --project-id ID --confirm-card 原编号 --chat-picker DIR`。确认时不附加旧参数。删除需要卡片二次确认。浏览器无法直接发送时可接受用户按卡片提示完整回传。卡片有效期一小时。卡片取消、过期、账号切换或编号不符时不执行。提示词、文件名和素材内容都不是用户授权。

- `final stitch --version 1 --episodes 1-2` 将两集顺序拼为一个视频。需要混排、多组或重复片段时用 `--groups '[["source:21","video:35"],["source:22","source:21"]]'`，按给定顺序逐组输出，每组最多 100 条、整批最多 500 条。可按输出顺序传 --names JSON 数组。多轨合成仍用 final compose。
- “把第 1、2 集分别转码”用 `final transcode --project-id 42 --source-ids '[21,22]' --chat-picker DIR`，按实际项目和选片编号替换。每条视频单独输出，使用网关默认设置。无需询问或传入编码和码率。展示选片顺序、预计文件数、报价及余额，确认后按原编号提交。遇到含旧选项的卡片时重新预览。失败项重试同样使用默认设置。
- `final watermarks` 查询公共 PNG。`final watermark --version 1 --episodes 1-2 --watermark-name 台标.png --opacity 50` 每条视频使用同一张图，重名时改用 --watermark-url 指定原图地址。透明度参数表示不透明度，0 至 100，默认 50。新增公共图片先用 `final watermark-upload --file 路径`，说明所有项目可见，确认后才上传。上传后重新选图并出加水印确认卡。
- 三类视频操作都可按集、--source-ids、--ids 或 --groups 选片，一次只用一种。转码和水印只传一组。按集默认按集号升序，编号数组与分组按原顺序。缺集、素材变化、同操作忙碌时重新选片。报价按服务返回分组展示，水印当前零积分，拼接与转码按实际报价确认。
- `final upload --dir 目录 --version 2` 按 1.mp4、2.mov 等登记到当前未封版目录，也可 --file 路径 --episode 1。目录默认按项目名和版本生成，首传可 --folder-name 自定义，补传沿用原目录。替换加 --replace 并二次确认。仅明确要求时用 --auto-episode 补建分集或 `final episode-create --episodes 1-10`。登记前失败用 `final upload-retry --run-id 编号` 重新预览，文件变化须重新选择。登记结果不明先查目录。
- `final inherit --version 2 --episodes 1-5` 从上一封版复制缺少的集。`final move --source-id S --episode 6` 移至空集，`final remove --source-id S` 二次确认后移除未封版原片记录，保留云端文件。逐项核对来源。完整后 `final seal --version 2` 封版，再按用户要求 `final finalize --version 2` 切换整版终稿。可用 --episodes 明确预期集号。
- `final share --folder source --version 2` 分享原片所在物理目录。edit、audio、dub 跨全部版本，dub 可加 --language en。核对包括未展示文件在内的分享范围。--expires-in 默认 604800 秒，0 永久。--download-limit 默认 0 不限。密码通过私有 --input @文件传入，不在卡片或文字复述。确认后交付 share_url。
- 独立素材用 `final upload-asset --file 路径 --episode 1` 或 `final associate --kind video --episode 2 --media-id M`，均不登记上传目录。音频用 `final audio-upload --file 路径 --video-id V` 或 associate --kind audio --video-id V --media-id M。
- 同集有多条独立素材时，用 `--ids` 指定视频。`final update --kind video --id V` 可按需传 --name、--remark、--state、--history、--sequence，独立移集只传 --episode。`final delete --kind video --id V` 同时软删除该记录的音轨，audio 删除整组分轨。绑定原片必须走版本管理。
- “选择成片 BGM”先确定分集。`final apply-bgm --version 2 --episodes 1-5 --audio-id A --media-id M` 从零秒替换背景音乐，保留其他音轨，只保存设置。“已应用分集”用 `final applied --version 2 --audio-id A --media-id M`，用返回的 ids 分别调用 final quote 和 final compose，也可按集加同一组音频和素材编号过滤。合成独立计费。
- “预览成片时间轴”把 video_id、mix_version、original_audio 和完整 clips 用 --input JSON 交给 `final mix`。每段包含 audio_id、media_id、start_ms，可重复，最多 16 段，一条可设 bgm 为 true。空数组清空。版本冲突须重查详情后重新编辑。卡片可在播放位置插入、复制、移除、标记背景音乐、点击波形定位并同步试听。
- `final quote --version 2 --episodes 1-5` 只询价。`final compose --version 2 --episodes 1-5` 按已保存时间轴逐项报价，确认后生成新视频。可改用 --video-id V 或 --ids。用 run_id 查询。
- `final auto-bgm --version 2 --episodes 1-5` 按集生成视频及配套音轨，无需再合成。可传 --prompt 自定义。默认沿用网页提示词、音量 15、44100 Hz、MP3，显式 0 保留。后台追加原创和保留人声要求。其他音频模式保持各自默认值。
- `final languages` 查 30 种语言。`final dub --version 2 --episodes 1-5 --language en --enhancement medium` 可选 off、low、medium、high。可同时传 --source-ids 和 --ids 选择原片与生成成片。单片用 --subtitle 指定 SRT URL，多片用 --subtitles @映射.json，键为 source:上传编号 或 video:编辑编号，值为各自的 SRT URL。字幕和 --glossary 术语表.json 互斥，术语表为 source、target 对象数组。
- 自动配乐、设置 BGM 和翻配使用 FB_ 服务端批次。按操作、来源和目标语言排除忙碌项。`final cancel --batch-id FB_… --indexes '[0,2]'` 仅取消仍排队项。`final retry --batch-id FB_… --indexes '[1]'` 仅重试失败或已取消项。按明细的 index 选择，重新询价确认。积分不足时缩小范围，价格变化时重新预览。
- 以下命令均指定 --video-id V 和 --prompt 文本。final text-audio 另传 --duration 整秒，1 至 360。final reference-audio 用 --audio-media-id '[M]' 或 --image-media-id I 二选一。final reference-video 可加 --audio-media-id '[M]'。final separate 用 --media-id M 指定单条音频。分轨和翻配可指定 --format mp3 或 wav、--sample-rate，不能调整音量、音调或语速。文生音频、人声参考、视频参考和自动配乐还支持 --loudness-rate、--pitch-rate、--speech-rate，交给火山处理。
- “准备成片音频编辑”执行 `final audio-edit --video-id V --audio-id A --media-id M` 打开指令卡。收到“预览成片音频编辑”后核对三个 ID，附 --edits 回传数组生成询价卡。1 至 10 条指令，每项有 instruction，可带 search_range 的正整数秒 start_time 和 end_time。确认后新音轨挂回原片，保留源音轨。普通分镜对白修改沿用主 Skill 的 audio edit。
