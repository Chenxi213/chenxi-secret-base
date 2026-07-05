const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('passwordBookAPI', {
  vaultExists: () => ipcRenderer.invoke('vault-exists'),
  setupPassword: (password) => ipcRenderer.invoke('setup-password', password),
  unlock: (password) => ipcRenderer.invoke('unlock', password),
  saveVault: (vault) => ipcRenderer.invoke('save-vault', vault),
  exportBackup: () => ipcRenderer.invoke('export-backup'),
  importBackup: () => ipcRenderer.invoke('import-backup'),
  copyText: (text) => ipcRenderer.invoke('copy-text', text),
  reportActivity: () => ipcRenderer.send('activity'),
  onLocked: (callback) => ipcRenderer.on('locked', callback)
});
