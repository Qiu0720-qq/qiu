// measurePoint.js — Measure Point state machine
// Sequence: idle → starting → waiting_coord → coord_ready → saving → saved/failed
// Only Save is allowed when state === "coord_ready" AND lastRc === 0.
// Point storage is handled entirely by window.PointLibrary (pointLibrary.js).

// ═══════════════════════════════════════════════════════
// § 1  State machine
// ═══════════════════════════════════════════════════════

const MP_STATES = /** @type {const} */ ({
  IDLE:         'idle',
  STARTING:     'starting',
  WAITING:      'waiting_coord',
  COORD_READY:  'coord_ready',
  SAVING:       'saving',
  SAVED:        'saved',
  FAILED:       'failed',
});

// Status display labels
const MP_STATUS_LABELS = {
  idle:         'idle',
  starting:     'starting measurement',
  waiting_coord:'waiting coordinate',
  coord_ready:  'coordinate received',
  saving:       'saving point',
  saved:        'point saved',
  failed:       'measure failed',
};

class MeasurePointMachine {
  constructor(ui) {
    this._ui    = ui;       // MeasurePointUI instance (handles DOM)
    this._state = MP_STATES.IDLE;
    this._result = null;    // { e, n, h, coordTime, rc, ascii, hex }
    this._error  = null;
    this._measureCmd   = '%R1Q,2008:1,0\r\n';
    this._getCoordCmd  = '%R1Q,2082:9000,0\r\n';
  }

  get state() { return this._state; }

  // ── Transitions ─────────────────────────────────────
  _transition(next, opts = {}) {
    this._state = next;
    this._error = opts.error ?? null;
    this._mpLog('INFO', `state → ${next}` + (opts.error ? `: ${opts.error}` : ''));
    this._ui.render(this);
  }

  // ── Public API ────────────────────────────────────────

  /** Called by "Measure Point" button */
  async startMeasure() {
    if (this._state !== MP_STATES.IDLE &&
        this._state !== MP_STATES.COORD_READY &&
        this._state !== MP_STATES.SAVED &&
        this._state !== MP_STATES.FAILED) return;

    const tsDevice = this._getTsDevice();
    if (!tsDevice) {
      this._transition(MP_STATES.FAILED, { error: 'Total station not configured' });
      return;
    }

    this._result = null;
    this._transition(MP_STATES.STARTING);

    // Step A: trigger measurement
    this._mpLog('INFO', `sending measure command: ${this._measureCmd.trim()}`);
    let measureResult;
    try {
      measureResult = await this._sendCmd(tsDevice, this._measureCmd, 10);
    } catch (err) {
      this._transition(MP_STATES.FAILED, { error: `measure failed: ${err.message}` });
      return;
    }
    this._mpLog('INFO', `measure response ASCII: ${measureResult.response_ascii ?? '-'}`);
    this._mpLog('INFO', `measure response HEX:   ${measureResult.response_hex   ?? '-'}`);

    const measureRc = this._parseRc(measureResult);
    if (measureRc !== 0) {
      this._transition(MP_STATES.FAILED, { error: `measure failed — RC ${measureRc}` });
      return;
    }

    // Step B: get coordinate
    this._transition(MP_STATES.WAITING);
    this._mpLog('INFO', `sending get-coord command: ${this._getCoordCmd.trim()}`);
    let coordResult;
    try {
      coordResult = await this._sendCmd(tsDevice, this._getCoordCmd, 10);
    } catch (err) {
      this._transition(MP_STATES.FAILED, { error: `get coordinate failed: ${err.message}` });
      return;
    }
    this._mpLog('INFO', `get-coord response ASCII: ${coordResult.response_ascii ?? '-'}`);
    this._mpLog('INFO', `get-coord response HEX:   ${coordResult.response_hex   ?? '-'}`);

    const coordRc  = this._parseRc(coordResult);
    const parsed   = this._parseCoord(coordResult);

    this._mpLog('INFO',
      `parsed — RC=${coordRc} E=${parsed.e} N=${parsed.n} H=${parsed.h} CoordTime=${parsed.coordTime}`);

    if (coordRc !== 0) {
      this._result = { ...parsed, rc: coordRc,
        ascii: coordResult.response_ascii, hex: coordResult.response_hex };
      this._transition(MP_STATES.FAILED,
        { error: `get coordinate failed — RC ${coordRc}` });
      return;
    }
    if (parsed.e == null || parsed.n == null || parsed.h == null) {
      this._result = { ...parsed, rc: coordRc,
        ascii: coordResult.response_ascii, hex: coordResult.response_hex };
      this._transition(MP_STATES.FAILED, { error: 'could not parse E/N/H from response' });
      return;
    }

    this._result = {
      e: parsed.e, n: parsed.n, h: parsed.h, coordTime: parsed.coordTime,
      rc: coordRc,
      ascii: coordResult.response_ascii ?? null,
      hex:   coordResult.response_hex   ?? null,
      instrumentId:   tsDevice.id   ?? null,
      instrumentType: tsDevice.type ?? null,
    };
    this._transition(MP_STATES.COORD_READY);
  }

  /** Called by "Save" button — only valid in coord_ready */
  async save(pointName) {
    if (this._state !== MP_STATES.COORD_READY) return;
    if (this._result?.rc !== 0)               return;

    const name = (pointName ?? '').trim();
    if (!name) {
      this._ui.showValidationError('Point Name is required');
      return;
    }

    const projectId = window.currentProjectId || 'default';

    // Duplicate name check before entering SAVING state
    if (window.PointLibrary.existsPointName(projectId, name)) {
      this._ui.showValidationError(`Point "${name}" already exists in this project`);
      return;
    }

    this._transition(MP_STATES.SAVING);

    try {
      const crs   = window.projectCRS;
      const calib = window.appliedCalibration;
      const now   = new Date().toISOString();

      const pointData = {
        pointName:        name,
        pointType:        'RTS_MEASURED',
        source:           'RTS',
        e:                this._result.e,
        n:                this._result.n,
        h:                this._result.h,
        coordTime:        this._result.coordTime,
        measuredAt:       now,
        measureCommand:   this._measureCmd,
        getCoordCommand:  this._getCoordCmd,
        lastRc:           this._result.rc,
        rawResponseAscii: this._result.ascii,
        rawResponseHex:   this._result.hex,
        instrumentId:     this._result.instrumentId,
        instrumentType:   this._result.instrumentType,
        coordinateSystemSummary: crs?.summaryLabel ?? null,
        calibrationApplied:      !!(calib),
      };

      this._mpLog('INFO', `saving point — projectId=${projectId}`);
      this._mpLog('INFO', `point data: ${JSON.stringify(pointData)}`);

      const saved = window.PointLibrary.createPoint(projectId, pointData);
      const total = window.PointLibrary.getPointsByProject(projectId).length;

      this._mpLog('INFO', `createPoint OK — id=${saved.id} total in project=${total}`);
      this._transition(MP_STATES.SAVED);

      // Auto-reset to idle after 3 s so user can measure next point
      setTimeout(() => {
        if (this._state === MP_STATES.SAVED) this.reset();
      }, 3000);

    } catch (err) {
      this._mpLog('ERROR', `save failed: ${err.message}`);
      this._transition(MP_STATES.FAILED, { error: `save failed: ${err.message}` });
    }
  }

  /** Cancel — return to idle */
  reset() {
    this._result = null;
    this._error  = null;
    this._transition(MP_STATES.IDLE);
  }

  // ── Helpers ──────────────────────────────────────────

  _getTsDevice() {
    return (window._latestSnapshotRef?.devices || [])
      .find(d => d.type === 'total_station') || null;
  }

  async _sendCmd(tsDevice, cmd, timeout) {
    const resp = await fetch(`/devices/${tsDevice.id}/send-command`, {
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

  /** Parse E/N/H/CoordTime from Leica ASCII response: %R1P,0,0:0,E,N,H,CoordTime */
  _parseCoord(result) {
    const ascii = result?.response_ascii ?? result?.ascii ?? '';

    // Try structured parsed field first
    const pd = result?.parsed ?? result?.parsed_data;
    if (pd) {
      const e = parseFloat(pd.easting  ?? pd.e ?? pd.E);
      const n = parseFloat(pd.northing ?? pd.n ?? pd.N);
      const h = parseFloat(pd.height   ?? pd.h ?? pd.H);
      const t = pd.coord_time ?? pd.coordTime ?? null;
      if (!isNaN(e) && !isNaN(n) && !isNaN(h))
        return { e, n, h, coordTime: t };
    }

    // Fallback: parse Leica ASCII  %R1P,0,0:RC,E,N,H[,CoordTime]
    const m = ascii.match(/%R1P,0,0:(\d+),([\d.+-]+),([\d.+-]+),([\d.+-]+)(?:,([\d]+))?/);
    if (m) {
      return {
        e:         parseFloat(m[2]),
        n:         parseFloat(m[3]),
        h:         parseFloat(m[4]),
        coordTime: m[5] ? parseInt(m[5], 10) : null,
      };
    }
    return { e: null, n: null, h: null, coordTime: null };
  }

  _mpLog(level, message) {
    const logList = document.getElementById('logList');
    if (!logList) return;
    const item = document.createElement('div');
    item.className = `log-item ${level.toLowerCase()}`;
    const ts = new Date().toISOString().replace('T', ' ').slice(0, 23);
    item.innerHTML =
      `<div class="log-meta">${ts} - ${level} - measure-point</div>` +
      `<div class="log-message">${message}</div>`;
    logList.insertBefore(item, logList.firstChild);
  }
}

// ═══════════════════════════════════════════════════════
// § 4  UI controller
// ═══════════════════════════════════════════════════════

class MeasurePointUI {
  constructor(machine) {
    this._m = machine;
    this._el = {
      btnMeasure:   document.getElementById('btnMeasurePoint'),
      btnSave:      document.getElementById('btnMpSave'),
      btnCancel:    document.getElementById('btnMpCancel'),
      statusText:   document.getElementById('mpStatusText'),
      resultPanel:  document.getElementById('mpResultPanel'),
      dispE:        document.getElementById('mpDispE'),
      dispN:        document.getElementById('mpDispN'),
      dispH:        document.getElementById('mpDispH'),
      dispTime:     document.getElementById('mpDispTime'),
      dispRc:       document.getElementById('mpDispRc'),
      pointName:    document.getElementById('mpPointName'),
      valError:     document.getElementById('mpValError'),
    };
    this._bindEvents();
  }

  _bindEvents() {
    this._el.btnMeasure?.addEventListener('click', () => this._m.startMeasure());
    this._el.btnSave?.addEventListener('click',    () => this._m.save(this._el.pointName?.value));
    this._el.btnCancel?.addEventListener('click',  () => this._m.reset());
  }

  /** Full re-render from machine state — single source of truth */
  render(machine) {
    const s = machine.state;
    const r = machine._result;
    const S = MP_STATES;

    // ── Status text ──
    this._set('statusText', MP_STATUS_LABELS[s] ?? s);
    if (s === S.FAILED && machine._error) {
      this._set('statusText', machine._error);
    }

    // ── Result panel visibility ──
    const showResult = [S.COORD_READY, S.SAVING, S.SAVED, S.FAILED].includes(s) && r;
    this._el.resultPanel?.classList.toggle('mp-result-visible', !!showResult);

    if (showResult && r) {
      this._set('dispE',    r.e    != null ? r.e.toFixed(4)    : '—');
      this._set('dispN',    r.n    != null ? r.n.toFixed(4)    : '—');
      this._set('dispH',    r.h    != null ? r.h.toFixed(4)    : '—');
      this._set('dispTime', r.coordTime   != null ? String(r.coordTime) : '—');
      this._set('dispRc',   r.rc   != null ? String(r.rc)      : '—');
      if (this._el.dispRc) {
        this._el.dispRc.className = 'mp-rc' + (r.rc === 0 ? ' mp-rc-ok' : ' mp-rc-err');
      }
    }

    // ── Clear validation error on state change ──
    if (this._el.valError) this._el.valError.textContent = '';

    // ── Button states ──
    this._btn('btnMeasure', {
      disabled: [S.STARTING, S.WAITING, S.SAVING].includes(s),
      text: (s === S.COORD_READY || s === S.SAVED) ? 'Re-measure' : 'Measure Point',
    });
    this._btn('btnSave', {
      disabled: s !== S.COORD_READY || r?.rc !== 0,
    });
    this._btn('btnCancel', {
      disabled: [S.STARTING, S.WAITING, S.SAVING].includes(s),
    });

    // ── Point name field ──
    if (this._el.pointName) {
      this._el.pointName.disabled = s !== S.COORD_READY;
      if (s === S.IDLE) this._el.pointName.value = '';
    }

    // ── Status colour ──
    if (this._el.statusText) {
      this._el.statusText.className = 'mp-status-text' +
        (s === S.FAILED ? ' mp-status-fail' :
         s === S.SAVED  ? ' mp-status-ok'   :
         [S.STARTING, S.WAITING, S.SAVING].includes(s) ? ' mp-status-busy' : '');
    }
  }

  showValidationError(msg) {
    if (this._el.valError) this._el.valError.textContent = msg;
  }

  _set(key, val) {
    const el = this._el[key];
    if (el) el.textContent = val;
  }

  _btn(key, { disabled, text }) {
    const el = this._el[key];
    if (!el) return;
    el.disabled = !!disabled;
    if (text !== undefined) el.textContent = text;
  }
}

// ═══════════════════════════════════════════════════════
// § 5  Bootstrap
// ═══════════════════════════════════════════════════════

document.addEventListener('DOMContentLoaded', () => {
  const machine = new MeasurePointMachine(null);   // ui set below
  const ui      = new MeasurePointUI(machine);
  machine._ui   = ui;

  // Initial render
  ui.render(machine);

  // Expose for debugging
  window.measurePointMachine = machine;

  // Keep a reference to latest snapshot devices
  document.addEventListener('snapshotUpdated', e => {
    window._latestSnapshotRef = e.detail;
  });
});
