import os
import sys
import shutil
import threading
import subprocess
import tkinter as tk
from tkinter import ttk, filedialog, messagebox


def resource_path(relative_path: str) -> str:
    """兼容 PyInstaller onefile 打包后的临时目录。"""
    base_path = getattr(sys, "_MEIPASS", os.path.abspath("."))
    return os.path.join(base_path, relative_path)


def find_ffmpeg_default() -> str:
    """优先 PATH，其次同目录（未来你可选择把 ffmpeg.exe 一起打包进去）。"""
    p = shutil.which("ffmpeg")
    if p:
        return p
    bundled = resource_path("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
    if os.path.exists(bundled):
        return bundled
    return ""


def is_nvenc_encoder(enc: str) -> bool:
    return enc.endswith("_nvenc")


def normalize_win_path(p: str) -> str:
    # 保留原始，但规范成 OS 风格
    return os.path.normpath(p)


def parse_scale_width(scale: str):
    """从 scale=宽:高 字符串中解析宽度（只处理数字宽度）。"""
    if not scale or ":" not in scale:
        return None
    w = scale.split(":", 1)[0].strip()
    return int(w) if w.isdigit() else None


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("HLS 切片工具 (FFmpeg) - 支持单分辨率/多分辨率 HLS")
        self.geometry("920x610")

        # ---------- variables ----------
        self.ffmpeg_path = tk.StringVar(value=find_ffmpeg_default())
        self.input_video = tk.StringVar()
        self.output_dir = tk.StringVar()

        # 编码相关（默认：H.265 GPU）
        self.encoder = tk.StringVar(value="hevc_nvenc")  # 默认 GPU H.265
        self.quality = tk.IntVar(value=26)               # NVENC CQ 默认 26（中等偏省）
        self.preset = tk.StringVar(value="p5")           # NVENC preset p1..p7，默认 p5
        self.enable_hwaccel = tk.BooleanVar(value=True)  # CUDA 硬解（可关）
        self.scale = tk.StringVar(value="")              # 默认留空=原画

        # 码率（可选，不填则只用 CQ/CRF）
        self.v_bitrate = tk.StringVar(value="")          # e.g. 40M
        self.v_maxrate = tk.StringVar(value="")          # e.g. 60M
        self.v_bufsize = tk.StringVar(value="")          # e.g. 120M

        # 音频
        self.a_bitrate = tk.StringVar(value="128k")

        # HLS
        self.hls_time = tk.IntVar(value=4)
        self.hls_independent = tk.BooleanVar(value=True)
        self.segment_prefix = tk.StringVar(value="segment_")
        self.index_name = tk.StringVar(value="index.m3u8")
        self.enable_multi_variant = tk.BooleanVar(value=True)
        self.master_name = tk.StringVar(value="master.m3u8")

        # 多分辨率档位（默认 8K/4K/1080p，均可手动改）
        self.ladder_profiles = [
            {
                "label": "8K",
                "enabled": tk.BooleanVar(value=True),
                "scale": tk.StringVar(value="7680:3840"),
                "bitrate": tk.StringVar(value="20M"),
                "maxrate": tk.StringVar(value="25M"),
                "bufsize": tk.StringVar(value="40M"),
            },
            {
                "label": "4K",
                "enabled": tk.BooleanVar(value=True),
                "scale": tk.StringVar(value="3840:1920"),
                "bitrate": tk.StringVar(value="10M"),
                "maxrate": tk.StringVar(value="12M"),
                "bufsize": tk.StringVar(value="20M"),
            },
            {
                "label": "1080p",
                "enabled": tk.BooleanVar(value=True),
                "scale": tk.StringVar(value="1920:960"),
                "bitrate": tk.StringVar(value="4M"),
                "maxrate": tk.StringVar(value="5M"),
                "bufsize": tk.StringVar(value="8M"),
            },
        ]

        # process
        self.proc = None

        self._build_ui()
        self._bind_events()
        self._refresh_preset_choices()

    # ---------------- UI ----------------
    def _build_ui(self):
        pad = {"padx": 10, "pady": 6}

        top = ttk.Frame(self)
        top.pack(fill="x", **pad)

        # ffmpeg path
        row = ttk.Frame(top)
        row.pack(fill="x", **pad)
        ttk.Label(row, text="ffmpeg 路径:").pack(side="left")
        ttk.Entry(row, textvariable=self.ffmpeg_path).pack(side="left", fill="x", expand=True, padx=8)
        ttk.Button(row, text="选择 ffmpeg", command=self.pick_ffmpeg).pack(side="left")

        # input
        row = ttk.Frame(top)
        row.pack(fill="x", **pad)
        ttk.Label(row, text="输入视频:").pack(side="left")
        ttk.Entry(row, textvariable=self.input_video).pack(side="left", fill="x", expand=True, padx=8)
        ttk.Button(row, text="选择视频", command=self.pick_video).pack(side="left")

        # output
        row = ttk.Frame(top)
        row.pack(fill="x", **pad)
        ttk.Label(row, text="输出目录:").pack(side="left")
        ttk.Entry(row, textvariable=self.output_dir).pack(side="left", fill="x", expand=True, padx=8)
        ttk.Button(row, text="选择目录", command=self.pick_output_dir).pack(side="left")
        ttk.Button(row, text="打开输出目录", command=self.open_output_dir).pack(side="left", padx=8)

        # options
        opt = ttk.LabelFrame(self, text="导出/转码参数（默认：H.265 GPU + 原画）")
        opt.pack(fill="x", **pad)

        grid = ttk.Frame(opt)
        grid.pack(fill="x", padx=10, pady=8)

        # encoder
        ttk.Label(grid, text="视频编码器:").grid(row=0, column=0, sticky="w")
        self.encoder_box = ttk.Combobox(
            grid,
            textvariable=self.encoder,
            values=[
                "hevc_nvenc",  # GPU H.265
                "h264_nvenc",  # GPU H.264
                "av1_nvenc",   # GPU AV1（兼容性看播放器）
                "libx265",     # CPU H.265
                "libx264",     # CPU H.264
            ],
            width=14,
            state="readonly"
        )
        self.encoder_box.grid(row=0, column=1, sticky="w", padx=8)

        # quality
        ttk.Label(grid, text="质量(默认 26):").grid(row=0, column=2, sticky="w")
        ttk.Spinbox(grid, from_=14, to=40, textvariable=self.quality, width=7).grid(row=0, column=3, sticky="w", padx=8)
        self.quality_hint = ttk.Label(grid, text="(NVENC: CQ；CPU: CRF；数值越小越清晰/越慢/体积更大)")
        self.quality_hint.grid(row=0, column=4, sticky="w")

        # preset
        ttk.Label(grid, text="Preset:").grid(row=1, column=0, sticky="w")
        self.preset_box = ttk.Combobox(grid, textvariable=self.preset, width=14, state="readonly")
        self.preset_box.grid(row=1, column=1, sticky="w", padx=8)

        # hwaccel
        ttk.Checkbutton(grid, text="启用 CUDA 硬解(可选)", variable=self.enable_hwaccel).grid(row=1, column=2, sticky="w")

        # audio bitrate
        ttk.Label(grid, text="音频码率:").grid(row=1, column=3, sticky="w")
        ttk.Entry(grid, textvariable=self.a_bitrate, width=10).grid(row=1, column=4, sticky="w", padx=8)

        # hls time
        ttk.Label(grid, text="分片时长(秒):").grid(row=2, column=0, sticky="w")
        ttk.Spinbox(grid, from_=1, to=15, textvariable=self.hls_time, width=7).grid(row=2, column=1, sticky="w", padx=8)

        ttk.Checkbutton(grid, text="HLS independent_segments", variable=self.hls_independent).grid(row=2, column=2, sticky="w")

        # scale (default empty = original)
        ttk.Label(grid, text="缩放(留空=原画，如 3840:-2):").grid(row=3, column=0, sticky="w")
        ttk.Entry(grid, textvariable=self.scale, width=14).grid(row=3, column=1, sticky="w", padx=8)

        # bitrate options
        ttk.Label(grid, text="可选码率(b:v):").grid(row=3, column=2, sticky="w")
        ttk.Entry(grid, textvariable=self.v_bitrate, width=10).grid(row=3, column=3, sticky="w", padx=8)
        ttk.Label(grid, text="maxrate:").grid(row=3, column=4, sticky="e")
        ttk.Entry(grid, textvariable=self.v_maxrate, width=10).grid(row=3, column=5, sticky="w", padx=8)

        ttk.Label(grid, text="bufsize:").grid(row=4, column=4, sticky="e")
        ttk.Entry(grid, textvariable=self.v_bufsize, width=10).grid(row=4, column=5, sticky="w", padx=8)

        # filenames
        ttk.Label(grid, text="分片前缀:").grid(row=4, column=0, sticky="w")
        ttk.Entry(grid, textvariable=self.segment_prefix, width=14).grid(row=4, column=1, sticky="w", padx=8)

        ttk.Label(grid, text="播放列表文件名:").grid(row=4, column=2, sticky="w")
        ttk.Entry(grid, textvariable=self.index_name, width=14).grid(row=4, column=3, sticky="w", padx=8)

        # output mode
        ttk.Checkbutton(
            grid,
            text="启用多分辨率主清单 (master.m3u8)",
            variable=self.enable_multi_variant
        ).grid(row=5, column=0, columnspan=3, sticky="w")
        ttk.Label(grid, text="主清单文件名:").grid(row=5, column=3, sticky="e")
        ttk.Entry(grid, textvariable=self.master_name, width=14).grid(row=5, column=4, sticky="w", padx=8)
        ttk.Label(
            grid,
            text="说明：勾选后会输出 master + 多个子清单；不勾选则仅输出单个 index.m3u8"
        ).grid(row=6, column=0, columnspan=6, sticky="w")

        ladder = ttk.LabelFrame(self, text="多分辨率档位（默认 8K / 4K / 1080p，可手动选择）")
        ladder.pack(fill="x", **pad)

        lgrid = ttk.Frame(ladder)
        lgrid.pack(fill="x", padx=10, pady=8)

        ttk.Label(lgrid, text="档位").grid(row=0, column=0, sticky="w")
        ttk.Label(lgrid, text="启用").grid(row=0, column=1, sticky="w")
        ttk.Label(lgrid, text="分辨率(宽:高)").grid(row=0, column=2, sticky="w")
        ttk.Label(lgrid, text="b:v").grid(row=0, column=3, sticky="w")
        ttk.Label(lgrid, text="maxrate").grid(row=0, column=4, sticky="w")
        ttk.Label(lgrid, text="bufsize").grid(row=0, column=5, sticky="w")

        for i, p in enumerate(self.ladder_profiles, start=1):
            ttk.Label(lgrid, text=p["label"]).grid(row=i, column=0, sticky="w", pady=2)
            ttk.Checkbutton(lgrid, variable=p["enabled"]).grid(row=i, column=1, sticky="w")
            ttk.Entry(lgrid, textvariable=p["scale"], width=14).grid(row=i, column=2, sticky="w", padx=6)
            ttk.Entry(lgrid, textvariable=p["bitrate"], width=9).grid(row=i, column=3, sticky="w", padx=6)
            ttk.Entry(lgrid, textvariable=p["maxrate"], width=9).grid(row=i, column=4, sticky="w", padx=6)
            ttk.Entry(lgrid, textvariable=p["bufsize"], width=9).grid(row=i, column=5, sticky="w", padx=6)

        # buttons
        btns = ttk.Frame(self)
        btns.pack(fill="x", **pad)
        self.start_btn = ttk.Button(btns, text="开始切片", command=self.start)
        self.start_btn.pack(side="left", padx=10)
        self.stop_btn = ttk.Button(btns, text="停止", command=self.stop, state="disabled")
        self.stop_btn.pack(side="left")

        ttk.Label(
            btns,
            text="提示：多分辨率模式会生成 master.m3u8；若网页要切换分辨率，请加载 master 文件。"
        ).pack(side="left", padx=20)

        # log
        logfrm = ttk.LabelFrame(self, text="日志")
        logfrm.pack(fill="both", expand=True, **pad)

        self.log = tk.Text(logfrm, height=18, wrap="word")
        self.log.pack(fill="both", expand=True, padx=10, pady=10)

    def _bind_events(self):
        self.encoder_box.bind("<<ComboboxSelected>>", lambda _e: self._refresh_preset_choices())

    def _refresh_preset_choices(self):
        enc = self.encoder.get().strip()

        if is_nvenc_encoder(enc):
            presets = ["p1", "p2", "p3", "p4", "p5", "p6", "p7"]
            # 默认 p5
            if self.preset.get() not in presets:
                self.preset.set("p5")
            # NVENC CQ 常用 19-28；你默认 26
            # 如果用户切换到 NVENC 且质量值明显偏离，也不强制改（让用户自己控制）
        else:
            presets = ["ultrafast", "superfast", "veryfast", "faster", "fast", "medium", "slow", "slower", "veryslow"]
            if self.preset.get() not in presets:
                self.preset.set("fast")

        self.preset_box["values"] = presets

    # ---------------- actions ----------------
    def pick_ffmpeg(self):
        path = filedialog.askopenfilename(
            title="选择 ffmpeg 可执行文件",
            filetypes=[("ffmpeg", "ffmpeg.exe" if os.name == "nt" else "ffmpeg"), ("All files", "*.*")]
        )
        if path:
            self.ffmpeg_path.set(path)

    def pick_video(self):
        path = filedialog.askopenfilename(
            title="选择输入视频",
            filetypes=[("Video files", "*.mp4 *.mov *.mkv *.m4v *.avi *.webm *.mts *.m2ts"), ("All files", "*.*")]
        )
        if path:
            self.input_video.set(path)

    def pick_output_dir(self):
        path = filedialog.askdirectory(title="选择输出目录")
        if path:
            self.output_dir.set(path)

    def open_output_dir(self):
        outdir = self.output_dir.get().strip()
        if not outdir:
            messagebox.showinfo("提示", "请先选择输出目录。")
            return
        outdir = normalize_win_path(outdir)
        if not os.path.exists(outdir):
            os.makedirs(outdir, exist_ok=True)
        if os.name == "nt":
            os.startfile(outdir)  # noqa
        else:
            subprocess.Popen(["xdg-open", outdir])

    def append_log(self, s: str):
        self.log.insert("end", s)
        self.log.see("end")

    def _validate(self):
        ffmpeg = self.ffmpeg_path.get().strip()
        inp = self.input_video.get().strip()
        outdir = self.output_dir.get().strip()
        enc = self.encoder.get().strip()

        if not ffmpeg:
            raise ValueError("找不到 ffmpeg。请把 ffmpeg 加入 PATH，或手动选择 ffmpeg 路径。")
        # 允许 ffmpeg 是 PATH 中的命令名，也允许是绝对路径
        if os.path.sep in ffmpeg or ffmpeg.lower().endswith(".exe"):
            if not os.path.exists(ffmpeg):
                raise ValueError("ffmpeg 路径无效。")
        else:
            if shutil.which(ffmpeg) is None:
                raise ValueError("ffmpeg 在 PATH 中不可用。")

        if not inp or not os.path.exists(inp):
            raise ValueError("请输入有效的视频文件。")

        if not outdir:
            raise ValueError("请选择输出目录。")

        if self.enable_multi_variant.get():
            selected = self._get_selected_ladder_profiles()
            if not selected:
                raise ValueError("多分辨率模式至少要启用一个档位。")

            if not (self.master_name.get().strip() or "master.m3u8"):
                raise ValueError("请填写主清单文件名（如 master.m3u8）。")

            if enc == "h264_nvenc":
                for p in selected:
                    w = parse_scale_width(p["scale"])
                    if w is not None and w > 4096:
                        raise ValueError(
                            f"h264_nvenc 最大宽度通常为 4096，当前档位 {p['label']} 为 {p['scale']}。"
                            "请改用 hevc_nvenc，或把该档位宽度降到 <=4096。"
                        )
        elif enc == "h264_nvenc":
            # 单分辨率模式下仅能检查显式 scale；若留空则保持原行为（由 ffmpeg 在运行时判定）。
            w = parse_scale_width(self.scale.get().strip())
            if w is not None and w > 4096:
                raise ValueError("h264_nvenc 最大宽度通常为 4096，请把 scale 宽度降到 <=4096。")

    def _get_selected_ladder_profiles(self):
        selected = []
        for p in self.ladder_profiles:
            if not p["enabled"].get():
                continue
            label = p["label"]
            scale = p["scale"].get().strip()
            bitrate = p["bitrate"].get().strip()
            maxrate = p["maxrate"].get().strip()
            bufsize = p["bufsize"].get().strip()

            if not scale or ":" not in scale:
                raise ValueError(f"{label} 档位分辨率格式无效，应为 宽:高（如 3840:1920）。")

            selected.append(
                {
                    "label": label,
                    "scale": scale,
                    "bitrate": bitrate,
                    "maxrate": maxrate,
                    "bufsize": bufsize,
                }
            )
        return selected

    def _append_video_codec_args(self, cmd, enc, preset, q, stream_index=None, bitrate="", maxrate="", bufsize=""):
        if stream_index is None:
            c_opt = "-c:v"
            preset_opt = "-preset"
            rc_opt = "-rc"
            cq_opt = "-cq"
            crf_opt = "-crf"
            b_opt = "-b:v"
            max_opt = "-maxrate"
            buf_opt = "-bufsize"
        else:
            c_opt = f"-c:v:{stream_index}"
            preset_opt = f"-preset:v:{stream_index}"
            rc_opt = f"-rc:v:{stream_index}"
            cq_opt = f"-cq:v:{stream_index}"
            crf_opt = f"-crf:v:{stream_index}"
            b_opt = f"-b:v:{stream_index}"
            max_opt = f"-maxrate:v:{stream_index}"
            buf_opt = f"-bufsize:v:{stream_index}"

        if is_nvenc_encoder(enc):
            cmd += [c_opt, enc, preset_opt, preset, rc_opt, "vbr", cq_opt, str(q)]
        else:
            cmd += [c_opt, enc, crf_opt, str(q), preset_opt, preset]

        if bitrate:
            cmd += [b_opt, bitrate]
        if maxrate:
            cmd += [max_opt, maxrate]
        if bufsize:
            cmd += [buf_opt, bufsize]

    def build_cmd_single(self):
        self._validate()

        ffmpeg = self.ffmpeg_path.get().strip()
        inp = normalize_win_path(self.input_video.get().strip())
        outdir = normalize_win_path(self.output_dir.get().strip())
        enc = self.encoder.get().strip()
        q = int(self.quality.get())
        preset = self.preset.get().strip()
        abr = self.a_bitrate.get().strip()
        hls_time = int(self.hls_time.get())
        scale = self.scale.get().strip()
        seg_prefix = (self.segment_prefix.get().strip() or "segment_")
        index_name = (self.index_name.get().strip() or "index.m3u8")

        v_bitrate = self.v_bitrate.get().strip()
        v_maxrate = self.v_maxrate.get().strip()
        v_bufsize = self.v_bufsize.get().strip()

        os.makedirs(outdir, exist_ok=True)

        seg_pattern = os.path.join(outdir, f"{seg_prefix}%03d.ts")
        m3u8_path = os.path.join(outdir, index_name)

        cmd = [ffmpeg, "-y"]

        # 可选 CUDA 硬解（只影响解码阶段；编码是否走 GPU 取决于编码器是否 *_nvenc）
        if self.enable_hwaccel.get():
            cmd += ["-hwaccel", "cuda"]

        cmd += ["-i", inp]

        # 缩放（留空=原画）
        if scale:
            cmd += ["-vf", f"scale={scale}"]

        # 视频编码参数
        self._append_video_codec_args(
            cmd, enc, preset, q, stream_index=None,
            bitrate=v_bitrate, maxrate=v_maxrate, bufsize=v_bufsize
        )

        # 音频
        cmd += ["-c:a", "aac", "-b:a", abr]
        # 尽量让关键帧与分片边界对齐，方便后续 ABR 切换。
        cmd += ["-force_key_frames", f"expr:gte(t,n_forced*{hls_time})"]

        # HLS
        cmd += ["-hls_time", str(hls_time), "-hls_playlist_type", "vod"]
        if self.hls_independent.get():
            cmd += ["-hls_flags", "independent_segments"]

        cmd += ["-hls_segment_filename", seg_pattern, m3u8_path]
        return cmd

    def build_cmd_multi(self):
        self._validate()

        ffmpeg = self.ffmpeg_path.get().strip()
        inp = normalize_win_path(self.input_video.get().strip())
        outdir = normalize_win_path(self.output_dir.get().strip())
        enc = self.encoder.get().strip()
        q = int(self.quality.get())
        preset = self.preset.get().strip()
        abr = self.a_bitrate.get().strip()
        hls_time = int(self.hls_time.get())
        seg_prefix = (self.segment_prefix.get().strip() or "segment_")
        master_name = (self.master_name.get().strip() or "master.m3u8")

        variants = self._get_selected_ladder_profiles()
        variant_count = len(variants)

        os.makedirs(outdir, exist_ok=True)

        cmd = [ffmpeg, "-y"]
        if self.enable_hwaccel.get():
            cmd += ["-hwaccel", "cuda"]
        cmd += ["-i", inp]

        # 构造多路缩放滤镜与映射。
        if variant_count == 1:
            only = variants[0]
            cmd += ["-filter_complex", f"[0:v]scale={only['scale']}[v0o]"]
            cmd += ["-map", "[v0o]", "-map", "0:a:0"]
        else:
            split_labels = "".join([f"[v{i}]" for i in range(variant_count)])
            filters = [f"[0:v]split={variant_count}{split_labels}"]
            for i, p in enumerate(variants):
                filters.append(f"[v{i}]scale={p['scale']}[v{i}o]")
            cmd += ["-filter_complex", ";".join(filters)]
            for i in range(variant_count):
                cmd += ["-map", f"[v{i}o]", "-map", "0:a:0"]

        for i, p in enumerate(variants):
            self._append_video_codec_args(
                cmd, enc, preset, q, stream_index=i,
                bitrate=p["bitrate"], maxrate=p["maxrate"], bufsize=p["bufsize"]
            )

        cmd += ["-c:a", "aac"]
        for i in range(variant_count):
            cmd += [f"-b:a:{i}", abr]

        cmd += ["-force_key_frames", f"expr:gte(t,n_forced*{hls_time})"]

        cmd += ["-f", "hls", "-hls_time", str(hls_time), "-hls_playlist_type", "vod"]
        if self.hls_independent.get():
            cmd += ["-hls_flags", "independent_segments"]

        seg_pattern = os.path.join(outdir, f"{seg_prefix}v%v_%03d.ts")
        variant_playlist_pattern = os.path.join(outdir, "v%v.m3u8")
        var_stream_map = " ".join([f"v:{i},a:{i}" for i in range(variant_count)])

        cmd += [
            "-master_pl_name", master_name,
            "-var_stream_map", var_stream_map,
            "-hls_segment_filename", seg_pattern,
            variant_playlist_pattern,
        ]
        return cmd

    def build_cmd(self):
        if self.enable_multi_variant.get():
            return self.build_cmd_multi()
        return self.build_cmd_single()

    def start(self):
        try:
            cmd = self.build_cmd()
        except Exception as e:
            messagebox.showerror("参数错误", str(e))
            return

        self.log.delete("1.0", "end")
        self.append_log("将执行命令：\n" + " ".join(self._quote(x) for x in cmd) + "\n\n")
        self.start_btn.config(state="disabled")
        self.stop_btn.config(state="normal")

        def run():
            try:
                # Windows 下隐藏弹窗（可选）
                startupinfo = None
                creationflags = 0
                if os.name == "nt":
                    startupinfo = subprocess.STARTUPINFO()
                    startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                    creationflags = subprocess.CREATE_NO_WINDOW

                # 关键：用二进制读取，避免 gbk 解码崩溃
                self.proc = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    startupinfo=startupinfo,
                    creationflags=creationflags,
                    bufsize=1
                )

                assert self.proc.stdout is not None
                for raw in iter(self.proc.stdout.readline, b""):
                    line = raw.decode("utf-8", errors="replace")
                    self.append_log(line)

                code = self.proc.wait()
                if code == 0:
                    if self.enable_multi_variant.get():
                        master = (self.master_name.get().strip() or "master.m3u8")
                        self.append_log(f"\n✅ 完成：已生成 {master} + 多个子清单与 ts 分片。\n")
                    else:
                        self.append_log("\n✅ 完成：已生成 index.m3u8 和 ts 分片。\n")
                else:
                    self.append_log(f"\n❌ 失败：ffmpeg 返回码 {code}\n")
            except Exception as ex:
                self.append_log(f"\n❌ 异常：{ex}\n")
            finally:
                self.proc = None
                self.start_btn.config(state="normal")
                self.stop_btn.config(state="disabled")

        threading.Thread(target=run, daemon=True).start()

    def stop(self):
        if self.proc and self.proc.poll() is None:
            try:
                self.proc.terminate()
                self.append_log("\n⚠️ 已请求停止（terminate）。\n")
            except Exception as e:
                self.append_log(f"\n⚠️ 停止失败：{e}\n")

    def _quote(self, s: str) -> str:
        # 仅用于日志展示
        if any(ch in s for ch in [" ", "(", ")", "&"]):
            return f"\"{s}\""
        return s


if __name__ == "__main__":
    App().mainloop()
