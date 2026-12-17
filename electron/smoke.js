// Integration check for the Python engine without opening a microphone UI.
const { spawn } = require('node:child_process');
const path = require('node:path');
const readline = require('node:readline');

const root = path.resolve(__dirname, '..');
const python = process.platform === 'win32'
  ? path.join(root, '.venv', 'Scripts', 'python.exe')
  : path.join(root, '.venv', 'bin', 'python');
const child = spawn(python, [path.join(root, 'run.py'), '--bridge'], {
  cwd: root, env: { ...process.env, YAPPER_CHILD: '1', PYTHONIOENCODING: 'utf-8' },
  stdio: ['pipe', 'pipe', 'pipe'], windowsHide: true,
});
let ready = false;
let microphones = false;
const timeout = setTimeout(() => {
  console.error('Timed out waiting for the speech engine');
  child.kill();
  process.exitCode = 1;
}, 60000);

readline.createInterface({ input: child.stdout }).on('line', (line) => {
  if (!line.startsWith('YAPPER_EVENT:')) return;
  const event = JSON.parse(line.slice('YAPPER_EVENT:'.length));
  if (event.type === 'ready') {
    if (!event.ok) {
      console.error('Speech engine failed to start');
      child.kill();
      process.exitCode = 1;
    } else {
      ready = true;
      child.stdin.write('{"command":"microphones"}\n');
    }
  } else if (event.type === 'microphones') {
    microphones = Array.isArray(event.devices);
    child.stdin.write('{"command":"quit"}\n');
  } else if (event.type === 'command_error') {
    console.error(event.message);
    process.exitCode = 1;
    child.kill();
  }
});
child.stderr.on('data', data => process.stderr.write(data));
child.on('exit', code => {
  clearTimeout(timeout);
  if (!ready || !microphones || code !== 0) process.exitCode = 1;
  else console.log('Engine loaded, microphone list returned, and bridge exited cleanly.');
});
