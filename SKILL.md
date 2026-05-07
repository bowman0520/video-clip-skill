---
name: video-clip
description: 本地视频裁剪工具，将视频转为 1:1 正方形、指定正方形分辨率（默认 1080x1080）、指定时长片段（默认最长 5 分钟）。采用模糊背景填充，完整保留主体画面，自动跳过开头黑屏，无黑边。支持 MP4/MOV/AVI/MKV/WEBM 等格式。当用户要求裁剪视频、剪辑视频、视频截取、视频转正方形、视频裁切、视频去黑边、cut video、clip video 时触发。
---

# 视频裁剪工具

## 默认输出

| 项目 | 默认值 | 说明 |
|------|--------|------|
| 宽高比 | 1:1（固定） | V1 只支持正方形，不提供 --ratio 参数 |
| 分辨率 | 1080x1080 | 可通过 --size 指定其他正方形尺寸（如 720x720） |
| 最长时长 | 300 秒（5 分钟） | 超出自动截断，不可配置 |
| 处理策略 | 模糊背景填充 | 原视频完整居中，模糊放大背景填充，不裁切主体 |
| 开头黑屏 | 自动跳过 | 默认开启，检测开头连续黑屏并自动调整起始时间 |

## 使用方式

运行 `scripts/clip.py`，传入 `--input` 和可选参数。

```bash
# 基本用法（全部默认值）
python scripts/clip.py --input video.mp4

# 指定时间范围
python scripts/clip.py --input video.mp4 --start 0:30 --end 3:30

# 指定正方形尺寸
python scripts/clip.py --input video.mp4 --size 720x720

# 自定义输出路径
python scripts/clip.py --input video.mp4 --output D:/output/result.mp4

# 手动指定 FFmpeg 路径
python scripts/clip.py --input video.mp4 --ffmpeg-path "C:/ffmpeg/bin/ffmpeg.exe"

# 试运行（只打印命令，不执行）
python scripts/clip.py --input video.mp4 --dry-run
```

## 参数说明

| 参数 | Flag | 默认值 | 说明 |
|------|------|--------|------|
| 输入路径 | `--input` / `-i` | （必填） | 视频文件路径 |
| 输出路径 | `--output` / `-o` | 同目录 `_clipped.mp4` | 输出文件 |
| 开始时间 | `--start` / `-s` | 0 | 支持 HH:MM:SS / MM:SS / 秒数 |
| 结束时间 | `--end` / `-e` | 视频末尾 | 同上，受最长时长限制 |
| 输出尺寸 | `--size` | 1080x1080 | 格式 WxH，V1 要求 W=H |
| FFmpeg 路径 | `--ffmpeg-path` | 自动检测 | 手动指定 ffmpeg 可执行文件 |
| 试运行 | `--dry-run` | false | 只打印 FFmpeg 命令不执行 |

## 处理策略

使用 **模糊背景填充（blurred background fill）**：将原视频分为两层叠加。

- **背景层**：原视频放大至覆盖目标尺寸 → 居中裁切 → boxblur 模糊
- **前景层**：原视频按比例缩放至完整适应目标尺寸 → 居中叠加
- 源比 1:1 宽（如 16:9）→ 左右填充模糊背景，前景完整显示
- 源比 1:1 高（如 9:16）→ 上下填充模糊背景，前景完整显示
- 源已是 1:1 → 直接缩放
- **不裁切主体、不产生黑边**

## 开头黑屏检测

默认开启，自动跳过视频开头的连续黑屏，避免输出以黑屏开始。

- 使用 FFmpeg `blackdetect` 滤镜扫描前 10 秒
- 仅处理从开头（`black_start <= 0.5s`）开始且持续 >= 0.5s 的黑屏
- 自动调整 `--start` 至黑屏结束 + 0.1s 安全偏移
- 黑屏超过 10 秒时不自动跳过，打印提示建议手动使用 `--start`
- 用户手动指定 `--start` 时，跳过自动检测，尊重用户设定
- **不处理视频中间的黑屏**（避免误删正常转场）

## 5 分钟限制

- 默认最长 300 秒，不可配置
- 指定 `--end` 后如超出 300 秒，自动截断并打印警告
- 未指定 `--end` 时，从 `--start` 起最多截取 300 秒

## 输出规则

- 输出目录：与输入文件同目录（除非指定 `--output`）
- 文件名：`<原文件名>_clipped.mp4`
- 格式：始终输出 MP4（H.264 + AAC）
- 像素格式：yuv420p（最大兼容性）

## 依赖

需要 FFmpeg（含 ffprobe）。脚本自动检测 PATH 及常见安装路径。

未安装时，Claude 应执行以下安装步骤：

```bash
# 方法1: winget
winget install Gyan.FFmpeg

# 方法2: 手动下载
# 从 https://www.gyan.dev/ffmpeg/builds/ 下载 ffmpeg-release-essentials.zip
# 解压到 C:\ffmpeg\，将 bin 目录加入用户 PATH
```

安装后重启终端，或使用 `--ffmpeg-path` 指定路径。

## 注意事项

- Windows 中文路径已做兼容处理
- 支持 MSYS/Git Bash 风格路径（如 `/c/Users/...`）
- V1 不自动检测源视频自带黑边（如 4:3 视频的上下黑条），仅自动跳过开头连续黑屏
- V1 不支持自定义宽高比（`--ratio`），固定 1:1
- V1 不支持交互模式或管道模式，仅 CLI
