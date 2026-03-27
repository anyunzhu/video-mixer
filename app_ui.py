import customtkinter as ctk
from tkinter import filedialog
import threading
import os
import random
import subprocess
import tempfile
import pygame
import imageio_ffmpeg
import platform

from core_mixer import scan_and_calculate, run_mix

# ═══════════════════════════════════════════
# 跨平台字体配置
# ═══════════════════════════════════════════
_system = platform.system()
if _system == "Darwin":  # macOS
    FONT_CJK = "PingFang SC"
    FONT_MONO = "Menlo"
elif _system == "Windows":
    FONT_CJK = "Microsoft YaHei"
    FONT_MONO = "Consolas"
else:  # Linux
    FONT_CJK = "Noto Sans CJK SC"
    FONT_MONO = "DejaVu Sans Mono"

# ═══════════════════════════════════════════
# 设计系统常量 (Light Mode 适配)
# ═══════════════════════════════════════════
COLORS = {
    # 主色（保持不变）
    "primary": "#4F46E5",
    "primary_hover": "#4338CA",
    
    # 状态色（保持不变）
    "success": "#10B981",
    "success_hover": "#059669",
    "warning": "#F59E0B",
    "error": "#EF4444",
    "error_hover": "#DC2626",
    "info": "#3B82F6",
    "info_hover": "#2563EB",
    
    # 背景色（改为浅色）
    "bg_primary": "#F3F4F6",      # 主背景：浅灰
    "bg_card": "#FFFFFF",          # 卡片背景：白色
    "bg_tertiary": "#E5E7EB",     # 第三层背景：稍深灰
    "bg_sidebar": "#F8FAFC",      # 侧边栏：非常浅的灰蓝
    
    # 文本色（改为深色）
    "text_primary": "#111827",     # 主文本：近黑
    "text_secondary": "#6B7280",   # 次要文本：中灰
    "text_tertiary": "#9CA3AF",    # 弱文本：浅灰
    
    # 边框（改为浅色边框）
    "border": "#D1D5DB",           # 正常边框
    "border_light": "#E5E7EB",     # 浅边框
}

SPACING = {
    "xs": 4, "sm": 8, "md": 12, "lg": 16, "xl": 20, "2xl": 24,
}

CORNER_RADIUS = {
    "sm": 6, "md": 8, "lg": 12, "xl": 16,
}

# ================= UI 主题配置 =================
ctk.set_appearance_mode("light")  # 浅色主题
ctk.set_default_color_theme("blue")  # 主题颜色：蓝色

# 支持的视频和音频格式
VIDEO_EXTENSIONS = ('.mp4', '.mov', '.avi', '.m4v', '.mkv')
AUDIO_EXTENSIONS = ('.mp3', '.wav', '.ogg', '.m4a', '.aac', '.flac', '.wma', '.opus', '.aiff', '.ape', '.alac')
# pygame.mixer 可靠支持的音频格式（其余格式需要 ffmpeg 转换）
PYGAME_SUPPORTED_AUDIO = ('.mp3', '.wav', '.ogg')


class VideoMixerApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        # 初始化 pygame mixer（跨平台适配）
        self.mixer_available = False
        try:
            if _system == "Darwin":
                # macOS 上使用更保守的参数
                pygame.mixer.init()
            else:
                pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=2048)
            self.mixer_available = True
        except Exception as e:
            print(f"pygame.mixer 初始化失败: {e}")
            self.mixer_available = False
        self.is_playing = False
        self.is_paused = False
        self.current_music_file = None  # 当前播放的音乐文件名
        self._temp_audio_files = []  # 跟踪临时音频文件以便清理

        # 窗口基础设置
        self.title("🎬 短视频智能混剪矩阵系统 v1.0")
        self.geometry("1100x800")
        self.minsize(1000, 750)
        self.configure(fg_color=COLORS["bg_primary"])
        
        # 增强字体系统（跨平台适配）
        self.fonts = {
            "title_xl": ctk.CTkFont(family=FONT_CJK, size=20, weight="bold"),
            "title_lg": ctk.CTkFont(family=FONT_CJK, size=16, weight="bold"),
            "title_md": ctk.CTkFont(family=FONT_CJK, size=14, weight="bold"),
            "body": ctk.CTkFont(family=FONT_CJK, size=12),
            "body_bold": ctk.CTkFont(family=FONT_CJK, size=12, weight="bold"),
            "caption": ctk.CTkFont(family=FONT_CJK, size=10),
            "caption_bold": ctk.CTkFont(family=FONT_CJK, size=10, weight="bold"),
            "mono": ctk.CTkFont(family=FONT_MONO, size=12),
            "mono_bold": ctk.CTkFont(family=FONT_MONO, size=12, weight="bold"),
        }

        # 核心布局：1行2列 (左边侧边栏，右边主内容区)
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)

        # 动态段落行列表
        self.segment_rows = []

        self._build_sidebar()
        self._build_main_area()

    def _build_sidebar(self):
        """构建左侧参数设置栏"""
        self.sidebar_frame = ctk.CTkFrame(
            self, 
            width=250, 
            corner_radius=0,
            fg_color=COLORS["bg_sidebar"],
            border_color=COLORS["border"],
            border_width=1
        )
        self.sidebar_frame.grid(row=0, column=0, sticky="nsew")
        self.sidebar_frame.grid_rowconfigure(6, weight=1)  # 把底部撑开

        # LOGO / 标题
        self.logo_label = ctk.CTkLabel(
            self.sidebar_frame, 
            text="⚙️ 参数配置", 
            font=self.fonts["title_xl"],
            text_color=COLORS["text_primary"]
        )
        self.logo_label.grid(row=0, column=0, padx=SPACING["xl"], pady=(SPACING["xl"], SPACING["xl"]))

        # 1. 命名前缀
        ctk.CTkLabel(
            self.sidebar_frame, 
            text="输出文件前缀:", 
            font=self.fonts["body_bold"],
            text_color=COLORS["text_primary"]
        ).grid(row=1, column=0, padx=SPACING["xl"], pady=(SPACING["md"], 0), sticky="w")
        
        self.prefix_entry = ctk.CTkEntry(
            self.sidebar_frame, 
            font=self.fonts["body"],
            corner_radius=CORNER_RADIUS["sm"],
            border_color=COLORS["border_light"],
            fg_color=COLORS["bg_tertiary"]
        )
        self.prefix_entry.insert(0, "313混剪")
        self.prefix_entry.grid(row=2, column=0, padx=SPACING["xl"], pady=(SPACING["sm"], SPACING["md"]), sticky="ew")

        # 2. 目标尺寸 (宽 x 高)
        ctk.CTkLabel(
            self.sidebar_frame, 
            text="视频尺寸 (宽 x 高):", 
            font=self.fonts["body_bold"],
            text_color=COLORS["text_primary"]
        ).grid(row=3, column=0, padx=SPACING["xl"], pady=(SPACING["md"], 0), sticky="w")
        
        size_frame = ctk.CTkFrame(self.sidebar_frame, fg_color="transparent")
        size_frame.grid(row=4, column=0, padx=SPACING["xl"], pady=(SPACING["sm"], SPACING["md"]), sticky="ew")
        size_frame.grid_columnconfigure((0, 2), weight=1)
        
        self.width_entry = ctk.CTkEntry(
            size_frame, 
            width=60, 
            font=self.fonts["body"],
            corner_radius=CORNER_RADIUS["sm"],
            border_color=COLORS["border_light"],
            fg_color=COLORS["bg_tertiary"]
        )
        self.width_entry.insert(0, "1080")
        self.width_entry.grid(row=0, column=0, sticky="ew")
        
        ctk.CTkLabel(
            size_frame, 
            text="×", 
            font=self.fonts["body_bold"],
            text_color=COLORS["text_secondary"]
        ).grid(row=0, column=1, padx=SPACING["sm"])
        
        self.height_entry = ctk.CTkEntry(
            size_frame, 
            width=60, 
            font=self.fonts["body"],
            corner_radius=CORNER_RADIUS["sm"],
            border_color=COLORS["border_light"],
            fg_color=COLORS["bg_tertiary"]
        )
        self.height_entry.insert(0, "1920")
        self.height_entry.grid(row=0, column=2, sticky="ew")

        # 3. FFmpeg 渲染预设
        ctk.CTkLabel(
            self.sidebar_frame, 
            text="渲染速度预设:", 
            font=self.fonts["body_bold"],
            text_color=COLORS["text_primary"]
        ).grid(row=5, column=0, padx=SPACING["xl"], pady=(SPACING["md"], 0), sticky="w")
        
        self.preset_option = ctk.CTkOptionMenu(
            self.sidebar_frame, 
            values=["ultrafast", "superfast", "veryfast", "faster", "fast", "medium"],
            font=self.fonts["body"],
            corner_radius=CORNER_RADIUS["sm"],
            fg_color=COLORS["bg_tertiary"],
            button_color=COLORS["primary"],
            button_hover_color=COLORS["primary_hover"],
            dropdown_fg_color=COLORS["bg_card"],
            dropdown_hover_color=COLORS["bg_tertiary"]
        )
        self.preset_option.set("ultrafast")
        self.preset_option.grid(row=6, column=0, padx=SPACING["xl"], pady=(SPACING["sm"], SPACING["md"]), sticky="nw")

    def _build_main_area(self):
        """构建右侧核心工作区"""
        self.main_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.main_frame.grid(row=0, column=1, padx=SPACING["xl"], pady=SPACING["xl"], sticky="nsew")
        self.main_frame.grid_rowconfigure(5, weight=1)  # 让日志框填满剩余空间
        self.main_frame.grid_columnconfigure(0, weight=1)

        # === 1. 视频段落区（动态行 + 添加按钮）===
        self._build_segment_area()

        # === 2. 组合信息区 ===
        self._build_combination_area()

        # === 3. 音乐区（可选，含试听播放器）===
        self._build_music_area()

        # === 4. 输出目录选择行 ===
        self._build_output_area()

        # === 5. 操作按钮 ===
        self.start_btn = ctk.CTkButton(
            self.main_frame, 
            text="🚀 一键开始混剪", 
            height=48, 
            font=self.fonts["title_lg"], 
            fg_color=COLORS["success"], 
            hover_color=COLORS["success_hover"],
            corner_radius=CORNER_RADIUS["lg"],
            command=self.start_processing
        )
        self.start_btn.grid(row=4, column=0, pady=(SPACING["lg"], SPACING["md"]), sticky="ew")

        # === 6. 日志文本框 + 进度条 ===
        self._build_log_area()

    def _build_segment_area(self):
        """构建视频段落区域"""
        segment_container = ctk.CTkFrame(
            self.main_frame,
            fg_color=COLORS["bg_card"],
            border_color=COLORS["border"],
            border_width=1,
            corner_radius=CORNER_RADIUS["lg"]
        )
        segment_container.grid(row=0, column=0, sticky="ew", pady=(0, SPACING["md"]))
        segment_container.grid_columnconfigure(0, weight=1)

        # 标题
        ctk.CTkLabel(
            segment_container, 
            text="📹 视频段落", 
            font=self.fonts["title_md"],
            text_color=COLORS["text_primary"]
        ).grid(row=0, column=0, padx=SPACING["lg"], pady=(SPACING["lg"], SPACING["sm"]), sticky="w")

        # 可滚动区域包裹段落行
        self.segment_scroll = ctk.CTkScrollableFrame(
            segment_container, 
            height=150,
            fg_color="transparent",
            corner_radius=CORNER_RADIUS["md"]
        )
        self.segment_scroll.grid(row=1, column=0, padx=SPACING["lg"], pady=SPACING["sm"], sticky="ew")
        self.segment_scroll.grid_columnconfigure(0, weight=1)

        # 添加按钮
        add_btn = ctk.CTkButton(
            segment_container, 
            text="+ 添加段落", 
            width=110, 
            font=self.fonts["body_bold"],
            fg_color=COLORS["primary"],
            hover_color=COLORS["primary_hover"],
            corner_radius=CORNER_RADIUS["sm"],
            command=self.add_segment_row
        )
        add_btn.grid(row=2, column=0, padx=SPACING["lg"], pady=(SPACING["sm"], SPACING["lg"]), sticky="w")

        # 默认初始化 3 行
        for name in ["开头", "中间", "结尾"]:
            self.add_segment_row(default_name=name)

    def add_segment_row(self, default_name="新段落"):
        """添加一个视频段落行"""
        row_index = len(self.segment_rows)
        
        frame = ctk.CTkFrame(self.segment_scroll, fg_color="transparent")
        frame.grid(row=row_index, column=0, sticky="ew", pady=SPACING["xs"])
        frame.grid_columnconfigure(3, weight=1)

        # 序号标签
        number_label = ctk.CTkLabel(
            frame,
            text=f"{row_index + 1}.",
            font=self.fonts["body_bold"],
            text_color=COLORS["text_secondary"],
            width=25,
            anchor="e"
        )
        number_label.grid(row=0, column=0, padx=(0, SPACING["xs"]))

        # 段落名称输入框
        name_entry = ctk.CTkEntry(
            frame, 
            width=80, 
            font=self.fonts["body"], 
            placeholder_text="段落名",
            corner_radius=CORNER_RADIUS["sm"],
            border_color=COLORS["border"],
            fg_color=COLORS["bg_tertiary"]
        )
        name_entry.insert(0, default_name)
        name_entry.grid(row=0, column=1, padx=(0, SPACING["sm"]))

        # 浏览按钮
        path_var = ctk.StringVar()
        browse_btn = ctk.CTkButton(
            frame, 
            text="选择文件夹", 
            width=90, 
            font=self.fonts["body"],
            fg_color=COLORS["info"],
            hover_color=COLORS["info_hover"],
            corner_radius=CORNER_RADIUS["sm"],
            command=lambda pv=path_var, ri=row_index: self._browse_segment_folder(pv, ri)
        )
        browse_btn.grid(row=0, column=2, padx=SPACING["sm"])

        # 路径显示标签
        path_label = ctk.CTkLabel(
            frame, 
            text="未选择", 
            font=self.fonts["caption"], 
            anchor="w",
            text_color=COLORS["text_secondary"]
        )
        path_label.grid(row=0, column=3, padx=SPACING["sm"], sticky="ew")

        # 素材数量标签
        count_label = ctk.CTkLabel(
            frame, 
            text="0 个素材", 
            font=self.fonts["mono_bold"], 
            width=80,
            text_color=COLORS["text_tertiary"]
        )
        count_label.grid(row=0, column=4, padx=SPACING["sm"])

        # 删除按钮
        delete_btn = ctk.CTkButton(
            frame, 
            text="✕", 
            width=32, 
            height=32,
            font=self.fonts["body_bold"],
            fg_color=COLORS["error"], 
            hover_color=COLORS["error_hover"],
            corner_radius=CORNER_RADIUS["sm"],
            command=lambda f=frame: self._delete_segment_row(f)
        )
        delete_btn.grid(row=0, column=5, padx=(SPACING["sm"], 0))

        # 存储行数据
        row_data = {
            "number_label": number_label,
            "name_entry": name_entry,
            "path_var": path_var,
            "path_label": path_label,
            "count_label": count_label,
            "browse_btn": browse_btn,
            "delete_btn": delete_btn,
            "frame": frame
        }
        self.segment_rows.append(row_data)

        # 更新删除按钮状态
        self._update_delete_buttons_state()
        
        # 刷新所有行的序号
        self._refresh_segment_numbers()

    def _browse_segment_folder(self, path_var, row_index):
        """选择段落文件夹"""
        folder_path = filedialog.askdirectory()
        if folder_path:
            path_var.set(folder_path)
            # 更新路径显示
            display_path = os.path.basename(folder_path) if len(folder_path) > 30 else folder_path
            self.segment_rows[row_index]["path_label"].configure(
                text=display_path,
                text_color=COLORS["text_primary"]
            )
            
            # 扫描视频文件数量
            video_count = self._count_video_files(folder_path)
            self.segment_rows[row_index]["count_label"].configure(
                text=f"{video_count} 个素材",
                text_color=COLORS["success"]
            )
            
            self.log_msg(f"📂 已选择段落文件夹: {folder_path} ({video_count} 个素材)")
            
            # 触发组合数重新计算
            self._update_combination_info()

    def _count_video_files(self, folder_path):
        """统计文件夹内视频文件数量"""
        if not os.path.exists(folder_path):
            return 0
        return len([f for f in os.listdir(folder_path) if f.lower().endswith(VIDEO_EXTENSIONS)])

    def _delete_segment_row(self, frame):
        """删除一个段落行"""
        # 找到并移除
        for i, row in enumerate(self.segment_rows):
            if row["frame"] == frame:
                frame.destroy()
                self.segment_rows.pop(i)
                break
        
        # 重新排列行
        for i, row in enumerate(self.segment_rows):
            row["frame"].grid(row=i, column=0, sticky="ew", pady=SPACING["xs"])
        
        # 更新删除按钮状态
        self._update_delete_buttons_state()
        
        # 刷新所有行的序号
        self._refresh_segment_numbers()
        
        # 触发组合数重新计算
        self._update_combination_info()

    def _update_delete_buttons_state(self):
        """更新删除按钮状态（至少保留2行）"""
        can_delete = len(self.segment_rows) > 2
        for row in self.segment_rows:
            row["delete_btn"].configure(state="normal" if can_delete else "disabled")

    def _refresh_segment_numbers(self):
        """刷新所有行的序号"""
        for i, row in enumerate(self.segment_rows):
            row["number_label"].configure(text=f"{i + 1}.")

    def _build_combination_area(self):
        """构建组合信息区域"""
        combo_frame = ctk.CTkFrame(
            self.main_frame,
            fg_color=COLORS["bg_card"],
            border_color=COLORS["border"],
            border_width=1,
            corner_radius=CORNER_RADIUS["lg"]
        )
        combo_frame.grid(row=1, column=0, sticky="ew", pady=(0, SPACING["md"]))
        combo_frame.grid_columnconfigure(1, weight=1)

        # 标题
        ctk.CTkLabel(
            combo_frame, 
            text="🧮 组合信息", 
            font=self.fonts["title_md"],
            text_color=COLORS["text_primary"]
        ).grid(row=0, column=0, columnspan=3, padx=SPACING["lg"], pady=(SPACING["lg"], SPACING["sm"]), sticky="w")

        # 理论最大组合数标签
        ctk.CTkLabel(
            combo_frame, 
            text="理论最大组合数:", 
            font=self.fonts["body"],
            text_color=COLORS["text_secondary"]
        ).grid(row=1, column=0, padx=(SPACING["lg"], SPACING["sm"]), pady=SPACING["sm"], sticky="w")
        
        self.max_combo_label = ctk.CTkLabel(
            combo_frame, 
            text="0 种", 
            font=self.fonts["title_lg"],
            text_color=COLORS["primary"]
        )
        self.max_combo_label.grid(row=1, column=1, padx=SPACING["sm"], pady=SPACING["sm"], sticky="w")

        # 期望产出数量输入框
        ctk.CTkLabel(
            combo_frame, 
            text="期望产出数量:", 
            font=self.fonts["body"],
            text_color=COLORS["text_secondary"]
        ).grid(row=2, column=0, padx=(SPACING["lg"], SPACING["sm"]), pady=(SPACING["sm"], SPACING["lg"]), sticky="w")
        
        self.output_count_entry = ctk.CTkEntry(
            combo_frame, 
            width=100, 
            font=self.fonts["body"],
            corner_radius=CORNER_RADIUS["sm"],
            border_color=COLORS["border"],
            fg_color=COLORS["bg_tertiary"]
        )
        self.output_count_entry.insert(0, "0")
        self.output_count_entry.grid(row=2, column=1, padx=SPACING["sm"], pady=(SPACING["sm"], SPACING["lg"]), sticky="w")

    def _update_combination_info(self):
        """更新组合信息"""
        # 收集所有有效的文件夹路径
        video_folders = []
        for row in self.segment_rows:
            path = row["path_var"].get()
            if path and os.path.exists(path):
                video_folders.append(path)
        
        if not video_folders:
            self.max_combo_label.configure(text="0 种")
            self.output_count_entry.delete(0, "end")
            self.output_count_entry.insert(0, "0")
            return
        
        # 调用后端计算
        result = scan_and_calculate(video_folders)
        max_combos = result["max_combinations"]
        
        self.max_combo_label.configure(text=f"{max_combos} 种")
        
        # 更新期望产出数量（默认等于最大组合数）
        self.output_count_entry.delete(0, "end")
        self.output_count_entry.insert(0, str(max_combos))

    def _build_music_area(self):
        """构建音乐区域（可选，含试听播放器）"""
        self.music_frame = ctk.CTkFrame(
            self.main_frame,
            fg_color=COLORS["bg_card"],
            border_color=COLORS["border"],
            border_width=1,
            corner_radius=CORNER_RADIUS["lg"]
        )
        self.music_frame.grid(row=2, column=0, sticky="ew", pady=(0, SPACING["md"]))
        self.music_frame.grid_columnconfigure(0, weight=1)

        # 顶部：启用开关
        header_frame = ctk.CTkFrame(self.music_frame, fg_color="transparent")
        header_frame.grid(row=0, column=0, sticky="ew", padx=SPACING["lg"], pady=(SPACING["lg"], SPACING["sm"]))

        ctk.CTkLabel(
            header_frame, 
            text="🎵 背景音乐（可选）", 
            font=self.fonts["title_md"],
            text_color=COLORS["text_primary"]
        ).pack(side="left")
        
        self.music_enabled_var = ctk.BooleanVar(value=False)
        self.music_switch = ctk.CTkSwitch(
            header_frame, 
            text="启用", 
            font=self.fonts["body"],
            variable=self.music_enabled_var,
            progress_color=COLORS["success"],
            button_color=COLORS["text_secondary"],
            button_hover_color=COLORS["text_primary"],
            command=self._toggle_music_area
        )
        self.music_switch.pack(side="left", padx=(SPACING["xl"], 0))

        # 音乐子组件容器（默认隐藏）
        self.music_content_frame = ctk.CTkFrame(self.music_frame, fg_color="transparent")
        
        # 1. 音乐文件夹选择行
        folder_row = ctk.CTkFrame(self.music_content_frame, fg_color="transparent")
        folder_row.pack(fill="x", padx=SPACING["lg"], pady=SPACING["sm"])
        folder_row.grid_columnconfigure(1, weight=1)

        self.music_folder_var = ctk.StringVar()
        ctk.CTkButton(
            folder_row, 
            text="选择音乐文件夹", 
            width=130, 
            font=self.fonts["body"],
            fg_color=COLORS["info"],
            hover_color=COLORS["info_hover"],
            corner_radius=CORNER_RADIUS["sm"],
            command=self._browse_music_folder
        ).grid(row=0, column=0, padx=(0, SPACING["md"]))
        
        self.music_folder_label = ctk.CTkLabel(
            folder_row, 
            text="未选择", 
            font=self.fonts["caption"], 
            anchor="w",
            text_color=COLORS["text_secondary"]
        )
        self.music_folder_label.grid(row=0, column=1, sticky="ew")
        
        # 音乐数量显示标签
        self.music_count_label = ctk.CTkLabel(
            folder_row, 
            text="", 
            font=self.fonts["mono_bold"], 
            width=120,
            text_color=COLORS["success"]
        )
        self.music_count_label.grid(row=0, column=2, padx=(SPACING["md"], 0))

        # 2. 播放控制区
        control_row = ctk.CTkFrame(self.music_content_frame, fg_color="transparent")
        control_row.pack(fill="x", padx=SPACING["lg"], pady=SPACING["sm"])

        self.play_btn = ctk.CTkButton(
            control_row, 
            text="▶ 播放", 
            width=75, 
            font=self.fonts["body"],
            fg_color=COLORS["bg_tertiary"],
            hover_color=COLORS["border"],
            text_color=COLORS["text_primary"],
            corner_radius=CORNER_RADIUS["sm"],
            command=self._play_music
        )
        self.play_btn.pack(side="left", padx=(0, SPACING["sm"]))

        self.pause_btn = ctk.CTkButton(
            control_row, 
            text="⏸ 暂停", 
            width=75, 
            font=self.fonts["body"],
            fg_color=COLORS["bg_tertiary"],
            hover_color=COLORS["border"],
            text_color=COLORS["text_primary"],
            corner_radius=CORNER_RADIUS["sm"],
            command=self._pause_music
        )
        self.pause_btn.pack(side="left", padx=SPACING["sm"])

        self.stop_btn = ctk.CTkButton(
            control_row, 
            text="⏹ 停止", 
            width=75, 
            font=self.fonts["body"],
            fg_color=COLORS["bg_tertiary"],
            hover_color=COLORS["border"],
            text_color=COLORS["text_primary"],
            corner_radius=CORNER_RADIUS["sm"],
            command=self._stop_music
        )
        self.stop_btn.pack(side="left", padx=SPACING["sm"])

        # 3. 音量滑块
        volume_row = ctk.CTkFrame(self.music_content_frame, fg_color="transparent")
        volume_row.pack(fill="x", padx=SPACING["lg"], pady=(SPACING["sm"], SPACING["lg"]))

        self.volume_label = ctk.CTkLabel(
            volume_row, 
            text="音量: 10%", 
            font=self.fonts["body"],
            text_color=COLORS["text_secondary"]
        )
        self.volume_label.pack(side="left")

        self.volume_slider = ctk.CTkSlider(
            volume_row, 
            from_=0.0, 
            to=1.0, 
            width=200,
            progress_color=COLORS["primary"],
            button_color=COLORS["primary"],
            button_hover_color=COLORS["primary_hover"],
            command=self._on_volume_change
        )
        self.volume_slider.set(0.1)
        self.volume_slider.pack(side="left", padx=(SPACING["md"], 0))

    def _toggle_music_area(self):
        """切换音乐区域显示/隐藏"""
        if self.music_enabled_var.get():
            self.music_content_frame.grid(row=1, column=0, sticky="ew")
        else:
            self.music_content_frame.grid_forget()
            self._stop_music()  # 停止播放

    def _browse_music_folder(self):
        """选择音乐文件夹"""
        folder_path = filedialog.askdirectory()
        if folder_path:
            self.music_folder_var.set(folder_path)
            display_path = os.path.basename(folder_path) if len(folder_path) > 30 else folder_path
            self.music_folder_label.configure(
                text=display_path,
                text_color=COLORS["text_primary"]
            )
            
            # 扫描音频文件数量
            music_count = len([
                f for f in os.listdir(folder_path)
                if f.lower().endswith(AUDIO_EXTENSIONS)
            ])
            
            if music_count > 0:
                self.music_count_label.configure(
                    text=f"发现 {music_count} 首音乐",
                    text_color=COLORS["success"]
                )
                self.log_msg(f"🎵 已选择音乐文件夹: {folder_path} ({music_count} 首音乐)")
            else:
                self.music_count_label.configure(
                    text="无音乐文件",
                    text_color=COLORS["warning"]
                )
                self.log_msg(f"⚠️ 音乐文件夹为空: {folder_path}")

    def _play_music(self):
        """随机选一首音乐播放试听"""
        if not self.mixer_available:
            self.log_msg("⚠️ 音频播放器不可用，请检查 pygame 安装")
            return

        music_folder = self.music_folder_var.get()
        
        if not music_folder:
            self.log_msg("⚠️ 请先选择音乐文件夹")
            return
        
        if not os.path.exists(music_folder):
            self.log_msg("⚠️ 音乐文件夹不存在，请重新选择")
            return
        
        # 如果处于暂停状态，恢复播放
        if self.is_paused:
            try:
                pygame.mixer.music.unpause()
                self.is_paused = False
                self.is_playing = True
                self.log_msg(f"▶ 继续播放: {self.current_music_file}")
                return
            except pygame.error as e:
                self.log_msg(f"❌ 恢复播放失败: {e}")
                self.is_paused = False
        
        # 扫描所有支持的音频文件
        music_files = [
            f for f in os.listdir(music_folder)
            if f.lower().endswith(AUDIO_EXTENSIONS)
        ]
        
        if not music_files:
            self.log_msg("⚠️ 音乐文件夹中没有可播放的音频文件")
            return
        
        # 随机打乱文件列表，便于重试
        random.shuffle(music_files)
        
        # 尝试播放，如果失败则尝试下一个文件
        for selected_music in music_files:
            music_path = os.path.join(music_folder, selected_music)
            play_path = music_path  # 默认播放原文件
            
            # 检查是否需要格式转换
            if not selected_music.lower().endswith(PYGAME_SUPPORTED_AUDIO):
                self.log_msg(f"🔄 正在转换音频格式: {selected_music}...")
                converted_path = self._convert_to_wav(music_path)
                if converted_path:
                    play_path = converted_path
                else:
                    self.log_msg(f"⚠️ 格式转换失败，尝试下一首...")
                    continue
            
            try:
                # 确保 mixer 已初始化（跨平台适配）
                if not pygame.mixer.get_init():
                    if _system == "Darwin":
                        pygame.mixer.init()
                    else:
                        pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=2048)
                
                pygame.mixer.music.load(play_path)
                pygame.mixer.music.set_volume(self.volume_slider.get())
                pygame.mixer.music.play()
                
                self.is_playing = True
                self.is_paused = False
                self.current_music_file = selected_music
                self.log_msg(f"🎵 正在播放: {selected_music}")
                return  # 播放成功，退出
                
            except pygame.error as e:
                self.log_msg(f"⚠️ 无法播放 {selected_music}: {e}，尝试下一首...")
                continue
            except Exception as e:
                self.log_msg(f"⚠️ 播放 {selected_music} 时出错: {e}，尝试下一首...")
                continue
        
        # 所有文件都播放失败
        self.log_msg("❌ 所有音乐文件都无法播放，请检查文件格式")

    def _pause_music(self):
        """暂停/恢复音乐"""
        if not self.mixer_available:
            self.log_msg("⚠️ 音频播放器不可用，请检查 pygame 安装")
            return
        try:
            if self.is_playing and not self.is_paused:
                pygame.mixer.music.pause()
                self.is_paused = True
                self.log_msg(f"⏸ 已暂停: {self.current_music_file}")
            elif self.is_paused:
                pygame.mixer.music.unpause()
                self.is_paused = False
                self.log_msg(f"▶ 继续播放: {self.current_music_file}")
        except pygame.error as e:
            self.log_msg(f"❌ 暂停/恢复失败: {e}")

    def _stop_music(self):
        """停止音乐"""
        if not self.mixer_available:
            self.log_msg("⚠️ 音频播放器不可用，请检查 pygame 安装")
            return
        try:
            pygame.mixer.music.stop()
            if self.is_playing:
                self.log_msg("⏹ 已停止播放")
        except pygame.error:
            pass  # 忽略停止时的错误
        finally:
            self.is_playing = False
            self.is_paused = False
            self.current_music_file = None
            # 清理临时音频文件
            self._cleanup_temp_audio()

    def _on_volume_change(self, value):
        """音量变化回调"""
        if not self.mixer_available:
            return
        self.volume_label.configure(text=f"音量: {int(float(value)*100)}%")
        try:
            pygame.mixer.music.set_volume(value)
        except pygame.error:
            pass  # 忽略音量设置时的错误

    def _convert_to_wav(self, audio_path):
        """将不支持的音频格式用 ffmpeg 转为临时 wav 文件"""
        try:
            ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
            # 创建临时 wav 文件
            temp_wav = tempfile.NamedTemporaryFile(suffix='.wav', delete=False, dir=tempfile.gettempdir())
            temp_path = temp_wav.name
            temp_wav.close()
            
            # 用 ffmpeg 转换
            cmd = [ffmpeg_exe, '-y', '-i', audio_path, '-acodec', 'pcm_s16le', '-ar', '44100', temp_path]
            result = subprocess.run(cmd, capture_output=True, timeout=30)
            
            if result.returncode == 0 and os.path.exists(temp_path):
                self._temp_audio_files.append(temp_path)
                return temp_path
            else:
                self.log_msg(f"⚠️ 音频转换失败: {os.path.basename(audio_path)}")
                return None
        except Exception as e:
            self.log_msg(f"⚠️ 音频转换异常: {e}")
            return None

    def _cleanup_temp_audio(self):
        """清理临时音频文件"""
        for f in self._temp_audio_files:
            try:
                if os.path.exists(f):
                    os.remove(f)
            except:
                pass
        self._temp_audio_files.clear()

    def _build_output_area(self):
        """构建输出目录选择区域"""
        output_frame = ctk.CTkFrame(
            self.main_frame,
            fg_color=COLORS["bg_card"],
            border_color=COLORS["border"],
            border_width=1,
            corner_radius=CORNER_RADIUS["lg"]
        )
        output_frame.grid(row=3, column=0, sticky="ew", pady=(0, SPACING["sm"]))
        output_frame.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            output_frame, 
            text="📁 输出目录:", 
            font=self.fonts["title_md"],
            text_color=COLORS["text_primary"]
        ).grid(row=0, column=0, padx=(SPACING["lg"], SPACING["md"]), pady=SPACING["lg"], sticky="w")
        
        self.output_path_var = ctk.StringVar()
        self.output_path_label = ctk.CTkLabel(
            output_frame, 
            text="未选择", 
            font=self.fonts["caption"], 
            anchor="w",
            text_color=COLORS["text_secondary"]
        )
        self.output_path_label.grid(row=0, column=1, sticky="ew", pady=SPACING["lg"])

        ctk.CTkButton(
            output_frame, 
            text="浏览", 
            width=80, 
            font=self.fonts["body"],
            fg_color=COLORS["info"],
            hover_color=COLORS["info_hover"],
            corner_radius=CORNER_RADIUS["sm"],
            command=self._browse_output_folder
        ).grid(row=0, column=2, padx=(SPACING["md"], SPACING["lg"]), pady=SPACING["lg"])

    def _browse_output_folder(self):
        """选择输出文件夹"""
        folder_path = filedialog.askdirectory()
        if folder_path:
            self.output_path_var.set(folder_path)
            display_path = folder_path if len(folder_path) < 50 else "..." + folder_path[-47:]
            self.output_path_label.configure(
                text=display_path,
                text_color=COLORS["text_primary"]
            )
            self.log_msg(f"📂 已选择输出目录: {folder_path}")

    def _build_log_area(self):
        """构建日志和进度条区域"""
        # 日志文本框
        self.log_textbox = ctk.CTkTextbox(
            self.main_frame, 
            font=self.fonts["mono"], 
            state="disabled", 
            wrap="word",
            fg_color=COLORS["bg_card"],
            border_color=COLORS["border"],
            border_width=1,
            corner_radius=CORNER_RADIUS["lg"],
            text_color=COLORS["text_primary"]
        )
        self.log_textbox.grid(row=5, column=0, pady=(SPACING["md"], 0), sticky="nsew")

        # 进度条区域
        progress_frame = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        progress_frame.grid(row=6, column=0, pady=(SPACING["md"], 0), sticky="ew")
        progress_frame.grid_columnconfigure(0, weight=1)

        # 进度条
        self.progress_bar = ctk.CTkProgressBar(
            progress_frame, 
            height=16,
            corner_radius=CORNER_RADIUS["sm"],
            progress_color=COLORS["success"],
            fg_color=COLORS["bg_tertiary"]
        )
        self.progress_bar.set(0)
        self.progress_bar.grid(row=0, column=0, padx=(0, SPACING["md"]), sticky="ew")
        
        # 进度文字
        self.progress_label = ctk.CTkLabel(
            progress_frame, 
            text="0 / 0", 
            font=self.fonts["mono_bold"],
            text_color=COLORS["text_secondary"]
        )
        self.progress_label.grid(row=0, column=1)

    # ================= 交互逻辑 =================

    def log_msg(self, message):
        """线程安全的日志打印"""
        def update_log():
            self.log_textbox.configure(state="normal")
            self.log_textbox.insert("end", f"{message}\n")
            self.log_textbox.see("end")  # 自动滚动到底部
            self.log_textbox.configure(state="disabled")
        self.after(0, update_log)

    def update_progress(self, current, total):
        """线程安全的进度更新"""
        def update_bar():
            if total > 0:
                self.progress_bar.set(current / total)
            self.progress_label.configure(text=f"{current} / {total}")
        self.after(0, update_bar)

    def start_processing(self):
        """点击开始按钮的响应"""
        # 收集视频文件夹路径
        video_folders = []
        for row in self.segment_rows:
            path = row["path_var"].get()
            if path:
                video_folders.append(path)
        
        # 验证：所有段落都选择了文件夹
        if len(video_folders) != len(self.segment_rows):
            self.log_msg("❌ 错误: 请为所有视频段落选择文件夹！")
            return
        
        # 验证输出目录
        output_path = self.output_path_var.get()
        if not output_path:
            self.log_msg("❌ 错误: 请选择输出目录！")
            return
        
        # 获取期望产出数量
        try:
            max_count = int(self.output_count_entry.get())
            if max_count <= 0:
                self.log_msg("❌ 错误: 期望产出数量必须大于 0！")
                return
        except ValueError:
            self.log_msg("❌ 错误: 期望产出数量必须是数字！")
            return
        
        # 获取音乐设置
        if self.music_enabled_var.get():
            music_folder = self.music_folder_var.get()
            if not music_folder:
                self.log_msg("❌ 错误: 已启用背景音乐但未选择音乐文件夹！")
                return
        else:
            music_folder = None
        
        # 获取音量
        volume = self.volume_slider.get()
        
        # 锁定按钮，防止重复点击
        self.start_btn.configure(
            state="disabled", 
            text="⏳ 正在渲染中...",
            fg_color=COLORS["text_tertiary"]
        )
        self.progress_bar.set(0)
        self.log_textbox.configure(state="normal")
        self.log_textbox.delete("1.0", "end")
        self.log_textbox.configure(state="disabled")

        self.log_msg("🚀 混剪任务启动！获取参数中...")
        
        # 获取其他参数
        params = {
            "video_folders": video_folders,
            "music_folder": music_folder,
            "output": output_path,
            "prefix": self.prefix_entry.get(),
            "w": self.width_entry.get(),
            "h": self.height_entry.get(),
            "max_count": max_count,
            "preset": self.preset_option.get(),
            "volume": volume
        }
        self.log_msg(f"📝 参数: {params}")

        # 使用独立线程运行核心逻辑，防止界面卡死！
        threading.Thread(target=self._run_backend, args=(params,), daemon=True).start()

    def _run_backend(self, params):
        """调用核心混剪模块执行视频混剪任务"""
        try:
            # 调用核心混剪函数
            run_mix(
                video_folders=params["video_folders"],
                music_folder=params["music_folder"],
                output_folder=params["output"],
                prefix=params["prefix"],
                width=int(params["w"]),
                height=int(params["h"]),
                max_count=params["max_count"],
                volume=params["volume"],
                preset=params["preset"],
                log_msg=self.log_msg,
                update_progress=self.update_progress,
            )
        except Exception as e:
            self.log_msg(f"❌ 发生错误: {e}")
        finally:
            # 停止 pygame 播放（如果正在播放）
            self._stop_music()
            # 任务结束后恢复 UI 状态
            self.log_msg("🎉 任务处理完毕！")
            self.after(0, lambda: self.start_btn.configure(
                state="normal", 
                text="🚀 一键开始混剪",
                fg_color=COLORS["success"]
            ))


if __name__ == "__main__":
    app = VideoMixerApp()
    app.mainloop()
