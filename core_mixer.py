"""
核心混剪模块 - 从 hunjian.py 提取的核心逻辑
提供视频混剪功能，支持多文件夹视频排列组合 + 背景音乐混合
"""

import os
import random
import subprocess
import re
import itertools
import imageio_ffmpeg


# 支持的视频格式
VIDEO_EXTENSIONS = ('.mp4', '.mov', '.avi', '.m4v', '.mkv')

# 支持的音频格式
AUDIO_EXTENSIONS = ('.mp3', '.wav', '.ogg', '.m4a', '.aac', '.flac', '.wma', '.opus', '.aiff', '.ape', '.alac')

# 固定帧率
TARGET_FPS = 30


def _get_ffmpeg_exe():
    """获取 FFmpeg 可执行文件路径"""
    return imageio_ffmpeg.get_ffmpeg_exe()


def _get_video_size(file_path):
    """获取视频尺寸，用于检测视频是否损坏"""
    ffmpeg_exe = _get_ffmpeg_exe()
    cmd = [ffmpeg_exe, "-hide_banner", "-i", str(file_path)]
    result = subprocess.run(cmd, stderr=subprocess.PIPE, stdout=subprocess.PIPE, text=True, errors='ignore')
    output = result.stderr
    match = re.search(r'Video:.*?\s(\d{3,5})x(\d{3,5})', output)
    if match:
        return int(match.group(1)), int(match.group(2))
    return None


def _scan_video_folders(video_folders, log_msg=None):
    """
    扫描视频文件夹，返回分组列表
    
    Args:
        video_folders: 视频文件夹路径列表
        log_msg: 日志回调函数
        
    Returns:
        分组列表，每个文件夹对应一个子列表；失败返回 None
    """
    all_files_grouped = []
    
    for folder in video_folders:
        if not os.path.exists(folder):
            if log_msg:
                log_msg(f"❌ 严重错误: 文件夹不存在 -> {folder}")
            return None
        
        files = [
            os.path.join(folder, f) 
            for f in os.listdir(folder) 
            if f.lower().endswith(VIDEO_EXTENSIONS)
        ]
        
        if not files:
            if log_msg:
                log_msg(f"❌ 严重错误: 文件夹为空 -> {folder}")
            return None
        
        all_files_grouped.append(files)
        folder_name = os.path.basename(folder)
        if log_msg:
            log_msg(f"   📂 {folder_name}: 发现 {len(files)} 个素材")
    
    return all_files_grouped


def _scan_music_folder(music_folder, log_msg=None):
    """
    扫描音乐文件夹
    
    Args:
        music_folder: 音乐文件夹路径
        log_msg: 日志回调函数
        
    Returns:
        音乐文件列表；失败返回 None
    """
    if not os.path.exists(music_folder):
        if log_msg:
            log_msg(f"❌ 严重错误: 音乐文件夹不存在 -> {music_folder}")
        return None
    
    music_files = [
        os.path.join(music_folder, f) 
        for f in os.listdir(music_folder) 
        if f.lower().endswith(AUDIO_EXTENSIONS)
    ]
    
    if not music_files:
        if log_msg:
            log_msg(f"❌ 严重错误: 音乐文件夹为空！")
        return None
    
    folder_name = os.path.basename(music_folder)
    if log_msg:
        log_msg(f"   📂 {folder_name}: 发现 {len(music_files)} 首音乐")
    
    return music_files


def scan_and_calculate(video_folders: list[str]) -> dict:
    """
    扫描视频文件夹并计算组合信息。
    
    参数:
        video_folders: 视频文件夹路径列表（可以是任意数量）
    
    返回:
        {
            "counts": [14, 6, 8],          # 每个文件夹中的视频文件数量
            "max_combinations": 672,         # 最大组合数（笛卡尔积）
            "folder_details": [              # 每个文件夹的详细信息
                {"path": "xxx", "count": 14, "files": [...]},
                ...
            ]
        }
    """
    counts = []
    folder_details = []
    
    for folder in video_folders:
        if not os.path.exists(folder):
            # 文件夹不存在，count 为 0
            counts.append(0)
            folder_details.append({
                "path": folder,
                "count": 0,
                "files": []
            })
            continue
        
        # 复用 VIDEO_EXTENSIONS 扫描逻辑
        files = [
            os.path.join(folder, f)
            for f in os.listdir(folder)
            if f.lower().endswith(VIDEO_EXTENSIONS)
        ]
        
        counts.append(len(files))
        folder_details.append({
            "path": folder,
            "count": len(files),
            "files": files
        })
    
    # 计算笛卡尔积：所有 count 相乘
    # 如果有任何一个 count 为 0，max_combinations 也为 0
    if 0 in counts or not counts:
        max_combinations = 0
    else:
        max_combinations = 1
        for c in counts:
            max_combinations *= c
    
    return {
        "counts": counts,
        "max_combinations": max_combinations,
        "folder_details": folder_details
    }


def _combine_videos_ffmpeg(video_paths, bgm_path, output_path, width, height, volume, preset):
    """
    使用 FFmpeg 合并视频并添加背景音乐
    
    Args:
        video_paths: 视频文件路径列表
        bgm_path: 背景音乐路径（可以为 None，表示不添加背景音乐）
        output_path: 输出文件路径
        width: 目标视频宽度
        height: 目标视频高度
        volume: 背景音乐音量 (0.0-1.0)
        preset: FFmpeg 编码预设
        
    Returns:
        成功返回 True，失败返回 False
    """
    ffmpeg_exe = _get_ffmpeg_exe()
    
    # 确保宽高是偶数（FFmpeg要求）
    t_w = width if width % 2 == 0 else width + 1
    t_h = height if height % 2 == 0 else height + 1

    input_args = []
    filter_parts = []
    concat_inputs = []
    
    # 1. 载入所有视频素材
    for i, path in enumerate(video_paths):
        input_args.extend(["-i", str(path)])
        
        filter_part = (
            f"[{i}:v]"
            f"scale={t_w}:{t_h}:force_original_aspect_ratio=increase,"
            f"crop={t_w}:{t_h}:(iw-ow)/2:(ih-oh)/2,"
            f"setsar=1,"
            f"fps={TARGET_FPS}"
            f"[v{i}];"
        )
        filter_parts.append(filter_part)
        concat_inputs.append(f"[v{i}]")
        concat_inputs.append(f"[{i}:a]")
    
    # 构建核心滤镜
    concat_str = "".join(concat_inputs)
    
    if bgm_path:
        # 有背景音乐：载入BGM并混合
        # 2. 载入背景音乐素材 (使用 -stream_loop -1 让音乐无限循环，防止音乐比视频短)
        bgm_index = len(video_paths)
        input_args.extend(["-stream_loop", "-1", "-i", str(bgm_path)])
        
        # 3. 构建核心音频滤镜
        # 把所有视频和视频原声拼接在一起，输出 [outv] 和 [orig_a]
        concat_filter = f"{concat_str}concat=n={len(video_paths)}:v=1:a=1[outv][orig_a];"
        
        # 调整背景音乐音量，输出[bgm]
        volume_filter = f"[{bgm_index}:a]volume={volume}[bgm];"
        
        # 混合原声和背景音乐。 duration=first 是关键：以拼接好的视频原声长度为准，原声结束音乐自动截断！
        mix_filter = f"[orig_a][bgm]amix=inputs=2:duration=first:dropout_transition=2[outa]"
        
        # 组合所有滤镜
        full_filter = "".join(filter_parts) + concat_filter + volume_filter + mix_filter
        audio_map = "[outa]"
    else:
        # 无背景音乐：直接拼接视频和原始音频
        # 把所有视频和视频原声拼接在一起，输出 [outv] 和 [outa]
        concat_filter = f"{concat_str}concat=n={len(video_paths)}:v=1:a=1[outv][outa]"
        
        # 组合所有滤镜（无需音量和混音滤镜）
        full_filter = "".join(filter_parts) + concat_filter
        audio_map = "[outa]"

    cmd = [
        ffmpeg_exe, "-y",
        *input_args,
        "-filter_complex", full_filter,
        "-map", "[outv]",
        "-map", audio_map,
        
        # 视频编码设置
        "-c:v", "libx264",
        "-r", str(TARGET_FPS),
        "-vsync", "cfr",
        "-preset", preset,
        "-crf", "23",
        "-c:a", "aac",
        "-loglevel", "error",
        str(output_path)
    ]

    try:
        subprocess.run(cmd, check=True, encoding='utf-8', errors='ignore')
        return True
    except Exception as e:
        return False


def run_mix(
    video_folders: list[str],   # [视频文件夹1路径, 视频文件夹2路径, 视频文件夹3路径]
    music_folder: str,           # 背景音乐文件夹路径
    output_folder: str,          # 输出文件夹路径
    prefix: str,                 # 输出文件名前缀
    width: int,                  # 视频宽度
    height: int,                 # 视频高度
    max_count: int,              # 最大生成数量
    volume: float,               # 背景音乐音量 (0.0-1.0)
    preset: str,                 # FFmpeg编码预设 (如 "ultrafast")
    log_msg=None,                # 日志回调函数 log_msg(message: str)
    update_progress=None,        # 进度回调函数 update_progress(current: int, total: int)
):
    """
    执行视频混剪任务
    
    Args:
        video_folders: 视频文件夹路径列表
        music_folder: 背景音乐文件夹路径
        output_folder: 输出文件夹路径
        prefix: 输出文件名前缀
        width: 视频宽度
        height: 视频高度
        max_count: 最大生成数量
        volume: 背景音乐音量 (0.0-1.0)
        preset: FFmpeg编码预设
        log_msg: 日志回调函数
        update_progress: 进度回调函数
    """
    # 确保输出文件夹存在
    if not os.path.exists(output_folder):
        os.makedirs(output_folder)

    if log_msg:
        log_msg("=" * 50)
        log_msg("🚀 智能去重混剪 (带BGM自动适配版) 启动")
        log_msg("=" * 50)

    # 1. 读取视频素材
    if log_msg:
        log_msg("🔍 正在扫描视频素材...")
    
    grouped_files = _scan_video_folders(video_folders, log_msg)
    
    if not grouped_files:
        if log_msg:
            log_msg("❌ 扫描失败，请检查文件夹。")
        return
    
    # 2. 读取音乐素材（可选）
    music_files = None
    if music_folder and music_folder.strip():
        if log_msg:
            log_msg("🎵 正在扫描音乐素材...")
        
        music_files = _scan_music_folder(music_folder, log_msg)
        
        if not music_files:
            return
    else:
        if log_msg:
            log_msg("ℹ️  未选择背景音乐，将使用纯视频拼接")

    # 创建打乱的音乐队列，用完一轮后重新打乱再循环
    if music_files:
        shuffled_music = list(music_files)
        random.shuffle(shuffled_music)
        music_index = 0
        if log_msg:
            log_msg(f"🎵 扫描到 {len(music_files)} 首可用音乐")

    # 3. 计算排列组合 (只计算视频的组合，音乐在生成时随机抽取)
    if log_msg:
        log_msg("\n🧮 正在计算所有可能的组合 (去重模式)...")
    
    try:
        all_combinations = list(itertools.product(*grouped_files))
        total_combos = len(all_combinations)
        if log_msg:
            log_msg(f"✅ 理论最大视频不重复组合数: {total_combos} 种")
    except MemoryError:
        if log_msg:
            log_msg("❌ 错误: 你的素材太多了，组合数爆炸，内存不足！建议减少素材或使用随机模式。")
        return

    # 4. 决定实际生成的数量
    actual_count = min(max_count, total_combos)
    if actual_count < max_count:
        if log_msg:
            log_msg(f"⚠️  注意: 视频素材不足以生成 {max_count} 条不重复视频。")
            log_msg(f"👉 脚本将自动调整目标为: {actual_count} 条 (已达上限)")
    else:
        if log_msg:
            log_msg(f"👉 目标生成: {actual_count} 条 (素材充足)")

    # 洗牌 (随机打乱顺序)
    if log_msg:
        log_msg("🎲 正在打乱视频顺序...")
    random.shuffle(all_combinations)

    final_tasks = all_combinations[:actual_count]

    if log_msg:
        log_msg(f"\n🚀 开始生成 (FFmpeg 加速中)...")
    
    success_count = 0
    fail_count = 0

    for i, combo_files in enumerate(final_tasks, 1):
        output_name = f"{prefix}_{i}.mp4"
        output_path = os.path.join(output_folder, output_name)
        selected_paths = list(combo_files)
        
        # 为当前视频挑选一首音乐（打乱后轮转，用完一轮后重新打乱）
        if music_files:
            if music_index >= len(shuffled_music):
                # 用完一轮，重新打乱
                random.shuffle(shuffled_music)
                music_index = 0
            selected_bgm = shuffled_music[music_index]
            music_index += 1
        else:
            selected_bgm = None
        
        # 简单检查视频是否损坏
        if not _get_video_size(selected_paths[0]):
            if log_msg:
                log_msg(f"❌ 警告: 发现损坏素材，跳过第 {i} 条")
            fail_count += 1
            if update_progress:
                update_progress(i, actual_count)
            continue

        # 传入视频路径，BGM路径，输出路径
        if _combine_videos_ffmpeg(selected_paths, selected_bgm, output_path, width, height, volume, preset):
            success_count += 1
        else:
            fail_count += 1
            if log_msg:
                log_msg(f"❌ 渲染失败: {output_name}")
        
        # 更新进度
        if update_progress:
            update_progress(i, actual_count)

    if log_msg:
        log_msg("\n" + "=" * 50)
        log_msg(f"🎉 任务结束！")
        log_msg(f"✅ 成功: {success_count} 条")
        log_msg(f"❌ 失败: {fail_count} 条")
        if actual_count < max_count:
            log_msg(f"💡 提示: 已生成所有可能的视频组合，没有更多新内容了。")
        log_msg(f"📂 查看结果: {output_folder}")
        log_msg("=" * 50)
