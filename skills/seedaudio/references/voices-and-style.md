# 音色 · 情感标签 · 语气 · 文本规范化参考(Seed TTS 3.0)

写合成文本、选音色、给语气时查这里。音色 id 来自[官方 3.0 音色表](https://docs.volcengine.com/docs/doubao-voice/voice-list-3-0-1)(`seedaudio-cli voices` 内置同一份,可过滤);官方表可能有更新,不确定时让用户核对。

---

## 1. 音色场景对照

**3.0 只接受 3.0 音色**(`multi_{female|male}_*_v3_uranus_bigtts`);2.0/1.0 的 `zh_female_*_uranus_bigtts` 之类会被拒。所有 3.0 预置音色都支持指令遵循、跨语种、情感标签。

| 场景 | 候选音色(名称 → id) | 配套参数 |
|---|---|---|
| 通用 / 日常 | 团子 `multi_female_tuanzi_v3_uranus_bigtts`、小天 `multi_male_taocheng_v3_uranus_bigtts`、云舟 `multi_male_m191_v3_uranus_bigtts`、温柔小雅 `multi_female_wenrouxiaoya_v3_uranus_bigtts`、阳光青年 `multi_male_yangguangqingnian_v3_uranus_bigtts` | 默认参数即可 |
| 有声书 / 长篇旁白 | 擎苍 `multi_male_qingcang_v3_uranus_bigtts`、深夜播客 `multi_male_shenyeboke_v3_uranus_bigtts`、悬疑解说 `multi_male_xuanyijieshuo_v3_uranus_bigtts`、儿童绘本 `multi_female_xiaoxue_v3_uranus_bigtts`、少儿故事 `multi_female_shaoergushi_v3_uranus_bigtts` | 段间 `--silence-ms 300` |
| 新闻 / 播报 / 知识 | 云舟、知性女声 `multi_female_zhixingnv_v3_uranus_bigtts`、心灵鸡汤 `multi_female_xinlingjitang_v3_uranus_bigtts` | `--instruct "专业清晰的播报语气"`,`--speed 1.05~1.15` |
| 客服 / 提示音 | 暖阳女声 `multi_female_kefunvsheng_v3_uranus_bigtts`、客服婉君 `multi_female_jietingkefu_wanjun_v3_uranus_bigtts`、活力小满 `multi_female_huoliyingxiao_nv_v3_uranus_bigtts`、营销小楠 `multi_female_yingxiaokefu_xiaonan_v3_uranus_bigtts` | 短句,音量适中 |
| 视频配音 / 角色 | TVB女声 `multi_female_tvbnv_v3_uranus_bigtts`、译制片男 `multi_male_yizhipiannan_v3_uranus_bigtts`、俏皮女声 `multi_female_qiaopinv_v3_uranus_bigtts`、猴哥 `multi_male_sunwukong_v3_uranus_bigtts`、佩奇猪 `multi_female_peiqi_v3_uranus_bigtts`、儒雅逸辰 `multi_male_ruyayichen_v3_uranus_bigtts` | 情感标签 + 指令 |
| 陪聊 / 轻松 | 春日部姐姐 `multi_female_chunribu_v3_uranus_bigtts`、小何(台湾口音)`multi_female_xiaohe_taiwan_v3_uranus_bigtts`、开朗弟弟 `multi_male_kailangdidi_v3_uranus_bigtts` | |
| 方言 / 粤语 | 安逸川妹(四川话)`multi_female_sichuandialectfemalevoicedb_3_v3_uranus_bigtts`、长沙小湘 `multi_female_changshadialectfemalevoicedb_1_v3_uranus_bigtts`、豫州小妮(河南话)`multi_female_henandialectfemalevoicedb_1_v3_uranus_bigtts`、粤语小滨 `multi_male_cantonesemalevoicedb_3_v3_uranus_bigtts`、粤语小洁 `multi_female_cantonesefemalevoicedb_4_v3_uranus_bigtts` | `--language zh-CN-x-sichuan` / `yue` 等,方言加 `--dialect-boost` |
| 英语(美式) | Jamie `multi_male_jamie_v3_uranus_bigtts`、Sarah `multi_female_sarah_v3_uranus_bigtts`、Jenny `multi_female_jenny_v3_uranus_bigtts`、Marcus `multi_male_marcus_v3_uranus_bigtts`、Lisa `multi_female_lisa_v3_uranus_bigtts` | `--language en` |
| 英语(英式) | Tobias `multi_male_benukaudiobook_v3_uranus_bigtts`、Stokie `multi_female_stokie_v3_uranus_bigtts` | `--language en-GB` |

更多:`seedaudio-cli voices --search 有声阅读` / `--language en` / `--gender male`。

**选音色三原则**:
1. 一个"角色/栏目"全程**固定一个音色**,换音色 = 换人。
2. 不确定 id 就 `voices` 查,别瞎填;别用 2.0 音色 id。
3. 本人复刻音色 `S_gReUP2I72` 已实测可用于 3.0(标签、指令、跨语种都正常),想更像本人加 `--similarity-boost`;它不能用于 `create`。其他新复刻音色首次合成会激活并收取音色槽位费,用前征得用户同意。

---

## 2. 情感标签(内联 Inline Tag)

来源:[音频情感标签最佳实践](https://docs.volcengine.com/docs/doubao-voice/audio-emotion-tag-inline-best-practices)。单向接口(本 CLI 用的就是单向)支持**全部 82 个**:控制类 54 + 副语言类 28。官方说中文名或英文名都生效;下表「含义」列只是说明,不一定是官方中文标签名,**统一写英文标签**。

### 2.1 用法规则

- 写在文本里,**英文半角方括号** `[happy]`;不支持中文括号、不支持嵌套、不能和 Markdown 语法嵌套。标签本身不会被读出。
- **只用下表里的标签**;表外的方括号内容会被过滤(不读也不生效),如 `[开心到飞起]` 无效。方括号内容超过 100 字符时不当标签,会被当正文读出来。
- **控制类**:作用于其后的所有文本,直到下一个控制类标签,或文本过长被服务端自动切分(切轮)为止。情绪转折处要换标签;长段落里要延续同一情绪,就在新段落开头再写一次。
- **副语言类**:只在所在位置插入一段非语言人声(笑、叹气、咳嗽…),不改变前后文本的情绪。插了 `[laughs]` 就别再写"哈哈哈"。
- 情绪类和副语言类可以组合:`[happy] 这个主意太好了![laughs] 我们今晚就试试。`
- **与 SSML 互斥**:`--ssml` 模式下标签不生效。
- 官方页提到用标签时"需开启 Markdown 过滤";实测不加 `--markdown` 标签也生效、不被读出。若遇到标签被念出来,加 `--markdown` 再试。

示例:
- `[sad] 原以为这次没机会了。[happy] 刚收到通知,我们入选了!`
- `[whispering] 别出声,他就在门外。[gasps]`
- `[serious] 请注意,[slow] 以下内容非常重要。`

### 2.2 控制类(54 个):情绪、态度、音高、音量、语速、发声方式

| 标签 | 含义 | 标签 | 含义 | 标签 | 含义 |
|---|---|---|---|---|---|
| `[happy]` | 开心 | `[commanding]` | 命令 | `[indifferent]` | 冷漠 |
| `[excited]` | 兴奋 | `[pleading]` | 恳求 | `[very low pitch]` | 音高很低 |
| `[bored]` | 无聊 | `[reassuring]` | 安抚 | `[low pitch]` | 音高低 |
| `[sad]` | 伤心 | `[sarcastic]` | 讽刺 | `[high pitch]` | 音高高 |
| `[distressed]` | 心理痛苦 | `[laughing]` | 边笑边说 | `[very high pitch]` | 音高很高 |
| `[angry]` | 生气 | `[crying]` | 边哭边说 | `[very slow]` | 语速很慢 |
| `[nervous]` | 紧张 | `[disappointed]` | 失望 | `[slow]` | 慢速 |
| `[fearful]` | 恐惧 | `[hopeless]` | 无望 | `[fast]` | 快速 |
| `[panicked]` | 恐慌 | `[desperate]` | 急切无助 | `[very fast]` | 语速很快 |
| `[surprised]` | 惊讶 | `[frustrated]` | 挫败 | `[very quiet]` | 极低音量 |
| `[disgusted]` | 厌恶 | `[worried]` | 担心 | `[quiet]` | 低音量 |
| `[curious]` | 好奇 | `[embarrassed]` | 尴尬 | `[loud]` | 高音量 |
| `[puzzled]` | 疑惑 | `[guilty]` | 愧疚 | `[very loud]` | 极高音量 |
| `[confident]` | 自信 | `[thoughtful]` | 若有所思 | `[whispering]` | 耳语 |
| `[soft]` | 轻柔发声 | `[shouting]` | 大喊 | `[muttering]` | 咕哝 |
| `[weak]` | 无力 | `[tired]` | 疲惫 | `[in pain]` | 疼痛中说话 |
| `[panting]` | 边喘气边说 | `[trembling]` | 声音颤抖 | `[stammering]` | 结巴 |
| `[sympathetic]` | 同情 | `[serious]` | 严肃 | `[hurried]` | 急促 |

### 2.3 副语言类(28 个):在该位置插入非语言人声

| 标签 | 含义 | 标签 | 含义 | 标签 | 含义 | 标签 | 含义 |
|---|---|---|---|---|---|---|---|
| `[laughs]` | 笑声 | `[sobs]` | 抽泣 | `[exhales]` | 呼气 | `[grunts]` | 闷哼 |
| `[chuckles]` | 轻笑 | `[wails]` | 嚎哭 | `[exhales sharply]` | 急促呼气 | `[groans]` | 呻吟 |
| `[giggles]` | 咯咯笑 | `[screams]` | 尖叫 | `[sighs]` | 叹气 | `[sniffs]` | 抽鼻子 |
| `[laughing hysterically]` | 失控狂笑 | `[scoffs]` | 轻蔑哼声 | `[pants]` | 喘息 | `[sneezes]` | 打喷嚏 |
| `[whimpers]` | 呜咽 | `[inhales]` | 吸气 | `[wheezing]` | 喘鸣 | `[smacks lips]` | 咂嘴 |
| `[cries]` | 哭声 | `[inhales deeply]` | 深吸气 | `[clears throat]` | 清嗓 | `[clicks tongue]` | 啧舌 |
| `[gasps]` | 倒吸气 | `[swallows]` | 吞咽 | `[coughs]` | 咳嗽 | `[yawns]` | 打哈欠 |

---

## 3. 表达指令库(`--instruct`)

`--instruct` 对应 `voice_settings.instructions`,描述整段的基调;句内变化交给情感标签。一条聚焦一种语气,具象优于抽象。

| 基调 | 指令示例 |
|---|---|
| 平述/中性 | `平和自然` |
| 开心 | `轻快上扬、雀跃` |
| 温柔安抚 | `温柔、放慢、带安抚感` |
| 难过 | `低沉缓慢、句尾下沉` |
| 专业播报 | `专业清晰的新闻播报语气` |
| 神秘悬念 | `压低声音、放慢、带神秘感` |
| 温暖治愈 | `温暖舒缓,像睡前故事` |
| 方言 | `地道四川话`(配 `--language zh-CN-x-sichuan --dialect-boost`) |

---

## 4. 文本规范化清单(读对的前提)

把"写法"改成"读法",交付时在"优化问题"里披露改了什么。3.0 默认开着文本归一化(`text_normalization`),但关键数字自己写成读法最稳。

### 数字
| 写法 | 读法 | 说明 |
|---|---|---|
| `3.14` | 三点一四 | 小数逐位 |
| `2026 年` | 二零二六年 | 年份逐位 |
| `2026 元` | 两千零二十六元 | 数量按数值 |
| `第 3 章` | 第三章 | 序数 |
| `13800138000` | 幺三八零零幺三八零零零 | 电话逐位,1 常读"幺" |
| `1/2` | 二分之一 | 分数 |
| `-5°C` | 零下五摄氏度 | |

### 金额 / 单位 / 时间
`$5`→五美元;`￥99`→九十九元;`5kg`→五千克;`5km`→五公里;`5%`→百分之五;`5‰`→千分之五;`12:30`→十二点三十分;`08:00`→上午八点。

### 符号
`&`→和;`@`→艾特;`#`→井号(或"第");`/`→每/斜杠(按语义);`~`→到(区间);`—`→停顿延展;`...`→省略号拖顿。**方括号 `[...]` 会被当成情感标签解析**——正文里要读的方括号内容改成别的写法。

### 缩写 / 外文
`API`→保留或改中文;`CEO`→保留或"首席执行官";`Mr.`→先生;`vs`→对;`OK`→好的。中英混读时 `--language zh` 一般即可;整段外语用对应语种代码。

### 多音字 / 生僻字 / 专名:发音词典
不用再换同音字,直接用 `--pronounce`(可重复):
- 纠正读音:`--pronounce "重庆/(chong2)(qing4)"`、`--pronounce "银行/(yin2)(hang2)"`(每个音节单独一对括号,数字 1–4 为声调)。
- 文本替换:`--pronounce "AI/人工智能"`(原词/目标文本)。
关键专名(人名/品牌)读错风险高时,提醒用户核对。

### Markdown / LaTeX
3.0 默认**不解析** Markdown。给 TTS 的文本先去掉 Markdown 记号;要按格式读(含 LaTeX 公式)时加 `--markdown`。

---

## 5. 停顿与节奏工具

| 手段 | 用法 | 适合 |
|---|---|---|
| 标点 | 逗号短停、句号长停、省略号拖顿、破折号延展 | **首选,最稳** |
| 节奏标签 | `[slow]` `[fast]` `[hurried]` `[very slow]` | 局部语速变化 |
| 整体语速 | `--speed 0.5~2.0` | 全段偏快/偏慢 |
| 句尾留白 | `--silence-ms 200~500` | 整段结尾(只加在最后一句之后) |
| 段间静音 | 分段合成时每段加 `--silence-ms`,或拼接时插静音 | 超长文分段 |
| SSML | `--ssml`(支持的标签以官方为准;与情感标签互斥) | 确有需要时小段试 |

> 别用空格、换行指望停顿。用标点、标签和 `--silence-ms`。

---

## 6. 进阶字段(走 `--from-json`)

没做成 flag 的 3.0 字段放进一个 JSON 文件当请求体基底;CLI 会深度合并,flag 覆盖同名字段:

```json
{
  "session_id": "chapter-03",
  "text_normalization": true,
  "watermark": {"aigc_watermark": true},
  "voice_settings": {"instructions": ["沉稳"]}
}
```

```bash
seedaudio-cli synthesize --from-json base.json -p "文本" --voice multi_male_m191_v3_uranus_bigtts --out a.mp3
seedaudio-cli --dry-run synthesize --from-json base.json -p "文本" --voice multi_male_m191_v3_uranus_bigtts   # 先打印核对
```

- `session_id`:同一段对话的多次串行请求用同一个值(服务端保留的历史有轮数/超时限制)。
- `text_normalization`:默认 true;要原样读数字串时设 false。
- `watermark.aigc_watermark`:结尾加音频节奏标识;`watermark.aigc_metadata` 是隐式水印元数据。
