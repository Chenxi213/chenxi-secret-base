#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
本地密码本 - 桌面版
支持主密码保护、加密保存、搜索、平台密码、证件信息、语音播报、自动锁定。
适用于 Windows / macOS / Linux。

无障碍特性：
- 清晰的中文标签与按钮文字
- 支持键盘快捷键（Ctrl+N 新增、Ctrl+F 搜索、Ctrl+L 锁定、Ctrl+Q 退出）
- 选中记录后自动朗读基本信息
- 操作结果语音播报（调用系统语音合成）
- 敏感信息默认隐藏，可点击显示

使用方式：
    python3 password_book.py
"""

import os
import sys
import json
import base64
import time
import platform
import subprocess
import threading
from datetime import datetime

from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import hashes
from cryptography.fernet import Fernet, InvalidToken

import tkinter as tk
from tkinter import ttk, messagebox, filedialog

# ---------------------------------------------------------------------------
# 常量
# ---------------------------------------------------------------------------
DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vault.dat")
BACKUP_EXT = ".vaultbak"
LOCK_TIMEOUT_MS = 5 * 60 * 1000  # 5 分钟自动锁定

# ---------------------------------------------------------------------------
# 加密工具
# ---------------------------------------------------------------------------

def derive_key(password: str, salt: bytes) -> bytes:
    """使用 PBKDF2 派生 Fernet 密钥。"""
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=600000,
    )
    return base64.urlsafe_b64encode(kdf.derive(password.encode("utf-8")))


def encrypt_vault(vault: list, key: bytes) -> bytes:
    """加密整个密码本。"""
    f = Fernet(key)
    plain = json.dumps(vault, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return f.encrypt(plain)


def decrypt_vault(cipher: bytes, password: str, salt: bytes) -> list:
    """解密整个密码本。失败时抛出 InvalidToken。"""
    key = derive_key(password, salt)
    f = Fernet(key)
    plain = f.decrypt(cipher)
    return json.loads(plain.decode("utf-8"))


# ---------------------------------------------------------------------------
# 语音播报（尽量使用系统自带语音合成，不依赖额外 Python 包）
# ---------------------------------------------------------------------------

_speech_lock = threading.Lock()


def speak(text: str):
    """在后台线程语音播报文本。"""
    def _run():
        with _speech_lock:
            system = platform.system()
            try:
                if system == "Darwin":
                    subprocess.run(["say", text], check=False, timeout=8, capture_output=True)
                elif system == "Linux":
                    try:
                        subprocess.run(["spd-say", text], check=False, timeout=8, capture_output=True)
                    except FileNotFoundError:
                        subprocess.run(["espeak", "-v", "zh", text], check=False, timeout=8, capture_output=True)
                elif system == "Windows":
                    # 使用 PowerShell 调用 SAPI
                    ps = (
                        'Add-Type -AssemblyName System.Speech; '
                        f'$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer; '
                        f'$synth.Speak("{text}");'
                    )
                    subprocess.run(
                        ["powershell", "-Command", ps],
                        check=False, timeout=8, capture_output=True
                    )
            except Exception:
                pass

    t = threading.Thread(target=_run, daemon=True)
    t.start()


# ---------------------------------------------------------------------------
# 主应用类
# ---------------------------------------------------------------------------

class PasswordBookApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("本地密码本")
        self.root.geometry("960x720")
        self.root.minsize(800, 600)

        # 数据
        self.vault: list = []          # 记录列表
        self.crypto_key: bytes = None  # 当前派生的 Fernet 密钥
        self.salt: bytes = None
        self.master_password: str = None
        self.speech_enabled: bool = True
        self.show_sensitive: bool = False
        self.selected_index: int = -1

        # 自动锁定
        self._lock_timer_id = None
        self._bind_activity()

        # 样式
        self._setup_styles()

        # 检查首次使用
        self._check_first_run()

    # ------------------------------------------------------------------
    # 样式
    # ------------------------------------------------------------------
    def _setup_styles(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TFrame", background="#f5f6f8")
        style.configure("TLabel", background="#f5f6f8", font=("Microsoft YaHei", 11))
        style.configure("TButton", font=("Microsoft YaHei", 11), padding=6)
        style.configure("Header.TLabel", font=("Microsoft YaHei", 14, "bold"), foreground="#1a1a2e")
        style.configure("Status.TLabel", font=("Microsoft YaHei", 10), foreground="#555")
        style.configure("Record.TFrame", background="#ffffff", relief="solid", borderwidth=1)
        style.configure("Hidden.TLabel", font=("Microsoft YaHei", 11), foreground="#888")
        style.map("TButton", background=[("active", "#e0e0e0")])

    # ------------------------------------------------------------------
    # 活动检测（自动锁定）
    # ------------------------------------------------------------------
    def _bind_activity(self):
        for ev in ("<KeyPress>", "<ButtonPress>", "<Motion>"):
            self.root.bind(ev, self._on_activity)
        self._reset_lock_timer()

    def _on_activity(self, event=None):
        self._reset_lock_timer()

    def _reset_lock_timer(self):
        if self._lock_timer_id is not None:
            self.root.after_cancel(self._lock_timer_id)
        self._lock_timer_id = self.root.after(LOCK_TIMEOUT_MS, self._auto_lock)

    def _auto_lock(self):
        if self.master_password is not None:
            self._lock()

    # ------------------------------------------------------------------
    # 首次运行检查
    # ------------------------------------------------------------------
    def _check_first_run(self):
        if os.path.exists(DATA_FILE):
            self._show_unlock()
        else:
            self._show_setup()

    # ------------------------------------------------------------------
    # 设置主密码（首次）
    # ------------------------------------------------------------------
    def _show_setup(self):
        self._clear_window()
        self.root.title("本地密码本 - 设置主密码")

        frame = ttk.Frame(self.root, padding=40)
        frame.place(relx=0.5, rely=0.5, anchor="center")

        ttk.Label(frame, text="欢迎使用本地密码本", style="Header.TLabel").pack(pady=(0, 8))
        ttk.Label(frame, text="请设置一个主密码，用于保护您的所有记录。").pack()
        ttk.Label(frame, text="主密码不会被保存，忘记后无法恢复数据。").pack(pady=(0, 20))

        ttk.Label(frame, text="输入主密码：").pack(anchor="w")
        pwd1 = ttk.Entry(frame, show="*", width=36, font=("Microsoft YaHei", 12))
        pwd1.pack(pady=(0, 12), fill="x")
        pwd1.focus()

        ttk.Label(frame, text="再次确认主密码：").pack(anchor="w")
        pwd2 = ttk.Entry(frame, show="*", width=36, font=("Microsoft YaHei", 12))
        pwd2.pack(pady=(0, 20), fill="x")

        def do_setup():
            p1 = pwd1.get().strip()
            p2 = pwd2.get().strip()
            if not p1:
                messagebox.showwarning("提示", "主密码不能为空")
                pwd1.focus()
                return
            if p1 != p2:
                messagebox.showwarning("提示", "两次输入的密码不一致")
                pwd2.focus()
                return
            if len(p1) < 6:
                messagebox.showwarning("提示", "主密码长度建议不少于 6 位")
                pwd1.focus()
                return

            self.salt = os.urandom(16)
            self.crypto_key = derive_key(p1, self.salt)
            self.master_password = p1
            self.vault = []
            self._save()
            self._show_main()
            self._speak_and_status("主密码设置成功")

        btn = ttk.Button(frame, text="开始使用", command=do_setup)
        btn.pack(pady=(8, 0))
        self.root.bind("<Return>", lambda e: do_setup())

    # ------------------------------------------------------------------
    # 解锁界面
    # ------------------------------------------------------------------
    def _show_unlock(self):
        self._clear_window()
        self.root.title("本地密码本 - 解锁")

        frame = ttk.Frame(self.root, padding=40)
        frame.place(relx=0.5, rely=0.5, anchor="center")

        ttk.Label(frame, text="密码本已锁定", style="Header.TLabel").pack(pady=(0, 8))
        ttk.Label(frame, text="请输入主密码解锁。").pack(pady=(0, 20))

        ttk.Label(frame, text="主密码：").pack(anchor="w")
        pwd = ttk.Entry(frame, show="*", width=36, font=("Microsoft YaHei", 12))
        pwd.pack(pady=(0, 20), fill="x")
        pwd.focus()

        def do_unlock():
            password = pwd.get()
            try:
                with open(DATA_FILE, "rb") as f:
                    payload = json.loads(f.read().decode("utf-8"))
                salt = base64.b64decode(payload["salt"])
                cipher = base64.b64decode(payload["data"])
                self.vault = decrypt_vault(cipher, password, salt)
                self.salt = salt
                self.crypto_key = derive_key(password, salt)
                self.master_password = password
                self._show_main()
                self._speak_and_status("解锁成功")
            except (InvalidToken, Exception):
                messagebox.showerror("错误", "主密码不正确，无法解锁")
                pwd.delete(0, "end")
                pwd.focus()

        btn = ttk.Button(frame, text="解锁", command=do_unlock)
        btn.pack(pady=(8, 0))
        self.root.bind("<Return>", lambda e: do_unlock())

    # ------------------------------------------------------------------
    # 主界面
    # ------------------------------------------------------------------
    def _show_main(self):
        self._clear_window()
        self.root.title("本地密码本")

        # 顶部工具栏
        toolbar = ttk.Frame(self.root, padding="12 8")
        toolbar.pack(fill="x")

        ttk.Label(toolbar, text="搜索：").pack(side="left")
        self.search_var = tk.StringVar()
        search_entry = ttk.Entry(toolbar, textvariable=self.search_var, width=24, font=("Microsoft YaHei", 11))
        search_entry.pack(side="left", padx=(4, 8))
        search_entry.bind("<Return>", lambda e: self._do_search())

        ttk.Label(toolbar, text="类别：").pack(side="left")
        self.category_var = tk.StringVar(value="全部")
        cat_combo = ttk.Combobox(toolbar, textvariable=self.category_var, values=["全部", "平台密码", "证件信息"], width=12, state="readonly")
        cat_combo.pack(side="left", padx=(4, 12))
        cat_combo.bind("<<ComboboxSelected>>", lambda e: self._do_search())

        ttk.Button(toolbar, text="新增 (Ctrl+N)", command=self._open_add_dialog).pack(side="left", padx=2)
        ttk.Button(toolbar, text="导出备份", command=self._export_backup).pack(side="left", padx=2)
        ttk.Button(toolbar, text="导入备份", command=self._import_backup).pack(side="left", padx=2)
        ttk.Button(toolbar, text="锁定 (Ctrl+L)", command=self._lock).pack(side="left", padx=2)

        # 快捷键
        self.root.bind("<Control-n>", lambda e: self._open_add_dialog())
        self.root.bind("<Control-l>", lambda e: self._lock())
        self.root.bind("<Control-f>", lambda e: search_entry.focus())
        self.root.bind("<Control-q>", lambda e: self.root.destroy())

        # 主体：左右分栏
        paned = ttk.PanedWindow(self.root, orient="horizontal")
        paned.pack(fill="both", expand=True, padx=12, pady=(0, 8))

        # 左侧列表
        left_frame = ttk.Frame(paned, padding=4)
        paned.add(left_frame, weight=1)

        ttk.Label(left_frame, text="记录列表", style="Header.TLabel").pack(anchor="w", pady=(0, 4))
        list_container = ttk.Frame(left_frame)
        list_container.pack(fill="both", expand=True)

        self.record_listbox = tk.Listbox(
            list_container,
            font=("Microsoft YaHei", 12),
            selectmode="single",
            activestyle="none",
            highlightthickness=0,
            borderwidth=1,
            relief="solid",
        )
        scrollbar = ttk.Scrollbar(list_container, orient="vertical", command=self.record_listbox.yview)
        self.record_listbox.configure(yscrollcommand=scrollbar.set)
        self.record_listbox.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        self.record_listbox.bind("<<ListboxSelect>>", self._on_list_select)

        # 右侧详情
        right_frame = ttk.Frame(paned, padding=8)
        paned.add(right_frame, weight=2)

        ttk.Label(right_frame, text="记录详情", style="Header.TLabel").pack(anchor="w", pady=(0, 8))

        self.detail_frame = ttk.Frame(right_frame)
        self.detail_frame.pack(fill="both", expand=True)

        # 默认提示
        self.detail_empty_label = ttk.Label(self.detail_frame, text="请从左侧选择一条记录查看详情")
        self.detail_empty_label.pack(expand=True)

        # 底部状态栏
        self.status_var = tk.StringVar(value="就绪")
        status_bar = ttk.Label(self.root, textvariable=self.status_var, style="Status.TLabel", padding=(12, 6))
        status_bar.pack(fill="x", side="bottom")

        self._refresh_list()
        self._speak_and_status(f"主界面已打开，共有 {len(self.vault)} 条记录")

    # ------------------------------------------------------------------
    # 列表与详情
    # ------------------------------------------------------------------
    def _refresh_list(self, records=None):
        self.record_listbox.delete(0, "end")
        self.displayed_records = records if records is not None else self.vault[:]
        for rec in self.displayed_records:
            icon = "【平台】" if rec.get("type") == "platform" else "【证件】"
            self.record_listbox.insert("end", f"{icon} {rec.get('name', '未命名')}")

    def _do_search(self):
        query = self.search_var.get().strip().lower()
        cat = self.category_var.get()
        results = []
        for rec in self.vault:
            if cat == "平台密码" and rec.get("type") != "platform":
                continue
            if cat == "证件信息" and rec.get("type") != "document":
                continue
            if query:
                text = " ".join(str(v) for v in rec.values()).lower()
                if query not in text:
                    continue
            results.append(rec)
        self._refresh_list(results)
        self._speak_and_status(f"搜索完成，找到 {len(results)} 条记录")

    def _on_list_select(self, event=None):
        sel = self.record_listbox.curselection()
        if not sel:
            return
        idx = sel[0]
        self.selected_index = idx
        rec = self.displayed_records[idx]
        self._render_detail(rec)
        self._speak_and_status(f"选中：{rec.get('name', '未命名')}")

    def _render_detail(self, rec: dict):
        for w in self.detail_frame.winfo_children():
            w.destroy()

        container = ttk.Frame(self.detail_frame, padding=8)
        container.pack(fill="both", expand=True)

        row = 0
        def add_row(label, value, hidden=False, copy_field=None):
            nonlocal row
            ttk.Label(container, text=f"{label}：", font=("Microsoft YaHei", 11, "bold")).grid(row=row, column=0, sticky="nw", pady=4, padx=(0, 8))

            display_val = value if not hidden or self.show_sensitive else "****"
            val_label = ttk.Label(container, text=display_val, font=("Microsoft YaHei", 11))
            val_label.grid(row=row, column=1, sticky="nw", pady=4)

            if copy_field and value:
                def _copy(v=value):
                    self._copy_to_clipboard(v)
                ttk.Button(container, text="复制", command=_copy).grid(row=row, column=2, padx=(8, 0), pady=4)
            row += 1

        rec_type = rec.get("type", "platform")
        type_name = "平台密码" if rec_type == "platform" else "证件信息"
        add_row("类型", type_name)
        add_row("名称", rec.get("name", ""))

        if rec_type == "platform":
            add_row("账号", rec.get("account", ""), copy_field=True)
            add_row("密码", rec.get("password", ""), hidden=True, copy_field=True)
            add_row("网址", rec.get("url", ""), copy_field=True)
        else:
            add_row("证件号码", rec.get("docNumber", ""), hidden=True, copy_field=True)
            add_row("到期日期", rec.get("expiry", ""))

        add_row("备注", rec.get("note", ""))

        # 创建日期
        created = rec.get("created", "")
        if created:
            add_row("创建时间", created)

        # 操作按钮区
        btn_frame = ttk.Frame(container)
        btn_frame.grid(row=row, column=0, columnspan=3, sticky="w", pady=(12, 0))

        def toggle_sensitive():
            self.show_sensitive = not self.show_sensitive
            self._render_detail(rec)
            self._speak_and_status("已显示敏感信息" if self.show_sensitive else "已隐藏敏感信息")

        ttk.Button(btn_frame, text="显示 / 隐藏 敏感信息", command=toggle_sensitive).pack(side="left", padx=2)
        ttk.Button(btn_frame, text="编辑", command=lambda: self._open_edit_dialog(rec)).pack(side="left", padx=2)
        ttk.Button(btn_frame, text="删除", command=lambda: self._delete_record(rec)).pack(side="left", padx=2)

    # ------------------------------------------------------------------
    # 新增 / 编辑对话框
    # ------------------------------------------------------------------
    def _open_add_dialog(self):
        self._edit_dialog(None)

    def _open_edit_dialog(self, rec: dict):
        self._edit_dialog(rec)

    def _edit_dialog(self, rec: dict):
        is_new = rec is None
        top = tk.Toplevel(self.root)
        top.title("新增记录" if is_new else "编辑记录")
        top.geometry("520x520")
        top.transient(self.root)
        top.grab_set()

        frame = ttk.Frame(top, padding=20)
        frame.pack(fill="both", expand=True)

        ttk.Label(frame, text="记录类型：").grid(row=0, column=0, sticky="w", pady=4)
        type_var = tk.StringVar(value=("platform" if is_new or rec.get("type") == "platform" else "document"))
        type_combo = ttk.Combobox(frame, textvariable=type_var, values=["platform", "document"], state="readonly", width=20)
        type_combo.grid(row=0, column=1, sticky="w", pady=4, padx=(4, 0))
        ttk.Label(frame, text="（platform=平台密码，document=证件信息）", foreground="#888").grid(row=0, column=2, sticky="w")

        ttk.Label(frame, text="名称：").grid(row=1, column=0, sticky="w", pady=4)
        name_var = tk.StringVar(value=rec.get("name", "") if rec else "")
        ttk.Entry(frame, textvariable=name_var, width=36).grid(row=1, column=1, columnspan=2, sticky="w", pady=4, padx=(4, 0))

        ttk.Label(frame, text="账号：").grid(row=2, column=0, sticky="w", pady=4)
        account_var = tk.StringVar(value=rec.get("account", "") if rec else "")
        ttk.Entry(frame, textvariable=account_var, width=36).grid(row=2, column=1, columnspan=2, sticky="w", pady=4, padx=(4, 0))

        ttk.Label(frame, text="密码：").grid(row=3, column=0, sticky="w", pady=4)
        password_var = tk.StringVar(value=rec.get("password", "") if rec else "")
        pwd_entry = ttk.Entry(frame, textvariable=password_var, width=36)
        pwd_entry.grid(row=3, column=1, sticky="w", pady=4, padx=(4, 0))
        ttk.Button(frame, text="随机生成", command=lambda: password_var.set(self._gen_password())).grid(row=3, column=2, sticky="w")

        ttk.Label(frame, text="网址：").grid(row=4, column=0, sticky="w", pady=4)
        url_var = tk.StringVar(value=rec.get("url", "") if rec else "")
        ttk.Entry(frame, textvariable=url_var, width=36).grid(row=4, column=1, columnspan=2, sticky="w", pady=4, padx=(4, 0))

        ttk.Label(frame, text="证件号码：").grid(row=5, column=0, sticky="w", pady=4)
        doc_var = tk.StringVar(value=rec.get("docNumber", "") if rec else "")
        ttk.Entry(frame, textvariable=doc_var, width=36).grid(row=5, column=1, columnspan=2, sticky="w", pady=4, padx=(4, 0))

        ttk.Label(frame, text="到期日期：").grid(row=6, column=0, sticky="w", pady=4)
        expiry_var = tk.StringVar(value=rec.get("expiry", "") if rec else "")
        ttk.Entry(frame, textvariable=expiry_var, width=36).grid(row=6, column=1, columnspan=2, sticky="w", pady=4, padx=(4, 0))

        ttk.Label(frame, text="备注：").grid(row=7, column=0, sticky="nw", pady=4)
        note_text = tk.Text(frame, width=36, height=4, font=("Microsoft YaHei", 11), relief="solid", borderwidth=1)
        note_text.grid(row=7, column=1, columnspan=2, sticky="w", pady=4, padx=(4, 0))
        if rec and rec.get("note"):
            note_text.insert("1.0", rec["note"])

        def save():
            name = name_var.get().strip()
            if not name:
                messagebox.showwarning("提示", "名称不能为空", parent=top)
                return
            record = {
                "type": type_var.get(),
                "name": name,
                "account": account_var.get().strip(),
                "password": password_var.get(),
                "url": url_var.get().strip(),
                "docNumber": doc_var.get().strip(),
                "expiry": expiry_var.get().strip(),
                "note": note_text.get("1.0", "end").strip(),
                "created": rec.get("created", datetime.now().strftime("%Y-%m-%d %H:%M")) if rec else datetime.now().strftime("%Y-%m-%d %H:%M"),
            }
            if is_new:
                self.vault.append(record)
                self._speak_and_status(f"已新增记录：{name}")
            else:
                idx = self.vault.index(rec)
                self.vault[idx] = record
                self._speak_and_status(f"已更新记录：{name}")
            self._save()
            self._refresh_list()
            top.destroy()

        btn_frame = ttk.Frame(frame)
        btn_frame.grid(row=8, column=0, columnspan=3, pady=(16, 0))
        ttk.Button(btn_frame, text="保存", command=save).pack(side="left", padx=4)
        ttk.Button(btn_frame, text="取消", command=top.destroy).pack(side="left", padx=4)

        top.bind("<Return>", lambda e: save())
        top.bind("<Escape>", lambda e: top.destroy())

    def _gen_password(self, length=16):
        import secrets, string
        alphabet = string.ascii_letters + string.digits + "!@#$%^&*"
        return "".join(secrets.choice(alphabet) for _ in range(length))

    def _delete_record(self, rec: dict):
        if messagebox.askyesno("确认删除", f"确定要删除记录「{rec.get('name')}」吗？"):
            self.vault.remove(rec)
            self._save()
            self._refresh_list()
            for w in self.detail_frame.winfo_children():
                w.destroy()
            self.detail_empty_label = ttk.Label(self.detail_frame, text="请从左侧选择一条记录查看详情")
            self.detail_empty_label.pack(expand=True)
            self._speak_and_status("记录已删除")

    # ------------------------------------------------------------------
    # 导入 / 导出
    # ------------------------------------------------------------------
    def _export_backup(self):
        path = filedialog.asksaveasfilename(
            defaultextension=BACKUP_EXT,
            filetypes=[("密码本备份", f"*{BACKUP_EXT}"), ("所有文件", "*.*")],
            title="导出加密备份",
        )
        if not path:
            return
        try:
            with open(DATA_FILE, "rb") as src:
                data = src.read()
            with open(path, "wb") as dst:
                dst.write(data)
            self._speak_and_status(f"备份已导出到：{os.path.basename(path)}")
        except Exception as e:
            messagebox.showerror("导出失败", str(e))

    def _import_backup(self):
        path = filedialog.askopenfilename(
            filetypes=[("密码本备份", f"*{BACKUP_EXT}"), ("所有文件", "*.*")],
            title="导入加密备份",
        )
        if not path:
            return
        if not messagebox.askyesno("确认导入", "导入备份将覆盖当前密码本，是否继续？"):
            return
        try:
            with open(path, "rb") as src:
                data = src.read()
            payload = json.loads(data.decode("utf-8"))
            salt = base64.b64decode(payload["salt"])
            cipher = base64.b64decode(payload["data"])
            # 尝试用当前主密码解密验证
            vault = decrypt_vault(cipher, self.master_password, salt)
            # 验证通过后写入本地
            with open(DATA_FILE, "wb") as dst:
                dst.write(data)
            self.vault = vault
            self.salt = salt
            self._refresh_list()
            self._speak_and_status("备份导入成功")
        except InvalidToken:
            messagebox.showerror("导入失败", "备份文件的主密码与当前主密码不一致")
        except Exception as e:
            messagebox.showerror("导入失败", str(e))

    # ------------------------------------------------------------------
    # 保存与锁定
    # ------------------------------------------------------------------
    def _save(self):
        cipher = encrypt_vault(self.vault, self.crypto_key)
        payload = {
            "salt": base64.b64encode(self.salt).decode("ascii"),
            "data": base64.b64encode(cipher).decode("ascii"),
        }
        with open(DATA_FILE, "wb") as f:
            f.write(json.dumps(payload).encode("utf-8"))

    def _lock(self):
        self.master_password = None
        self.crypto_key = None
        self.vault = []
        self.selected_index = -1
        self._speak_and_status("已锁定")
        self._show_unlock()

    # ------------------------------------------------------------------
    # 辅助
    # ------------------------------------------------------------------
    def _copy_to_clipboard(self, text: str):
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self._speak_and_status("已复制到剪贴板")

    def _speak_and_status(self, text: str):
        if hasattr(self, "status_var"):
            self.status_var.set(text)
        if self.speech_enabled:
            speak(text)

    def _clear_window(self):
        for w in self.root.winfo_children():
            w.destroy()


# ---------------------------------------------------------------------------
# 启动
# ---------------------------------------------------------------------------

def main():
    root = tk.Tk()
    app = PasswordBookApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
