# 晨曦的秘密基地

本地无障碍密码本，支持主密码保护、加密存储、搜索、平台密码、证件信息保存。

包含三个版本：
- **Electron 版** (`password-book-electron/`) — 桌面应用，推荐使用
- **Python 版** (`password-book/`) — 命令行启动的桌面程序
- **HTML 版** (`password-book/password-book.html`) — 浏览器直接打开

## 功能

- 主密码保护 + AES-256-GCM 加密存储
- 保存平台密码（账号、密码、网址）
- 保存证件信息（证件号码、到期日期）
- 搜索 + 类别筛选
- 一键复制账号、密码、证件号
- 导出/导入加密备份
- 5 分钟无操作自动锁定
- 键盘快捷键操作
- 语音播报（保存成功、复制成功）
- 密码随机生成器

## Electron 版（推荐）

```bash
cd password-book-electron
npm install
npm start
```

打包成可执行文件：

```bash
npm run build-win    # Windows
npm run build-mac    # macOS
npm run build-linux  # Linux
```

## Python 版

```bash
pip install cryptography
python3 password_book.py
```

## HTML 版

直接用浏览器打开 `password-book/password-book.html` 即可使用。
