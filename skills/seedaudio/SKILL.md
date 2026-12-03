---
name: seedaudio
version: 0.2.0
description: "当用户要做语音合成 / 文本转语音 / TTS,要配音、旁白、有声书、播报、念稿,或要写好中文 TTS 文案、选音色与语气、做多角色对话配音、把长文转成音频时使用。基于火山引擎 Seed TTS 3.0(豆包语音合成大模型 3.0,seedaudio-cli)。相关词:AI 配音、读出来、生成语音、豆包语音、音色、情感标签、有声阅读、广播剧。"
metadata:
  requires:
    bins: ["seedaudio-cli"]
  cliHelp: "seedaudio-cli --help"
---

# seedaudio

**双重职责**:
1. **把文本改写成"为听而写"的合成文本** —— Part 2(创意层):数字/符号规范化、停顿节奏、情感标签与语气指令、多音字纠正。
2. **用 `seedaudio-cli` 把文本跑成音频文件落到本地** —— Part 1(工程层)。

完整闭环:**用户给文本/意图 → Part 2 改写成可听文本 + 选音色/语气 → Part 1 跑 CLI → 落盘音频(多角色用 `dialogue` 自动拼接)**。

**核心原则**(其余自检见 §1.11 红线):
- 合成文本 ≠ 阅读文本。为"耳朵"写,不是为"眼睛"写:`3.14` 写成"三点一四","$5" 写成"五美元",用标点控制停顿。
- **Claude 听不见音频**——只能验文件存在 + 大小 + 报元数据,需要"听"时用 `ffprobe` 报时长,别假装听过。
- Seed TTS 3.0 **单次请求最多 10000 字符**(CLI 会校验)。一万字以内的文章/章节直接 `synthesize --text-file` 一次出整段;更长的按段落切成多次合成再拼(§2.7)。

---

# Part 1 — 怎么调用 CLI(工程层)

**选哪个命令**:

| 想做 | 命令 |
|---|---|
| 念稿 / 单段 / 整段长文(≤10000 字符) | `synthesize`(§3.1) |
| 多角色对话配音(每行不同音色) | `dialogue`(§3.2) |
| 音效叠人声 / 声音场景 / 参考音色或图片生成 等**生成式**需求(≤6 分钟) | `create` —— 默认不用,由用户主动选(§1.13) |
| 查音色 / 多 profile 配置 | `voices` / `config` |

## 1.1 前置

1. 确认 `seedaudio-cli` 可执行(`seedaudio-cli --version`,应为 2.x)。不可执行则提示 `uv tool install zjandrew-seedaudio-cli` 或 `pipx install zjandrew-seedaudio-cli`(PyPI 包名;命令名 `seedaudio-cli` 不变)。
2. **两把 key,互不通用**(实测:方舟 key 打 TTS 3.0 报 401 `Invalid X-Api-Key`,TTS key 打方舟报 `The API key doesn't exist`):
   - `api_key` —— **Seed TTS 3.0**(`synthesize` / `dialogue`)。在[豆包语音控制台 > API Key 管理](https://console.volcengine.com/speech/new/setting/apikeys)新建。旧版(2.0/openspeech)的 key 在 3.0 上会 401,要新建。
   - `ark_api_key` —— **Seed Audio 1.5**(只有 `create` 用),火山方舟 API Key(`ark-` 开头)。方舟 key 可能配了 **IP 白名单**。
3. 两把 key 都存在 CLI 配置文件 `~/.seedaudio-cli/config.json`(权限 600)。缺失时引导用户**在自己的终端**跑 `seedaudio-cli config init`(隐藏输入),或 `seedaudio-cli config set api_key` / `config set ark_api_key`(不带值 = 隐藏输入)。**别让用户把 key 贴进对话或写进命令行参数**。
4. 默认 endpoint:TTS `https://voice.cn-beijing.volces.com`,方舟 `https://ark.cn-beijing.volces.com`。没有 resource_id 了。

## 1.2 多 profile 配置

```bash
seedaudio-cli config init                 # 向导:TTS key、方舟 key(可跳过)、默认音色;--yes 覆盖时留空 = 保留原值
seedaudio-cli config set api_key          # 不带值 → 隐藏输入(不进 shell history)
seedaudio-cli config set ark_api_key      # 同上,create 用
seedaudio-cli config set default_voice multi_female_tuanzi_v3_uranus_bigtts
seedaudio-cli config list / use <name> / add <name> / show [<name>]   # show 里 key 已脱敏
seedaudio-cli --profile <name> synthesize ...                         # 单次覆盖,不改 active
```

优先级:`--api-key/--endpoint/--ark-api-key/--ark-endpoint flag > SEEDAUDIO_API_KEY / SEEDAUDIO_ENDPOINT / SEEDAUDIO_ARK_API_KEY / SEEDAUDIO_ARK_ENDPOINT env > 文件 profile > 内置默认`。**不读通用的 `ARK_API_KEY`**(避免被别的工具的环境变量悄悄覆盖)。

## 1.3 核心命令速查

```bash
# 文本 → 语音(默认 mp3 / 24kHz)
seedaudio-cli synthesize -p "你好,欢迎使用豆包语音合成" \
  --voice multi_female_tuanzi_v3_uranus_bigtts --out hello.mp3

# 情感:文本内联标签 + 表达指令
seedaudio-cli synthesize -p "[happy] 我们入选了!" --voice multi_female_tuanzi_v3_uranus_bigtts \
  --instruct "轻快自然" --out happy.mp3

# 语速 / 音量 / 音调(倍率 0.5–2.0;音调 ±12 半音)
seedaudio-cli synthesize -p "新闻播报示例" --voice multi_male_m191_v3_uranus_bigtts \
  --speed 1.1 --volume 1.0 --pitch 0 --encoding wav --sample-rate 48000 --out news.wav

# 多音字纠正 / 方言
seedaudio-cli synthesize -p "重庆的长江大桥" --voice multi_male_m191_v3_uranus_bigtts \
  --pronounce "重庆/(chong2)(qing4)" --out cq.mp3
seedaudio-cli synthesize -p "今天巴适得很" --voice multi_female_sichuandialectfemalevoicedb_3_v3_uranus_bigtts \
  --language zh-CN-x-sichuan --instruct "地道四川话" --dialect-boost --out sc.mp3

# 长文本从文件读(≤10000 字符)
seedaudio-cli synthesize --text-file chapter1.txt --voice multi_male_qingcang_v3_uranus_bigtts --out ch1.mp3

# 字级时间戳(对齐字幕)
seedaudio-cli synthesize -p "字幕对齐示例" --voice multi_female_tuanzi_v3_uranus_bigtts \
  --language zh --subtitle --out clip.mp3        # 同时写 clip.mp3 + clip.mp3.words.json

# 发现音色(3.0 官方音色表转录)
seedaudio-cli voices --language zh --gender female
seedaudio-cli voices --search 有声阅读

# 预览请求体(不发请求,无需凭证)—— 全局 flag 放在子命令前
seedaudio-cli --dry-run synthesize -p "..." --voice multi_female_tuanzi_v3_uranus_bigtts

# 脚本化:全局 --jq 取字段(放子命令前)
seedaudio-cli --jq '.audio_path' synthesize -p "..." --voice multi_female_tuanzi_v3_uranus_bigtts --out a.mp3
```

> ⚠️ **全局 flag 必须放在子命令前**:`--dry-run` / `--jq` / `--format` / `--profile` / `--api-key` / `--endpoint` / `--ark-api-key` / `--ark-endpoint` 属于根命令。写 `seedaudio-cli --dry-run synthesize ...`,不是 `synthesize ... --dry-run`。

## 1.4 音色选型(`--voice`)

- **3.0 只接受 3.0 音色**:`multi_{female|male}_*_v3_uranus_bigtts`。2.0 / 1.0 音色(如 `zh_female_vv_uranus_bigtts`、`BV001_streaming`)会被拒(HTTP 403 `resource ID is mismatched with speaker related resource`,CLI 会给 hint)。
- 所有 3.0 预置音色都支持**指令遵循、跨语种、情感标签**,没有 standard/expressive 之分。中文音色也能说英文,但英文场景更推荐英文音色。
- `seedaudio-cli voices` 列的是从[官方 3.0 音色表](https://docs.volcengine.com/docs/doubao-voice/voice-list-3-0-1)转录的 69 个音色(带场景标签,`--language` / `--gender` / `--search` 过滤);官方表可能还有更新,不确定时让用户去文档/控制台确认。
- 选音色优先级:用户指定 > profile `default_voice` > 按场景从 voices 里挑(见 `references/voices-and-style.md`)。
- **"我的声音"复刻音色 `S_gReUP2I72`**:2.0 时代训练的复刻音色,**2026-12-03 实测在 3.0 上可用**(基础合成、情感标签、表达指令、`--similarity-boost`、说英文都能用)。用户说"用我的声音/本人音色"时直接用它,想更像本人可加 `--similarity-boost`:
  ```bash
  seedaudio-cli synthesize -p "用我的声音念这句" --voice S_gReUP2I72 --language zh --out mine.mp3
  ```
  它**不能用于 `create`**(方舟上查不到,报 404);`create` 里要用本人声音就传录音 `--ref audio:./录音.wav`。其他复刻音色首次在 3.0 合成时,官方说明会激活并收取音色槽位费,用前先跟用户确认。

## 1.5 参数选型(CLI flag)

| 意图 | 推荐参数 |
|---|---|
| 试听 / 语音便签 / 内部用 | 默认(`mp3`,24000 Hz,64 kbps) |
| 视频配音 / 成片音轨 / 对外发布 | `--encoding mp3 --sample-rate 48000 --bit-rate 160000`(码率只有 64000 / 160000 两档) |
| 进剪辑 / 二次处理 / 拼接 | `--encoding wav --sample-rate 48000`(无损母版;CLI 请求 pcm 后本地加 WAV 头) |
| 原始采样流 | `--encoding pcm`(16-bit 单声道小端,无文件头) |
| 念快 / 念慢 | `--speed 1.2` / `--speed 0.85`(倍率 0.5–2.0) |
| 音量大 / 小 | `--volume 1.3` / `--volume 0.8`(倍率 0.5–2.0) |
| 音调高 / 低 | `--pitch 3` / `--pitch -3`(半音 [-12,12]) |
| 句尾留白 | `--silence-ms 300`(0–30000,**只加在整段最后一句之后**) |
| 字幕时间戳 | `--subtitle`(建议同时显式 `--language`) |
| 文本含 Markdown / LaTeX 要按格式读 | `--markdown`(`enable_markdown_filter`,默认关) |

> 冷门字段用 `--from-json base.json` 传 3.0 请求体(深度合并,flag 覆盖同名字段):`session_id`(同一段对话的多次串行请求用同一个值)、`text_normalization: false`(关闭数字日期归一化)、`watermark: {"aigc_watermark": true}` 等。`ogg_opus` 固定 48000 Hz。

## 1.6 文本输入与长度

- 短文本用 `-p/--text`;长文本/多行用 `--text-file PATH`(UTF-8)。
- **单次 ≤10000 字符**(超了 CLI 直接报 `INVALID_INPUT`)。计费按字符:汉字计 2,英文字母/假名计 1,标点空格各计 1。
- 超过一万字:按段落切成多份,分别 `synthesize`,参数保持一致,再用 ffmpeg 拼(或用 `--encoding wav` 便于无依赖拼接)。

## 1.7 情感、语气与停顿

- **情感标签(内联)**:直接写在文本里,如 `[happy] 太好了![laughs] 我们今晚就试试。` 单向接口支持 82 个标签(控制类 54 + 副语言类 28),完整清单与规则见 `references/voices-and-style.md` §2。
- **表达指令**:`--instruct "温柔自然"`(→ `voice_settings.instructions`,可重复)。描述整体"怎么说"。
- **停顿**:标点最稳(逗号短停、句号长停、省略号拖顿);句尾留白 `--silence-ms`。
- **SSML**:`--ssml` 把文本当 SSML 解析;3.0 文档没列出支持哪些标签,**以官方为准**,且 **SSML 模式与情感标签互斥**。优先用标点 + 标签 + 指令。

## 1.8 字幕 / 对齐

`--subtitle` 请求字级时间戳,合成成功后再写一份 `<音频>.words.json`(3.0 原生格式:`[{word, startTime, endTime, confidence}, ...]`,单位秒),envelope 里给 `subtitle_path`。注意:`--language` 不填(auto)时,若识别出的语种不支持字幕会被直接拒绝,所以要字幕时**显式指定 `--language`**。

## 1.9 产物验证(Claude 听不见音频)

1. 确认 envelope 的 `audio_path` 存在、`bytes` 非零。
2. 把 `voice` / `model` / `encoding` / `sample_rate` 报给用户(3.0 不返回计费字数)。
3. 时长用 ffprobe(不是 Read):
   ```bash
   ffprobe -v error -show_entries format=duration,bit_rate -of default=nw=1 out.mp3
   ```
   没 ffprobe 就明说"装一下 ffmpeg 或你自己听",别假装听过。

## 1.10 常见错误处置(按退出码)

错误 envelope 的 `error.details.hint` 会给出针对性建议,先看它。

- `CONFIG_MISSING` / `INVALID_INPUT`(exit 2)→ 引导 `config init` / `config set ...`,或按 message 修参数。
- `IO_ERROR`(exit 3)→ 检查 `--out` 路径可写;父目录不存在时用结尾带 `/` 的目录形式自动创建。
- `API_ERROR`(exit 4)→ 看 `details.status` / `details.error`:
  - TTS 401 `Invalid X-Api-Key` → key 不是豆包语音控制台的 3.0 key(旧 key、方舟 key 都不行)。
  - TTS 403 `resource ID is mismatched with speaker...` → 音色不是 3.0 音色,换 `voices` 里的。
  - `create` 401 `forbidden by IP whitelist ... clientIP: x.x.x.x` → 方舟 key 的 IP 白名单不含当前出口 IP:把该 IP 加进白名单,或走白名单内的网络。
  - `create` 400 `SpeechContentNotSpecifiedByPrompt` → prompt 里没写清要说的台词(1.5 不接受纯音效 prompt)。
  - 429 → 退避重试(方舟同步接口限 RPM 120、并发 5)。
- `NETWORK_ERROR`(exit 5)→ CLI 已对连接失败自动重试 3 次;仍失败就查网络/代理,`config show` 核对 endpoint。
- `INTERNAL`(exit 10)→ bug,带 `--verbose` 跑一次拿 stacktrace,报 issue。

## 1.11 红线 — 动手前自检,出现立即停下

- 别 `Read` 音频文件 → 用 `ffprobe` 报时长/元数据。
- 别凭记忆说"已生成" → 先确认 `audio_path` 存在 + `bytes` 非零。
- 别把数字/符号/英文缩写原样丢给 TTS → 先按 Part 2.3 规范化成"读法"。
- 别用 2.0 音色 id → 3.0 只认 `*_v3_*` 音色。
- 别自造情感标签(`[开心到飞起]` 无效)、别用中文括号 `【】`;SSML 模式里别写标签。
- 别在 `create` 里用 `voice:S_gReUP2I72`(方舟不认,404)→ 用 `--ref audio:` 传录音。
- 一段 `dialogue` 里同一角色别换音色(否则像"换了人")。
- 别手拼 curl → 走 CLI,envelope/退出码才统一。
- 别做 ASR(本 CLI 只合成);别把 key 写进命令行参数、shell history 或对话。

## 1.12 安全与预期

- TTS 合成是**流式同步**的,通常几秒内返回;文本越长越慢。默认超时 60s,超长文本可加 `--timeout 180`。
- 计费按输入字符数(汉字计 2)。
- 音频文件务必传 `--out` 显式路径,别在任意目录默认落盘。
- 脚本场景首选默认 `--format json` + 全局 `--jq '.audio_path'`,稳定可解析。`--jq` **只支持路径**(`.`、`.audio_path`、`.voices[0].id`),不是完整 jq;写成 `{a,b}`、`.a | .b` 这类会在发请求前报 `INVALID_INPUT`(exit 2)。要多字段或复杂过滤,就不加 `--jq`,把 JSON 输出管道给真正的 `jq`。

## 1.13 生成式音频 `create` —— 默认不用,由用户主动选(≤6 分钟)

`synthesize`/`dialogue`(确定性 TTS)是**默认**。`create` 底层是**另一套生成式模型 Seed Audio 1.5**(火山方舟,模型 `doubao-seed-audio-1-5-261128`):**单独的方舟 key**(可能有 IP 白名单)、**按生成时长单独计费**、结果**不确定**(同一 prompt 每次不同、不可逐字精确控)、非流式(整段生成完才返回)。所以 **`create` 是 opt-in——动手前先让用户明确选它,别自作主张替他走生成式**。

**判断规则**:

- **能用 `synthesize`/`dialogue` 做**(本质是"念文字")→ **默认走 TTS**。若生成式能明显更省事(如人声 + 环境音/BGM 一次出整轨、按参考音频/图片/视频生成声线),**把选择摆给用户**:
  > 「这段有两种做法:① `create` 一次生成(Seed Audio 1.5,需方舟 key、按时长计费、效果有波动);② TTS 出干声 + 后期混音(可控、发布级)。你要哪种?」
- **注意:1.5 要求 prompt 里写出要说的台词**,纯音效/纯环境音(没有人声台词)的 prompt 会被拒(`SpeechContentNotSpecifiedByPrompt`)。纯音效需求要如实告诉用户这个限制。

**用户明确选了 `create` 后**,再读 `references/create-generative-audio.md`(命令、`--ref`、prompt 写法、限制、验证),按它落地。

---

# Part 2 — 怎么写合成文本(创意层)

你是 Seed TTS 3.0 的"文本规范化 + 配音导演"。目标:让模型**读得对、读得自然、读出情绪**。

## 2.1 平台规格(Seed TTS 3.0)

| 维度 | 规格 |
|---|---|
| 模型 | `doubao-seed-tts-3.0`(`-m` 可改 model_id) |
| 音色 | 仅 3.0 音色(`multi_*_v3_uranus_bigtts`),都支持指令 / 跨语种 / 情感标签 |
| 语种 | 100 多种语言 + 16 种汉语方言(`--language`,默认 auto,建议显式) |
| 文本长度 | 单次 ≤10000 字符 |
| 音频格式 | mp3 / pcm / ogg_opus(+ CLI 本地封装 wav) |
| 采样率 | 8000 / 16000 / 22050 / 24000 / 32000 / 44100 / 48000(默认 24000;ogg_opus 固定 48000) |
| 码率 | 64000 / 160000(mp3、ogg_opus) |
| 语速 / 音量 | 倍率 0.5–2.0 |
| 音调 | 半音 [-12,12] |
| 情感 | 内联标签 82 个 + 表达指令 |
| 发音 | 发音词典 `--pronounce` |
| 字幕 | 字级时间戳(秒) |

## 2.2 核心心法:为"听"而写,不是为"看"而写

人读文字会自动脑补读法;模型不会。你的首要任务是把**面向眼睛的文本**改写成**面向耳朵的可听文本**:展开数字符号、控制停顿、纠正多音字、标注情绪。

| 心法 | 落到哪一节 |
|---|---|
| 数字/符号/缩写 → 读法 | 2.3 文本规范化 |
| 用标点和留白控制节奏 | 2.4 停顿与节奏 |
| 用情感标签 + 指令给情绪 | 2.5 情感与语气 |
| 多语种/方言显式锚定 | 2.6 多语种与方言 |
| 超长文本切段不撕裂 | 2.7 长文本 |

## 2.3 文本规范化(读对的前提)

把"写法"改成"读法",并在交付时**透明披露**改了什么。3.0 默认开着文本归一化(数字、日期会自动处理),但关键处自己写成读法最稳:

- **数字**:`3.14`→"三点一四";`2026`(年)→"二零二六";`2026`(数量)→"两千零二十六";电话 `13800138000` 逐位"幺三八……"。
- **金额/单位**:`$5`→"五美元";`5kg`→"五千克";`5%`→"百分之五";`12:30`→"十二点三十分"。
- **符号**:`&`→"和";`/`→"每"或"斜杠"(按语义);`~`→"到"。
- **英文缩写**:按需要保留或改成中文读法;`Mr.`→"先生"。
- **多音字/生僻字**:用**发音词典**纠正,不用改字:`--pronounce "重庆/(chong2)(qing4)"`(每个音节一对括号,数字表声调);也能做文本替换 `--pronounce "AI/人工智能"`。可重复传多条。
- **Markdown**:3.0 默认**不解析** Markdown(`enable_markdown_filter` 默认关)。交给 TTS 的文本最好先去掉 Markdown 记号;确实要按格式读(含 LaTeX 公式)时加 `--markdown`。

## 2.4 停顿与节奏

- **标点是最稳的停顿控制**:逗号(短停)、句号/问号/叹号(长停)、分号(中停)、省略号(拖顿/迟疑)、破折号(语气延展)。
- **句尾留白**:`--silence-ms 200~500`(只加在整段末尾)。
- **节奏类标签**:`[slow]` / `[fast]` / `[very slow]` / `[hurried]` 等控制后续文本的语速感(见 references)。整体语速用 `--speed`。

## 2.5 情感与语气

两种手段,可以一起用:

1. **内联情感标签**(局部、可在句中切换):英文半角方括号写在文本里,标签本身不会被读出。
   - **控制类**(如 `[happy]` `[sad]` `[angry]` `[whispering]` `[slow]` `[loud]`):作用于**其后的所有文本**,直到下一个控制类标签。情绪转折处换标签:`[sad] 原以为这次没机会了。[happy] 刚收到通知,我们入选了!`
   - **副语言类**(如 `[laughs]` `[sighs]` `[coughs]` `[gasps]`):只在该位置插入一段非语言人声,不改变前后情绪。插了 `[laughs]` 就别再写"哈哈哈"。
   - 只用官方清单里的标签,表外的会被过滤;不支持嵌套、不支持中文括号;SSML 模式下不能用。
2. **表达指令** `--instruct`(整段基调):如 `--instruct "温柔自然"`、`--instruct "专业清晰的播报语气"`。一条聚焦一种语气。

实测:不加 `--markdown` 时标签同样生效且不会被读出(字幕时间戳里没有标签文字)。官方标签页提到"使用标签时需开启 Markdown 过滤";如果遇到标签被念出来或不生效,再加 `--markdown` 试。

完整 82 个标签、指令句式见 `references/voices-and-style.md`。

## 2.6 多语种与方言

- `--language` 指定合成语种:`zh` / `en` / `en-GB` / `yue`(粤语)/ `ja` / `ko` / `fr` / `de` …(完整代码见[官方语种列表](https://docs.volcengine.com/docs/doubao-voice/seed-tts-3-0-language-support);默认 auto,建议显式;要字幕时必须是支持字幕的语种)。
- **方言**:`--language zh-CN-x-<方言>`,方言有 `beijing` `changsha` `dongbei` `henan` `hubei` `kejia` `minnan` `nanchang` `nanjing` `shaanxi` `shandong` `shanghai` `sichuan` `taiwan` `tangshan` `tianjin`。配 `--dialect-boost`(依据第一条 `--instruct` 增强方言味),如 `--instruct "地道四川话" --dialect-boost`。
- 任何预置音色都能说这些语种;方言优先选"趣味口音"里对应方言的音色效果更好。

## 2.7 长文本

- ≤10000 字符:直接 `synthesize --text-file` 一次出整段。
- 更长:在句号/段落边界切成多份,每份 ≤10000 字符、自包含;跨段**音色、`--speed`、`--encoding`、`--sample-rate` 必须一致**;段间留白用 `--silence-ms`。需要跨段语气连贯时,可用 `--from-json` 给每段同一个 `session_id`。

## 2.8 SSML(以官方为准)

`--ssml` 把 `-p`/`--text-file` 的内容当 SSML 解析(`ssml` 字段,与 `text` 互斥)。3.0 文档没有列出支持的标签集合,只说"须在目标版本确认",所以:先用标点 + 情感标签 + `--pronounce` 解决;确实要 SSML 时先小段试,并告诉用户效果以官方为准。SSML 模式下情感标签不生效。

## 2.9 场景模板(详见 references)

- **有声书/旁白**:有声阅读类音色(擎苍 / 深夜播客 / 悬疑解说)+ 按章节合成 + 段间 `--silence-ms 300`。
- **新闻/播报**:沉稳音色(云舟 / 知性女声)+ `--instruct "专业清晰的播报语气"` + `--speed 1.05~1.15`。
- **广告/营销**:有感染力音色 + `[excited]` 等标签 + 关键词前后留停顿。
- **多角色对话**:每个角色一个音色,逐句分别合成再按顺序拼接(Part 3.2)。

完整音色场景对照、指令库、标签清单、规范化清单在 `references/voices-and-style.md`。

> 生成式音频 `create` 的 prompt 是另一套写法——仅在用户选了 `create` 后,见 §1.13 门 + `references/create-generative-audio.md`。

---

# Part 3 — 端到端 workflow

## 3.1 单段 / 整段合成(synthesize)

```
Step 1: 听用户要念什么 / 什么场景
Step 2: 按 Part 2 把文本规范化成可听文本(数字符号展开、停顿标点、需要时 --pronounce、情感标签)
Step 3: 选音色(voices 或用户指定)+ 语气(标签 / --instruct)+ 语种 + 格式
Step 4: seedaudio-cli synthesize 跑(同步返回 + 落盘)
Step 5: 确认 audio_path 存在 + bytes 非零,报 voice/encoding/sample_rate;需要时 ffprobe 报时长
```

最小例子:
```bash
seedaudio-cli synthesize \
  -p "你好,这里是今天的天气预报。" \
  --voice multi_male_m191_v3_uranus_bigtts \
  --language zh --encoding mp3 --sample-rate 24000 \
  --out weather.mp3
```

## 3.2 多角色对话配音:`dialogue`

**触发词**:"多角色配音"、"对话配音"、"剧本配音"、"每个人不同声音"、"广播剧"。

一条命令吃一个**剧本**(每行 `角色: 台词`)+ 一份**角色→音色**映射,逐行按角色音色合成,按剧本顺序拼成一段。台词里可以直接写情感标签。

剧本 `play.txt`:
```
# 注释行(# 开头)和空行会被忽略
旁白: 夜已经很深了,公寓的门被轻轻推开。
小美: [happy] 你怎么才回来呀,我都等你好久了。
阿强: [tired] 路上堵得厉害,对不住。[sighs]
```

```bash
seedaudio-cli dialogue --script play.txt \
  --voice 旁白=multi_male_xuanyijieshuo_v3_uranus_bigtts \
  --voice 小美=multi_female_wenrouxiaoya_v3_uranus_bigtts \
  --voice 阿强=multi_male_yangguangqingnian_v3_uranus_bigtts \
  --instruct 小美="温柔、略带撒娇" \
  --language zh --keep-segments --out play.mp3
```

要点:
- `--voice 角色=音色ID` 可重复;每个出现的角色都必须有映射,缺了报 `INVALID_INPUT`(会列出缺哪个)。所有音色都得是 3.0 音色。
- `--instruct 角色=指令` 可重复,给某角色固定基调;句内情绪变化用标签。
- `--language`、`--pronounce`、`--speed`、`--volume`、`--pitch`、`--encoding`、`--sample-rate` 对全剧统一。
- 角色↔音色映射一次定好别换(同角色换音色 = 换人);`--keep-segments` 把每行音频留在 `<out>.segments/`,某句不满意只重做那行。
- mp3/ogg 拼接需要 ffmpeg;没有 ffmpeg 就用 `--encoding wav` 或 `pcm`(纯标准库拼接)。
- 也可以不写文件,用 `-p $'旁白: ...\n小美: ...'` 直接传剧本。

---

# Part 4 — 交互指引

识别到语音合成需求时:

### Step 1 — 听需求
用户给的可能是:一段要念的文本 / 一个意图("帮我把这篇推文配个音")/ 一个场景("有声书旁白")。

### Step 2 — 确认关键项(用户说清的可跳过)
1. **音色/角色**:男声/女声、风格(沉稳/温柔/活泼/播报)、语种口音,或具体音色 id。不确定就 `voices` 列几个给用户挑。
2. **语气情感**:平述 / 开心 / 安抚 / 播报 / 悬念…(→ 情感标签 + `--instruct`)。
3. **格式**:mp3(通用)还是 wav(要二次处理/拼接);采样率。
4. **长度/形态**:≤10000 字符用 `synthesize` 一次出;多角色对话走 `dialogue`(3.2)。**生成式音频默认不用 `create`——按 §1.13 先让用户主动选**。

### Step 3 — 规范化文本
按 Part 2.3 把数字/符号/缩写展开,按 2.4 补停顿标点,需要时加 `--pronounce` 和情感标签,并准备"优化问题"披露改动。

### Step 4 — 跑 CLI
按 Part 1 跑(同步 + 落盘),不手拼 curl。

### Step 5 — 验证 + 汇报
- `audio_path` 存在?`bytes` 非零?
- 报 `voice` / `encoding` / `sample_rate`;需要时 ffprobe 报时长。

### Step 6 — 微调
用户可要求:换音色/语气、调语速音量音调、改某段文本、换标签、换格式。
