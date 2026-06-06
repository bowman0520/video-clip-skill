"""
本地视频裁剪工具
将视频转为指定比例（默认 1:1）、指定分辨率（默认 1080x1080）、指定时长片段（默认最长 5 分钟）。
模糊背景填充，完整保留主体画面，自动跳过开头黑屏。
"""

import os
import re
import sys
import json
import argparse
import subprocess
from pathlib import Path

# Windows 终端中文乱码和代理字符编码问题
if sys.platform == "win32":
    os.system("")  # 启用 ANSI 转义支持
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8", errors="surrogatepass")

# --- 常量 ---
DEFAULT_RATIO = "1:1"
DEFAULT_SIZE = "1080x1080"
DEFAULT_MAX_DURATION = 300  # 5 分钟，单位秒
SUPPORTED_EXTENSIONS = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".flv", ".wmv", ".ts"}


def normalize_path(path: str) -> str:
    """规范化路径：处理 MSYS/Git Bash 风格路径、中文编码、展开用户目录等。"""
    path = path.strip().strip('"').strip("'")
    # MSYS/Git Bash 路径格式: /c/xxx -> C:/xxx
    if len(path) >= 3 and path[0] == "/" and path[2] == "/":
        drive = path[1].upper()
        path = f"{drive}:{path[2:]}"
    path = os.path.expanduser(path)
    path = os.path.abspath(path)
    # 清理代理字符
    path = path.encode("utf-8", errors="surrogatepass").decode("utf-8", errors="replace")
    return path


def format_size(size_bytes: int) -> str:
    """将字节数格式化为人类可读的大小字符串。"""
    if size_bytes < 1024:
        return f"{size_bytes} B"
    elif size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} KB"
    else:
        return f"{size_bytes / (1024 * 1024):.2f} MB"


def parse_time(t: str) -> float:
    """解析时间字符串，支持 HH:MM:SS、MM:SS、秒数。返回秒数。"""
    t = t.strip()
    # 纯数字
    try:
        return float(t)
    except ValueError:
        pass
    # HH:MM:SS 或 MM:SS
    parts = t.split(":")
    if len(parts) == 3:
        h, m, s = parts
        return float(h) * 3600 + float(m) * 60 + float(s)
    elif len(parts) == 2:
        m, s = parts
        return float(m) * 60 + float(s)
    else:
        raise ValueError(f"无法解析时间格式: '{t}'，支持 HH:MM:SS、MM:SS 或秒数")


def find_ffmpeg(ffmpeg_path_hint: str = None) -> tuple[str, str]:
    """查找 ffmpeg 和 ffprobe 路径。返回 (ffmpeg_path, ffprobe_path)。"""
    if ffmpeg_path_hint:
        ffmpeg_path = normalize_path(ffmpeg_path_hint)
        if not os.path.isfile(ffmpeg_path):
            print(f"错误: 指定的 ffmpeg 路径不存在: {ffmpeg_path}")
            sys.exit(2)
        # ffprobe 通常在同一目录
        ffprobe_path = ffmpeg_path.replace("ffmpeg.exe", "ffprobe.exe")
        ffprobe_path = ffprobe_path.replace("ffmpeg", "ffprobe")
        if not os.path.isfile(ffprobe_path):
            print(f"错误: 在 ffmpeg 同目录下未找到 ffprobe: {ffprobe_path}")
            sys.exit(2)
        return ffmpeg_path, ffprobe_path

    # 搜索路径列表
    search_paths = [
        # PATH 中的
        "ffmpeg",
        # 常见安装位置
        r"C:\ffmpeg\bin\ffmpeg.exe",
        r"C:\ffmpeg\ffmpeg-7.1-essentials_build\bin\ffmpeg.exe",
        r"C:\ffmpeg\ffmpeg-7.0-essentials_build\bin\ffmpeg.exe",
        r"C:\Program Files\ffmpeg\bin\ffmpeg.exe",
    ]

    # 添加 skill 自身 bin/ 目录
    skill_bin = Path(__file__).parent.parent / "bin"
    if skill_bin.exists():
        search_paths.append(str(skill_bin / "ffmpeg.exe"))

    for candidate in search_paths:
        try:
            result = subprocess.run(
                [candidate, "-version"],
                capture_output=True, text=True, timeout=5,
                encoding="utf-8", errors="replace"
            )
            if result.returncode == 0:
                ffmpeg_found = candidate
                # 构建 ffprobe 路径
                if os.path.isfile(candidate):
                    ffprobe_found = candidate.replace("ffmpeg.exe", "ffprobe.exe")
                    ffprobe_found = ffprobe_found.replace("ffmpeg", "ffprobe")
                else:
                    # PATH 中的，直接用名字
                    ffprobe_found = "ffprobe"
                # 验证 ffprobe
                try:
                    subprocess.run(
                        [ffprobe_found, "-version"],
                        capture_output=True, text=True, timeout=5,
                        encoding="utf-8", errors="replace"
                    )
                    return ffmpeg_found, ffprobe_found
                except (FileNotFoundError, subprocess.TimeoutExpired):
                    continue
        except (FileNotFoundError, subprocess.TimeoutExpired):
            continue

    print("错误: 未找到 FFmpeg。请先安装 FFmpeg：")
    print("  方法1: winget install Gyan.FFmpeg")
    print("  方法2: 从 https://www.gyan.dev/ffmpeg/builds/ 下载 essentials 版本")
    print("         解压到 C:\\ffmpeg\\，并将 bin 目录加入 PATH")
    print("  或使用 --ffmpeg-path 参数指定 ffmpeg 路径")
    sys.exit(2)


def probe_video(video_path: str, ffprobe_path: str) -> dict:
    """使用 ffprobe 获取视频信息：宽度、高度、时长、是否有音频轨。"""
    # 不加 -select_streams，一次读取所有流，确保能检测音频轨
    cmd = [
        ffprobe_path,
        "-v", "error",
        "-show_entries", "stream=index,codec_type,width,height,duration,codec_name",
        "-show_entries", "format=duration",
        "-of", "json",
        video_path
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30, encoding="utf-8", errors="replace")
    except subprocess.TimeoutExpired:
        print("错误: ffprobe 执行超时，文件可能已损坏")
        sys.exit(3)

    if result.returncode != 0:
        print(f"错误: ffprobe 执行失败:\n{result.stderr}")
        sys.exit(3)

    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError:
        print(f"错误: ffprobe 输出无法解析:\n{result.stdout}")
        sys.exit(3)

    streams = data.get("streams", [])
    format_info = data.get("format", {})

    # 查找第一个视频流
    video_stream = None
    has_audio = False
    for stream in streams:
        if stream.get("codec_type") == "video" and video_stream is None:
            video_stream = stream
        if stream.get("codec_type") == "audio":
            has_audio = True

    if video_stream is None:
        print("错误: 未找到视频流")
        sys.exit(8)

    width = int(video_stream["width"])
    height = int(video_stream["height"])

    # 时长：优先用 format.duration，缺失则用视频流的 duration
    duration = None
    if "duration" in format_info:
        duration = float(format_info["duration"])
    elif "duration" in video_stream:
        duration = float(video_stream["duration"])

    if duration is None:
        print("错误: 无法获取视频时长")
        sys.exit(3)

    return {
        "width": width,
        "height": height,
        "duration": duration,
        "has_audio": has_audio,
        "codec": video_stream.get("codec_name", "unknown"),
    }


def detect_intro_black(video_path: str, ffmpeg_path: str) -> float | None:
    """检测视频开头的连续黑屏，返回建议的起始时间（黑屏结束 + 0.1s 偏移）。

    只扫描前 10 秒，只处理从开头（black_start <= 0.5s）开始且持续 >= 0.5s 的黑屏。
    如果黑屏超过 10 秒，返回值会 > 10，由调用方决定是否自动跳过。
    未检测到黑屏时返回 None。
    """
    cmd = [
        ffmpeg_path,
        "-ss", "0",
        "-t", "10",
        "-i", video_path,
        "-vf", "blackdetect=d=0.04:pic_th=0.80",
        "-f", "null", "-",
    ]
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, timeout=30,
            encoding="utf-8", errors="replace"
        )
    except subprocess.TimeoutExpired:
        return None

    # blackdetect 输出到 stderr，格式: black_start:0 black_end:2.34 black_duration:2.34
    longest_end = None
    for line in result.stderr.splitlines():
        m = re.search(r"black_start:(\S+)\s+black_end:(\S+)\s+black_duration:(\S+)", line)
        if not m:
            continue
        black_start = float(m.group(1))
        black_end = float(m.group(2))
        if black_start <= 0.5:
            longest_end = black_end
            break  # 只关心第一段从开头开始的黑屏

    if longest_end is None:
        return None

    return longest_end + 0.1  # 安全偏移


def detect_black_bars(video_path: str, ffmpeg_path: str, src_w: int, src_h: int) -> tuple[int, int, int, int] | None:
    """检测视频上下左右的黑边，返回 (crop_w, crop_h, crop_x, crop_y) 或 None。

    使用 FFmpeg cropdetect 滤镜扫描前 10 秒，取众数作为裁剪参数。
    只有当裁剪区域明显小于源视频时才认为有黑边。
    """
    cmd = [
        ffmpeg_path,
        "-ss", "0",
        "-t", "10",
        "-i", video_path,
        "-vf", "cropdetect=limit=24:round=2:reset=0",
        "-f", "null", "-",
    ]
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, timeout=30,
            encoding="utf-8", errors="replace"
        )
    except subprocess.TimeoutExpired:
        return None

    # 收集所有 crop 值
    crops = []
    for line in result.stderr.splitlines():
        m = re.search(r"crop=(\d+):(\d+):(\d+):(\d+)", line)
        if m:
            crops.append((int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4))))

    if not crops:
        return None

    # 取众数
    from collections import Counter
    counter = Counter(crops)
    crop_w, crop_h, crop_x, crop_y = counter.most_common(1)[0][0]

    # 裁剪区域和源视频差距小于 4px 视为无黑边（避免误判）
    if abs(crop_w - src_w) < 4 and abs(crop_h - src_h) < 4:
        return None

    return crop_w, crop_h, crop_x, crop_y


def compute_blur_fill_filter(src_w: int, src_h: int, out_w: int, out_h: int,
                            crop_w: int = None, crop_h: int = None,
                            crop_x: int = None, crop_y: int = None) -> str:
    """构建模糊背景填充 filter 链，返回完整 -vf 字符串。

    如果提供 crop 参数，先裁剪黑边再做模糊填充。
    背景层：原视频放大覆盖目标尺寸 → 居中裁切 → boxblur
    前景层：原视频按比例缩放至完整适应目标 → 居中叠加
    """
    # 先裁黑边
    prefix = ""
    if crop_w is not None:
        prefix = f"crop={crop_w}:{crop_h}:{crop_x}:{crop_y},"

    return (
        f"[0:v]{prefix}split=2[bg][fg];"
        f"[bg]scale={out_w}:{out_h}:force_original_aspect_ratio=increase,"
        f"crop={out_w}:{out_h},"
        f"boxblur=20:2[blurred_bg];"
        f"[fg]scale={out_w}:{out_h}:force_original_aspect_ratio=decrease,"
        f"setsar=1[foreground];"
        f"[blurred_bg][foreground]overlay=(W-w)/2:(H-h)/2,"
        f"format=yuv420p,"
        f"setsar=1:1"
    )


def parse_size(size_str: str) -> tuple[int, int]:
    """解析尺寸字符串 'WxH'，返回 (width, height)。"""
    parts = size_str.lower().split("x")
    if len(parts) != 2:
        print(f"错误: 尺寸格式无效: '{size_str}'，应为 WxH（如 1080x1080、1920x1080）")
        sys.exit(5)
    try:
        w, h = int(parts[0]), int(parts[1])
    except ValueError:
        print(f"错误: 尺寸格式无效: '{size_str}'，宽高必须为整数")
        sys.exit(5)
    if w <= 0 or h <= 0:
        print(f"错误: 尺寸必须为正数: {w}x{h}")
        sys.exit(5)
    if w % 2 != 0 or h % 2 != 0:
        print(f"错误: 尺寸必须为偶数: {w}x{h}")
        sys.exit(5)
    return w, h


def parse_ratio(ratio_str: str) -> tuple[int, int]:
    """解析比例字符串 'W:H'，返回 (ratio_w, ratio_h)。"""
    parts = ratio_str.strip().split(":")
    if len(parts) != 2:
        print(f"错误: 比例格式无效: '{ratio_str}'，应为 W:H（如 16:9、9:16、1:1）")
        sys.exit(5)
    try:
        rw, rh = int(parts[0]), int(parts[1])
    except ValueError:
        print(f"错误: 比例格式无效: '{ratio_str}'，宽高比必须为整数")
        sys.exit(5)
    if rw <= 0 or rh <= 0:
        print(f"错误: 比例必须为正数: {rw}:{rh}")
        sys.exit(5)
    return rw, rh


def compute_size_from_ratio(ratio_w: int, ratio_h: int, base: int = 1080) -> tuple[int, int]:
    """根据比例和基准短边计算输出尺寸，确保偶数。"""
    if ratio_w >= ratio_h:
        w = int(base * ratio_w / ratio_h)
        h = base
    else:
        w = base
        h = int(base * ratio_h / ratio_w)
    # 确保偶数
    w = w if w % 2 == 0 else w + 1
    h = h if h % 2 == 0 else h + 1
    return w, h


def build_ffmpeg_command(
    input_path: str,
    output_path: str,
    start: float,
    duration: float,
    vf_filter: str,
    has_audio: bool,
    ffmpeg_path: str,
) -> list[str]:
    """构建 FFmpeg 命令。"""

    cmd = [
        ffmpeg_path,
        "-ss", str(start),
        "-i", input_path,
        "-t", str(duration),
        "-map", "0:v:0",
    ]

    # 音频：使用可选映射，无音频时不报错
    if has_audio:
        cmd.extend(["-map", "0:a?", "-c:a", "aac", "-b:a", "128k"])

    cmd.extend([
        "-vf", vf_filter,
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "23",
        "-movflags", "+faststart",
        "-y",
        output_path,
    ])

    return cmd


def main():
    parser = argparse.ArgumentParser(
        description="本地视频裁剪工具 - 指定比例/尺寸裁剪，模糊背景填充，完整保留主体"
    )
    parser.add_argument("--input", "-i", required=True, help="输入视频文件路径")
    parser.add_argument("--output", "-o", default=None, help="输出文件路径（默认: 同目录 _clipped.mp4）")
    parser.add_argument("--start", "-s", default="0", help="开始时间（HH:MM:SS / 秒数，默认 0）")
    parser.add_argument("--end", "-e", default=None, help="结束时间（HH:MM:SS / 秒数，默认视频末尾）")
    parser.add_argument("--ratio", default=DEFAULT_RATIO, help=f"输出宽高比（格式 W:H，如 16:9、9:16、1:1，默认 {DEFAULT_RATIO}）")
    parser.add_argument("--size", default=None, help="输出尺寸（格式 WxH，如 1920x1080。指定后忽略 --ratio）")
    parser.add_argument("--ffmpeg-path", default=None, help="手动指定 ffmpeg 可执行文件路径")
    parser.add_argument("--dry-run", action="store_true", help="只打印 FFmpeg 命令，不执行")

    args = parser.parse_args()

    # --- 先解析参数格式，再检查文件（确保参数错误能正确报出） ---

    # 解析比例
    ratio_w, ratio_h = parse_ratio(args.ratio)
    out_ratio = f"{ratio_w}:{ratio_h}"

    # 解析尺寸：--size 优先，否则从 --ratio 计算
    if args.size is not None:
        out_w, out_h = parse_size(args.size)
        # 根据实际尺寸反算比例显示
        from math import gcd
        g = gcd(out_w, out_h)
        out_ratio = f"{out_w // g}:{out_h // g}"
    else:
        out_w, out_h = compute_size_from_ratio(ratio_w, ratio_h)
        out_ratio = f"{ratio_w}:{ratio_h}"

    # 解析时间
    try:
        start = parse_time(args.start)
    except ValueError as e:
        print(f"错误: {e}")
        sys.exit(4)

    end = None
    if args.end is not None:
        try:
            end = parse_time(args.end)
        except ValueError as e:
            print(f"错误: {e}")
            sys.exit(4)
        if end <= start:
            print(f"错误: 结束时间 ({end}s) 必须大于开始时间 ({start}s)")
            sys.exit(4)

    # --- 检查输入文件 ---
    input_path = normalize_path(args.input)
    if not os.path.isfile(input_path):
        print(f"错误: 输入文件不存在: {input_path}")
        sys.exit(1)

    ext = Path(input_path).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        print(f"警告: 文件格式 '{ext}' 不在支持列表中，仍尝试处理")

    # --- 解析输出路径 ---
    if args.output:
        output_path = normalize_path(args.output)
    else:
        stem = Path(input_path).stem
        output_path = str(Path(input_path).parent / f"{stem}_clipped.mp4")

    # --- 查找 FFmpeg ---
    ffmpeg_path, ffprobe_path = find_ffmpeg(args.ffmpeg_path)

    # --- 探测视频信息 ---
    print("正在分析视频...")
    info = probe_video(input_path, ffprobe_path)
    print(f"  源视频: {info['width']}x{info['height']}, 时长 {info['duration']:.1f}s, "
          f"编码 {info['codec']}, 音频 {'有' if info['has_audio'] else '无'}")

    # --- 开头黑屏检测（仅当用户未指定 --start 时自动执行） ---
    user_specified_start = args.start != "0"
    if not user_specified_start:
        print("  检测开头黑屏...")
        black_start = detect_intro_black(input_path, ffmpeg_path)
        if black_start is not None:
            if black_start > 10:
                print(f"  警告: 检测到开头黑屏超过 10 秒（约 {black_start:.1f}s），"
                      f"建议手动使用 --start 指定起点，例如 --start {black_start:.1f}")
            else:
                start = black_start
                print(f"  检测到开头黑屏，自动跳过至 {start:.1f}s")
        else:
            print("  未检测到开头黑屏")

    # --- 计算裁剪时长 ---
    if end is not None:
        clip_duration = end - start
    else:
        clip_duration = info["duration"] - start

    if clip_duration <= 0:
        print(f"错误: 开始时间 ({start}s) 超出视频时长 ({info['duration']:.1f}s)")
        sys.exit(4)

    # 5 分钟限制
    if clip_duration > DEFAULT_MAX_DURATION:
        print(f"警告: 裁剪时长 {clip_duration:.0f} 秒超过默认上限 {DEFAULT_MAX_DURATION} 秒，自动截断至 {DEFAULT_MAX_DURATION} 秒")
        clip_duration = DEFAULT_MAX_DURATION

    # --- 黑边检测 ---
    print("  检测视频黑边...")
    black_bars = detect_black_bars(input_path, ffmpeg_path, info["width"], info["height"])
    crop_params = {}
    effective_w, effective_h = info["width"], info["height"]
    if black_bars is not None:
        crop_w, crop_h, crop_x, crop_y = black_bars
        src_area = info["width"] * info["height"]
        crop_area = crop_w * crop_h
        if crop_area < src_area * 0.5:
            print(f"  检测到黑边裁剪面积过大 ({info['width']}x{info['height']} -> {crop_w}x{crop_h}，"
                  f"仅保留 {crop_area * 100 / src_area:.0f}%)，疑似深色背景误判，跳过黑边裁剪")
        else:
            crop_params = {"crop_w": crop_w, "crop_h": crop_h, "crop_x": crop_x, "crop_y": crop_y}
            effective_w, effective_h = crop_w, crop_h
            print(f"  检测到黑边，自动裁剪: {info['width']}x{info['height']} -> {crop_w}x{crop_h} (偏移 {crop_x},{crop_y})")
    else:
        print("  未检测到黑边")

    # --- 构建模糊背景填充 filter ---
    vf_filter = compute_blur_fill_filter(effective_w, effective_h, out_w, out_h, **crop_params)

    src_ratio = effective_w / effective_h
    out_ratio_val = out_w / out_h
    if abs(src_ratio - out_ratio_val) < 0.01:
        print(f"  处理策略: 源比例与目标比例一致，直接缩放")
    elif src_ratio > out_ratio_val:
        print(f"  处理策略: 模糊背景填充（源 {effective_w}x{effective_h} 宽于目标 {out_ratio}，左右填充模糊背景）")
    else:
        print(f"  处理策略: 模糊背景填充（源 {effective_w}x{effective_h} 高于目标 {out_ratio}，上下填充模糊背景）")

    # --- 构建 FFmpeg 命令 ---
    cmd = build_ffmpeg_command(
        input_path, output_path,
        start, clip_duration,
        vf_filter,
        info["has_audio"],
        ffmpeg_path,
    )

    if args.dry_run:
        print("\n[Dry Run] 将执行以下命令：")
        print(" ".join(cmd))
        print(f"\n输出: {output_path}")
        print(f"  尺寸: {out_w}x{out_h}")
        print(f"  时长: {clip_duration:.1f}s")
        print(f"  比例: {out_ratio}")
        sys.exit(0)

    # --- 执行 FFmpeg ---
    print(f"\n开始处理...")
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=600, encoding="utf-8", errors="replace")
    except subprocess.TimeoutExpired:
        print("错误: FFmpeg 执行超时（10 分钟）")
        sys.exit(6)

    if result.returncode != 0:
        print(f"错误: FFmpeg 执行失败:\n{result.stderr}")
        sys.exit(6)

    # --- 输出结果 ---
    if os.path.isfile(output_path):
        output_size = os.path.getsize(output_path)
        input_size = os.path.getsize(input_path)
        print(f"\n处理完成！")
        print(f"  输入: {input_path} ({format_size(input_size)})")
        print(f"  输出: {output_path} ({format_size(output_size)})")
        print(f"  尺寸: {out_w}x{out_h} ({out_ratio})")
        print(f"  时长: {clip_duration:.1f}s")
    else:
        print(f"错误: 输出文件未生成: {output_path}")
        sys.exit(6)


if __name__ == "__main__":
    main()
