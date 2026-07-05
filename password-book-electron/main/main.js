const {
  app, BrowserWindow, ipcMain, dialog, clipboard
} = require('electron');
const path = require('path');
const crypto = require('crypto');
const fs = require('fs');

// 数据文件路径
const VAULT_PATH = path.join(app.getPath('userData'), 'vault.dat');
const LOCK_TIMEOUT = 5 * 60 * 1000; // 5 分钟自动锁定

// 加密工具
function deriveKey(password, salt) {
  return crypto.pbkdf2Sync(password, salt, 600000, 32, 'sha256');
}

function encryptVault(data, key) {
  const iv = crypto.randomBytes(16);
  const cipher = crypto.createCipheriv('aes-256-gcm', key, iv);
  let encrypted = cipher.update(JSON.stringify(data), 'utf8');
  encrypted = Buffer.concat([encrypted, cipher.final()]);
  const tag = cipher.getAuthTag();
  return { iv: iv.toString('base64'), tag: tag.toString('base64'), data: encrypted.toString('base64') };
}

function decryptVault(payload, password, salt) {
  const key = deriveKey(password, salt);
  const iv = Buffer.from(payload.iv, 'base64');
  const tag = Buffer.from(payload.tag, 'base64');
  const encrypted = Buffer.from(payload.data, 'base64');
  const decipher = crypto.createDecipheriv('aes-256-gcm', key, iv);
  decipher.setAuthTag(tag);
  let decrypted = decipher.update(encrypted);
  decrypted = Buffer.concat([decrypted, decipher.final()]);
  return JSON.parse(decrypted.toString('utf8'));
}

// 状态
let cryptoKey = null;
let salt = null;
let masterPassword = null;
let lockTimer = null;

function resetLockTimer(win) {
  if (lockTimer) clearTimeout(lockTimer);
  lockTimer = setTimeout(() => {
    if (masterPassword) {
      masterPassword = null;
      cryptoKey = null;
      win.webContents.send('locked');
    }
  }, LOCK_TIMEOUT);
}

function createWindow() {
  const win = new BrowserWindow({
    width: 1000,
    height: 720,
    minWidth: 800,
    minHeight: 600,
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false
    },
    title: '晨曦的秘密基地'
  });

  win.loadFile(path.join(__dirname, '..', 'renderer', 'index.html'));

  // 活动检测 - 重置自动锁定
  win.on('focus', () => resetLockTimer(win));

  // IPC 事件
  ipcMain.on('activity', () => resetLockTimer(win));

  // 检查是否有已保存的密码本
  ipcMain.handle('vault-exists', () => {
    return fs.existsSync(VAULT_PATH);
  });

  // 首次设置主密码
  ipcMain.handle('setup-password', async (event, password) => {
    salt = crypto.randomBytes(16);
    cryptoKey = deriveKey(password, salt);
    masterPassword = password;
    const payload = encryptVault([], cryptoKey);
    saveVault(payload);
    return { success: true };
  });

  // 解锁
  ipcMain.handle('unlock', async (event, password) => {
    try {
      const raw = JSON.parse(fs.readFileSync(VAULT_PATH, 'utf8'));
      salt = Buffer.from(raw.salt, 'base64');
      const vault = decryptVault(raw.payload, password, salt);
      cryptoKey = deriveKey(password, salt);
      masterPassword = password;
      return { success: true, vault };
    } catch (e) {
      return { success: false, error: '主密码不正确' };
    }
  });

  // 保存密码本
  ipcMain.handle('save-vault', async (event, vault) => {
    if (!cryptoKey) return { success: false, error: '未解锁' };
    const payload = encryptVault(vault, cryptoKey);
    saveVault(payload);
    return { success: true };
  });

  // 导出备份
  ipcMain.handle('export-backup', async () => {
    const result = await dialog.showSaveDialog(win, {
      title: '导出加密备份',
      defaultPath: '密码本备份.vaultbak',
      filters: [{ name: '密码本备份', extensions: ['vaultbak'] }, { name: '所有文件', extensions: ['*'] }]
    });
    if (!result.canceled && result.filePath) {
      fs.copyFileSync(VAULT_PATH, result.filePath);
      return { success: true, path: result.filePath };
    }
    return { success: false };
  });

  // 导入备份
  ipcMain.handle('import-backup', async () => {
    const result = await dialog.showOpenDialog(win, {
      title: '导入加密备份',
      filters: [{ name: '密码本备份', extensions: ['vaultbak'] }, { name: '所有文件', extensions: ['*'] }],
      properties: ['openFile']
    });
    if (!result.canceled && result.filePaths.length > 0) {
      try {
        const raw = JSON.parse(fs.readFileSync(result.filePaths[0], 'utf8'));
        // 验证格式
        if (!raw.salt || !raw.payload) throw new Error('格式不正确');
        // 尝试解密
        const tmpSalt = Buffer.from(raw.salt, 'base64');
        decryptVault(raw.payload, masterPassword, tmpSalt);
        // 验证通过，复制文件
        fs.copyFileSync(result.filePaths[0], VAULT_PATH);
        salt = tmpSalt;
        cryptoKey = deriveKey(masterPassword, salt);
        const vault = decryptVault(raw.payload, masterPassword, salt);
        return { success: true, vault };
      } catch (e) {
        return { success: false, error: '主密码不匹配或文件格式错误' };
      }
    }
    return { success: false };
  });

  // 复制到剪贴板
  ipcMain.handle('copy-text', async (event, text) => {
    clipboard.writeText(text);
    return { success: true };
  });
}

function saveVault(payload) {
  const data = {
    salt: salt.toString('base64'),
    payload
  };
  fs.writeFileSync(VAULT_PATH, JSON.stringify(data), 'utf8');
}

app.whenReady().then(createWindow);
app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') app.quit();
});
app.on('activate', () => {
  if (BrowserWindow.getAllWindows().length === 0) createWindow();
});
