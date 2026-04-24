// pointLibrary.js — Project-level survey point repository
//
// Storage: localStorage, one key per project:
//   "rtkserver_pl_v1_<projectId>"  →  JSON array of SurveyPointRecord
//
// Public API (via window.PointLibrary):
//   createPoint(projectId, data)              → record | throws
//   updatePoint(pointId, patch)               → record | throws
//   deletePoint(pointId)                      → void   (soft-delete)
//   getPointById(pointId)                     → record | null
//   getPointsByProject(projectId)             → record[]  (non-deleted)
//   existsPointName(projectId, pointName)     → boolean
//   getAllRaw(projectId)                       → record[]  (including deleted)
//
// Events fired on document:
//   pointLibraryChanged  →  { detail: { projectId, action, record, total } }

(function () {
  'use strict';

  // ── Storage helpers ──────────────────────────────────────────────────────

  const _STORAGE_PREFIX = 'rtkserver_pl_v1_';

  function _key(projectId) {
    return _STORAGE_PREFIX + (projectId || 'default');
  }

  function _load(projectId) {
    try {
      const raw = localStorage.getItem(_key(projectId));
      return raw ? JSON.parse(raw) : [];
    } catch (_) { return []; }
  }

  function _save(projectId, records) {
    localStorage.setItem(_key(projectId), JSON.stringify(records));
  }

  // ── ID generator ─────────────────────────────────────────────────────────

  let _seq = 0;
  function _genId() {
    return `MP_${Date.now()}_${++_seq}`;
  }

  // ── Validation ───────────────────────────────────────────────────────────

  const REQUIRED_FIELDS = ['pointName', 'e', 'n', 'h', 'source', 'pointType', 'measuredAt'];

  function _validate(data) {
    for (const f of REQUIRED_FIELDS) {
      if (data[f] == null || data[f] === '') {
        throw new Error(`Missing required field: ${f}`);
      }
    }
    if (isNaN(Number(data.e)) || isNaN(Number(data.n)) || isNaN(Number(data.h))) {
      throw new Error('E, N, H must be valid numbers');
    }
  }

  // ── Notify listeners ─────────────────────────────────────────────────────

  function _notify(projectId, action, record, allRecords) {
    const total = allRecords.filter(r => !r.isDeleted).length;
    document.dispatchEvent(new CustomEvent('pointLibraryChanged', {
      detail: { projectId, action, record, total },
    }));
  }

  // ── Repository methods ───────────────────────────────────────────────────

  /**
   * Create and persist a new survey point record.
   * @param {string} projectId
   * @param {object} data  — all SurveyPointRecord fields except id/createdAt/updatedAt
   * @returns {object} the saved record (with generated id and timestamps)
   * @throws {Error} if validation fails or point name already exists
   */
  function createPoint(projectId, data) {
    if (!projectId) throw new Error('projectId is required');
    _validate(data);

    const pId = String(projectId);
    const records = _load(pId);

    // Duplicate name check (case-insensitive, non-deleted only)
    const nameLower = String(data.pointName).trim().toLowerCase();
    const duplicate = records.find(
      r => !r.isDeleted && r.pointName.trim().toLowerCase() === nameLower
    );
    if (duplicate) {
      throw new Error(`Point name "${data.pointName}" already exists in this project`);
    }

    const now = new Date().toISOString();
    const record = {
      // generated
      id:         _genId(),
      projectId:  pId,
      createdAt:  now,
      updatedAt:  now,
      isDeleted:  false,

      // required fields from caller
      pointName:  String(data.pointName).trim(),
      pointType:  data.pointType  || 'RTS_MEASURED',
      source:     data.source     || 'RTS',
      e:          Number(data.e),
      n:          Number(data.n),
      h:          Number(data.h),
      measuredAt: data.measuredAt || now,

      // optional / provenance
      coordTime:             data.coordTime             ?? null,
      measureCommand:        data.measureCommand        ?? null,
      getCoordCommand:       data.getCoordCommand       ?? null,
      lastRc:                data.lastRc                ?? null,
      rawResponseAscii:      data.rawResponseAscii      ?? null,
      rawResponseHex:        data.rawResponseHex        ?? null,
      instrumentId:          data.instrumentId          ?? null,
      instrumentType:        data.instrumentType        ?? null,
      targetHeight:          data.targetHeight          ?? null,
      code:                  data.code                  ?? null,
      description:           data.description           ?? null,
      note:                  data.note                  ?? null,
      jobId:                 data.jobId                 ?? null,
      coordinateSystemSummary: data.coordinateSystemSummary ?? null,
      calibrationApplied:    data.calibrationApplied    ?? false,
    };

    records.push(record);
    _save(pId, records);
    _notify(pId, 'create', record, records);
    return record;
  }

  /**
   * Update fields on an existing record.
   * @param {string} pointId
   * @param {object} patch  — fields to merge in
   * @returns {object} the updated record
   */
  function updatePoint(pointId, patch) {
    // Search across all projects (id is globally unique)
    for (const key of Object.keys(localStorage)) {
      if (!key.startsWith(_STORAGE_PREFIX)) continue;
      let records;
      try { records = JSON.parse(localStorage.getItem(key)) || []; } catch (_) { continue; }
      const idx = records.findIndex(r => r.id === pointId);
      if (idx === -1) continue;

      const projectId = key.slice(_STORAGE_PREFIX.length);
      records[idx] = { ...records[idx], ...patch, updatedAt: new Date().toISOString() };
      _save(projectId, records);
      _notify(projectId, 'update', records[idx], records);
      return records[idx];
    }
    throw new Error(`Point not found: ${pointId}`);
  }

  /**
   * Soft-delete a point (isDeleted = true).
   */
  function deletePoint(pointId) {
    updatePoint(pointId, { isDeleted: true });
  }

  /**
   * Find one record by id across all projects.
   */
  function getPointById(pointId) {
    for (const key of Object.keys(localStorage)) {
      if (!key.startsWith(_STORAGE_PREFIX)) continue;
      let records;
      try { records = JSON.parse(localStorage.getItem(key)) || []; } catch (_) { continue; }
      const found = records.find(r => r.id === pointId);
      if (found) return found;
    }
    return null;
  }

  /**
   * Get all non-deleted points for a project, sorted by measuredAt descending.
   */
  function getPointsByProject(projectId) {
    return _load(String(projectId))
      .filter(r => !r.isDeleted)
      .sort((a, b) => (b.measuredAt > a.measuredAt ? 1 : -1));
  }

  /**
   * Check whether a point name already exists in the project (case-insensitive).
   */
  function existsPointName(projectId, pointName) {
    const nameLower = String(pointName).trim().toLowerCase();
    return _load(String(projectId)).some(
      r => !r.isDeleted && r.pointName.trim().toLowerCase() === nameLower
    );
  }

  /**
   * Get all records including deleted ones (for export / audit).
   */
  function getAllRaw(projectId) {
    return _load(String(projectId));
  }

  // ── Expose as singleton ──────────────────────────────────────────────────

  window.PointLibrary = {
    createPoint,
    updatePoint,
    deletePoint,
    getPointById,
    getPointsByProject,
    existsPointName,
    getAllRaw,
  };

  // Default project id helper — other modules read window.currentProjectId
  if (!window.currentProjectId) window.currentProjectId = 'default';

})();
