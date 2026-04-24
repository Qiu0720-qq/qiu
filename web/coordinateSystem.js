// coordinateSystem.js — Project Coordinate System
// Datums, Gauss-Kruger/TM projection, preset library, UI controller
// Exposes globals: BUILTIN_DATUMS, BUILTIN_CRS_PRESETS,
//                  blhToProjectCoords(), window.projectCRS

// ═══════════════════════════════════════════════════════
// § 1  Datum definitions
// ═══════════════════════════════════════════════════════

const BUILTIN_DATUMS = {
  CGCS2000: {
    code: 'CGCS2000', name: 'CGCS2000', epsg: 4490,
    ellipsoid: { name: 'CGCS2000', semiMajorAxis: 6378137.0, inverseFlattening: 298.257222101 },
  },
  BEIJING54: {
    code: 'BEIJING54', name: 'Beijing 1954', epsg: 4214,
    ellipsoid: { name: 'Krassowsky 1940', semiMajorAxis: 6378245.0, inverseFlattening: 298.3 },
  },
  XIAN80: {
    code: 'XIAN80', name: 'Xian 1980', epsg: 4610,
    ellipsoid: { name: 'IAG 1975', semiMajorAxis: 6378140.0, inverseFlattening: 298.257 },
  },
  WGS84: {
    code: 'WGS84', name: 'WGS84', epsg: 4326,
    ellipsoid: { name: 'WGS84', semiMajorAxis: 6378137.0, inverseFlattening: 298.257223563 },
  },
  LOCAL_SITE: {
    code: 'LOCAL_SITE', name: 'Local Site',
    ellipsoid: { name: 'Local', semiMajorAxis: 6378137.0, inverseFlattening: 298.257223563 },
    remark: 'No fixed national CRS, local project/site mode only',
  },
};

// ═══════════════════════════════════════════════════════
// § 2  Projection factory functions
// ═══════════════════════════════════════════════════════

function createGaussKruger3Projection(centralMeridian, zoneNumber) {
  return {
    code: 'GAUSS_KRUGER_3',
    name: `GK 3° / CM ${centralMeridian}°`,
    zoneWidth: 3, centralMeridian, zoneNumber,
    latitudeOfOrigin: 0, scaleFactor: 1, falseEasting: 500000, falseNorthing: 0,
  };
}

function createGaussKruger6Projection(centralMeridian, zoneNumber) {
  return {
    code: 'GAUSS_KRUGER_6',
    name: `GK 6° / CM ${centralMeridian}°`,
    zoneWidth: 6, centralMeridian, zoneNumber,
    latitudeOfOrigin: 0, scaleFactor: 1, falseEasting: 500000, falseNorthing: 0,
  };
}

const _PROJ_NONE = {
  code: 'NONE', name: 'None / Local Site',
  latitudeOfOrigin: 0, scaleFactor: 1, falseEasting: 0, falseNorthing: 0,
};

// ═══════════════════════════════════════════════════════
// § 3  Builtin CRS presets
// ═══════════════════════════════════════════════════════

// Helper to build a preset row
const _p = (id, name, datum, proj, heightMode, coordMode) => ({
  id, name, datum, projection: proj,
  height: { mode: heightMode }, coordMode, isBuiltin: true,
});

const BUILTIN_CRS_PRESETS = [
  // ── CGCS2000 / GK 3° ──────────────────────────────
  _p('cgcs2000-gk3-cm75',  'CGCS2000 / GK 3° / CM 75°',  BUILTIN_DATUMS.CGCS2000, createGaussKruger3Projection(75,  25), 'ELLIPSOIDAL', 'GRID'),
  _p('cgcs2000-gk3-cm78',  'CGCS2000 / GK 3° / CM 78°',  BUILTIN_DATUMS.CGCS2000, createGaussKruger3Projection(78,  26), 'ELLIPSOIDAL', 'GRID'),
  _p('cgcs2000-gk3-cm81',  'CGCS2000 / GK 3° / CM 81°',  BUILTIN_DATUMS.CGCS2000, createGaussKruger3Projection(81,  27), 'ELLIPSOIDAL', 'GRID'),
  _p('cgcs2000-gk3-cm84',  'CGCS2000 / GK 3° / CM 84°',  BUILTIN_DATUMS.CGCS2000, createGaussKruger3Projection(84,  28), 'ELLIPSOIDAL', 'GRID'),
  _p('cgcs2000-gk3-cm87',  'CGCS2000 / GK 3° / CM 87°',  BUILTIN_DATUMS.CGCS2000, createGaussKruger3Projection(87,  29), 'ELLIPSOIDAL', 'GRID'),
  _p('cgcs2000-gk3-cm90',  'CGCS2000 / GK 3° / CM 90°',  BUILTIN_DATUMS.CGCS2000, createGaussKruger3Projection(90,  30), 'ELLIPSOIDAL', 'GRID'),
  _p('cgcs2000-gk3-cm93',  'CGCS2000 / GK 3° / CM 93°',  BUILTIN_DATUMS.CGCS2000, createGaussKruger3Projection(93,  31), 'ELLIPSOIDAL', 'GRID'),
  _p('cgcs2000-gk3-cm96',  'CGCS2000 / GK 3° / CM 96°',  BUILTIN_DATUMS.CGCS2000, createGaussKruger3Projection(96,  32), 'ELLIPSOIDAL', 'GRID'),
  _p('cgcs2000-gk3-cm99',  'CGCS2000 / GK 3° / CM 99°',  BUILTIN_DATUMS.CGCS2000, createGaussKruger3Projection(99,  33), 'ELLIPSOIDAL', 'GRID'),
  _p('cgcs2000-gk3-cm102', 'CGCS2000 / GK 3° / CM 102°', BUILTIN_DATUMS.CGCS2000, createGaussKruger3Projection(102, 34), 'ELLIPSOIDAL', 'GRID'),
  _p('cgcs2000-gk3-cm105', 'CGCS2000 / GK 3° / CM 105°', BUILTIN_DATUMS.CGCS2000, createGaussKruger3Projection(105, 35), 'ELLIPSOIDAL', 'GRID'),
  _p('cgcs2000-gk3-cm108', 'CGCS2000 / GK 3° / CM 108°', BUILTIN_DATUMS.CGCS2000, createGaussKruger3Projection(108, 36), 'ELLIPSOIDAL', 'GRID'),
  _p('cgcs2000-gk3-cm111', 'CGCS2000 / GK 3° / CM 111°', BUILTIN_DATUMS.CGCS2000, createGaussKruger3Projection(111, 37), 'ELLIPSOIDAL', 'GRID'),
  _p('cgcs2000-gk3-cm114', 'CGCS2000 / GK 3° / CM 114°', BUILTIN_DATUMS.CGCS2000, createGaussKruger3Projection(114, 38), 'ELLIPSOIDAL', 'GRID'),
  _p('cgcs2000-gk3-cm117', 'CGCS2000 / GK 3° / CM 117°', BUILTIN_DATUMS.CGCS2000, createGaussKruger3Projection(117, 39), 'ELLIPSOIDAL', 'GRID'),
  _p('cgcs2000-gk3-cm120', 'CGCS2000 / GK 3° / CM 120°', BUILTIN_DATUMS.CGCS2000, createGaussKruger3Projection(120, 40), 'ELLIPSOIDAL', 'GRID'),
  _p('cgcs2000-gk3-cm123', 'CGCS2000 / GK 3° / CM 123°', BUILTIN_DATUMS.CGCS2000, createGaussKruger3Projection(123, 41), 'ELLIPSOIDAL', 'GRID'),
  _p('cgcs2000-gk3-cm126', 'CGCS2000 / GK 3° / CM 126°', BUILTIN_DATUMS.CGCS2000, createGaussKruger3Projection(126, 42), 'ELLIPSOIDAL', 'GRID'),
  _p('cgcs2000-gk3-cm129', 'CGCS2000 / GK 3° / CM 129°', BUILTIN_DATUMS.CGCS2000, createGaussKruger3Projection(129, 43), 'ELLIPSOIDAL', 'GRID'),
  _p('cgcs2000-gk3-cm132', 'CGCS2000 / GK 3° / CM 132°', BUILTIN_DATUMS.CGCS2000, createGaussKruger3Projection(132, 44), 'ELLIPSOIDAL', 'GRID'),
  _p('cgcs2000-gk3-cm135', 'CGCS2000 / GK 3° / CM 135°', BUILTIN_DATUMS.CGCS2000, createGaussKruger3Projection(135, 45), 'ELLIPSOIDAL', 'GRID'),
  // ── CGCS2000 / GK 6° ──────────────────────────────
  _p('cgcs2000-gk6-cm75',  'CGCS2000 / GK 6° / CM 75°',  BUILTIN_DATUMS.CGCS2000, createGaussKruger6Projection(75,  13), 'ELLIPSOIDAL', 'GRID'),
  _p('cgcs2000-gk6-cm81',  'CGCS2000 / GK 6° / CM 81°',  BUILTIN_DATUMS.CGCS2000, createGaussKruger6Projection(81,  14), 'ELLIPSOIDAL', 'GRID'),
  _p('cgcs2000-gk6-cm87',  'CGCS2000 / GK 6° / CM 87°',  BUILTIN_DATUMS.CGCS2000, createGaussKruger6Projection(87,  15), 'ELLIPSOIDAL', 'GRID'),
  _p('cgcs2000-gk6-cm93',  'CGCS2000 / GK 6° / CM 93°',  BUILTIN_DATUMS.CGCS2000, createGaussKruger6Projection(93,  16), 'ELLIPSOIDAL', 'GRID'),
  _p('cgcs2000-gk6-cm99',  'CGCS2000 / GK 6° / CM 99°',  BUILTIN_DATUMS.CGCS2000, createGaussKruger6Projection(99,  17), 'ELLIPSOIDAL', 'GRID'),
  _p('cgcs2000-gk6-cm105', 'CGCS2000 / GK 6° / CM 105°', BUILTIN_DATUMS.CGCS2000, createGaussKruger6Projection(105, 18), 'ELLIPSOIDAL', 'GRID'),
  _p('cgcs2000-gk6-cm111', 'CGCS2000 / GK 6° / CM 111°', BUILTIN_DATUMS.CGCS2000, createGaussKruger6Projection(111, 19), 'ELLIPSOIDAL', 'GRID'),
  _p('cgcs2000-gk6-cm117', 'CGCS2000 / GK 6° / CM 117°', BUILTIN_DATUMS.CGCS2000, createGaussKruger6Projection(117, 20), 'ELLIPSOIDAL', 'GRID'),
  _p('cgcs2000-gk6-cm123', 'CGCS2000 / GK 6° / CM 123°', BUILTIN_DATUMS.CGCS2000, createGaussKruger6Projection(123, 21), 'ELLIPSOIDAL', 'GRID'),
  _p('cgcs2000-gk6-cm129', 'CGCS2000 / GK 6° / CM 129°', BUILTIN_DATUMS.CGCS2000, createGaussKruger6Projection(129, 22), 'ELLIPSOIDAL', 'GRID'),
  _p('cgcs2000-gk6-cm135', 'CGCS2000 / GK 6° / CM 135°', BUILTIN_DATUMS.CGCS2000, createGaussKruger6Projection(135, 23), 'ELLIPSOIDAL', 'GRID'),
  // ── Beijing 1954 ──────────────────────────────────
  _p('beijing54-gk3-cm111', 'Beijing54 / GK 3° / CM 111°', BUILTIN_DATUMS.BEIJING54, createGaussKruger3Projection(111, 37), 'ELLIPSOIDAL', 'GRID'),
  _p('beijing54-gk3-cm114', 'Beijing54 / GK 3° / CM 114°', BUILTIN_DATUMS.BEIJING54, createGaussKruger3Projection(114, 38), 'ELLIPSOIDAL', 'GRID'),
  _p('beijing54-gk3-cm117', 'Beijing54 / GK 3° / CM 117°', BUILTIN_DATUMS.BEIJING54, createGaussKruger3Projection(117, 39), 'ELLIPSOIDAL', 'GRID'),
  _p('beijing54-gk3-cm120', 'Beijing54 / GK 3° / CM 120°', BUILTIN_DATUMS.BEIJING54, createGaussKruger3Projection(120, 40), 'ELLIPSOIDAL', 'GRID'),
  _p('beijing54-gk3-cm123', 'Beijing54 / GK 3° / CM 123°', BUILTIN_DATUMS.BEIJING54, createGaussKruger3Projection(123, 41), 'ELLIPSOIDAL', 'GRID'),
  _p('beijing54-gk6-cm111', 'Beijing54 / GK 6° / CM 111°', BUILTIN_DATUMS.BEIJING54, createGaussKruger6Projection(111, 19), 'ELLIPSOIDAL', 'GRID'),
  _p('beijing54-gk6-cm117', 'Beijing54 / GK 6° / CM 117°', BUILTIN_DATUMS.BEIJING54, createGaussKruger6Projection(117, 20), 'ELLIPSOIDAL', 'GRID'),
  _p('beijing54-gk6-cm123', 'Beijing54 / GK 6° / CM 123°', BUILTIN_DATUMS.BEIJING54, createGaussKruger6Projection(123, 21), 'ELLIPSOIDAL', 'GRID'),
  // ── Xian 1980 ─────────────────────────────────────
  _p('xian80-gk3-cm111', 'Xian80 / GK 3° / CM 111°', BUILTIN_DATUMS.XIAN80, createGaussKruger3Projection(111, 37), 'ELLIPSOIDAL', 'GRID'),
  _p('xian80-gk3-cm114', 'Xian80 / GK 3° / CM 114°', BUILTIN_DATUMS.XIAN80, createGaussKruger3Projection(114, 38), 'ELLIPSOIDAL', 'GRID'),
  _p('xian80-gk3-cm117', 'Xian80 / GK 3° / CM 117°', BUILTIN_DATUMS.XIAN80, createGaussKruger3Projection(117, 39), 'ELLIPSOIDAL', 'GRID'),
  _p('xian80-gk3-cm120', 'Xian80 / GK 3° / CM 120°', BUILTIN_DATUMS.XIAN80, createGaussKruger3Projection(120, 40), 'ELLIPSOIDAL', 'GRID'),
  _p('xian80-gk3-cm123', 'Xian80 / GK 3° / CM 123°', BUILTIN_DATUMS.XIAN80, createGaussKruger3Projection(123, 41), 'ELLIPSOIDAL', 'GRID'),
  _p('xian80-gk6-cm111', 'Xian80 / GK 6° / CM 111°', BUILTIN_DATUMS.XIAN80, createGaussKruger6Projection(111, 19), 'ELLIPSOIDAL', 'GRID'),
  _p('xian80-gk6-cm117', 'Xian80 / GK 6° / CM 117°', BUILTIN_DATUMS.XIAN80, createGaussKruger6Projection(117, 20), 'ELLIPSOIDAL', 'GRID'),
  _p('xian80-gk6-cm123', 'Xian80 / GK 6° / CM 123°', BUILTIN_DATUMS.XIAN80, createGaussKruger6Projection(123, 21), 'ELLIPSOIDAL', 'GRID'),
  // ── Local Site ────────────────────────────────────
  _p('local-site-none', 'Local Site / No Projection', BUILTIN_DATUMS.LOCAL_SITE, _PROJ_NONE, 'LOCAL_HEIGHT', 'LOCAL_SITE'),
];

// ═══════════════════════════════════════════════════════
// § 4  Gauss-Kruger (Transverse Mercator) forward projection
//      Standard series formulas, accurate to mm level for all China zones
// ═══════════════════════════════════════════════════════

/**
 * Project geodetic BLH → grid E/N using Gauss-Kruger (TM).
 * @param {number} B_deg  Latitude  (degrees)
 * @param {number} L_deg  Longitude (degrees)
 * @param {object} ellipsoid  { semiMajorAxis, inverseFlattening }
 * @param {object} proj       { centralMeridian, scaleFactor, falseEasting, falseNorthing }
 * @returns {{ E: number, N: number }}
 */
function _gaussKrugerForward(B_deg, L_deg, ellipsoid, proj) {
  const DEG = Math.PI / 180;
  const B  = B_deg * DEG;
  const l  = (L_deg - proj.centralMeridian) * DEG; // longitude offset from CM

  const a  = ellipsoid.semiMajorAxis;
  const f  = 1.0 / ellipsoid.inverseFlattening;
  const b  = a * (1 - f);
  const e2 = (a * a - b * b) / (a * a);   // first eccentricity²
  const ep2= (a * a - b * b) / (b * b);   // second eccentricity²
  const k0 = proj.scaleFactor;

  const sinB = Math.sin(B), cosB = Math.cos(B), tanB = Math.tan(B);
  const t = tanB, t2 = t*t, t4 = t2*t2, t6 = t2*t4;
  const eta2 = ep2 * cosB * cosB;
  const Nv = a / Math.sqrt(1 - e2 * sinB * sinB); // radius of curvature, prime vertical

  // Meridian arc from equator to B (6th-order series)
  const e4 = e2*e2, e6 = e4*e2;
  const A0 = 1 - e2/4 - 3*e4/64 - 5*e6/256;
  const A2 = 3/8  * (e2 + e4/4 + 15*e6/128);
  const A4 = 15/256 * (e4 + 3*e6/4);
  const A6 = 35*e6/3072;
  const M = a * (A0*B - A2*Math.sin(2*B) + A4*Math.sin(4*B) - A6*Math.sin(6*B));

  const l2=l*l, l3=l2*l, l4=l2*l2, l5=l4*l, l6=l4*l2, l7=l6*l, l8=l6*l2;
  const c2=cosB*cosB, c3=c2*cosB, c5=c3*c2, c7=c5*c2;

  const E = k0 * Nv * (
    cosB*l
    + c3*(1 - t2 + eta2)/6                                     * l3
    + c5*(5 - 18*t2 + t4 + 14*eta2 - 58*t2*eta2)/120          * l5
    + c7*(61 - 479*t2 + 179*t4 - t6)/5040                     * l7
  ) + proj.falseEasting;

  const N = k0 * (
    M
    + Nv*sinB*cosB/2                                           * l2
    + Nv*sinB*c3*(5 - t2 + 9*eta2 + 4*eta2*eta2)/24           * l4
    + Nv*sinB*c5*(61 - 58*t2 + t4 + 270*eta2 - 330*t2*eta2)/720 * l6
    + Nv*sinB*c7*(1385 - 3111*t2 + 543*t4 - t6)/40320         * l8
  ) + proj.falseNorthing;

  return { E, N };
}

// ═══════════════════════════════════════════════════════
// § 5  Public API — BLH → project coordinates
// ═══════════════════════════════════════════════════════

/**
 * Convert geodetic BLH to project grid coordinates using the active project CRS.
 * Source: B = latitude (deg), L = longitude (deg), H = ellipsoidal height (m)
 * Target: E = easting (m), N = northing (m), H = passed through
 *
 * Returns { E, N, H, label } on success, or { error: string } on failure.
 */
function blhToProjectCoords(B_deg, L_deg, H_m, crs) {
  if (!crs) return { error: 'Project CRS not set' };
  if (!crs.enabled) return { error: 'Project CRS not enabled' };
  if (crs.projection.code === 'NONE' || crs.coordMode === 'LOCAL_SITE') {
    return { error: 'Local Site / No Projection mode — BLH → grid conversion not available' };
  }
  if (crs.projection.centralMeridian == null) {
    return { error: 'Central Meridian not configured in project CRS' };
  }
  const { E, N } = _gaussKrugerForward(B_deg, L_deg, crs.datum.ellipsoid, crs.projection);
  return { E, N, H: H_m, label: crs.summaryLabel };
}

/** Build the display label for a CRS config */
function getProjectCRSSummary(crs) {
  if (!crs || !crs.enabled) return 'Not configured';
  return crs.summaryLabel || `${crs.datum.name} / ${crs.projection.name}`;
}

// ═══════════════════════════════════════════════════════
// § 6  Project CRS state (localStorage persistence)
// ═══════════════════════════════════════════════════════

const _CRS_STORAGE_KEY = 'rtkserver_project_crs';

function _makeLocalSiteDefault() {
  return {
    enabled: false,
    presetId: 'local-site-none',
    datum: BUILTIN_DATUMS.LOCAL_SITE,
    projection: _PROJ_NONE,
    height: { mode: 'LOCAL_HEIGHT' },
    coordMode: 'LOCAL_SITE',
    datumTransformEnabled: false,
    datumTransform: null,
    appliedSiteCalibrationId: null,
    summaryLabel: 'Local Site / No Projection',
  };
}

function _crsFromPreset(preset) {
  return {
    enabled: preset.coordMode !== 'LOCAL_SITE',
    presetId: preset.id,
    datum: preset.datum,
    projection: preset.projection,
    height: preset.height,
    coordMode: preset.coordMode,
    datumTransformEnabled: false,
    datumTransform: null,
    appliedSiteCalibrationId: null,
    summaryLabel: preset.name,
  };
}

function loadProjectCRS() {
  try {
    const raw = localStorage.getItem(_CRS_STORAGE_KEY);
    if (raw) return JSON.parse(raw);
  } catch (_) {}
  return _makeLocalSiteDefault();
}

function saveProjectCRS(crs) {
  localStorage.setItem(_CRS_STORAGE_KEY, JSON.stringify(crs));
  window.projectCRS = crs;
  // Notify other modules
  document.dispatchEvent(new CustomEvent('projectCRSChanged', { detail: crs }));
}

// ═══════════════════════════════════════════════════════
// § 7  UI Controller
// ═══════════════════════════════════════════════════════

class ProjectCRSDialog {
  constructor() {
    this._modal = document.getElementById('modalProjectCRS');
    if (!this._modal) return;
    this._summary = document.getElementById('crsSummaryDisplay');
    this._bind();
    this._populatePresets();
    this._loadCurrent();
    this._updateInlineSummary();
  }

  _bind() {
    document.getElementById('btnProjectCRS')
      ?.addEventListener('click', () => this._modal.classList.add('modal-open'));
    document.getElementById('btnCRSApply')
      ?.addEventListener('click', () => this._apply());
    document.getElementById('crsPresetSelect')
      ?.addEventListener('change', (e) => this._onPresetSelect(e.target.value));

    // Manual controls → update preview
    ['crsDatumCode', 'crsZoneWidth', 'crsCentralMeridian', 'crsHeightMode']
      .forEach(id => document.getElementById(id)
        ?.addEventListener('input', () => this._updatePreview()));
    ['crsDatumCode', 'crsZoneWidth', 'crsHeightMode']
      .forEach(id => document.getElementById(id)
        ?.addEventListener('change', () => {
          this._onZoneWidthChange();
          this._updatePreview();
        }));

    // React to external CRS changes
    document.addEventListener('projectCRSChanged', () => this._updateInlineSummary());
  }

  _populatePresets() {
    const sel = document.getElementById('crsPresetSelect');
    if (!sel) return;
    const groups = {};
    BUILTIN_CRS_PRESETS.forEach(p => {
      const g = p.datum.name;
      if (!groups[g]) groups[g] = [];
      groups[g].push(p);
    });
    sel.innerHTML = '<option value="">— Select preset —</option>';
    Object.entries(groups).forEach(([gname, presets]) => {
      const og = document.createElement('optgroup');
      og.label = gname;
      presets.forEach(p => {
        const o = document.createElement('option');
        o.value = p.id;
        o.textContent = p.name;
        og.appendChild(o);
      });
      sel.appendChild(og);
    });
  }

  _loadCurrent() {
    const crs = window.projectCRS;
    if (!crs) return;
    // Preset selector
    const sel = document.getElementById('crsPresetSelect');
    if (sel && crs.presetId) sel.value = crs.presetId;
    // Manual fields
    this._setField('crsDatumCode', crs.datum?.code || 'CGCS2000');
    const zw = crs.projection?.zoneWidth ?? (crs.projection?.code === 'NONE' ? '0' : '3');
    this._setField('crsZoneWidth', String(zw));
    this._setField('crsCentralMeridian', crs.projection?.centralMeridian ?? '');
    this._setField('crsHeightMode', crs.height?.mode || 'ELLIPSOIDAL');
    this._onZoneWidthChange();
    this._updatePreview();
  }

  _setField(id, val) {
    const el = document.getElementById(id);
    if (el) el.value = val;
  }

  _onPresetSelect(presetId) {
    const preset = BUILTIN_CRS_PRESETS.find(p => p.id === presetId);
    if (!preset) return;
    this._setField('crsDatumCode', preset.datum.code);
    this._setField('crsZoneWidth', String(preset.projection.zoneWidth ?? 0));
    this._setField('crsCentralMeridian', preset.projection.centralMeridian ?? '');
    this._setField('crsHeightMode', preset.height.mode);
    this._onZoneWidthChange();
    this._updatePreview();
  }

  _onZoneWidthChange() {
    const zw = document.getElementById('crsZoneWidth')?.value;
    const cmField = document.getElementById('crsCMField');
    if (cmField) cmField.style.opacity = (zw === '0') ? '0.4' : '1';
    const cmInput = document.getElementById('crsCentralMeridian');
    if (cmInput) cmInput.disabled = (zw === '0');
  }

  _buildCRS() {
    const datumCode = document.getElementById('crsDatumCode')?.value || 'CGCS2000';
    const zoneWidth = parseInt(document.getElementById('crsZoneWidth')?.value || '3');
    const cm = parseFloat(document.getElementById('crsCentralMeridian')?.value || '0');
    const heightMode = document.getElementById('crsHeightMode')?.value || 'ELLIPSOIDAL';
    const presetId = document.getElementById('crsPresetSelect')?.value || null;

    const datum = BUILTIN_DATUMS[datumCode] || BUILTIN_DATUMS.CGCS2000;

    let proj, coordMode;
    if (zoneWidth === 3) {
      proj = createGaussKruger3Projection(cm);
      coordMode = 'GRID';
    } else if (zoneWidth === 6) {
      proj = createGaussKruger6Projection(cm);
      coordMode = 'GRID';
    } else {
      proj = _PROJ_NONE;
      coordMode = 'LOCAL_SITE';
    }

    const summaryLabel = zoneWidth === 0
      ? 'Local Site / No Projection'
      : `${datum.name} / ${proj.name}`;

    return {
      enabled: coordMode !== 'LOCAL_SITE',
      presetId: presetId || null,
      datum,
      projection: proj,
      height: { mode: heightMode },
      coordMode,
      datumTransformEnabled: false,
      datumTransform: null,
      appliedSiteCalibrationId: null,
      summaryLabel,
    };
  }

  _updatePreview() {
    const box = document.getElementById('crsSummaryPreview');
    if (!box) return;
    try {
      const crs = this._buildCRS();
      const zw = document.getElementById('crsZoneWidth')?.value;
      const cm = document.getElementById('crsCentralMeridian')?.value;
      box.textContent = crs.summaryLabel;
      box.className = 'crs-summary-box ' + (zw !== '0' && cm ? 'crs-ok' : 'crs-local');
    } catch (_) {
      box.textContent = '—';
    }
  }

  _apply() {
    const crs = this._buildCRS();
    saveProjectCRS(crs);
    this._updateInlineSummary();
    this._modal.classList.remove('modal-open');
  }

  _updateInlineSummary() {
    if (!this._summary) return;
    const crs = window.projectCRS;
    if (!crs || !crs.enabled) {
      this._summary.textContent = 'Not configured (Local Site)';
      this._summary.className = 'crs-inline-summary';
    } else {
      this._summary.textContent = crs.summaryLabel;
      this._summary.className = 'crs-inline-summary crs-active';
    }
  }
}

// ── Bootstrap ─────────────────────────────────────────
document.addEventListener('DOMContentLoaded', () => {
  window.projectCRS = loadProjectCRS();
  window.projectCRSDialog = new ProjectCRSDialog();
});
