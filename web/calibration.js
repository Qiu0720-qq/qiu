// calibration.js — Site Calibration: parser, math engine, UI controller
// Phase 1: 4-param horizontal + constant/plane vertical

// ═══════════════════════════════════════════════════════
// § 1  Matrix utilities
// ═══════════════════════════════════════════════════════

/**
 * Gauss-Jordan elimination with partial pivoting.
 * Solves A*x = b for square A. Returns null if singular.
 */
function calibSolveLinear(A, b) {
  const n = b.length;
  const M = A.map((row, i) => [...row, b[i]]);

  for (let col = 0; col < n; col++) {
    let maxRow = col;
    for (let row = col + 1; row < n; row++) {
      if (Math.abs(M[row][col]) > Math.abs(M[maxRow][col])) maxRow = row;
    }
    [M[col], M[maxRow]] = [M[maxRow], M[col]];
    if (Math.abs(M[col][col]) < 1e-12) return null;

    const pivot = M[col][col];
    for (let j = col; j <= n; j++) M[col][j] /= pivot;
    for (let row = 0; row < n; row++) {
      if (row === col) continue;
      const factor = M[row][col];
      for (let j = col; j <= n; j++) M[row][j] -= factor * M[col][j];
    }
  }
  return M.map((row) => row[n]);
}

/**
 * Least-squares via normal equations: solve (A^T A)x = A^T b
 */
function calibLeastSquares(A, b) {
  const m = A.length;
  const n = A[0].length;
  const ATA = Array.from({ length: n }, () => new Array(n).fill(0));
  const ATb = new Array(n).fill(0);
  for (let i = 0; i < m; i++) {
    for (let j = 0; j < n; j++) {
      ATb[j] += A[i][j] * b[i];
      for (let k = 0; k < n; k++) ATA[j][k] += A[i][j] * A[i][k];
    }
  }
  return calibSolveLinear(ATA, ATb);
}

// ═══════════════════════════════════════════════════════
// § 2  LOC file parser  (Carlson/Trimble .loc format)
// ═══════════════════════════════════════════════════════

/**
 * Parse a Carlson .loc file.
 *
 * The file contains two separate XML fragments concatenated — NOT a single
 * valid XML document:
 *   1. <carlson_xml> ... </carlson_xml>   ← control points live here
 *   2. <MicroSurvey> ... </MicroSurvey>   ← ignored for import
 *
 * Strategy: extract only the <carlson_xml>...</carlson_xml> substring by
 * string search, then parse that fragment with DOMParser.
 *
 * Field mapping:
 *   Name  ← <record id="...">
 *   Src B ← <value name="Lat" />
 *   Src L ← <value name="Lon" />
 *   Src H ← <value name="Ellipsoid_Elv" />
 *   Tgt E ← <value name="Local_X" />
 *   Tgt N ← <value name="Local_Y" />
 *   Tgt H ← <value name="Local_Z" />
 *   Hz    ← <value name="Use_Horizontal" value="Yes" />
 *   Vt    ← <value name="Use_Vertical"   value="Yes" />
 */
function parseLocFile(text) {
  const points = [], errors = [];

  // ── 1. Extract <carlson_xml>…</carlson_xml> substring ──────────────────
  const startTag = '<carlson_xml';
  const endTag   = '</carlson_xml>';
  const startIdx = text.indexOf(startTag);
  const endIdx   = text.indexOf(endTag);

  if (startIdx === -1 || endIdx === -1) {
    return { points, errors: ['Could not find <carlson_xml> section in .loc file'] };
  }

  const carlsonXml = text.slice(startIdx, endIdx + endTag.length);

  // ── 2. Parse the extracted fragment ────────────────────────────────────
  let doc;
  try {
    doc = new DOMParser().parseFromString(carlsonXml, 'text/xml');
  } catch (e) {
    return { points, errors: [`Failed to parse carlson_xml section: ${e.message}`] };
  }
  if (doc.querySelector('parsererror')) {
    const msg = (doc.querySelector('parsererror')?.textContent || '').slice(0, 160);
    return { points, errors: [`Failed to parse carlson_xml section: ${msg}`] };
  }

  // ── 3. Find <record id="Localization Points"> ──────────────────────────
  const allRecords = [...doc.querySelectorAll('record')];
  const locRoot = allRecords.find(r => r.getAttribute('id') === 'Localization Points');
  if (!locRoot) {
    return { points, errors: ['No <record id="Localization Points"> found in carlson_xml'] };
  }

  // ── 4. Walk direct child <record> elements — each is one control point ─
  const NON_POINT_IDS = new Set([
    'Units', 'Similarity', 'Helmert', 'Scale',
    'Rotate_Translate_Scale', 'Local_Transformation_Settings',
    'Localization Points',
  ]);

  const childRecords = [...locRoot.children].filter(
    el => el.tagName === 'record' && !NON_POINT_IDS.has(el.getAttribute('id') || '')
  );

  if (!childRecords.length) {
    return { points, errors: ['No control point records found inside Localization Points'] };
  }

  // ── 5. Helpers ──────────────────────────────────────────────────────────
  const getVal = (rec, fieldName) => {
    const el = [...rec.querySelectorAll('value')]
      .find(v => v.getAttribute('name') === fieldName);
    return el ? el.getAttribute('value') : null;
  };
  const getFloat = (rec, field) => parseFloat(getVal(rec, field) ?? '');
  const getBool  = (rec, field) =>
    (getVal(rec, field) ?? '').trim().toLowerCase() === 'yes';

  // ── 6. Extract each control point ──────────────────────────────────────
  childRecords.forEach(rec => {
    const name = rec.getAttribute('id') || `PT${points.length + 1}`;

    const srcB = getFloat(rec, 'Lat');
    const srcL = getFloat(rec, 'Lon');
    const srcH = getFloat(rec, 'Ellipsoid_Elv');
    const tgtE = getFloat(rec, 'Local_X');
    const tgtN = getFloat(rec, 'Local_Y');
    const tgtH = getFloat(rec, 'Local_Z');

    if (isNaN(srcB) || isNaN(srcL)) {
      errors.push(`"${name}": missing Lat/Lon — skipped`);
      return;
    }

    points.push({
      name,
      srcB,
      srcL,
      srcH: isNaN(srcH) ? 0 : srcH,
      tgtE: isNaN(tgtE) ? null : tgtE,
      tgtN: isNaN(tgtN) ? null : tgtN,
      tgtH: isNaN(tgtH) ? null : tgtH,
      useHorizontal: getBool(rec, 'Use_Horizontal'),
      useVertical:   getBool(rec, 'Use_Vertical'),
    });
  });

  if (!points.length) {
    errors.push('No valid control points imported');
  }

  return { points, errors };
}

// ═══════════════════════════════════════════════════════
// § 3  Data model factories
// ═══════════════════════════════════════════════════════

let _ptSeq = 0;
/**
 * Create one calibration point.
 * Source = BLH (geodetic): srcB=latitude, srcL=longitude, srcH=ellipsoidal height
 * Target = NEZ (engineering): tgtE=easting, tgtN=northing, tgtH=height
 */
function makeCalibPoint(name, srcB, srcL, srcH, tgtE = null, tgtN = null, tgtH = null) {
  return {
    id: `pt_${++_ptSeq}`,
    name: name || `PT${_ptSeq}`,
    // Source BLH
    srcB, srcL, srcH,
    // Target NEZ
    tgtE, tgtN, tgtH,
    useHorizontal: true, useVertical: true, enabled: true,
    hResE: null, hResN: null, hResDist: null, vRes: null,
  };
}

function makeCalibModel() {
  return {
    controlPoints: [],
    horizontalParams: null,   // { Tx, Ty, a, b, scale, rotation }
    horizontalStats: null,    // { rms, maxRes }
    verticalModel: 'plane',
    verticalParams: null,
    verticalStats: null,
    isCalculated: false,
    appliedToProject: false,
  };
}

// ═══════════════════════════════════════════════════════
// § 4  Horizontal 4-param (2D similarity)
// ═══════════════════════════════════════════════════════

/**
 * 2D similarity transform (4-param): source grid EN → target grid EN.
 *
 * Pipeline:
 *   1. If projCrs is provided and enabled: project each source BLH → grid (E,N)
 *      via blhToProjectCoords(). Fitting then happens in metric space.
 *   2. If no CRS available: fall back to raw srcB/srcL (degrees).
 *      ⚠ This is geometrically incorrect — scale/rotation will be meaningless.
 *
 * Model: tgtE = Tx + a*srcE - b*srcN
 *        tgtN = Ty + b*srcE + a*srcN
 *   scale       = sqrt(a²+b²)
 *   scalePpm    = (scale−1)×1e6
 *   rotationRad = atan2(b,a)
 *   rotationDeg = rotationRad×180/π
 */
function computeHorizontal4Param(points, projCrs) {
  const active = points.filter(p => p.enabled && p.useHorizontal && p.tgtE != null && p.tgtN != null);
  if (active.length < 2) return { error: `Need ≥2 horizontal points (have ${active.length})` };

  const useProjCrs = !!(projCrs && projCrs.enabled &&
                        projCrs.projection?.code !== 'NONE' &&
                        projCrs.projection?.centralMeridian != null &&
                        typeof blhToProjectCoords === 'function');

  // Step 1: project source BLH → grid EN
  const srcGrid = active.map(p => {
    if (useProjCrs) {
      const r = blhToProjectCoords(p.srcB, p.srcL, p.srcH, projCrs);
      if (!r.error) return { srcE: r.E, srcN: r.N, projOk: true };
      return { srcE: p.srcB, srcN: p.srcL, projOk: false, projError: r.error };
    }
    return { srcE: p.srcB, srcN: p.srcL, projOk: false };
  });

  // Step 2: build normal equations
  const A = [], bVec = [];
  for (let i = 0; i < active.length; i++) {
    const { srcE, srcN } = srcGrid[i];
    A.push([1, 0,  srcE, -srcN]); bVec.push(active[i].tgtE);
    A.push([0, 1,  srcN,  srcE]); bVec.push(active[i].tgtN);
  }
  const x = calibLeastSquares(A, bVec);
  if (!x) return { error: 'Singular matrix — points may be collinear or duplicated' };

  const [Tx, Ty, a, bv] = x;
  const scale    = Math.sqrt(a * a + bv * bv);
  const scalePpm = (scale - 1) * 1e6;
  const rotationRad = Math.atan2(bv, a);
  const rotationDeg = rotationRad * 180 / Math.PI;

  // Step 3: compute per-point residuals
  const residuals = active.map((p, i) => {
    const { srcE, srcN, projOk } = srcGrid[i];
    const calcE = Tx + a * srcE - bv * srcN;
    const calcN = Ty + bv * srcE + a * srcN;
    const dE = calcE - p.tgtE;
    const dN = calcN - p.tgtN;
    return {
      id: p.id, name: p.name || p.id,
      srcB: p.srcB, srcL: p.srcL, srcH: p.srcH,
      srcProjE: srcE, srcProjN: srcN, projOk,
      tgtE: p.tgtE, tgtN: p.tgtN,
      calcE, calcN, dE, dN, dist: Math.sqrt(dE * dE + dN * dN),
    };
  });
  const rms    = Math.sqrt(residuals.reduce((s, r) => s + r.dist * r.dist, 0) / residuals.length);
  const maxRes = Math.max(...residuals.map(r => r.dist));

  return {
    params: { Tx, Ty, a, b: bv, scale, scalePpm, rotationRad, rotationDeg },
    stats: { rms, maxRes },
    residuals,
    usedProjection: useProjCrs,
    srcGrid,
  };
}

// ═══════════════════════════════════════════════════════
// § 5  Vertical fit
// ═══════════════════════════════════════════════════════

/**
 * Vertical height fit.
 * dH = tgtH − srcH
 *
 * constant: dH = c
 * plane:    dH = c + coeffE*E + coeffN*N
 *   where E/N are projected grid coords (if projCrs available) or srcB/srcL (fallback).
 *
 * When using projected meter coords:
 *   northSlopePpm = coeffN × 1e6  (m height per m northing × 1e6)
 *   eastSlopePpm  = coeffE × 1e6  (m height per m easting  × 1e6)
 *
 * ⚠ If srcB/srcL (degrees) are used, coeffE/coeffN are m/degree — NOT ppm.
 *   northSlopePpm/eastSlopePpm will be null in that case.
 */
function computeVerticalFit(points, mode, projCrs) {
  const active = points.filter(p => p.enabled && p.useVertical && p.tgtH != null && p.srcH != null);
  const minPts = { constant: 1, plane: 3 };
  const needed = minPts[mode] ?? 1;
  if (active.length < needed) return { error: `"${mode}" needs ≥${needed} vertical point(s) (have ${active.length})` };

  const useProjCrs = !!(projCrs && projCrs.enabled &&
                        projCrs.projection?.code !== 'NONE' &&
                        projCrs.projection?.centralMeridian != null &&
                        typeof blhToProjectCoords === 'function');

  const dH = active.map(p => p.tgtH - p.srcH);
  let params, calcDH, hCoords = null;

  if (mode === 'constant') {
    const c = dH.reduce((s, v) => s + v, 0) / dH.length;
    params = { c, coeffE: 0, coeffN: 0, northSlopePpm: 0, eastSlopePpm: 0 };
    calcDH = active.map(() => c);

  } else if (mode === 'plane') {
    // Collect horizontal coords for plane fit
    hCoords = active.map(p => {
      if (useProjCrs) {
        const r = blhToProjectCoords(p.srcB, p.srcL, p.srcH, projCrs);
        if (!r.error) return { E: r.E, N: r.N, projOk: true };
      }
      return { E: p.srcB, N: p.srcL, projOk: false };
    });

    // Model columns: [1, E, N]  → dH = c + coeffE*E + coeffN*N
    const A = hCoords.map(h => [1, h.E, h.N]);
    const x = calibLeastSquares(A, dH);
    if (!x) return { error: 'Singular matrix for plane fit — check point distribution' };
    const [c, coeffE, coeffN] = x;
    const northSlopePpm = useProjCrs ? coeffN * 1e6 : null;
    const eastSlopePpm  = useProjCrs ? coeffE * 1e6 : null;
    params = { c, coeffE, coeffN, northSlopePpm, eastSlopePpm };
    calcDH = active.map((_, i) => c + coeffE * hCoords[i].E + coeffN * hCoords[i].N);

  } else {
    return { error: 'Surface mode not implemented (Phase 2)' };
  }

  // vh = H_calc − targetH  (calc minus target)
  const residuals = active.map((p, i) => ({
    id: p.id, name: p.name || p.id,
    srcH: p.srcH, tgtH: p.tgtH,
    inputDH: dH[i], calcDH: calcDH[i],
    calcH: p.srcH + calcDH[i],
    res: (p.srcH + calcDH[i]) - p.tgtH,
  }));
  const rms    = Math.sqrt(residuals.reduce((s, r) => s + r.res * r.res, 0) / residuals.length);
  const maxRes = Math.max(...residuals.map(r => Math.abs(r.res)));
  return { params, stats: { rms, maxRes }, residuals, usedProjection: useProjCrs, hCoords };
}

// ═══════════════════════════════════════════════════════
// § 6  UI Controller
// ═══════════════════════════════════════════════════════

class SiteCalibrationUI {
  constructor() {
    this.model = makeCalibModel();
    this.modal = document.getElementById('modalCalib');
    if (!this.modal) return;
    this._bind();
    this._renderTable();
  }

  _bind() {
    this.fileInput    = document.getElementById('calibFileInput');
    this.importStatus = document.getElementById('calibImportStatus');
    this.tbodyEl      = document.getElementById('calibPointsTbody');
    this.horizResults = document.getElementById('calibHorizResults');
    this.vertResults  = document.getElementById('calibVertResults');
    this.vertModeEl   = document.getElementById('calibVertMode');
    this.btnApply     = document.getElementById('btnCalibApply');
    this.calcErrorsEl = document.getElementById('calibCalcErrors');

    document.getElementById('btnCalibImport')
      ?.addEventListener('click', () => this._handleImport());
    document.getElementById('btnCalibAddPoint')
      ?.addEventListener('click', () => this._addEmpty());
    document.getElementById('btnCalibRecalculate')
      ?.addEventListener('click', () => this._recalculate());
    this.btnApply
      ?.addEventListener('click', () => this._applyToProject());
    this.vertModeEl
      ?.addEventListener('change', () => {
        this.model.verticalModel = this.vertModeEl.value;
        if (this.model.controlPoints.length) this._recalculate();
      });

    this.tbodyEl?.addEventListener('change',  e => this._onTableChange(e));
    this.tbodyEl?.addEventListener('input',   e => this._onTableInput(e));

    // Open button
    document.getElementById('btnSiteCalibration')
      ?.addEventListener('click', () => this.modal.classList.add('modal-open'));
  }

  _handleImport() {
    const file = this.fileInput?.files?.[0];
    if (!file) { this.importStatus.textContent = 'No file selected'; return; }

    const reader = new FileReader();
    reader.onload = e => {
      const result = parseLocFile(e.target.result);
      if (!result.points.length) {
        this.importStatus.textContent = `Import failed: ${result.errors[0] || 'no valid points'}`;
        return;
      }
      this.model.controlPoints = result.points.map(p =>
        // p.srcB = latitude (B), p.srcL = longitude (L), p.srcH = ellipsoidal height
        // p.tgtE = easting (E), p.tgtN = northing (N), p.tgtH = engineering height
        Object.assign(
          makeCalibPoint(p.name, p.srcB, p.srcL, p.srcH, p.tgtE, p.tgtN, p.tgtH),
          // honour Use_Horizontal / Use_Vertical flags from the .loc file
          { useHorizontal: p.useHorizontal ?? true, useVertical: p.useVertical ?? true }
        ));
      this.importStatus.textContent =
        `Imported ${this.model.controlPoints.length} point(s)` +
        (result.errors.length ? ` — ${result.errors.length} warning(s)` : '');
      this._clearResults();
      this._renderTable();
    };
    reader.onerror = () => { this.importStatus.textContent = 'Failed to read file'; };
    reader.readAsText(file);
  }

  _addEmpty() {
    this.model.controlPoints.push(makeCalibPoint('', null, null, null));
    this._renderTable();
  }

  _onTableChange(e) {
    const pt = this._ptFromRow(e.target.closest('tr'));
    if (!pt) return;
    const f = e.target.dataset.field;
    if (f === 'useHorizontal') pt.useHorizontal = e.target.checked;
    else if (f === 'useVertical') pt.useVertical = e.target.checked;
    else if (f === 'enabled') {
      pt.enabled = e.target.checked;
      e.target.closest('tr').className = pt.enabled ? '' : 'calib-row-disabled';
    }
  }

  _onTableInput(e) {
    const pt = this._ptFromRow(e.target.closest('tr'));
    if (!pt) return;
    const f = e.target.dataset.field;
    if (f === 'name') { pt.name = e.target.value; return; }
    const v = parseFloat(e.target.value);
    pt[f] = isNaN(v) ? null : v;
  }

  _ptFromRow(tr) {
    return tr ? this.model.controlPoints.find(p => p.id === tr.dataset.ptId) : null;
  }

  _renderTable() {
    if (!this.tbodyEl) return;
    this.tbodyEl.innerHTML = '';
    const fv = v => (v != null && v !== '') ? v : '';
    const fr = v => (v != null) ? v.toFixed(4) : '—';

    this.model.controlPoints.forEach(pt => {
      const tr = document.createElement('tr');
      tr.dataset.ptId = pt.id;
      tr.className = pt.enabled ? '' : 'calib-row-disabled';
      tr.innerHTML = `
        <td><input class="calib-ci" data-field="name" value="${pt.name}" placeholder="Name"></td>
        <td><input class="calib-ci calib-num" data-field="srcB" type="number" step="any" value="${fv(pt.srcB)}" title="Source latitude B"></td>
        <td><input class="calib-ci calib-num" data-field="srcL" type="number" step="any" value="${fv(pt.srcL)}" title="Source longitude L"></td>
        <td><input class="calib-ci calib-num" data-field="srcH" type="number" step="any" value="${fv(pt.srcH)}" title="Source ellipsoidal height H"></td>
        <td><input class="calib-ci calib-num" data-field="tgtE" type="number" step="any" value="${fv(pt.tgtE)}" title="Target easting E"></td>
        <td><input class="calib-ci calib-num" data-field="tgtN" type="number" step="any" value="${fv(pt.tgtN)}" title="Target northing N"></td>
        <td><input class="calib-ci calib-num" data-field="tgtH" type="number" step="any" value="${fv(pt.tgtH)}" title="Target height Z/H"></td>
        <td class="calib-ctr"><input type="checkbox" data-field="useHorizontal" ${pt.useHorizontal ? 'checked' : ''}></td>
        <td class="calib-ctr"><input type="checkbox" data-field="useVertical" ${pt.useVertical ? 'checked' : ''}></td>
        <td class="calib-ctr"><input type="checkbox" data-field="enabled" ${pt.enabled ? 'checked' : ''}></td>
        <td class="calib-res">${fr(pt.hResDist)}</td>
        <td class="calib-res">${fr(pt.vRes)}</td>
        <td><button class="calib-del" data-del="${pt.id}">✕</button></td>`;
      this.tbodyEl.appendChild(tr);
    });

    this.tbodyEl.querySelectorAll('[data-del]').forEach(btn =>
      btn.addEventListener('click', () => {
        this.model.controlPoints = this.model.controlPoints.filter(p => p.id !== btn.dataset.del);
        this._clearResults();
        this._renderTable();
      }));
  }

  _recalculate() {
    const pts = this.model.controlPoints;
    const projCrs = window.projectCRS || null;

    // Reset residuals
    pts.forEach(p => { p.hResE = p.hResN = p.hResDist = p.vRes = null; });

    // Horizontal
    const hRes = computeHorizontal4Param(pts, projCrs);
    if (hRes.error) {
      this.model.horizontalParams = null;
      this.horizResults.innerHTML = `<span class="calib-err">${hRes.error}</span>`;
    } else {
      this.model.horizontalParams = hRes.params;
      this.model.horizontalStats = hRes.stats;
      hRes.residuals.forEach(r => {
        const p = pts.find(q => q.id === r.id);
        if (p) { p.hResE = r.dE; p.hResN = r.dN; p.hResDist = r.dist; }
      });
      this._showHorizParams(hRes.params, hRes.stats, hRes.usedProjection);
    }

    // Vertical
    const vRes = computeVerticalFit(pts, this.model.verticalModel, projCrs);
    if (vRes.error) {
      this.model.verticalParams = null;
      this.vertResults.innerHTML = `<span class="calib-err">${vRes.error}</span>`;
    } else {
      this.model.verticalParams = vRes.params;
      this.model.verticalStats = vRes.stats;
      vRes.residuals.forEach(r => {
        const p = pts.find(q => q.id === r.id);
        if (p) p.vRes = r.res;
      });
      this._showVertParams(vRes.params, vRes.stats, this.model.verticalModel, vRes.usedProjection);
    }

    this.model.isCalculated = !!(this.model.horizontalParams || this.model.verticalParams);
    this.btnApply.disabled = !this.model.isCalculated;

    this._showDebugPanel(
      hRes.error ? null : hRes,
      vRes.error ? null : vRes,
      pts, projCrs
    );
    this._renderTable();
  }

  _showHorizParams(p, s, usedProjection) {
    const projTag = usedProjection
      ? `<span class="calib-good" title="Source BLH projected to grid EN before fitting">✔ GK projected</span>`
      : `<span class="calib-warn" title="Using raw B/L degrees — configure Project CRS for accurate results">⚠ Raw BLH (no CRS)</span>`;
    this.horizResults.innerHTML = `
      <div class="calib-param-grid">
        <span>Source</span><strong>${projTag}</strong>
        <span>Tx</span><strong>${p.Tx.toFixed(4)}</strong>
        <span>Ty</span><strong>${p.Ty.toFixed(4)}</strong>
        <span>Scale factor</span><strong>${p.scale.toFixed(9)}</strong>
        <span>Scale (ppm)</span><strong>${usedProjection ? p.scalePpm.toFixed(3) + ' ppm' : 'N/A (no CRS)'}</strong>
        <span>Rotation</span><strong>${p.rotationDeg.toFixed(6)}°</strong>
        <span>a</span><strong>${p.a.toFixed(9)}</strong>
        <span>b</span><strong>${p.b.toFixed(9)}</strong>
        <span>RMS</span><strong class="${s.rms < 0.01 ? 'calib-good' : 'calib-warn'}">${s.rms.toFixed(4)} m</strong>
        <span>Max Res</span><strong>${s.maxRes.toFixed(4)} m</strong>
      </div>`;
  }

  _showVertParams(p, s, mode, usedProjection) {
    const projTag = usedProjection
      ? `<span class="calib-good">✔ GK projected EN</span>`
      : `<span class="calib-warn">⚠ Raw B/L (no CRS)</span>`;
    let extra = '';
    if (mode === 'plane') {
      const nPpm = p.northSlopePpm != null ? p.northSlopePpm.toFixed(3) + ' ppm' : p.coeffN.toExponential(3) + ' (m/deg!)';
      const ePpm = p.eastSlopePpm  != null ? p.eastSlopePpm.toFixed(3)  + ' ppm' : p.coeffE.toExponential(3) + ' (m/deg!)';
      extra = `
        <span>H coords</span><strong>${projTag}</strong>
        <span>N slope</span><strong>${nPpm}</strong>
        <span>E slope</span><strong>${ePpm}</strong>
        <span>coeffN (raw)</span><strong>${p.coeffN.toExponential(4)}</strong>
        <span>coeffE (raw)</span><strong>${p.coeffE.toExponential(4)}</strong>`;
    }
    this.vertResults.innerHTML = `
      <div class="calib-param-grid">
        <span>Δh (c)</span><strong>${p.c.toFixed(4)} m</strong>
        ${extra}
        <span>RMS</span><strong class="${s.rms < 0.01 ? 'calib-good' : 'calib-warn'}">${s.rms.toFixed(4)} m</strong>
        <span>Max Res</span><strong>${s.maxRes.toFixed(4)} m</strong>
      </div>`;
  }

  _showDebugPanel(hRes, vRes, pts, projCrs) {
    const panel = document.getElementById('calibDebugContent');
    if (!panel) return;

    const f6 = v => (v != null && !isNaN(v)) ? v.toFixed(6) : '—';
    const f4 = v => (v != null && !isNaN(v)) ? v.toFixed(4) : '—';
    const f3 = v => (v != null && !isNaN(v)) ? v.toFixed(3) : '—';

    const crsLabel = projCrs && projCrs.enabled
      ? `<span class="calib-good">${projCrs.summaryLabel || 'CRS enabled'}</span>`
      : `<span class="calib-warn">No Project CRS — raw B/L used for fitting</span>`;

    // Build per-point table
    const hMap = {};
    if (hRes) hRes.residuals.forEach(r => { hMap[r.id] = r; });
    const vMap = {};
    if (vRes) vRes.residuals.forEach(r => { vMap[r.id] = r; });

    const active = pts.filter(p => p.enabled);
    let rows = '';
    active.forEach(p => {
      const h = hMap[p.id] || {};
      const v = vMap[p.id] || {};
      const projOk = h.projOk ? '<span class="calib-good">✔</span>' : '<span class="calib-warn">✗</span>';
      rows += `<tr>
        <td>${p.name || p.id}</td>
        <td>${f6(p.srcB)}</td><td>${f6(p.srcL)}</td><td>${f4(p.srcH)}</td>
        <td>${f4(h.srcProjE)}</td><td>${f4(h.srcProjN)}</td><td>${projOk}</td>
        <td>${f4(p.tgtE)}</td><td>${f4(p.tgtN)}</td><td>${f4(p.tgtH)}</td>
        <td class="${Math.abs(h.dE||0)>0.01?'calib-warn':''}">${f4(h.dE)}</td>
        <td class="${Math.abs(h.dN||0)>0.01?'calib-warn':''}">${f4(h.dN)}</td>
        <td class="${Math.abs(h.dist||0)>0.01?'calib-warn':''}">${f4(h.dist)}</td>
        <td class="${Math.abs(v.res||0)>0.01?'calib-warn':''}">${f4(v.res)}</td>
      </tr>`;
    });

    // Raw param block
    let hParamText = hRes
      ? `Tx=${f4(hRes.params.Tx)}  Ty=${f4(hRes.params.Ty)}\na=${hRes.params.a.toExponential(6)}  b=${hRes.params.b.toExponential(6)}\nscale=${hRes.params.scale.toFixed(9)}  scalePpm=${hRes.params.scalePpm != null ? hRes.params.scalePpm.toFixed(3) : 'N/A'}\nrotation=${hRes.params.rotationDeg.toFixed(6)}°  (${hRes.params.rotationRad.toExponential(6)} rad)\nRMS=${f4(hRes.stats.rms)} m  maxRes=${f4(hRes.stats.maxRes)} m`
      : '(no result)';
    let vParamText = vRes
      ? `c=${f4(vRes.params.c)} m\n` +
        (vRes.params.coeffN != null ? `coeffN=${vRes.params.coeffN.toExponential(6)}  northSlopePpm=${vRes.params.northSlopePpm != null ? vRes.params.northSlopePpm.toFixed(3) : 'N/A (m/deg)'}\ncoeffE=${vRes.params.coeffE.toExponential(6)}  eastSlopePpm=${vRes.params.eastSlopePpm != null ? vRes.params.eastSlopePpm.toFixed(3) : 'N/A (m/deg)'}` : '') +
        `\nRMS=${f4(vRes.stats.rms)} m  maxRes=${f4(vRes.stats.maxRes)} m`
      : '(no result)';

    panel.innerHTML = `
      <div style="margin-bottom:8px">Project CRS: ${crsLabel}</div>
      <div class="calib-debug-grid">
        <div>
          <div class="calib-debug-label">Horizontal raw params</div>
          <pre class="calib-debug-pre">${hParamText}</pre>
        </div>
        <div>
          <div class="calib-debug-label">Vertical raw params</div>
          <pre class="calib-debug-pre">${vParamText}</pre>
        </div>
      </div>
      <div style="overflow-x:auto;margin-top:8px">
        <table class="calib-debug-table">
          <thead><tr>
            <th>Name</th>
            <th>Src B</th><th>Src L</th><th>Src H</th>
            <th>Proj E</th><th>Proj N</th><th>Proj?</th>
            <th>Tgt E</th><th>Tgt N</th><th>Tgt H</th>
            <th>H-dE</th><th>H-dN</th><th>H-dist</th>
            <th>V-res</th>
          </tr></thead>
          <tbody>${rows}</tbody>
        </table>
      </div>`;
  }

  _clearResults() {
    this.model.isCalculated = false;
    this.model.horizontalParams = this.model.verticalParams = null;
    if (this.horizResults) this.horizResults.innerHTML = '—';
    if (this.vertResults) this.vertResults.innerHTML = '—';
    if (this.btnApply) this.btnApply.disabled = true;
    const p = document.getElementById('calibDebugContent');
    if (p) p.innerHTML = '';
  }

  _applyToProject() {
    if (!this.model.isCalculated) return;
    window.appliedCalibration = {
      horizontal: this.model.horizontalParams,
      vertical: this.model.verticalParams,
      verticalModel: this.model.verticalModel,
      verticalUsedProjection: !!(this.model.verticalParams?.northSlopePpm != null),
      appliedAt: new Date().toISOString(),
    };
    this.model.appliedToProject = true;
    const hp = this.model.horizontalParams;
    const vp = this.model.verticalParams;
    if (this.calcErrorsEl) {
      const rotDeg = hp?.rotationDeg ?? hp?.rotation;
      const msg = [
        '✔ Calibration applied to project.',
        hp ? `H: scale=${hp.scale.toFixed(8)} (${hp.scalePpm != null ? hp.scalePpm.toFixed(1)+' ppm' : '?'}), rot=${rotDeg != null ? rotDeg.toFixed(6)+'°' : '?'}` : '',
        vp ? `V(${this.model.verticalModel}): Δh=${vp.c.toFixed(4)} m` + (vp.northSlopePpm != null ? `, N=${vp.northSlopePpm.toFixed(2)} ppm, E=${vp.eastSlopePpm.toFixed(2)} ppm` : '') : '',
      ].filter(Boolean).join('  ');
      this.calcErrorsEl.textContent = msg;
      this.calcErrorsEl.style.color = 'var(--good)';
    }
  }
}

// ── Bootstrap ─────────────────────────────────────────
document.addEventListener('DOMContentLoaded', () => {
  window.siteCalibUI = new SiteCalibrationUI();
});
