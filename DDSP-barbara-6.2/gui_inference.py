import os
import sys
import shutil
import subprocess
import threading
import re
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))


class EditableLabel(tk.Frame):
    def __init__(self, parent, text, variable, callback=None, **kwargs):
        super().__init__(parent, **kwargs)
        self.variable = variable
        self.callback = callback
        self.label = tk.Label(self, text=text, **kwargs)
        self.label.pack(side=tk.LEFT)
        
    def bind_on_double_click(self, widget):
        widget.bind("<Double-Button-1>", self._on_double_click)
        
    def _on_double_click(self, event):
        entry = tk.Entry(self, textvariable=self.variable, font=("Consolas", 10, "bold"),
                         width=8, justify=tk.CENTER)
        entry.pack(side=tk.LEFT, padx=5)
        entry.focus_set()
        entry.select_all()
        
        def on_validate(*args):
            value = self.variable.get()
            if self.callback:
                self.callback(value)
                
        def on_return(event):
            if self.callback:
                self.callback(self.variable.get())
            entry.destroy()
            
        def on_escape(event):
            entry.destroy()
            
        entry.bind("<Return>", on_return)
        entry.bind("<Escape>", on_escape)
        entry.bind("<FocusOut>", lambda e: entry.destroy())


class ToolTip:
    def __init__(self, widget, text):
        self.widget = widget
        self.text = text
        self.tooltip = None
        self.widget.bind("<Enter>", self.show_tooltip)
        self.widget.bind("<Leave>", self.hide_tooltip)

    def show_tooltip(self, event=None):
        x = self.widget.winfo_rootx() + 20
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 5
        self.tooltip = tk.Toplevel(self.widget)
        self.tooltip.wm_overrideredirect(True)
        self.tooltip.wm_geometry(f"+{x}+{y}")
        tk.Label(self.tooltip, text=self.text, justify=tk.LEFT,
                background="#2b2b2b", foreground="#ffffff",
                relief=tk.SOLID, borderwidth=1,
                font=("Microsoft YaHei", 9)).pack()

    def hide_tooltip(self, event=None):
        if self.tooltip:
            self.tooltip.destroy()
            self.tooltip = None


class DDSPGUIClient:
    def __init__(self, root):
        self.root = root
        self.root.title("DDSP-SVC AI翻唱工具")
        self.root.geometry("900x1000")
        self.root.resizable(True, True)
        
        self.script_dir = SCRIPT_DIR
        self.raw_dir = os.path.join(self.script_dir, "raw")
        self.results_dir = os.path.join(self.script_dir, "results")
        self.model_dir = os.path.join(self.script_dir, "exp", "reflow-test")
        self.python_exe = os.path.join(self.script_dir, "env", "python.exe")
        self.main_script = os.path.join(self.script_dir, "main_reflow.py")
        
        os.makedirs(self.raw_dir, exist_ok=True)
        os.makedirs(self.results_dir, exist_ok=True)
        
        self.params = {
            'model_path': tk.StringVar(value=""),
            'model_step': tk.StringVar(value=""),
            'infer_step': tk.DoubleVar(value=50.0),
            't_start': tk.DoubleVar(value=0.0),
            'method': tk.StringVar(value="euler"),
            'key': tk.DoubleVar(value=0.0),
            'v_shift': tk.DoubleVar(value=0.0),
            'spk_id': tk.StringVar(value="1"),
        }
        
        self.selected_file = None
        self.selected_model = None
        self.processing = False
        self.mp3_source = None
        
        self._setup_styles()
        self._create_widgets()
        self._refresh_model_list()
        self._update_start_button_state()
        
    def _setup_styles(self):
        self.style = ttk.Style()
        self.style.theme_use('clam')
        self.root.configure(bg="#ffffff")
        
    def _create_widgets(self):
        main_frame = tk.Frame(self.root, bg="#ffffff")
        main_frame.pack(fill=tk.BOTH, expand=True, padx=30, pady=20)
        
        tk.Label(main_frame, text="🎤 DDSP-SVC AI翻唱工具",
                font=("Microsoft YaHei", 22, "bold"),
                foreground="#00a8cc", bg="#ffffff").pack(pady=(0, 5))
        
        tk.Label(main_frame, text="基于整流流（Rectified Flow）的歌声转换系统",
                font=("Microsoft YaHei", 9),
                foreground="#888888", bg="#ffffff").pack(pady=(0, 15))
        
        self._create_file_section(main_frame)
        self._create_model_section(main_frame)
        self._create_model_params_section(main_frame)
        self._create_infer_params_section(main_frame)
        self._create_output_section(main_frame)
        self._create_start_button(main_frame)
        
    def _create_file_section(self, parent):
        card = self._create_card(parent)
        
        inner = tk.Frame(card, bg="#f8f8f8")
        inner.pack(fill=tk.X, padx=15, pady=12)
        
        tk.Label(inner, text="📁 音频文件选择",
                font=("Microsoft YaHei", 11, "bold"),
                fg="#333333", bg="#f8f8f8").pack(anchor=tk.W)
        
        tk.Label(inner, text="支持 WAV/MP3 格式，选中后自动复制到 raw 文件夹",
                font=("Microsoft YaHei", 8),
                fg="#888888", bg="#f8f8f8").pack(anchor=tk.W, pady=(0, 10))
        
        file_select_frame = tk.Frame(inner, bg="#f8f8f8")
        file_select_frame.pack(fill=tk.X)
        
        self.file_entry = tk.Entry(file_select_frame,
                                   font=("Consolas", 10),
                                   bg="#ffffff", fg="#333333",
                                   insertbackground="#00a8cc",
                                   relief=tk.SOLID, borderwidth=1,
                                   width=50)
        self.file_entry.pack(side=tk.LEFT, padx=(0, 10))
        
        browse_btn = tk.Button(file_select_frame, text="浏览...",
                              font=("Microsoft YaHei", 9),
                              bg="#00a8cc", fg="#ffffff",
                              activebackground="#008bb5",
                              activeforeground="#ffffff",
                              relief=tk.FLAT, padx=15, pady=5,
                              cursor="hand2", command=self.browse_file)
        browse_btn.pack(side=tk.LEFT)
        
        self.file_status = tk.Label(parent, text="",
                                    font=("Microsoft YaHei", 9),
                                    fg="#888888", bg="#ffffff")
        self.file_status.pack(pady=(5, 15))
        
    def _create_model_section(self, parent):
        card = self._create_card(parent)
        
        inner = tk.Frame(card, bg="#f8f8f8")
        inner.pack(fill=tk.X, padx=15, pady=12)
        
        tk.Label(inner, text="🤖 模型选择",
                font=("Microsoft YaHei", 11, "bold"),
                fg="#333333", bg="#f8f8f8").pack(anchor=tk.W)
        
        tk.Label(inner, text="从 exp/reflow-test 文件夹中选择模型文件",
                font=("Microsoft YaHei", 8),
                fg="#888888", bg="#f8f8f8").pack(anchor=tk.W, pady=(0, 10))
        
        model_frame = tk.Frame(inner, bg="#f8f8f8")
        model_frame.pack(fill=tk.X)
        
        tk.Label(model_frame, text="模型:",
                font=("Microsoft YaHei", 9),
                fg="#555555", bg="#f8f8f8", width=8, anchor=tk.W).pack(side=tk.LEFT)
        
        self.model_combo = ttk.Combobox(model_frame,
                                        textvariable=tk.StringVar(),
                                        values=[],
                                        state="readonly",
                                        width=40,
                                        font=("Consolas", 10))
        self.model_combo.pack(side=tk.LEFT, padx=(0, 10))
        self.model_combo.bind("<<ComboboxSelected>>", self._on_model_selected)
        
        refresh_btn = tk.Button(model_frame, text="🔄",
                              font=("Microsoft YaHei", 9),
                              bg="#6c757d", fg="#ffffff",
                              activebackground="#5a6268",
                              activeforeground="#ffffff",
                              relief=tk.FLAT, padx=10, pady=3,
                              cursor="hand2", command=self._refresh_model_list)
        refresh_btn.pack(side=tk.LEFT)
        
        self.model_status = tk.Label(parent, text="",
                                     font=("Microsoft YaHei", 9),
                                     fg="#888888", bg="#ffffff")
        self.model_status.pack(pady=(5, 15))
        
    def _refresh_model_list(self):
        model_files = []
        if os.path.exists(self.model_dir):
            for f in os.listdir(self.model_dir):
                if f.endswith('.pt') and f.startswith('model_'):
                    model_files.append(f)
        model_files.sort(reverse=True)
        
        self.model_combo['values'] = model_files
        if model_files:
            self.model_combo.current(0)
            self._on_model_selected(None)
        
    def _on_model_selected(self, event):
        selected = self.model_combo.get()
        if selected:
            self.selected_model = os.path.join(self.model_dir, selected)
            match = re.search(r'model_(\d+)', selected)
            if match:
                self.params['model_step'].set(match.group(1))
            self.model_status.config(text=f"✅ 已选择: {selected}", fg="#28a745")
        else:
            self.selected_model = None
            self.params['model_step'].set("")
            self.model_status.config(text="", fg="#888888")
        self._update_start_button_state()
        
    def _create_card(self, parent):
        card = tk.Frame(parent, bg="#f8f8f8",
                       relief=tk.RAISED, borderwidth=1)
        card.pack(fill=tk.X, pady=8)
        return card
        
    def _create_model_params_section(self, parent):
        card = self._create_card(parent)
        
        inner = tk.Frame(card, bg="#f8f8f8")
        inner.pack(fill=tk.X, padx=15, pady=12)
        
        tk.Label(inner, text="⚙️ 模型参数",
                font=("Microsoft YaHei", 11, "bold"),
                fg="#333333", bg="#f8f8f8").pack(anchor=tk.W)
        
        sliders_frame = tk.Frame(inner, bg="#f8f8f8")
        sliders_frame.pack(fill=tk.X, pady=5)
        
        self._create_slider_row(sliders_frame, "模型步数:",
                               self.params['model_step'],
                               0, 0, 0,
                               "从模型文件名自动提取，双击可编辑",
                               editable=False)
        
        spk_frame = tk.Frame(inner, bg="#f8f8f8")
        spk_frame.pack(fill=tk.X, pady=5)
        
        tk.Label(spk_frame, text="说话人ID:",
                font=("Microsoft YaHei", 9),
                fg="#555555", bg="#f8f8f8", width=12, anchor=tk.W).pack(side=tk.LEFT)
        
        spk_entry = tk.Entry(spk_frame, textvariable=self.params['spk_id'],
                            font=("Consolas", 10), width=10,
                            justify=tk.CENTER)
        spk_entry.pack(side=tk.LEFT, padx=10)
        spk_entry.bind('<KeyRelease>', lambda e: self._update_start_button_state())
        
    def _create_infer_params_section(self, parent):
        card = self._create_card(parent)
        
        inner = tk.Frame(card, bg="#f8f8f8")
        inner.pack(fill=tk.X, padx=15, pady=12)
        
        tk.Label(inner, text="🎛️ 推理参数",
                font=("Microsoft YaHei", 11, "bold"),
                fg="#333333", bg="#f8f8f8").pack(anchor=tk.W)
        
        sliders_frame = tk.Frame(inner, bg="#f8f8f8")
        sliders_frame.pack(fill=tk.X, pady=5)
        
        self._create_slider_row(sliders_frame, "推理步数:",
                               self.params['infer_step'],
                               10, 100, 5,
                               "扩散模型采样步数，越高质量越好但速度越慢")
        
        self._create_slider_row(sliders_frame, "t_start:",
                               self.params['t_start'],
                               0.0, 1.0, 0.1,
                               "0=纯扩散, 1=纯前级, 推荐0.0-0.3之间")
        
        self._create_slider_row(sliders_frame, "音高偏移:",
                               self.params['key'],
                               -12, 12, 1,
                               "半音为单位，0=保持原调，正值升调，负值降调")
        
        self._create_slider_row(sliders_frame, "音区偏移:",
                               self.params['v_shift'],
                               -6, 6, 1,
                               "用于保持共振峰的变调，±3内高保真")
        
        method_frame = tk.Frame(inner, bg="#f8f8f8")
        method_frame.pack(fill=tk.X, pady=(10, 0))
        
        tk.Label(method_frame, text="采样器:",
                font=("Microsoft YaHei", 9),
                fg="#555555", bg="#f8f8f8", width=12, anchor=tk.W).pack(side=tk.LEFT)
        
        method_combo = ttk.Combobox(method_frame,
                                   textvariable=self.params['method'],
                                   values=["euler", "rk4"],
                                   state="readonly",
                                   width=10,
                                   font=("Consolas", 10))
        method_combo.pack(side=tk.LEFT, padx=10)
        
        tk.Label(method_frame, text="  euler=快速  rk4=高质量",
                font=("Microsoft YaHei", 8),
                fg="#888888", bg="#f8f8f8").pack(side=tk.LEFT)
        
    def _create_slider_row(self, parent, label_text, variable, from_, to, step, desc="", editable=True):
        row = tk.Frame(parent, bg="#f8f8f8")
        row.pack(fill=tk.X, pady=5)
        
        label_left = tk.Label(row, text=label_text,
                             font=("Microsoft YaHei", 9),
                             fg="#555555", bg="#f8f8f8", width=12, anchor=tk.W)
        label_left.pack(side=tk.LEFT)
        
        scale_widget = None
        if from_ < to and to > 0:
            scale_widget = ttk.Scale(row, from_=from_, to=to, orient=tk.HORIZONTAL,
                                     length=280, variable=variable)
            scale_widget.pack(side=tk.LEFT, padx=8)
        
        if editable:
            entry_widget = tk.Entry(row, textvariable=variable,
                                   font=("Consolas", 11, "bold"),
                                   fg="#00a8cc", bg="#e8f4f8",
                                   relief=tk.SOLID, borderwidth=1,
                                   width=8, justify=tk.CENTER)
            entry_widget.pack(side=tk.LEFT, padx=5)
        else:
            value_label = tk.Label(row, textvariable=variable,
                                  font=("Consolas", 11, "bold"),
                                  fg="#00a8cc", bg="#e8f4f8",
                                  relief=tk.SOLID, borderwidth=1,
                                  width=8)
            value_label.pack(side=tk.LEFT, padx=5)
        
        if desc:
            ToolTip(label_left, desc)
            
    def _create_output_section(self, parent):
        card = self._create_card(parent)
        
        inner = tk.Frame(card, bg="#f8f8f8")
        inner.pack(fill=tk.X, padx=15, pady=12)
        
        tk.Label(inner, text="📊 推理进度",
                font=("Microsoft YaHei", 11, "bold"),
                fg="#333333", bg="#f8f8f8").pack(anchor=tk.W)
        
        self.progress_var = tk.DoubleVar()
        self.progress_bar = ttk.Progressbar(inner, variable=self.progress_var,
                                           maximum=100, length=700,
                                           mode='determinate')
        self.progress_bar.pack(pady=10)
        
        self.progress_label = tk.Label(inner, text="等待开始...",
                                       font=("Microsoft YaHei", 9),
                                       fg="#888888", bg="#f8f8f8")
        self.progress_label.pack()
        
        output_frame = tk.Frame(inner, bg="#2b2b2b",
                               relief=tk.SOLID, borderwidth=1)
        output_frame.pack(fill=tk.X, pady=(10, 0))
        
        self.output_text = tk.Text(output_frame, font=("Consolas", 8),
                                   height=4, bg="#2b2b2b", fg="#00ff00",
                                   insertbackground="#ffffff",
                                   relief=tk.FLAT, padx=5, pady=5)
        self.output_text.pack(fill=tk.X)
        self.output_text.config(state=tk.DISABLED)
        
    def _create_start_button(self, parent):
        btn_frame = tk.Frame(parent, bg="#ffffff")
        btn_frame.pack(pady=15)
        
        self.start_btn = tk.Button(btn_frame, text="🚀 开始推理",
                                  font=("Microsoft YaHei", 13, "bold"),
                                  bg="#6c757d", fg="#ffffff",
                                  activebackground="#5a6268",
                                  activeforeground="#ffffff",
                                  relief=tk.FLAT, padx=50, pady=12,
                                  cursor="no", command=self.start_inference)
        self.start_btn.pack()
        
        self.status_label = tk.Label(parent, text="请先选择音频文件和模型",
                                     font=("Microsoft YaHei", 9),
                                     fg="#888888", bg="#ffffff")
        self.status_label.pack(pady=(5, 0))
        
    def _update_start_button_state(self):
        if not hasattr(self, 'start_btn') or not hasattr(self, 'status_label'):
            return
            
        can_start = True
        reasons = []
        
        if not self.selected_file or not os.path.exists(self.selected_file):
            can_start = False
            reasons.append("请选择音频文件")
        elif not self.selected_model or not os.path.exists(self.selected_model):
            can_start = False
            reasons.append("请选择模型文件")
            
        if can_start:
            self.start_btn.config(state=tk.NORMAL, bg="#00a8cc", fg="#ffffff",
                                activebackground="#008bb5", activeforeground="#ffffff",
                                cursor="hand2")
            self.status_label.config(text="就绪，点击开始推理", fg="#28a745")
        else:
            self.start_btn.config(state=tk.DISABLED, bg="#6c757d", fg="#ffffff",
                                activebackground="#5a6268", activeforeground="#ffffff",
                                cursor="no")
            self.status_label.config(text=" | ".join(reasons), fg="#dc3545")
        
    def browse_file(self):
        filetypes = [
            ("音频文件", "*.wav *.mp3"),
            ("WAV文件", "*.wav"),
            ("MP3文件", "*.mp3"),
            ("所有文件", "*.*")
        ]
        
        filename = filedialog.askopenfilename(
            title="选择音频文件",
            filetypes=filetypes,
            initialdir=os.path.expanduser("~")
        )
        
        if filename:
            self.mp3_source = filename if filename.lower().endswith('.mp3') else None
            self.selected_file = filename
            self.file_entry.delete(0, tk.END)
            self.file_entry.insert(0, filename)
            
            basename = os.path.splitext(os.path.basename(filename))[0]
            ext = os.path.splitext(filename)[1].lower()
            
            try:
                if ext == '.mp3':
                    target_name = f"{basename}.wav"
                    target_path = os.path.join(self.raw_dir, target_name)
                    self._convert_and_copy(filename, target_path)
                else:
                    target_name = f"{basename}.wav"
                    target_path = os.path.join(self.raw_dir, target_name)
                    shutil.copy2(filename, target_path)
                    
                self.file_status.config(
                    text=f"✅ 已复制到: raw/{target_name}",
                    fg="#28a745"
                )
                self.selected_file = target_path
                
            except Exception as e:
                messagebox.showerror("错误", f"文件复制失败:\n{str(e)}")
                self.file_status.config(text="❌ 文件复制失败", fg="#dc3545")
                self.selected_file = None
                
        self._update_start_button_state()
                
    def _convert_and_copy(self, mp3_path, wav_path):
        try:
            import librosa
            import soundfile as sf
            
            y, sr = librosa.load(mp3_path, sr=44100, mono=False)
            if y.ndim > 1:
                y = y.T
            else:
                y = librosa.to_mono(y)
            
            sf.write(wav_path, y, sr)
            
        except ImportError:
            try:
                temp_wav = os.path.join(self.raw_dir, "_temp_convert.wav")
                result = subprocess.run([
                    'ffmpeg', '-i', mp3_path, '-ar', '44100',
                    '-ac', '1', '-y', temp_wav
                ], capture_output=True, text=True)
                
                if result.returncode != 0:
                    raise Exception(f"ffmpeg错误: {result.stderr}")
                    
                basename = os.path.splitext(os.path.basename(wav_path))[0]
                final_path = os.path.join(self.raw_dir, f"{basename}.wav")
                if os.path.exists(final_path):
                    os.remove(final_path)
                os.rename(temp_wav, final_path)
                
            except FileNotFoundError:
                messagebox.showerror("错误",
                    "MP3转换需要 librosa 或 ffmpeg\n请将音频转换为WAV格式后重试")
                raise
                
    def start_inference(self):
        if self.processing:
            messagebox.showwarning("警告", "推理正在进行中，请稍候...")
            return
            
        if not self.selected_file or not os.path.exists(self.selected_file):
            messagebox.showwarning("警告", "请先选择音频文件")
            return
            
        if not self.selected_model or not os.path.exists(self.selected_model):
            messagebox.showwarning("警告", "请先选择模型文件")
            return
            
        raw_basename = os.path.basename(self.selected_file)
        model_basename = os.path.basename(self.selected_model)
        
        method = self.params['method'].get()
        spk_id = self.params['spk_id'].get()
        wav_name = os.path.splitext(raw_basename)[0]
        model_step = self.params['model_step'].get()
        
        infer_step_val = int(self.params['infer_step'].get())
        t_start_val = self.params['t_start'].get()
        key_val = int(self.params['key'].get())
        v_shift_val = int(self.params['v_shift'].get())
        
        output_filename = f"{wav_name}_{model_step}_{infer_step_val}_{t_start_val}_{method}_rmvpe_{key_val}key_v={v_shift_val}.wav"
        output_path = os.path.join(self.results_dir, output_filename)
        
        cmd = [
            self.python_exe,
            self.main_script,
            '-i', self.selected_file,
            '-m', self.selected_model,
            '-o', output_path,
            '-k', str(key_val),
            '-id', spk_id,
            '-method', method,
            '-step', str(infer_step_val),
            '-pe', 'rmvpe',
            '-ts', str(t_start_val),
            '-v', str(v_shift_val)
        ]
        
        self.processing = True
        self.start_btn.config(state=tk.DISABLED, bg="#6c757d", fg="#ffffff",
                            cursor="no")
        self.status_label.config(text="推理中...", fg="#ff9800")
        self.progress_var.set(0)
        self.progress_label.config(text="正在初始化模型...")
        self._clear_output()
        self._append_output("命令: " + " ".join(cmd) + "\n\n")
        
        thread = threading.Thread(target=self._run_inference, args=(cmd,))
        thread.daemon = True
        thread.start()
        
    def _run_inference(self, cmd):
        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            universal_newlines=True,
            cwd=self.script_dir
        )
        
        for line in process.stdout:
            self._append_output(line)
            if "sample time step" in line or "%" in line:
                self._update_progress(line)
                
        process.wait()
        self.root.after(0, self._on_inference_complete, process.returncode)
        
    def _update_progress(self, line):
        if "%" in line:
            match = re.search(r'(\d+)%', line)
            if match:
                progress = int(match.group(1))
                self.root.after(0, lambda p=progress: self.progress_var.set(p))
                self.root.after(0, lambda p=progress: self.progress_label.config(
                    text=f"推理进度: {p}%"
                ))
                
    def _on_inference_complete(self, returncode):
        self.processing = False
        self.start_btn.config(state=tk.NORMAL, bg="#00a8cc", fg="#ffffff",
                            activebackground="#008bb5", activeforeground="#ffffff",
                            cursor="hand2")
        
        if self.mp3_source and os.path.exists(self.selected_file):
            try:
                os.remove(self.selected_file)
                self._append_output(f"\n🗑️ 已删除临时文件: {os.path.basename(self.selected_file)}\n")
            except:
                pass
                
        if returncode == 0:
            self.status_label.config(text="✅ 推理完成!", fg="#28a745")
            self.progress_var.set(100)
            self.progress_label.config(text="处理完毕，输出至 results 文件夹")
            self._append_output("\n" + "="*50 + "\n")
            self._append_output("✅ 推理完成!\n")
            self._append_output("="*50 + "\n")
        else:
            self.status_label.config(text="❌ 推理失败", fg="#dc3545")
            self.progress_label.config(text="发生错误，请查看上方日志")
            self._append_output("\n" + "="*50 + "\n")
            self._append_output("❌ 推理失败 (错误码: " + str(returncode) + ")\n")
            self._append_output("="*50 + "\n")
            
        self._update_start_button_state()
            
    def _clear_output(self):
        self.output_text.config(state=tk.NORMAL)
        self.output_text.delete(1.0, tk.END)
        self.output_text.config(state=tk.DISABLED)
        
    def _append_output(self, text):
        def append():
            self.output_text.config(state=tk.NORMAL)
            self.output_text.insert(tk.END, text)
            self.output_text.see(tk.END)
            self.output_text.config(state=tk.DISABLED)
        self.root.after(0, append)


def main():
    root = tk.Tk()
    app = DDSPGUIClient(root)
    app.root.mainloop()


if __name__ == "__main__":
    main()
