"""Rebuilt SQLite evidence store. Raw arguments are private local-state data."""
import json
import sqlite3
from collections import defaultdict

from detectors import content_size, error_result, path_identity, read_identity, covered_read, output_kind
from parser import canonical

SCHEMA_VERSION = 2
SCHEMA = '''
PRAGMA foreign_keys=ON;
PRAGMA user_version=2;
CREATE TABLE schema_version (version INTEGER NOT NULL);
INSERT INTO schema_version VALUES (2);
CREATE TABLE sessions (
 id INTEGER PRIMARY KEY, session TEXT NOT NULL, project TEXT NOT NULL,
 file TEXT UNIQUE NOT NULL, nested INTEGER NOT NULL, parent INTEGER REFERENCES sessions(id),
 first_timestamp TEXT, last_timestamp TEXT);
CREATE INDEX sessions_group ON sessions(project, session);
CREATE TABLE contexts (
 context TEXT PRIMARY KEY, session INTEGER NOT NULL REFERENCES sessions(id),
 sidechain INTEGER NOT NULL, source_session TEXT, agent_id TEXT);
CREATE TABLE tool_calls (
 id INTEGER PRIMARY KEY, context TEXT NOT NULL REFERENCES contexts(context), ordinal INTEGER NOT NULL,
 tool_name TEXT NOT NULL, input_json TEXT NOT NULL, cwd TEXT, result_bytes INTEGER,
 is_error INTEGER, output_kind TEXT, file TEXT NOT NULL, line INTEGER NOT NULL,
 tool_use_id TEXT, uuid TEXT, parent_uuid TEXT);
CREATE INDEX calls_context ON tool_calls(context, ordinal);
CREATE INDEX calls_locator ON tool_calls(file, line, tool_use_id);
CREATE TABLE results (
 id INTEGER PRIMARY KEY, call INTEGER REFERENCES tool_calls(id),
 context TEXT NOT NULL REFERENCES contexts(context), bytes INTEGER NOT NULL,
 is_error INTEGER NOT NULL, output_kind TEXT NOT NULL, locator_json TEXT NOT NULL);
CREATE INDEX results_call ON results(call);
CREATE TABLE reads (
 call INTEGER NOT NULL REFERENCES tool_calls(id), path TEXT, range_basis TEXT,
 start INTEGER, end INTEGER, pages_json TEXT,
 requested_ranges_json TEXT NOT NULL, covered_ranges_json TEXT NOT NULL, coverage_basis TEXT NOT NULL,
 PRIMARY KEY(call, start));
CREATE INDEX reads_path ON reads(path, range_basis);
CREATE TABLE offers (
 project TEXT NOT NULL, session TEXT NOT NULL, kind TEXT NOT NULL, name TEXT NOT NULL,
 offered INTEGER NOT NULL, used INTEGER NOT NULL, PRIMARY KEY(project, session, kind, name));
CREATE INDEX offers_name ON offers(kind, name);
CREATE TABLE findings (
 id INTEGER PRIMARY KEY, category TEXT NOT NULL, project TEXT NOT NULL, session TEXT NOT NULL,
 context TEXT NOT NULL REFERENCES contexts(context), call INTEGER REFERENCES tool_calls(id),
 details_json TEXT NOT NULL, locator_json TEXT NOT NULL, row_json TEXT NOT NULL);
CREATE INDEX findings_category ON findings(category, project, session);
CREATE INDEX findings_call ON findings(call);
CREATE VIEW fleet_configuration AS
 SELECT kind, name, sum(offered) offered_sessions, sum(used) used_sessions,
        sum(offered=1 AND used=0) offered_unused_sessions,
        CASE WHEN sum(offered)>0 AND sum(used)=0 THEN 1 ELSE 0 END never_used
 FROM offers GROUP BY kind, name;
CREATE VIEW output_by_project AS
 SELECT s.project, r.output_kind, count(*) results, sum(r.bytes) bytes
 FROM results r JOIN contexts c ON c.context=r.context JOIN sessions s ON s.id=c.session
 GROUP BY s.project, r.output_kind;
CREATE VIEW rereads_by_file AS
 SELECT json_extract(details_json, '$.path') path, count(*) rereads
 FROM findings WHERE category='reread' GROUP BY path;
CREATE VIEW grouped_calls AS
 WITH ranked AS (
 SELECT f.category,f.project,f.session,f.context,t.tool_name,t.input_json,
        t.ordinal,f.locator_json,
        row_number() OVER (PARTITION BY f.category,f.context,t.tool_name,t.input_json ORDER BY t.ordinal) first_rank,
        row_number() OVER (PARTITION BY f.category,f.context,t.tool_name,t.input_json ORDER BY t.ordinal DESC) last_rank
 FROM findings f JOIN tool_calls t ON t.id=f.call
 WHERE f.category IN ('repeat_call','retry_loop'))
 SELECT category,project,session,context,tool_name,input_json,count(*) finding_count,
        CASE WHEN category='retry_loop' THEN count(*) ELSE
        (SELECT count(*) FROM tool_calls t WHERE t.context=r.context
         AND t.tool_name=r.tool_name AND t.input_json=r.input_json) END occurrence_count,
        CASE WHEN category='repeat_call' THEN
          (SELECT json_object('file',t.file,'line',t.line,'uuid',t.uuid,'tool_use_id',t.tool_use_id)
           FROM tool_calls t WHERE t.context=r.context AND t.tool_name=r.tool_name AND t.input_json=r.input_json
           ORDER BY t.ordinal LIMIT 1)
        ELSE max(CASE WHEN first_rank=1 THEN locator_json END) END first_locator_json,
        max(CASE WHEN last_rank=1 THEN locator_json END) last_locator_json
 FROM ranked r GROUP BY category,context,tool_name,input_json;

'''


class Database:
    def __init__(self, path):
        self.path = path
        path.unlink(missing_ok=True)
        self.db = sqlite3.connect(path)
        try:
            self.db.executescript(SCHEMA)
        except BaseException:
            self.db.close()
            raise

    def add_session(self, transcripts, rows, stats):
        db = self.db
        session_ids = {}
        for t in transcripts:
            cur = db.execute('INSERT INTO sessions(session,project,file,nested,first_timestamp,last_timestamp) VALUES(?,?,?,?,?,?)',
                             (t.session_id, t.project, t.path, int(t.child), min(t.timestamps, default=None), max(t.timestamps, default=None)))
            session_ids[t.path] = cur.lastrowid
        main = next((session_ids[t.path] for t in transcripts if not t.child), None)
        for t in transcripts:
            if t.child:
                db.execute('UPDATE sessions SET parent=? WHERE id=?', (main, session_ids[t.path]))
            calls, locators, ordinals = {}, {}, defaultdict(int)
            for e in t.events:
                db.execute('INSERT OR IGNORE INTO contexts VALUES(?,?,?,?,?)',
                           (e.context, session_ids[t.path], int(e.sidechain), e.source_session, e.agent_id))
                loc = e.locator
                if e.kind == 'call':
                    ordinals[e.context] += 1
                    cur = db.execute('''INSERT INTO tool_calls(context,ordinal,tool_name,input_json,cwd,file,line,tool_use_id,uuid,parent_uuid)
                                      VALUES(?,?,?,?,?,?,?,?,?,?)''',
                                     (e.context, ordinals[e.context], e.data['name'], canonical(e.data['arguments']), e.data['cwd'],
                                      loc['file'], loc['line'], loc['tool_use_id'], loc['uuid'], e.parent_uuid))
                    cid = cur.lastrowid
                    calls[(e.context, loc['tool_use_id'])] = (cid, e)
                    locators[canonical(loc)] = cid
                    if e.data['name'] == 'Read':
                        identity = read_identity(e.data['arguments'])
                        basis, ranges = identity if identity else ('invalid', ())
                        if basis not in ('lines', 'pages'):
                            ranges = ((None, None),)
                        for start, end in ranges:
                            db.execute('INSERT INTO reads VALUES(?,?,?,?,?,?,?,?,?)',
                                       (cid, path_identity(e.data['arguments'], e.data['cwd']), basis, start, end,
                                        canonical(e.data['arguments'].get('pages')), canonical(identity[1] if identity else None),
                                        canonical(identity[1] if identity else None), 'requested_missing_result'))
                elif e.kind == 'result':
                    cid, call = calls.get((e.context, loc['tool_use_id']), (None, None))
                    size = content_size(e.data.get('content', ''))
                    failed = int(error_result(e.data, call.data['name'] if call else '(unpaired)'))
                    kind = output_kind(call, e.data.get('content'))
                    db.execute('INSERT INTO results(call,context,bytes,is_error,output_kind,locator_json) VALUES(?,?,?,?,?,?)',
                               (cid, e.context, size, failed, kind, canonical(loc)))
                    if cid:
                        db.execute('UPDATE tool_calls SET result_bytes=coalesce(result_bytes,0)+?, is_error=max(coalesce(is_error,0),?), output_kind=? WHERE id=?',
                                   (size, failed, kind, cid))
                        locators[canonical(loc)] = cid
                        if call.data['name'] == 'Read':
                            identity, basis = covered_read(call, e)
                            # Preserve every distinct result's intervals as a union.
                            previous = db.execute('SELECT covered_ranges_json,coverage_basis FROM reads WHERE call=? LIMIT 1', (cid,)).fetchone()
                            ranges = identity[1] if identity else None
                            if identity and identity[0] == 'lines' and previous and previous[1].startswith('result_') and basis.startswith('result_'):
                                ranges = sorted(set(tuple(x) for x in json.loads(previous[0])) | set(ranges))
                            db.execute('UPDATE reads SET covered_ranges_json=?,coverage_basis=? WHERE call=?',
                                       (canonical(ranges), basis, cid))
            for row in rows:
                if row['locator']['file'] != t.path:
                    continue
                cid = locators.get(canonical(row['locator']))
                db.execute('INSERT INTO findings(category,project,session,context,call,details_json,locator_json,row_json) VALUES(?,?,?,?,?,?,?,?)',
                           (row['category'], row['project'], row['session_id'], row['context'], cid,
                            canonical(row['details']), canonical(row['locator']), canonical(row)))
        if transcripts:
            t = transcripts[0]
            db.executemany('INSERT INTO offers VALUES(?,?,?,?,?,?)',
                           [(t.project, t.session_id, x['kind'], x['name'], int(x['offered']), int(x['used'])) for x in stats['configuration']])
        db.commit()

    def close(self):
        self.db.close()
