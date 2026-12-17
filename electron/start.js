const { spawn } = require('node:child_process');
const electron = require('electron');

// Codex and some Node tooling set this flag; Electron must start in app mode.
const env = { ...process.env };
delete env.ELECTRON_RUN_AS_NODE;

const child = spawn(electron, ['.'], { cwd: __dirname, stdio: 'inherit', env });
child.on('error', error => { console.error(error); process.exitCode = 1; });
child.on('exit', code => { process.exitCode = code ?? 1; });
