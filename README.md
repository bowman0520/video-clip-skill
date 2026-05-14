# video-clip

本地视频裁剪工具，支持自定义宽高比（默认 1:1），采用模糊背景填充，完整保留主体画面，自动跳过开头黑屏。

## 功能特性

- **自定义宽高比**：通过 `--ratio` 指定输出比例（如 16:9、9:16、4:3），默认 1:1
- **自定义尺寸**：通过 `--size` 指定精确输出分辨率（如 1920x1080），指定后忽略 --ratio
- **模糊背景填充**：原视频完整居中显示，背景为模糊放大的原画面，不裁切主体、无黑边
- **开头黑屏自动跳过**：使用 FFmpeg blackdetect 检测开头连续黑屏并自动调整起始时间
- **5 分钟时长限制**：默认最长 300 秒，超出自动截断
- **音频保留**：自动检测并保留音频轨（AAC 128k）
- **Windows 中文路径兼容**：支持 MSYS/Git Bash 风格路径和中文文件名

## 依赖

- Python 3.10+
- FFmpeg（含 ffprobe）

安装 FFmpeg：

```bash
# 方法1: winget
winget install Gyan.FFmpeg

# 方法2: 手动下载
# 从 https://www.gyan.dev/ffmpeg/builds/ 下载 ffmpeg-release-essentials.zip
# 解压到 C:\ffmpeg\，将 bin 目录加入 PATH
```

## 使用方式

```bash
# 基本用法（默认 1:1 正方形，1080x1080）
python scripts/clip.py --input video.mp4

# 指定 16:9 横屏比例（自动计算 1920x1080）
python scripts/clip.py --input video.mp4 --ratio 16:9

# 指定 9:16 竖屏比例（自动计算 1080x1920）
python scripts/clip.py --input video.mp4 --ratio 9:16

# 指定 4:3 比例（自动计算 1440x1080）
python scripts/clip.py --input video.mp4 --ratio 4:3

# 指定精确输出尺寸（忽略 --ratio）
python scripts/clip.py --input video.mp4 --size 1920x1080

# 指定时间范围
python scripts/clip.py --input video.mp4 --start 0:30 --end 3:30

# 比例 + 时间范围
python scripts/clip.py --input video.mp4 --ratio 16:9 --start 0:30 --end 3:30

# 自定义输出路径
python scripts/clip.py --input video.mp4 --output D:/output/result.mp4

# 手动指定 FFmpeg 路径
python scripts/clip.py --input video.mp4 --ffmpeg-path "C:/ffmpeg/bin/ffmpeg.exe"

# 试运行（只打印命令，不执行）
python scripts/clip.py --input video.mp4 --ratio 16:9 --dry-run
```

## 参数说明

| 参数 | Flag | 默认值 | 说明 |
|------|------|--------|------|
| 输入路径 | `--input` / `-i` | （必填） | 视频文件路径 |
| 输出路径 | `--output` / `-o` | 同目录 `_clipped.mp4` | 输出文件 |
| 宽高比 | `--ratio` | 1:1 | 格式 W:H，如 16:9、9:16、4:3 |
| 输出尺寸 | `--size` | 按 --ratio 计算 | 格式 WxH，指定后忽略 --ratio |
| 开始时间 | `--start` / `-s` | 0 | 支持 HH:MM:SS / MM:SS / 秒数 |
| 结束时间 | `--end` / `-e` | 视频末尾 | 同上，受最长时长限制 |
| FFmpeg 路径 | `--ffmpeg-path` | 自动检测 | 手动指定 ffmpeg 可执行文件 |
| 试运行 | `--dry-run` | false | 只打印 FFmpeg 命令不执行 |

## 尺寸计算规则

- **仅指定 --ratio**：以 1080 为短边基准，自动计算输出尺寸
  - `--ratio 16:9` → 1920x1080
  - `--ratio 9:16` → 1080x1920
  - `--ratio 4:3` → 1440x1080
  - `--ratio 1:1` → 1080x1080
- **指定 --size**：直接使用指定尺寸，忽略 --ratio
- **都不指定**：默认 1:1，1080x1080

## 处理策略

使用模糊背景填充（blurred background fill），将原视频分为两层叠加：

- **背景层**：原视频放大至覆盖目标尺寸，居中裁切，boxblur 模糊
- **前景层**：原视频按比例缩放至完整适应目标尺寸，居中叠加

| 源视频 vs 目标 | 效果 |
|---------------|------|
| 源宽于目标（如 16:9 → 1:1） | 左右填充模糊背景，前景完整显示 |
| 源高于目标（如 9:16 → 16:9） | 上下填充模糊背景，前景完整显示 |
| 比例一致 | 直接缩放 |

## 开头黑屏检测

默认开启，自动跳过视频开头的连续黑屏：

- 使用 FFmpeg `blackdetect` 滤镜扫描前 10 秒
- 仅处理从开头（black_start <= 0.5s）开始且持续 >= 0.5s 的黑屏
- 自动调整起始时间至黑屏结束 + 0.1s 安全偏移
- 黑屏超过 10 秒时不自动跳过，提示手动使用 `--start`
- 用户手动指定 `--start` 时，跳过自动检测
- 不处理视频中间的黑屏（避免误删正常转场）

## 输出规则

- 输出目录：与输入文件同目录（除非指定 `--output`）
- 文件名：`<原文件名>_clipped.mp4`
- 格式：MP4（H.264 + AAC）
- 像素格式：yuv420p

## 支持格式

MP4, MOV, AVI, MKV, WEBM, FLV, WMV, TS

## 注意事项

- 不自动检测源视频自带黑边（如 4:3 视频的上下黑条），仅自动跳过开头连续黑屏
- 不支持交互模式或管道模式，仅 CLI
- 只支持单文件输入，不支持目录批量处理
