// autoMeasure.js — Auto Measure state machine
//
// Command order (strictly enforced):
//   START  : send %R1Q,2008:1,0\r\n  exactly ONCE
//   LOOP   : send %R1Q,2082:9000,0\r\n serially (wait for reply before next)
//   STOP   : send %R1Q,2008:3,0\r\n, then exit loop
//
// Save modes:
//   TIME     — save once per N seconds (timer fires; uses latest valid coord)
//   DISTANCE — save whenever planar displacement >= threshold from last saved point

// ═══════════════════════════════════════════════════════════════════════════
// § 1  Point-name auto-increment
// ═══════════════════════════════════════════════════════════════════════════

/**
 * Given a point name, return the next name according to the rules:
 *   "1"   → "2"       (pure numeric: increment)
 *   "a"   → "a1"      (pure alpha: append 1)
 *   "pt"  → "pt1"     (alpha prefix, no suffix: append 1)
 *   "a5"  → "a6"      (alpha prefix + numeric suffix: increment suffix)
 *   "a9"  → "a10"     (no zero-padding unless original was zero-padded)
 *   "001" → "002"     (numeric with leading zeros: preserve width)
 */
function nextPointName(name) {
  const s = String(name);

  // pure numeric (with optional leading zeros)
  if (/^\d+$/.test(s)) {
    const n = parseInt(s, 10) + 1;
    // preserve leading-zero width
    return s.length > 1 && s[0] === '0'
      ? String(n).padStart(s.length, '0')
      : String(n);
  }

  // split into prefix + numeric suffix
  const m = s.match(/^(.*?)(\d+)$/);
  if (m) {
    const prefix = m[1];
    const numStr = m[2];
    const n = parseInt(numStr, 10) + 1;
    const padded = numStr[0] === '0' && numStr.length > 1
      ? String(n).padStart(numStr.length, '0')
      : String(n);
    return prefix + padded;
  }

  // pure alpha / no numeric suffix — append "1"
  return s + '1';
}

// ═══════════════════════════════════════════════════════════════════════════
// § 2  AutoMeasureMachine — state machine
// ═══════════════════════════════════════════════════════════════════════════

const AM_STATES = {
  IDLE:     'idle',
  STARTING: 'starting',
  RUNNING:  'running',
  SAVING:   'saving',
  STOPPING: 'stopping',
  STOPPED:  'stopped',
  FAILED:   'failed',
};

const AM_CMD_START     = '%R1Q,2008:1,0\r\n';
const AM_CMD_GET_COORD = '%R1Q,2082:9000,0\r\n';
const AM_CMD_STOP      = '%R1Q,2008:3,0\r\n';

const AM_MAX_CONSEC_FAIL = 5;   // auto-stop after this many consecutive failures

class AutoMeasureMachine {
  constructor(ui) {
    this._ui    = ui;
    this._state = AM_STATES.IDLE;

    // run-time context
    this._stopRequested  = false;
    this._currentName    = '';
    this._basePointName  = '';
    this._seqIndex       = 0;
    this._savedCount     = 0;
    this._lastSavedCoord = null;   // { e, n, h } of last persisted point
    this._latestCoord    = null;   // { e, n, h, coordTime, rc, ascii, hex }
    this._lastSavedName  = '—';
    this._consecFails    = 0;

    // time-mode book-keeping
    this._nextSaveAt     = 0;     // epoch ms when next save is due
  }

  get state() { return this._state; }

  // ── Transition ───────────────────────────────────────────────────────────

  _go(next, err = null) {
    this._state = next;
    this._amLog('INFO', `state → ${next}` + (err ? `: ${err}` : ''));
    this._ui.render(this);
  }

  // ── Public: start ─────────────────────────────────────────────────────────

  async start(cfg) {
    if (this._state !== AM_STATES.IDLE &&
        this._state !== AM_STATES.STOPPED &&
        this._state !== AM_STATES.FAILED) return;

    // ── Validate config ──────────────────────────────────────────────────
    if (!cfg.startPointName.trim()) {
      this._ui.showError('Start Point Name is required');
      return;
    }
    if (cfg.mode === 'TIME') {
      const iv = parseFloat(cfg.intervalSeconds);
      if (!isFinite(iv) || iv <= 0) {
        this._ui.showError('Interval must be a positive number');
        return;
      }
    } else {
      const dt = parseFloat(cfg.distanceThreshold);
      if (!isFinite(dt) || dt <= 0) {
        this._ui.showError('Distance threshold must be a positive number');
        return;
      }
    }

    const tsDevice = this._getTsDevice();
    if (!tsDevice) {
      this._ui.showError('Total station not connected');
      return;
    }

    // ── Init run-time context ────────────────────────────────────────────
    this._cfg            = cfg;
    this._stopRequested  = false;
    this._currentName    = cfg.startPointName.trim();
    this._basePointName  = cfg.startPointName.trim();
    this._seqIndex       = 0;
    this._savedCount     = 0;
    this._lastSavedCoord = null;
    this._latestCoord    = null;
    this._lastSavedName  = '—';
    this._consecFails    = 0;

    this._go(AM_STATES.STARTING);
    this._amLog('INFO', 'auto measure start');

    // ── Step 1: send 2008:1 once ─────────────────────────────────────────
    this._amLog('INFO', `send: ${AM_CMD_START.trim()}`);
    try {
      const r = await this._sendCmd(tsDevice, AM_CMD_START, 10);
      const rc = this._parseRc(r);
      this._amLog('INFO',
        `2008 response  ASCII: ${r.response_ascii ?? '-'}  HEX: ${r.response_hex ?? '-'}  RC=${rc}`);
      if (rc !== 0) {
        this._go(AM_STATES.FAILED, `start measure failed — RC ${rc}`);
        return;
      }
    } catch (err) {
      this._go(AM_STATES.FAILED, `start measure failed: ${err.message}`);
      return;
    }

    this._go(AM_STATES.RUNNING);

    // ── Step 2: prime time-mode save timer ────────────────────────────────
    if (cfg.mode === 'TIME') {
      this._nextSaveAt = Date.now() + parseFloat(cfg.intervalSeconds) * 1000;
    }

    // ── Step 3: enter serial loop ─────────────────────────────────────────
    this._loop(tsDevice);
  }

  // ── Public: stop ─────────────────────────────────────────────────────────

  stop() {
    if (this._state === AM_STATES.IDLE  ||
        this._state === AM_STATES.STOPPED ||
        this._state === AM_STATES.FAILED  ||
        this._state === AM_STATES.STOPPING) return;
    this._stopRequested = true;
    this._go(AM_STATES.STOPPING);
    // actual 2008:3 is sent inside _loop when the current 2082 finishes
  }

  // ── Serial measurement loop ───────────────────────────────────────────────

  async _loop(tsDevice) {
    while (!this._stopRequested) {
      // ── Get coord ────────────────────────────────────────────────────────
      this._amLog('INFO', `send: ${AM_CMD_GET_COORD.trim()}`);
      let coordResult;
      try {
        coordResult = await this._sendCmd(tsDevice, AM_CMD_GET_COORD, 15);
      } catch (err) {
        this._consecFails++;
        this._amLog('WARN',
          `2082 request failed (${this._consecFails}/${AM_MAX_CONSEC_FAIL}): ${err.message}`);
        if (this._consecFails >= AM_MAX_CONSEC_FAIL) {
          this._go(AM_STATES.FAILED,
            `auto-stopped after ${AM_MAX_CONSEC_FAIL} consecutive failures`);
          return;
        }
        continue;
      }

      const rc     = this._parseRc(coordResult);
      const parsed = this._parseCoord(coordResult);

      this._amLog('INFO',
        `2082  ASCII: ${coordResult.response_ascii ?? '-'}  HEX: ${coordResult.response_hex ?? '-'}`);
      this._amLog('INFO',
        `2082  RC=${rc} E=${parsed.e} N=${parsed.n} H=${parsed.h} CoordTime=${parsed.coordTime}`);

      if (rc !== 0 || parsed.e == null || parsed.n == null || parsed.h == null) {
        this._consecFails++;
        this._amLog('WARN',
          `2082 invalid result, rc=${rc}, consecutive fails=${this._consecFails}/${AM_MAX_CONSEC_FAIL}`);
        if (this._consecFails >= AM_MAX_CONSEC_FAIL) {
          this._go(AM_STATES.FAILED,
            `auto-stopped after ${AM_MAX_CONSEC_FAIL} consecutive failures`);
          return;
        }
        // keep running but don't update display
        if (this._stopRequested) break;
        continue;
      }

      // Valid coord — reset fail counter and update live display
      this._consecFails = 0;
      this._latestCoord = {
        e: parsed.e, n: parsed.n, h: parsed.h,
        coordTime: parsed.coordTime,
        rc,
        ascii: coordResult.response_ascii ?? null,
        hex:   coordResult.response_hex   ?? null,
      };
      this._ui.render(this);

      // ── Check stop flag (may have been set while we awaited) ─────────────
      if (this._stopRequested) break;

      // ── Evaluate save condition ──────────────────────────────────────────
      await this._evaluateSave(this._latestCoord);

      if (this._stopRequested) break;
    }

    // ── Send stop command ────────────────────────────────────────────────────
    this._amLog('INFO', `send: ${AM_CMD_STOP.trim()}`);
    try {
      const r = await this._sendCmd(tsDevice, AM_CMD_STOP, 10);
      this._amLog('INFO',
        `2008:3 response  ASCII: ${r.response_ascii ?? '-'}  HEX: ${r.response_hex ?? '-'}`);
    } catch (err) {
      this._amLog('WARN', `stop command error (ignored): ${err.message}`);
    }
    this._amLog('INFO', 'auto measure stopped');
    this._go(AM_STATES.STOPPED);
  }

  // ── Save condition evaluator ─────────────────────────────────────────────
  //
  // @param currentPoint  { e, n, h, coordTime, rc, ascii, hex }
  //        — the freshly parsed coord from THIS iteration's 2082 response.
  //          Never re-reads this._latestCoord to avoid any stale-read risk.
  //
  // lastSavedPoint (this._lastSavedCoord) is the ONLY comparison reference
  // in distance mode.  It is set in _savePoint() only on successful write.

  async _evaluateSave(currentPoint) {
    if (!currentPoint) {
      this._amLog('WARN', 'evaluateSave: currentPoint is null — skipping');
      return;
    }

    const mode = this._cfg.mode;

    // ── TIME mode ────────────────────────────────────────────────────────────
    if (mode === 'TIME') {
      const now        = Date.now();
      const intervalMs = parseFloat(this._cfg.intervalSeconds) * 1000;
      const shouldSave = now >= this._nextSaveAt;
      this._amLog('INFO',
        `TIME mode — name="${this._currentName}" shouldSave=${shouldSave} ` +
        `now=${now} nextSaveAt=${this._nextSaveAt}`);
      if (shouldSave) {
        await this._savePoint(currentPoint);
        this._nextSaveAt = Math.max(now, this._nextSaveAt) + intervalMs;
      }
      return;
    }

    // ── DISTANCE mode ────────────────────────────────────────────────────────
    // currentPoint  = this iteration's measurement (E/N as numbers)
    // lastSavedPoint = this._lastSavedCoord  (set only after a real library write)

    const curE = Number(currentPoint.e);
    const curN = Number(currentPoint.n);
    const curH = Number(currentPoint.h);

    this._amLog('INFO',
      `DISTANCE mode — current: E=${curE.toFixed(4)} N=${curN.toFixed(4)} H=${curH.toFixed(4)} ` +
      `CoordTime=${currentPoint.coordTime ?? '—'}`);

    const lastSavedPoint = this._lastSavedCoord;   // null until first save

    if (!lastSavedPoint) {
      // ── First point: save immediately, no distance check ────────────────
      this._amLog('INFO',
        `DISTANCE mode — no lastSavedPoint → first point, save directly → name="${this._currentName}"`);
      await this._savePoint(currentPoint);
      return;
    }

    // ── Subsequent points: compare against lastSavedPoint ────────────────
    const lastE = Number(lastSavedPoint.e);
    const lastN = Number(lastSavedPoint.n);
    const dE    = curE - lastE;
    const dN    = curN - lastN;
    const dist  = Math.sqrt(dE * dE + dN * dN);
    const threshold = parseFloat(this._cfg.distanceThreshold);
    const shouldSave = dist >= threshold;

    this._amLog('INFO',
      `DISTANCE mode — lastSaved: E=${lastE.toFixed(4)} N=${lastN.toFixed(4)} | ` +
      `deltaE=${dE.toFixed(4)} deltaN=${dN.toFixed(4)} | ` +
      `dist=${dist.toFixed(4)} threshold=${threshold} shouldSave=${shouldSave} name="${this._currentName}"`);

    if (shouldSave) {
      await this._savePoint(currentPoint);
    }
  }

  // ── Persist one point ─────────────────────────────────────────────────────

  async _savePoint(currentPoint) {
    this._go(AM_STATES.SAVING);

    const projectId = window.currentProjectId || 'default';
    const crs       = window.projectCRS;
    const calib     = window.appliedCalibration;
    const now       = new Date().toISOString();

    const pointData = {
      pointName:   this._currentName,
      pointType:   'RTS_AUTO_MEASURED',
      source:      'RTS',
      e:           Number(currentPoint.e),
      n:           Number(currentPoint.n),
      h:           Number(currentPoint.h),
      coordTime:   currentPoint.coordTime,
      measuredAt:  now,

      measureCommand:   AM_CMD_START,
      getCoordCommand:  AM_CMD_GET_COORD,
      stopCommand:      AM_CMD_STOP,

      lastRc:           currentPoint.rc,
      rawResponseAscii: currentPoint.ascii,
      rawResponseHex:   currentPoint.hex,

      targetHeight: this._cfg.targetHeight !== '' ? parseFloat(this._cfg.targetHeight) || null : null,

      coordinateSystemSummary: crs?.summaryLabel   ?? null,
      calibrationApplied:      !!(calib),

      // auto-measure-specific fields
      autoMeasureMode:    this._cfg.mode,
      intervalSeconds:    this._cfg.mode === 'TIME'     ? parseFloat(this._cfg.intervalSeconds) : null,
      distanceThreshold:  this._cfg.mode === 'DISTANCE' ? parseFloat(this._cfg.distanceThreshold) : null,
      sequenceIndex:      this._seqIndex,
      basePointName:      this._basePointName,
    };

    this._amLog('INFO', `saving point — projectId=${projectId} name="${this._currentName}"`);
    this._amLog('INFO', `point data: ${JSON.stringify(pointData)}`);

    let saveOk = false;
    try {
      const saved = window.PointLibrary.createPoint(projectId, pointData);
      saveOk = true;

      this._savedCount++;
      this._seqIndex++;

      // ── Update lastSavedPoint ONLY on confirmed write ───────────────────
      this._lastSavedCoord = { e: Number(currentPoint.e), n: Number(currentPoint.n), h: Number(currentPoint.h) };
      this._lastSavedName  = saved.pointName;

      const total    = window.PointLibrary.getPointsByProject(projectId).length;
      const prevName = this._currentName;
      this._currentName = nextPointName(this._currentName);

      this._amLog('INFO',
        `save OK — id=${saved.id}  savedCount=${this._savedCount}  total=${total}`);
      this._amLog('INFO',
        `updated lastSavedPoint: E=${this._lastSavedCoord.e.toFixed(4)} N=${this._lastSavedCoord.n.toFixed(4)}`);
      this._amLog('INFO',
        `next point name: "${this._currentName}" (was "${prevName}")`);

    } catch (err) {
      this._amLog('ERROR', `save FAILED for "${this._currentName}": ${err.message}`);
      this._amLog('WARN',  `lastSavedPoint NOT updated (save failed)`);
      // keep running — do not update lastSavedCoord
    }

    // Return to RUNNING (unless stop was requested while we were saving)
    if (!this._stopRequested) {
      this._go(AM_STATES.RUNNING);
    }
  }

  // ── Helpers ───────────────────────────────────────────────────────────────

  _getTsDevice() {
    return (window._latestSnapshotRef?.devices || [])
      .find(d => d.type === 'total_station') || null;
  }

  async _sendCmd(device, cmd, timeout) {
    const resp = await fetch(`/devices/${device.id}/send-command`, {
      method:  'POST',
      headers: { 'Content-Type': 'application/json' },
      body:    JSON.stringify({ command: cmd, timeout, await_response: true }),
    });
    const payload = await resp.json();
    if (!resp.ok || !payload.success) {
      throw new Error(payload.message || `HTTP ${resp.status}`);
    }
    return payload.data ?? {};
  }

  _parseRc(result) {
    const v = result?.rc ?? result?.return_code ?? result?.RC ?? result?.parsed?.rc;
    if (v == null) return null;
    return parseInt(v, 10);
  }

  _parseCoord(result) {
    const ascii = result?.response_ascii ?? result?.ascii ?? '';
    const pd    = result?.parsed ?? result?.parsed_data;
    if (pd) {
      const e = parseFloat(pd.easting  ?? pd.e ?? pd.E);
      const n = parseFloat(pd.northing ?? pd.n ?? pd.N);
      const h = parseFloat(pd.height   ?? pd.h ?? pd.H);
      const t = pd.coord_time ?? pd.coordTime ?? null;
      if (!isNaN(e) && !isNaN(n) && !isNaN(h)) return { e, n, h, coordTime: t };
    }
    const m = ascii.match(/%R1P,0,0:(\d+),([\d.+-]+),([\d.+-]+),([\d.+-]+)(?:,([\d]+))?/);
    if (m) {
      return {
        e: parseFloat(m[2]), n: parseFloat(m[3]), h: parseFloat(m[4]),
        coordTime: m[5] ? parseInt(m[5], 10) : null,
      };
    }
    return { e: null, n: null, h: null, coordTime: null };
  }

  _amLog(level, message) {
    const logList = document.getElementById('logList');
    if (!logList) return;
    const item = document.createElement('div');
    item.className = `log-item ${level.toLowerCase()}`;
    const ts = new Date().toISOString().replace('T', ' ').slice(0, 23);
    item.innerHTML =
      `<div class="log-meta">${ts} - ${level} - auto-measure</div>` +
      `<div class="log-message">${message}</div>`;
    logList.insertBefore(item, logList.firstChild);
  }
}

// ═══════════════════════════════════════════════════════════════════════════
// § 3  AutoMeasureUI — DOM controller
// ═══════════════════════════════════════════════════════════════════════════

class AutoMeasureUI {
  constructor(machine) {
    this._m = machine;
    this._el = {
      btnStart:       document.getElementById('btnAmStart'),
      btnStop:        document.getElementById('btnAmStop'),
      statusText:     document.getElementById('amStatusText'),
      errorText:      document.getElementById('amErrorText'),

      startName:      document.getElementById('amStartName'),
      targetHeight:   document.getElementById('amTargetHeight'),

      modeTime:       document.getElementById('amModeTime'),
      modeDist:       document.getElementById('amModeDist'),
      timeParams:     document.getElementById('amTimeParams'),
      distParams:     document.getElementById('amDistParams'),
      interval:       document.getElementById('amInterval'),
      distThreshold:  document.getElementById('amDistThreshold'),

      dispE:          document.getElementById('amDispE'),
      dispN:          document.getElementById('amDispN'),
      dispH:          document.getElementById('amDispH'),
      dispTime:       document.getElementById('amDispTime'),
      dispLastSaved:  document.getElementById('amDispLastSaved'),
      dispCount:      document.getElementById('amDispCount'),
      dispNextName:   document.getElementById('amDispNextName'),
    };

    // Mode toggle
    this._el.modeTime.addEventListener('change', () => this._toggleModeParams());
    this._el.modeDist.addEventListener('change', () => this._toggleModeParams());
    this._toggleModeParams();

    // Buttons
    this._el.btnStart.addEventListener('click', () => this._onStart());
    this._el.btnStop.addEventListener('click',  () => this._m.stop());
  }

  _toggleModeParams() {
    const isTime = this._el.modeTime.checked;
    this._el.timeParams.style.display = isTime   ? '' : 'none';
    this._el.distParams.style.display = isTime   ? 'none' : '';
  }

  _onStart() {
    this._el.errorText.textContent = '';
    const cfg = {
      startPointName:    this._el.startName.value,
      targetHeight:      this._el.targetHeight.value.trim(),
      mode:              this._el.modeTime.checked ? 'TIME' : 'DISTANCE',
      intervalSeconds:   this._el.interval.value.trim(),
      distanceThreshold: this._el.distThreshold.value.trim(),
    };
    this._m.start(cfg);
  }

  showError(msg) {
    this._el.errorText.textContent = msg;
  }

  render(machine) {
    const s = machine.state;
    const running = s === AM_STATES.RUNNING || s === AM_STATES.SAVING || s === AM_STATES.STOPPING;
    const canStart = s === AM_STATES.IDLE || s === AM_STATES.STOPPED || s === AM_STATES.FAILED;

    this._el.btnStart.disabled = !canStart;
    this._el.btnStop.disabled  = !running && s !== AM_STATES.STARTING;
    this._el.statusText.textContent = s;

    // status color
    this._el.statusText.className = 'am-status-text' +
      (s === AM_STATES.RUNNING || s === AM_STATES.SAVING ? ' am-status-busy' : '') +
      (s === AM_STATES.FAILED                            ? ' am-status-fail' : '') +
      (s === AM_STATES.STOPPED                           ? ' am-status-ok'   : '');

    // live coord display
    const c = machine._latestCoord;
    if (c) {
      this._el.dispE.textContent = c.e != null ? c.e.toFixed(4) : '—';
      this._el.dispN.textContent = c.n != null ? c.n.toFixed(4) : '—';
      this._el.dispH.textContent = c.h != null ? c.h.toFixed(4) : '—';
      this._el.dispTime.textContent = c.coordTime != null ? c.coordTime : '—';
    } else {
      this._el.dispE.textContent = '—';
      this._el.dispN.textContent = '—';
      this._el.dispH.textContent = '—';
      this._el.dispTime.textContent = '—';
    }

    this._el.dispLastSaved.textContent = machine._lastSavedName;
    this._el.dispCount.textContent     = machine._savedCount;
    this._el.dispNextName.textContent  = running ? machine._currentName : '—';
  }
}

// ═══════════════════════════════════════════════════════════════════════════
// § 4  Bootstrap
// ═══════════════════════════════════════════════════════════════════════════

(function () {
  const machine = new AutoMeasureMachine(null);
  const ui      = new AutoMeasureUI(machine);
  machine._ui   = ui;
  ui.render(machine);
  window._autoMeasureMachine = machine;   // expose for debugging
})();
