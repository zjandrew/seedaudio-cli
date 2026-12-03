# seedaudio-cli

CLI for Volcengine speech models, with an accompanying SKILL for Claude Code / AI agents:

- **Seed TTS 3.0** (`doubao-seed-tts-3.0`) — `synthesize` / `dialogue`. Unidirectional HTTP
  streaming endpoint (`POST /api/v3/text-to-speech/{voice_id}/streaming`): text in, audio file
  out, synchronous.
- **Seed Audio 1.5** (`doubao-seed-audio-1-5-261128`, on Volcengine Ark) — `create`.
  Generative audio (speech + sound effects / BGM, reference audio / voice / image / video),
  up to 6 minutes.

> **2.0.0 is a breaking upgrade.** Seed TTS 2.0 (`openspeech.bytedance.com`, `resource_id`,
> `seed-tts-2.0-*` models, 2.0 voices) and seed-audio-1.0 are no longer supported. See
> [Migrating from 1.x](#migrating-from-1x).

## Install

```bash
# Recommended:
uv tool install zjandrew-seedaudio-cli

# Or with pipx:
pipx install zjandrew-seedaudio-cli

# Companion SKILL:
npx skills add zjandrew/seedaudio-cli -g -y
```

The PyPI distribution is named `zjandrew-seedaudio-cli`; the binary is still `seedaudio-cli`.

Local development:

```bash
git clone https://github.com/zjandrew/seedaudio-cli.git
cd seedaudio-cli
uv sync --all-extras
uv run seedaudio-cli --version
```

## Configure

The two models use **two different keys**, and neither works for the other:

| Config key | Used by | Where to get it |
|---|---|---|
| `api_key` | `synthesize`, `dialogue` (Seed TTS 3.0, `X-Api-Key`) | [豆包语音控制台 > API Key 管理](https://console.volcengine.com/speech/new/setting/apikeys). Keys created for TTS 2.0 return 401 on 3.0, so create a new one. |
| `ark_api_key` | `create` (Seed Audio 1.5, `Authorization: Bearer`) | [火山方舟 > API Key 管理](https://ark.volcengine.com/region:cn-beijing/apikey). If the key has an IP whitelist, requests from other IPs get 401. |

```bash
# Interactive wizard (creates ~/.seedaudio-cli/config.json, chmod 600; keys are typed hidden):
seedaudio-cli config init

# Or set fields one by one (omit the value for secrets to get a hidden prompt):
seedaudio-cli config set api_key
seedaudio-cli config set ark_api_key
seedaudio-cli config set default_voice multi_female_tuanzi_v3_uranus_bigtts

# Or env vars:
export SEEDAUDIO_API_KEY=...
export SEEDAUDIO_ARK_API_KEY=...
export SEEDAUDIO_ENDPOINT=https://voice.cn-beijing.volces.com      # optional
export SEEDAUDIO_ARK_ENDPOINT=https://ark.cn-beijing.volces.com    # optional
```

Priority: CLI flag (`--api-key`, `--endpoint`, `--ark-api-key`, `--ark-endpoint`) > env var >
config file > built-in default. The generic `ARK_API_KEY` env var is deliberately **not** read.

### Multiple profiles

```bash
seedaudio-cli config list
seedaudio-cli config add prod
seedaudio-cli config use prod
seedaudio-cli --profile prod synthesize -p "..."
```

## Usage

```bash
# Text → speech (mp3, 24 kHz)
seedaudio-cli synthesize -p "你好，欢迎使用豆包语音合成" \
  --voice multi_female_tuanzi_v3_uranus_bigtts --out hello.mp3

# Emotion: inline tags in the text + a delivery instruction
seedaudio-cli synthesize -p "[sad] 原以为这次没机会了。[happy] 刚收到通知，我们入选了！" \
  --voice multi_female_tuanzi_v3_uranus_bigtts --instruct "轻快自然" --out happy.mp3

# Speed / volume are multipliers (0.5–2.0); pitch is semitones (-12..12).
# wav = pcm from the API + a local RIFF header.
seedaudio-cli synthesize -p "新闻播报示例" --voice multi_male_m191_v3_uranus_bigtts \
  --speed 1.1 --volume 1.0 --pitch 0 --encoding wav --sample-rate 48000 --out news.wav

# Pronunciation dictionary and dialects
seedaudio-cli synthesize -p "重庆的长江大桥" --voice multi_male_m191_v3_uranus_bigtts \
  --pronounce "重庆/(chong2)(qing4)" --out cq.mp3
seedaudio-cli synthesize -p "今天巴适得很" \
  --voice multi_female_sichuandialectfemalevoicedb_3_v3_uranus_bigtts \
  --language zh-CN-x-sichuan --instruct "地道四川话" --dialect-boost --out sc.mp3

# Long text (≤10000 characters per request)
seedaudio-cli synthesize --text-file chapter1.txt --voice multi_male_qingcang_v3_uranus_bigtts --out chapter1.mp3

# Word-level timestamps alongside the audio
seedaudio-cli synthesize -p "字幕对齐示例" --voice multi_female_tuanzi_v3_uranus_bigtts \
  --language zh --subtitle --out clip.mp3   # writes clip.mp3 + clip.mp3.words.json

# Multi-role dialogue: each line `角色: 台词`, mapped to a voice per role
seedaudio-cli dialogue --script play.txt \
  --voice 旁白=multi_male_xuanyijieshuo_v3_uranus_bigtts \
  --voice 小美=multi_female_wenrouxiaoya_v3_uranus_bigtts \
  --instruct 小美="温柔" --out play.mp3

# Generative audio (Seed Audio 1.5). The prompt must contain the words to be spoken.
seedaudio-cli create -p "下雨的咖啡馆，雨声与杯碟轻响，温柔的女声说：“又是一个适合发呆的午后。”" --out cafe.mp3
seedaudio-cli create -p "用 @音频1 的音色温柔地说：“晚安。”" --ref audio:./sample.wav --out g.mp3
seedaudio-cli create -p "用 @音频1 的音色说：“比赛开始！”" \
  --ref voice:multi_male_xuanyijieshuo_v3_uranus_bigtts --subtitle srt --out n.mp3

# Discover voices (the 3.0 voice list, filterable)
seedaudio-cli voices --language zh --gender female
seedaudio-cli voices --search 有声阅读

# Dry run (prints URL + request body, no API call — works without credentials)
seedaudio-cli --dry-run synthesize -p "..." --voice multi_female_tuanzi_v3_uranus_bigtts
```

The global `--jq` takes a path only (`.`, `.audio_path`, `.voices[0].id`); it is not full jq.
Anything else is rejected with exit code 2 before any API call. For more, pipe the JSON output
to real `jq`.

Less common request fields (`session_id`, `text_normalization`, `watermark`, …) can be passed
with `--from-json base.json`; it is deep-merged with the flags, and flags win.

## Migrating from 1.x

| 1.x | 2.0 |
|---|---|
| endpoint `https://openspeech.bytedance.com` | `https://voice.cn-beijing.volces.com` (old value in the config file is mapped automatically) |
| `resource_id`, `--resource-id` | removed (ignored if present in the config file) |
| `-m seed-tts-2.0-standard` / `-expressive` | `-m doubao-seed-tts-3.0` (default; a stored `seed-tts-2.0*` default model is dropped) |
| 2.0 voices (`zh_female_vv_uranus_bigtts`, …) | 3.0 voices only: `multi_{female\|male}_*_v3_uranus_bigtts` |
| `--speech-rate` / `--loudness-rate` (-50..100) | `--speed` / `--volume` (0.5–2.0 multipliers) |
| `--bit-rate` any value | `64000` or `160000` |
| `--instruct` → `context_texts` | `--instruct` → `voice_settings.instructions`; plus inline tags like `[happy]` |
| `create`: seed-audio-1.0 with the speech key | Seed Audio 1.5 on Ark, needs `ark_api_key` |
| `create` URL valid 2 h, ≤120 s output | URL valid 24 h, ≤6 min output; prompt must include the spoken words |

TTS 2.0 voice clones (`S_…`) keep working on 3.0: one was tested with plain text, inline tags,
`--similarity-boost` and English. Per the docs, a clone's first 3.0 synthesis may activate it and
charge a voice-slot fee. Clones are not visible to Seed Audio 1.5 on Ark, so `create` needs a
recording via `--ref audio:` instead.

## SKILL

`skills/seedaudio/SKILL.md` ships in this repo. Install for Claude Code:

```bash
npx skills add zjandrew/seedaudio-cli -g -y
```

## Exit codes

| Code | Meaning |
|---|---|
| 0 | success |
| 2 | INVALID_INPUT / CONFIG_MISSING |
| 3 | IO_ERROR |
| 4 | API_ERROR |
| 5 | NETWORK_ERROR |
| 10 | INTERNAL |

## License

MIT
