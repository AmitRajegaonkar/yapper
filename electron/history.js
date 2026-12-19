const { DatabaseSync } = require('node:sqlite');

module.exports = function history(file) {
  const db = new DatabaseSync(file);
  db.exec(`PRAGMA secure_delete=ON;
    CREATE TABLE IF NOT EXISTS clips (
      id INTEGER PRIMARY KEY AUTOINCREMENT, created INTEGER NOT NULL,
      body TEXT NOT NULL, words INTEGER NOT NULL, seconds REAL NOT NULL
    )`);
  const insert = db.prepare('INSERT INTO clips(created, body, words, seconds) VALUES(?,?,?,?)');
  return {
    add(text, seconds) {
      if (text.trim()) insert.run(Date.now(), text.trim(), text.trim().split(/\s+/u).length, seconds || 0);
    },
    latest() {
      return db.prepare('SELECT body FROM clips ORDER BY created DESC, id DESC LIMIT 1').get()?.body || null;
    },
    edit(id, original, text) {
      if (!Number.isSafeInteger(id) || typeof original !== 'string' || typeof text !== 'string' || !text.trim() || text.length > 100000)
        throw Error('Invalid dictation edit');
      const body = text.trim();
      const result = db.prepare('UPDATE clips SET body=?, words=? WHERE id=? AND body=?')
        .run(body, body.split(/\s+/u).length, id, original);
      if (result.changes !== 1) throw Error('This dictation has changed. Refresh and try again.');
    },
    read({query = '', day = '', before = null} = {}) {
      const rows = db.prepare(`SELECT * FROM clips WHERE (? IS NULL OR (created, id) < (SELECT created, id FROM clips WHERE id = ?))
        AND instr(lower(body), lower(?)) > 0
        AND (? = '' OR date(created/1000,'unixepoch','localtime') = ?)
        ORDER BY created DESC, id DESC LIMIT 51`).all(before,before,query,day,day);
      const days = db.prepare(`SELECT date(created/1000,'unixepoch','localtime') day,
        sum(words) words, count(*) clips, sum(seconds) seconds FROM clips GROUP BY day ORDER BY day`).all();
      return { more: rows.length > 50, rows: rows.slice(0,50), days };
    },
    remove(id) {
      if (id === 'all') db.exec('DELETE FROM clips');
      else db.prepare('DELETE FROM clips WHERE id=?').run(id);
    },
    exportDatabase(target, settings) {
      db.prepare('VACUUM INTO ?').run(target);
      if (settings) {
        const backup = new DatabaseSync(target);
        try {
          backup.exec('CREATE TABLE yapper_backup_settings (version INTEGER NOT NULL, data TEXT NOT NULL)');
          backup.prepare('INSERT INTO yapper_backup_settings VALUES (?, ?)').run(1, JSON.stringify(settings));
        } finally { backup.close(); }
      }
    },
    importDatabase(source, restoreSettings) {
      const backup = new DatabaseSync(source, { readOnly: true });
      let rows, settings = null;
      try {
        rows = backup.prepare('SELECT created, body, words, seconds FROM clips').all();
        const hasSettings = backup.prepare("SELECT 1 FROM sqlite_master WHERE type='table' AND name='yapper_backup_settings'").get();
        if (hasSettings) {
          const entries = backup.prepare('SELECT version, data FROM yapper_backup_settings LIMIT 2').all();
          if (entries.length !== 1 || entries[0].version !== 1 || typeof entries[0].data !== 'string' || entries[0].data.length > 1000000) throw Error('Invalid backup settings');
          settings = JSON.parse(entries[0].data);
          if (!settings || typeof settings !== 'object' || Array.isArray(settings)) throw Error('Invalid backup settings');
        }
      }
      finally { backup.close(); }
      const exists = db.prepare('SELECT 1 FROM clips WHERE created=? AND body=? AND words=? AND seconds=? LIMIT 1');
      db.exec('BEGIN');
      let imported = 0;
      try {
        for (const {created, body, words, seconds} of rows) {
          if (!Number.isSafeInteger(created) || typeof body !== 'string' || !Number.isSafeInteger(words) || words < 0 || !Number.isFinite(seconds) || seconds < 0) throw Error('Invalid history backup');
          if (!exists.get(created, body, words, seconds)) {
            insert.run(created, body, words, seconds);
            imported++;
          }
        }
        if (settings && restoreSettings) restoreSettings(settings);
        db.exec('COMMIT');
      } catch (error) { db.exec('ROLLBACK'); throw error; }
      return {count: imported, settings: !!settings};
    },
    close() { db.close(); }
  };
};
