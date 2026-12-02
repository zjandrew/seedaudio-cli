# create —— 生成式音频(Seed Audio 1.5)落地参考

> **只在用户已明确选择"用生成式音频"后再读这份**(是否用、如何把选择摆给用户,见 SKILL §1.13 的门)。
>
> `create` 底层是火山方舟上的 **Seed Audio 1.5**(`doubao-seed-audio-1-5-261128`):同步、非流式(整段生成完才返回),**输出 ≤6 分钟**;用**方舟 API key**(`ark_api_key`,和 TTS key 不通用,可能有 IP 白名单);**按生成时长计费**(`usage.duration_ms`);结果**不确定**(同一 prompt 每次不同、不可逐字精确控)。

## 能做什么

- **人声 + 音效/BGM/环境音**:一段 prompt 同时生成人声和背景声,一次出整轨(TTS 只出干声)。
- **多角色对白**:一段 prompt 定义多个说话人,模型自动编排时序。
- **副语言**:笑声、叹气、停顿、气声等。
- **按参考生成**:参考音频/音色(最多 6 段,复刻声线)、参考图片(按形象生成声线)、参考视频(给画面配音)。
- **时间控制**:可在 prompt 里指定总时长、台词起止、音效出现时机。

**不能做**:没有台词的纯音效/纯环境音。实测 `一声清脆的鸟鸣` 这类 prompt 会被拒(`SpeechContentNotSpecifiedByPrompt`)——**prompt 必须写出要说的完整台词**。也不支持纯方言。

## 命令 / 参考(`--ref` 可选,可重复;音频/音色顺序对应 prompt 里的 `@音频1/2/…`)

```bash
# 纯 prompt(必须含台词)
seedaudio-cli create -p "下雨的咖啡馆,雨声与杯碟轻响,一位温柔的女声轻声说:“又是一个适合发呆的午后。”" --out cafe.mp3

# 用预置音色当参考(speaker://)
seedaudio-cli create -p "用 @音频1 的音色,激昂地播报:“比赛现在开始!”" \
  --ref voice:multi_male_xuanyijieshuo_v3_uranus_bigtts --out n.mp3

# 用本地录音当参考(自动转 data URI;wav/mp3,2–30 秒,≤15MB)
seedaudio-cli create -p "用 @音频1 的音色,温柔地说:“晚安,好梦。”" --ref audio:./sample.wav --out g.mp3

# 图片参考(只能 1 张,不能和音频/音色/视频混用)
seedaudio-cli create -p "给这个角色配一句:“我终于找到你了。”" --ref image:./character.png --out line.mp3

# 视频参考(只能 URL:http(s):// 或 tos://)
seedaudio-cli create -p "为画面中的主持人配一句开场白:“欢迎收看。”" --ref video:https://example.com/clip.mp4 --out v.mp3

# 字幕(srt = 句级;jsonl = 字级)、水印、wav 输出
seedaudio-cli create -p "..." --subtitle srt --watermark --encoding wav --out a.wav
```

`--ref` 写法:

| 写法 | 发出去的内容 | 限制 |
|---|---|---|
| `voice:<音色ID>` | `speaker://<ID>`(实测 2.0 和 3.0 预置音色都能用) | 和音频共享 6 段额度 |
| `voice:file-xxx` | `file://file-xxx`(方舟 Files API 注册的音色文件) | 同上 |
| `audio:PATH_OR_URL` | 本地文件 → `data:audio/<wav\|mp3>;base64,...` | wav/mp3;单段 2–30 秒、≤15MB;总时长 ≤180 秒 |
| `image:PATH_OR_URL` | 本地文件 → `data:image/<fmt>;base64,...` | 1 张,≤10MB,jpeg/png/webp/bmp/tiff/gif/heic/heif |
| `video:URL` | URL 原样 | 1 段,4–360 秒,mp4/mov |

**豆包语音控制台的复刻音色(`S_...`)在方舟上不可见**:实测 `voice:S_gReUP2I72` 报 404 `ResourceNotFound`。要在 1.5 里用自己的声音,直接 `--ref audio:./我的录音.wav`,或用方舟 Files API(`purpose=voice`)注册音色文件后 `--ref voice:file-...`(本 CLI 未封装注册)。

## 参数 / 限制

- prompt ≤10000 字符;输出 ≤6 分钟。
- `--encoding mp3|wav|pcm|ogg_opus`(默认 mp3;实测 mp3 输出是 44.1kHz 立体声);`--sample-rate` 不传则服务端默认 44100(可选 8000/16000/24000/32000/44100/48000,**没有 40000**;ogg_opus 只能 48000)。
- `--speech-rate` / `--loudness-rate`(均 [-50,100])、`--pitch`([-12,12]);`-m` 可换模型 id 或 Endpoint id。
- 冷门字段用 `--from-json base.json`(深度合并,flag 覆盖同名字段)。
- `--dry-run` 会把 data URI 脱敏成 `<data:audio/wav;base64 NNKB>` 再打印,不需要 key。
- 默认超时 300 秒。方舟同步接口限 RPM 120、并发 5。
- 结果 URL 有效 24 小时、最多下载 100 次;CLI 会立即下载到 `--out`(字幕下载到同名 `.srt` / `.jsonl`)。

## 写 prompt:把它当"配音导演脚本"

prompt 是**创作指令 + 台词**。越复杂越要写成导演脚本:说清**声源分层、时间线、情感弧线、音色/角色、时长目标**,台词用引号括起来写全。

```
[时长目标] 生成一段约 60 秒的…;
[开场]     先是<环境音/音效>约 N 秒;
[主体]     然后<音色>的<角色>用<情绪/语气>说:“…台词…”;中间穿插<音效/环境音>;
[转折]     接着…(情绪如何变化);
[收尾]     最后以<…>结束。整体<风格基调>。
```

- **人声 + 背景**:分开写"背景有<环境音>"和"<音色>说:“台词”",说明人声在前、清晰。
- **副语言**:直接点名非文字的声音,如"先轻声笑两下""说完叹一口气""用气声耳语"。
- **参考音色**:`用 @音频N 的音色,<情绪>地说:“台词”`,`@音频N` 与 `--ref` 中音频/音色的顺序对上。
- **时间点**(官方示例里的写法):台词前加 `[2.7s:5.7s]` 指定这句的起止,如 `说道:[2.7s:5.7s]“美丽的旅程,值得一个璀璨的开始。”`;也可以按时间段分段描述,每段写成 `[0.000s:7.000s]<这段的声音描述>` 并用 `<end_of_timestamp>` 收尾,再接这段里的台词。
- 台词里的数字/符号按 SKILL Part 2.3 规范化。

## 验证 / 交付(生成式有波动)

- **你听不见**:确认 `audio_path` 存在、`bytes` 非零;报 `duration_ms`(计费时长)、`final_duration_ms`、`url`;`ffprobe` 核实际时长。
- 角色是否分得开、音效是否到位——**必须让用户实际听一遍**;不满意就微调描述重新生成(同一 prompt 每次也不同)。**要精确可控就回到 `synthesize` / `dialogue`。**
- 常见错误:401 `IP whitelist ... clientIP` → 方舟 key 的白名单要加这个 IP;401 `API key doesn't exist` → 用的不是方舟 key;400 `SpeechContentNotSpecifiedByPrompt` → prompt 里补上台词;404 `ResourceNotFound`(音色)→ 音色 id 方舟不认识。
