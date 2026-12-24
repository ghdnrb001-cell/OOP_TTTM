/* BaDu Mall V9.5 - Live API Client Bridge connecting the UI to OOP Backend + SQLite 3NF */
(function () {
  'use strict';

  const ROLE_USERNAMES = {
    admin: 'admin',
    manager: 'director',
    lease: 'leasing',
    bill: 'accountant',
    cskh: 'service_desk',
    fmcoord: 'fm_dispatch',
    tech: 'technician',
    supervisor: 'fm_supervisor',
    marketing: 'marketing',
  };

  let staffToken = sessionStorage.getItem('badu_staff_token') || '';
  let tenantToken = sessionStorage.getItem('badu_tenant_token') || '';
  let staffUsername = sessionStorage.getItem('badu_staff_user') || 'admin';
  let initialized = false;
  const UI_STATE_KEY = 'badu_ui_state';

  function saveUiState() {
    try {
      sessionStorage.setItem(UI_STATE_KEY, JSON.stringify({
        mode: window.mode || 'public',
        role: window.role || 'admin',
        page: window.page || 'dashboard',
        tp: window.tp || 'overview',
        pubPage: window.pubPage || 'home',
        tenantId: window.tenantId || '',
        floor: window.floor || 1,
        mapFloor: window.mapFloor || 1,
        report: window.report || 'BC5',
        activeTechnician: window.activeTechnician || '',
      }));
    } catch (_) {}
  }

  function restoreUiState() {
    try {
      const raw = sessionStorage.getItem(UI_STATE_KEY);
      if (!raw) return;
      const st = JSON.parse(raw);
      if (st.mode) window.mode = st.mode;
      if (st.role) window.role = st.role;
      if (st.page) window.page = st.page;
      if (st.tp) window.tp = st.tp;
      if (st.pubPage) window.pubPage = st.pubPage;
      if (typeof st.tenantId === 'string') window.tenantId = st.tenantId;
      if (st.floor) window.floor = Number(st.floor);
      if (st.mapFloor) window.mapFloor = Number(st.mapFloor);
      if (st.report) window.report = st.report;
      if (st.activeTechnician) window.activeTechnician = st.activeTechnician;
      const roleSelect = document.getElementById('role');
      if (roleSelect && window.role) roleSelect.value = window.role;
    } catch (_) {}
  }

  function activeToken(portalMode) {
    const m = portalMode || window.mode;
    if (m === 'tenant') return tenantToken;
    if (m === 'admin') return staffToken;
    return '';
  }

  async function apiRequest(method, url, body, portalMode, _retried = false) {
    const effectiveMode = portalMode || window.mode;
    const headers = { 'Content-Type': 'application/json' };
    const tok = activeToken(effectiveMode);
    if (tok) headers['X-Auth-Token'] = tok;

    const opts = { method, headers, cache: 'no-store' };
    if (body !== undefined && body !== null && method !== 'GET') {
      opts.body = JSON.stringify(body);
    }

    const res = await fetch(url, opts);
    const contentType = res.headers.get('content-type') || '';
    if (!res.ok) {
      let errMsg = `Lỗi HTTP ${res.status}`;
      let errField = null;
      if (contentType.includes('application/json')) {
        const data = await res.json();
        errMsg = data.error || errMsg;
        errField = data.field || null;
      }
      if (!_retried && effectiveMode === 'admin' && res.status === 403 && errMsg.includes('Phiên đăng nhập không hợp lệ')) {
        await ensureStaffSession(window.role || 'admin');
        return apiRequest(method, url, body, portalMode, true);
      }
      const err = new Error(errMsg);
      if (errField) err.qField = errField;
      throw err;
    }
    if (contentType.includes('application/json')) {
      return await res.json();
    }
    return res;
  }

  function applyServerState(state) {
    if (!state || !state.spaces) return;
    window.db = Object.assign({}, window.db || {}, state, {
      v6Ready: true,
      qSeed7: true,
      qSeedOverdue7: true,
      readNotifications: window.db?.readNotifications || {},
    });
    window.qStorageIssue = '';
    window.qStorageBlocked = false;
    try {
      const serialized = JSON.stringify(window.db);
      window.qLoadedRaw = serialized;
      window.qLastCommitted = JSON.parse(serialized);
    } catch (_) {}
  }

  async function ensureStaffSession(targetRole) {
    const username = ROLE_USERNAMES[targetRole || window.role || 'admin'] || 'admin';
    const data = await apiRequest('POST', '/api/auth/staff-login', {
      username,
      password: 'demo123',
    }, 'public');
    staffToken = data.token;
    staffUsername = data.username;
    sessionStorage.setItem('badu_staff_token', staffToken);
    sessionStorage.setItem('badu_staff_user', staffUsername);
    return data;
  }

  async function bootstrapFromServer() {
    try {
      restoreUiState();
      const state = await apiRequest('GET', '/api/bootstrap', null, 'public');
      applyServerState(state);
      if (window.mode === 'admin') {
        let valid = false;
        if (staffToken) {
          try {
            const chk = await apiRequest('GET', '/api/auth/session', null, 'admin');
            valid = !!chk.valid && chk.role === (window.role || 'admin');
          } catch (_) {
            valid = false;
          }
        }
        if (!valid) {
          await ensureStaffSession(window.role || 'admin');
        }
      } else if (window.mode === 'tenant' && window.tenantId) {
        let valid = false;
        if (tenantToken) {
          try {
            const chk = await apiRequest('GET', '/api/auth/session', null, 'tenant');
            valid = !!chk.valid && chk.tenantId === window.tenantId;
          } catch (_) {
            valid = true; // Fallback if server was not restarted yet
          }
        }
        if (!valid) {
          tenantToken = '';
          sessionStorage.removeItem('badu_tenant_token');
          window.tenantId = '';
          window.tp = 'login';
          saveUiState();
          window.notify('Phiên đăng nhập đã hết hạn, vui lòng đăng nhập lại.');
        }
      }
      initialized = true;
    } catch (err) {
      window.notify('Không kết nối được backend: ' + err.message);
    } finally {
      window.render();
    }
  }

  window.__BADU_SERVER_SYNC = true;
  // Replace save() so localStorage quota limits never block server-persisted transactions
  window.save = function () {
    return true;
  };

  // Override modal() to natively support async API callbacks with validation & server error reporting
  window.modal = function (title, body, action, callback) {
    const actor = { mode: window.mode, role: window.role, tenantId: window.tenantId };
    const opener = document.activeElement;
    const bodyNode = document.getElementById('modalBody');
    let needsReopen = false;
    document.getElementById('modalTitle').textContent = title;
    bodyNode.innerHTML = body + '<div id="modalError" class="error" role="alert" tabindex="-1"></div>';
    const confirmBtn = document.getElementById('confirmBtn');
    confirmBtn.textContent = action || 'Lưu';
    confirmBtn.style.display = callback ? '' : 'none';
    confirmBtn.disabled = false;

    const clearFieldError = (control) => {
      if (!control?.removeAttribute) return;
      control.removeAttribute('aria-invalid');
      const descriptions = (control.getAttribute('aria-describedby') || '')
        .split(/\s+/)
        .filter((x) => x && x !== 'modalError');
      if (descriptions.length) control.setAttribute('aria-describedby', descriptions.join(' '));
      else control.removeAttribute('aria-describedby');
    };
    const clearEditedError = (event) => {
      clearFieldError(event.target);
      if (!needsReopen) document.getElementById('modalError').textContent = '';
    };
    bodyNode.oninput = clearEditedError;
    bodyNode.onchange = clearEditedError;

    confirmBtn.onclick = async () => {
      if (confirmBtn.disabled || !window.dialog.open) return;
      try {
        document.getElementById('modalError').textContent = '';
        for (const control of bodyNode.querySelectorAll('input,select,textarea')) clearFieldError(control);
        window.req(
          actor.mode === window.mode && actor.role === window.role && actor.tenantId === window.tenantId,
          'Người dùng đã thay đổi. Đóng và mở lại biểu mẫu.'
        );
        const invalid = [...bodyNode.querySelectorAll('input,select,textarea')].find(
          (el) => el.willValidate && !el.checkValidity()
        );
        if (invalid) {
          throw window.qFieldError(
            invalid.id,
            invalid.validity?.valueMissing
              ? 'Vui lòng điền trường bắt buộc này.'
              : invalid.validationMessage || 'Kiểm tra lại dữ liệu nhập.'
          );
        }
        confirmBtn.disabled = true;
        await callback();
        window.dialog.close();
        window.render();
        if (opener?.isConnected) opener.focus();
      } catch (err) {
        confirmBtn.disabled = false;
        document.getElementById('modalError').textContent = err.message;
        const control = err.qField ? window.qField(err.qField) : null;
        if (control) {
          control.setAttribute('aria-invalid', 'true');
          const descriptions = new Set((control.getAttribute('aria-describedby') || '').split(/\s+/).filter(Boolean));
          descriptions.add('modalError');
          control.setAttribute('aria-describedby', [...descriptions].join(' '));
          control.focus();
        } else {
          document.getElementById('modalError').focus();
        }
      }
    };

    window.dialog.setAttribute('aria-labelledby', 'modalTitle');
    window.dialog.showModal();
    if (typeof window.qEnhanceForms === 'function') window.qEnhanceForms();
  };

  // --- Portal & Role Authentication ---
  const origSwitchPortal = window.switchPortal;
  window.switchPortal = async function (m) {
    if (m === 'admin') {
      try {
        await ensureStaffSession('admin');
      } catch (err) {
        window.notify(err.message);
      }
    }
    origSwitchPortal(m);
    saveUiState();
  };

  const origSwitchRole = window.switchRole;
  window.switchRole = async function (v) {
    try {
      await ensureStaffSession(v);
      origSwitchRole(v);
      saveUiState();
      window.notify('Đã đăng nhập vai trò (PBKDF2 Verified): ' + v);
    } catch (err) {
      window.notify('Không thể chuyển vai trò: ' + err.message);
    }
  };

  const origGo = window.go;
  window.go = function (p) {
    const res = origGo(p);
    saveUiState();
    return res;
  };
  const origTenantGo = window.tenantGo;
  window.tenantGo = function (p) {
    const res = origTenantGo(p);
    saveUiState();
    return res;
  };
  const origPublicGo = window.publicGo;
  window.publicGo = function (p) {
    const res = origPublicGo(p);
    saveUiState();
    return res;
  };

  window.tenantLogin = async function () {
    try {
      const tid = window.val('loginTenant');
      const password = window.val('loginPass');
      const res = await apiRequest('POST', '/api/auth/tenant-login', { tenantId: tid, password }, 'public');
      tenantToken = res.token;
      sessionStorage.setItem('badu_tenant_token', tenantToken);
      window.tenantId = res.tenantId;
      window.tp = 'overview';
      saveUiState();
      const state = await apiRequest('GET', '/api/bootstrap', null, 'public');
      applyServerState(state);
      window.render();
      window.notify('Đã đăng nhập bảo mật: ' + res.displayName);
    } catch (err) {
      window.notify(err.message);
    }
  };

  const origLogout = window.tenantLogout;
  window.tenantLogout = async function () {
    try {
      if (tenantToken) await apiRequest('POST', '/api/auth/logout', {}, 'tenant');
    } catch (_) {}
    tenantToken = '';
    sessionStorage.removeItem('badu_tenant_token');
    origLogout();
    saveUiState();
  };

  // --- TV1: Spaces, Map, Tenants, Leases, Handover, Applications, Renewals ---
  window.v5Edit = function (key) {
    window.guard('map');
    const u = window.db.mapV5.find((x) => x.key === key);
    window.req(u, 'Vị trí không còn tồn tại.');
    const s = u.spaceId ? window.space(u.spaceId) : null;
    window.req(s || u.kind === 'reserve', 'Tiện ích không phải là mặt bằng cho thuê.');
    const hasHistory = s && window.db.leases.some((l) => l.items.some((i) => i.space === s.id));
    const suggestion = `${u.zone}${u.floor}-NEW${String(window.db.spaces.filter((sp) => sp.floor === u.floor).length + 1).padStart(2, '0')}`;
    window.modal(
      s ? 'Chỉnh sửa gian ' + s.id : 'Tạo gian tại ' + u.key,
      `<p class="note">Tầng ${u.floor} · Khu ${u.zone} · lưu vào CSDL SQLite 3NF.</p><div class="grid2">${window.field('Mã gian', window.input('v5code', s ? s.id : suggestion, 'text', s ? 'disabled' : ''))}${window.field('Loại gian', window.options('v5kind', [['retail', 'Gian bán lẻ'], ['food', 'Ẩm thực'], ['anchor', 'Gian chủ lực'], ['kiosk', 'Kiosk']], s ? u.kind : u.h < 55 ? 'kiosk' : 'retail'))}${window.field('Diện tích (m²)', window.input('v5area', s ? s.area : u.h < 55 ? 18 : 80, 'number', hasHistory ? 'disabled' : 'min="1"'))}${window.field('Đơn giá (đ/m²/tháng)', window.input('v5rate', s ? s.rate : 100000, 'number', 'min="1"'))}</div>${window.field('Tên / mô tả vị trí', window.input('v5label', s ? u.label || '' : ''))}<label class="checkrow"><input id="v5off" type="checkbox" ${s?.off ? 'checked' : ''} ${hasHistory ? 'disabled' : ''}>Không khả dụng</label>`,
      'Lưu gian',
      async () => {
        const code = window.val('v5code').toUpperCase();
        const state = await apiRequest('POST', `/api/map-units/${encodeURIComponent(u.key)}/space`, {
          code,
          kind: window.val('v5kind'),
          area: window.nval('v5area'),
          rate: window.nval('v5rate'),
          off: document.getElementById('v5off').checked,
          label: window.val('v5label'),
        });
        applyServerState(state);
        window.mapAdd = false;
        window.mapStatus = 'all';
        window.selectedKey = u.key;
        window.notify('Đã lưu gian ' + code + ' vào CSDL.');
      }
    );
  };

  window.qToggleSpace = function (k) {
    window.guard('map');
    const sp = window.space(k);
    if (!sp) return;
    const next = !sp.off;
    window.confirmAction((next ? 'Ngừng khai thác ' : 'Mở khai thác ') + k, 'Cập nhật vào SQLite và giữ nguyên lịch sử.', 'Xác nhận', async (reason) => {
      const state = await apiRequest('POST', `/api/spaces/${encodeURIComponent(k)}/toggle-off`, { reason });
      applyServerState(state);
      window.notify((next ? 'Ngừng' : 'Mở') + ' khai thác ' + k);
    });
  };

  window.qDeleteSpace = function (k) {
    window.guard('map');
    window.confirmAction('Xóa gian ' + k, 'Xóa khỏi CSDL và trả vị trí về ô dự phòng.', 'Xóa gian', async (reason) => {
      const state = await apiRequest('DELETE', `/api/spaces/${encodeURIComponent(k)}?reason=${encodeURIComponent(reason)}`);
      applyServerState(state);
      window.notify('Đã xóa gian ' + k);
    });
  };

  window.editTenant = function (k) {
    window.guard('tenants');
    const t = k ? window.db.tenants.find((x) => x.id === k) : { name: '', tax: '', industry: '', email: '' };
    window.modal(
      k ? 'Hồ sơ khách thuê ' + k : 'Thêm khách thuê',
      `<div class="grid2">${window.field('Tên doanh nghiệp / thương hiệu', window.input('name', t.name, 'text', 'maxlength="100"'))}${window.field('Mã số thuế', window.input('tax', t.tax, 'text', 'maxlength="13" inputmode="numeric"'))}${window.field('Ngành hàng', window.input('industry', t.industry, 'text', 'maxlength="100"'))}${window.field('Email liên hệ', window.input('email', t.email, 'email', 'maxlength="254"'))}</div><h3 class="b95formtitle">Thông tin pháp lý và người đại diện</h3>${window.b95Fields(t, window.b95Legal, 'b95a')}<h3 class="b95formtitle">Người liên hệ tại gian hàng</h3>${window.b95Fields(t, window.b95Contact.filter(([key]) => key !== 'email'), 'b95a')}<h3 class="b95formtitle">Lịch sử hợp đồng</h3>${window.table(['Mã', 'Trạng thái'], window.db.leases.filter((l) => k && l.tenant === k).map((l) => [l.id, window.sb(l.status)]))}`,
      'Lưu hồ sơ',
      async () => {
        const extra = { ...window.b95Read(window.b95Legal, 'b95a'), ...window.b95Read(window.b95Contact.filter(([key]) => key !== 'email'), 'b95a') };
        const payload = { id: k || '', name: window.val('name'), tax: window.val('tax'), industry: window.val('industry'), email: window.val('email'), ...extra };
        const state = await apiRequest('POST', '/api/tenants', payload);
        applyServerState(state);
        window.notify('Đã lưu khách thuê ' + payload.name);
      }
    );
  };

  window.saveProfile = function () {
    const t = window.qRequireTenant();
    window.modal(
      'Cập nhật thông tin liên hệ',
      `<p class="muted">${window.e(t.name)} · ${window.e(t.id)}.</p>${window.b95Fields(t, window.b95Contact, 'b95p')}`,
      'Lưu thay đổi',
      async () => {
        const values = window.b95Read(window.b95Contact, 'b95p');
        const state = await apiRequest('PUT', '/api/tenant/profile', values);
        applyServerState(state);
        window.notify('Đã cập nhật thông tin liên hệ.');
      }
    );
  };

  window.qToggleTenant = function (k) {
    window.guard('tenants');
    const t = window.db.tenants.find((x) => x.id === k);
    if (!t) return;
    window.confirmAction((!t.inactive ? 'Ngừng ' : 'Mở lại ') + t.name, 'Cập nhật trạng thái tài khoản khách thuê trong CSDL.', 'Xác nhận', async (reason) => {
      const state = await apiRequest('POST', `/api/tenants/${encodeURIComponent(k)}/toggle-active`, { reason });
      applyServerState(state);
      window.notify('Đã cập nhật trạng thái khách thuê ' + k);
    });
  };

  window.qDeleteTenant = function (k) {
    window.guard('tenants');
    const t = window.db.tenants.find((x) => x.id === k);
    if (!t) return;
    window.confirmAction('Xóa khách thuê ' + t.name, 'Chỉ xóa hồ sơ chưa phát sinh nghiệp vụ.', 'Xóa hồ sơ', async (reason) => {
      const state = await apiRequest('DELETE', `/api/tenants/${encodeURIComponent(k)}?reason=${encodeURIComponent(reason)}`);
      applyServerState(state);
      window.notify('Đã xóa khách ' + k);
    });
  };

  window.newLease = function (k) {
    window.guard('leases');
    const existing = k ? window.lease(k) : null;
    window.qDraftContext = existing ? window.clone(existing) : null;
    window.modal(
      k ? 'Sửa bản nháp ' + k : 'Lập hợp đồng thuê',
      `<div class="grid2">${window.field('Khách thuê', window.options('tenant', window.db.tenants.filter((t) => !t.inactive).map((t) => [t.id, t.name]), existing?.tenant || ''))}${window.field('Chính sách giá', window.options('policy', [...(existing ? [['snapshot', 'Giữ giá đã lưu; gian bổ sung theo giá cơ sở']] : []), ['standard', 'Tiêu chuẩn'], ['early', 'Early Bird -10% (≤12 tháng)'], ['long', 'Dài hạn -15% (>36 tháng)']], existing ? 'snapshot' : 'standard'))}${window.field('Bắt đầu', window.input('start', existing?.start || '2026-11-01', 'date'))}${window.field('Kết thúc', window.input('end', existing?.end || '2026-11-30', 'date'))}</div><h3>Danh sách mặt bằng thuê</h3><input id="leaseSearch" placeholder="Lọc mã gian…" oninput="for(const r of this.nextElementSibling.querySelectorAll('tbody tr'))r.hidden=!r.textContent.toLowerCase().includes(this.value.toLowerCase())">${window.table(['Chọn', 'Gian', 'Hiện trạng', 'Diện tích', 'Giá cơ sở / tháng'], window.db.spaces.filter((s) => !s.off).map((s) => [`<input type="checkbox" class="pick" value="${window.e(s.id)}" ${existing?.items.some((i) => i.space === s.id) ? 'checked' : ''} onchange="leasePreview()">`, window.e(s.id), window.stat(window.availability(s)), s.area + ' m²', window.money(s.rate * s.area)]))}<div class="sum" id="leaseSum">Chọn gian để xem tổng tiền thuê và cọc.</div>`,
      k ? 'Lưu thay đổi' : 'Lưu bản nháp',
      async () => {
        const keys = [...document.querySelectorAll('.pick:checked')].map((x) => x.value);
        const state = await apiRequest('POST', '/api/leases', {
          id: k || null,
          tenant: window.val('tenant'),
          start: window.val('start'),
          end: window.val('end'),
          policy: window.val('policy'),
          spaces: keys,
        });
        applyServerState(state);
        window.notify(k ? 'Đã cập nhật bản nháp ' + k : 'Đã lưu hợp đồng bản nháp.');
      }
    );
    document.getElementById('policy').onchange = window.leasePreview;
    window.leasePreview();
  };

  window.changeLease = async function (k, target) {
    try {
      const state = await apiRequest('POST', `/api/leases/${encodeURIComponent(k)}/status`, { status: target });
      applyServerState(state);
      window.dialog.close();
      window.render();
      window.notify('Đã cập nhật ' + k + ' → ' + (window.stateNames[target] || target));
    } catch (err) {
      document.getElementById('modalError').textContent = err.message;
    }
  };

  window.returnLeaseToDraft = function (k) {
    window.guard('leases');
    if (window.dialog.open) window.dialog.close();
    window.modal('Trả hồ sơ ' + k + ' về sửa', window.field('Nội dung cần chỉnh sửa', window.input('qReturnReason')), 'Trả về kinh doanh', async () => {
      const state = await apiRequest('POST', `/api/leases/${encodeURIComponent(k)}/return-draft`, { reason: window.val('qReturnReason') });
      applyServerState(state);
      window.notify('Đã trả hợp đồng ' + k + ' về sửa.');
    });
  };

  window.qCancelLease = function (k) {
    window.guard('leases');
    window.dialog.close();
    window.confirmAction('Hủy hợp đồng ' + k, 'Giữ hồ sơ và lý do hủy trong CSDL.', 'Hủy hợp đồng', async (reason) => {
      const state = await apiRequest('POST', `/api/leases/${encodeURIComponent(k)}/cancel`, { reason });
      applyServerState(state);
      window.notify('Đã hủy hợp đồng ' + k);
    });
  };

  window.qDeleteLease = function (k) {
    window.guard('leases');
    window.confirmAction('Xóa bản nháp ' + k, 'Chỉ xóa bản nháp chưa phát sinh nghiệp vụ.', 'Xóa bản nháp', async (reason) => {
      const state = await apiRequest('DELETE', `/api/leases/${encodeURIComponent(k)}?reason=${encodeURIComponent(reason)}`);
      applyServerState(state);
      window.notify('Đã xóa bản nháp ' + k);
    });
  };

  window.collectDeposit = async function (k) {
    try {
      const l = window.lease(k);
      const remaining = window.deposit(l) - l.deposit;
      if (!confirm('Xác nhận thu ' + window.money(remaining) + ' tiền cọc vào CSDL?')) return;
      const state = await apiRequest('POST', `/api/leases/${encodeURIComponent(k)}/deposit`, {});
      applyServerState(state);
      window.dialog.close();
      window.render();
      window.notify('Đã ghi nhận tiền cọc ' + k);
    } catch (err) {
      document.getElementById('modalError').textContent = err.message;
    }
  };

  window.hand = function (k, kind) {
    window.guard('handover');
    const l = window.lease(k);
    const open = kind === 'OPEN';
    if (open && l.deposit < window.deposit(l)) return window.notify('Chưa thu đủ cọc.');
    const fields = l.items
      .map((i, j) => {
        const prev = window.qLastRead(k, i.space);
        return `<div class="card" style="padding:12px"><b>${window.e(i.space)}</b><div class="grid2">${window.field('Điện (kWh)', window.input('he' + j, prev?.e1 || 0, 'number', 'min="0"'))}${window.field('Nước (m³)', window.input('hw' + j, prev?.w1 || 0, 'number', 'min="0"'))}</div><label class="checkrow"><input class="accept" type="checkbox">Xác nhận mặt bằng, điện và nước đạt yêu cầu</label></div>`;
      })
      .join('');
    window.modal(open ? 'Biên bản nhận mặt bằng' : 'Biên bản trả mặt bằng', `<p>${window.e(k)} · ${window.e(window.tenant(l.tenant))}</p>${window.field('Ngày bàn giao', window.input('hdate', open ? l.start : l.end, 'date'))}${fields}`, 'Xác nhận biên bản', async () => {
      const accepted = [...document.querySelectorAll('.accept')];
      window.req(accepted.length === l.items.length && accepted.every((x) => x.checked), 'Phải xác nhận đủ các hạng mục của từng gian.');
      const readings = {};
      l.items.forEach((i, j) => {
        readings[i.space] = { e: window.nval('he' + j), w: window.nval('hw' + j) };
      });
      const state = await apiRequest('POST', `/api/leases/${encodeURIComponent(k)}/handover`, {
        kind,
        date: window.val('hdate'),
        readings,
      });
      applyServerState(state);
      window.notify((open ? 'Nhận' : 'Trả') + ' mặt bằng ' + k + ' thành công.');
    });
  };

  window.closeLease = function (k) {
    window.guard('handover');
    const l = window.lease(k);
    const check = window.qClosingCheck(l);
    window.modal(
      'Quyết toán ' + k,
      `<p>Hóa đơn còn nợ: <b>${window.money(check.outstanding)}</b></p><p>Kỳ thuê: ${check.months.join(', ') || 'Chưa đủ ngày bàn giao'}</p><p>${check.missing ? window.badge('Thiếu hóa đơn kỳ thuê', 'red') : window.badge('Đủ hóa đơn', 'green')}</p><p>Cọc hoàn lại: <b>${window.money(l.deposit)}</b></p>`,
      'Xác nhận hoàn cọc & đóng',
      async () => {
        const state = await apiRequest('POST', `/api/leases/${encodeURIComponent(k)}/close`, {});
        applyServerState(state);
        window.notify('Đã quyết toán & đóng ' + k);
      }
    );
  };

  // --- TV2: Rates, Methods, Meters, Invoices, Receipts, Claims ---
  window.editRates = function () {
    window.guard('services');
    window.modal(
      'Bảng giá dịch vụ',
      `<div class="grid2">${Object.entries({ e1: window.db.rates.strategy === 'flat' ? 'Điện cố định' : 'Điện bậc 1', e2: window.db.rates.strategy === 'flat' ? 'Điện bậc 2 (chưa áp dụng)' : 'Điện bậc 2', threshold: window.db.rates.strategy === 'flat' ? 'Ngưỡng bậc (chưa áp dụng)' : 'Ngưỡng bậc (kWh)', water: 'Nước / m³', common: 'Phí chung / m²' }).map(([k, label]) => window.field(label, window.input('r' + k, window.db.rates[k], 'number', 'min="0"'))).join('')}</div>`,
      'Lưu bảng giá',
      async () => {
        const state = await apiRequest('PUT', '/api/rates', {
          e1: window.nval('re1'),
          e2: window.nval('re2'),
          threshold: window.nval('rthreshold'),
          water: window.nval('rwater'),
          common: window.nval('rcommon'),
        });
        applyServerState(state);
        window.notify('Đã cập nhật bảng giá dịch vụ.');
      }
    );
  };

  window.toggleMethod = async function (i) {
    try {
      const m = window.db.methods[i];
      const state = await apiRequest('POST', `/api/methods/${encodeURIComponent(m.name)}/toggle`, {});
      applyServerState(state);
      window.render();
      window.notify('Đã cập nhật phương thức ' + m.name);
    } catch (err) {
      window.notify(err.message);
    }
  };

  window.newMethod = function () {
    window.guard('methods');
    window.modal('Thêm phương thức', window.field('Tên phương thức', window.input('method', '', 'text', 'maxlength="100"')), 'Lưu', async () => {
      const state = await apiRequest('POST', '/api/methods', { name: window.val('method') });
      applyServerState(state);
      window.notify('Đã thêm phương thức.');
    });
  };

  window.qDeleteMethod = function (i) {
    window.guard('methods');
    const m = window.db.methods[i];
    if (!m) return;
    window.confirmAction('Xóa phương thức ' + m.name, 'Chỉ xóa phương thức chưa có giao dịch.', 'Xóa phương thức', async (reason) => {
      const state = await apiRequest('DELETE', `/api/methods/${encodeURIComponent(m.name)}?reason=${encodeURIComponent(reason)}`);
      applyServerState(state);
      window.notify('Đã xóa phương thức ' + m.name);
    });
  };

  window.newMeter = function () {
    window.guard('meters');
    const items = window.leaseItems().filter(([key]) => {
      const [k, s] = key.split('|');
      const l = window.lease(k);
      const r = window.qLastRead(k, s);
      return l.status === 'Active' && r && r.kind !== 'CLOSE' && (r.kind === 'OPEN' ? r.month : window.qNextMonth(r.month)) <= l.end.slice(0, 7);
    });
    if (!items.length) return window.notify('Chưa có gian đang thuê.');
    window.modal(
      'Phiếu chốt chỉ số',
      `${window.field('Gian thuê', window.options('mi', items))}<div class="grid2">${window.field('Kỳ', window.input('month', window.period, 'month'))}${window.field('Ngày chốt', window.input('mdate', window.qMonthEnd(window.period), 'date'))}</div><div id="prevRead"></div><div class="grid2">${window.field('Điện mới (kWh)', window.input('ne', 0, 'number', 'min="0" step="0.01"'))}${window.field('Nước mới (m³)', window.input('nw', 0, 'number', 'min="0" step="0.01"'))}</div><div id="consum" class="sum"></div>`,
      'Chốt chỉ số',
      async () => {
        const [k, s] = window.val('mi').split('|');
        const state = await apiRequest('POST', '/api/meters', {
          lease: k,
          space: s,
          month: window.val('month'),
          date: window.val('mdate'),
          e1: window.nval('ne'),
          w1: window.nval('nw'),
        });
        applyServerState(state);
        window.notify('Đã chốt chỉ số ' + s);
      }
    );
    const last = () => { const [k, s] = window.val('mi').split('|'); return window.qLastRead(k, s); };
    const update = () => { const r = last(); try { document.getElementById('consum').textContent = 'Tiêu thụ ' + (window.nval('ne') - (r?.e1 || 0)) + ' kWh · ' + (window.nval('nw') - (r?.w1 || 0)) + ' m³'; } catch { document.getElementById('consum').textContent = 'Nhập chỉ số hợp lệ.'; } };
    const load = () => { const r = last(); const [k] = window.val('mi').split('|'); const l = window.lease(k); document.getElementById('prevRead').innerHTML = `<div class="note">Chỉ số trước: ${r?.e1 || 0} kWh · ${r?.w1 || 0} m³ · ${window.e(r?.date || 'Chưa có')}</div>`; document.getElementById('ne').value = r?.e1 || 0; document.getElementById('nw').value = r?.w1 || 0; if (r && r.kind !== 'CLOSE') { document.getElementById('month').value = r.kind === 'OPEN' ? r.month : window.qNextMonth(r.month); document.getElementById('mdate').value = [window.qMonthEnd(window.val('month')), l?.end || '9999-12-31'].sort()[0]; } update(); };
    document.getElementById('mi').onchange = load;
    document.getElementById('month').onchange = () => { if (window.qValidMonth(window.val('month'))) document.getElementById('mdate').value = window.qMonthEnd(window.val('month')); };
    document.getElementById('ne').oninput = document.getElementById('nw').oninput = update;
    load();
  };

  window.editMeter = function (k) {
    window.guard('meters');
    const { r } = window.qEditableMeter(k);
    window.modal(
      'Sửa chỉ số ' + k,
      `<p>${window.e(r.lease)} / ${window.e(r.space)} · Kỳ ${window.e(r.month)}</p><div class="grid2">${window.field('Ngày chốt', window.input('meDate', r.date, 'date'))}${window.field('Điện mới (kWh)', window.input('meElectric', r.e1, 'number', 'min="0" step="0.01"'))}${window.field('Nước mới (m³)', window.input('meWater', r.w1, 'number', 'min="0" step="0.01"'))}</div>${window.field('Lý do sửa', window.input('meReason'))}`,
      'Lưu chỉ số',
      async () => {
        const state = await apiRequest('PUT', `/api/meters/${encodeURIComponent(k)}`, {
          date: window.val('meDate'),
          e1: window.nval('meElectric'),
          w1: window.nval('meWater'),
          reason: window.val('meReason'),
        });
        applyServerState(state);
        window.notify('Đã sửa chỉ số ' + k);
      }
    );
  };

  window.deleteMeter = function (k) {
    window.guard('meters');
    const { r } = window.qEditableMeter(k);
    window.modal('Xóa bản chốt ' + k, `<p>Kỳ ${window.e(r.month)} sẽ được mở lại để ghi đúng.</p>${window.field('Lý do xóa', window.input('qMeterReason'))}`, 'Xóa bản chốt', async () => {
      const state = await apiRequest('DELETE', `/api/meters/${encodeURIComponent(k)}?reason=${encodeURIComponent(window.val('qMeterReason'))}`);
      applyServerState(state);
      window.notify('Đã xóa bản chốt ' + k);
    });
  };

  window.newInvoice = function () {
    window.guard('invoices');
    const items = window.leaseItems();
    if (!items.length) return window.notify('Không có gian đủ điều kiện.');
    window.modal(
      'Lập hóa đơn tháng',
      `<div class="grid2">${window.field('Gian thuê', window.options('ii', items))}${window.field('Kỳ', window.input('im', window.period, 'month'))}${window.field('Giảm giá (đ)', window.input('disc', 0, 'number', 'min="0" step="1"'))}${window.field('Hạn thanh toán', window.input('due', window.asOf, 'date'))}</div><div id="billPreview"></div>`,
      'Phát hành hóa đơn',
      async () => {
        const [leaseId, spaceId] = window.val('ii').split('|');
        const state = await apiRequest('POST', '/api/invoices', {
          lease: leaseId,
          space: spaceId,
          month: window.val('im'),
          discount: window.nval('disc'),
          due: window.val('due'),
        });
        applyServerState(state);
        window.notify('Đã phát hành hóa đơn mới.');
      }
    );
    const update = () => {
      try {
        const i = window.computeInvoice(window.val('ii'), window.val('im'), window.nval('disc'));
        document.getElementById('billPreview').innerHTML = `<p class="note">Ngày phát hành: ${window.dateText(i.issued)} · Kỳ thuê tính phí: ${window.dateText(i.billedFrom)} – ${window.dateText(i.billedTo)}.</p>` + window.invoiceLines(i);
      } catch (err) {
        document.getElementById('billPreview').innerHTML = '<div class="note warning">' + window.e(err.message) + '</div>';
      }
    };
    for (const x of ['ii', 'im', 'disc']) document.getElementById(x).onchange = update;
    update();
  };

  window.cancelInvoice = function (k) {
    window.guard('invoices');
    window.dialog.close();
    window.confirmAction('Hủy hóa đơn ' + k, 'Giữ lại hóa đơn và lý do hủy trong CSDL.', 'Hủy hóa đơn', async (reason) => {
      const state = await apiRequest('POST', `/api/invoices/${encodeURIComponent(k)}/cancel`, { reason });
      applyServerState(state);
      window.notify('Đã hủy hóa đơn ' + k);
    });
  };

  window.newReceipt = function () {
    window.guard('payments');
    const methods = window.db.methods.filter((m) => m.active);
    if (!methods.length) return window.notify('Chưa có phương thức đang hoạt động.');
    window.modal(
      'Lập phiếu thu',
      `<div class="grid2">${window.field('Khách thuê', window.options('pt', window.db.tenants.filter((t) => !t.inactive).map((t) => [t.id, t.name])))}${window.field('Phương thức', window.options('pm', methods.map((m) => [m.name, m.name])))}${window.field('Ngày thu', window.input('pd', window.asOf, 'date'))}${window.field('Mã giao dịch / tham chiếu', window.input('pref', '', 'text', 'placeholder="Bắt buộc khi chuyển khoản"'))}</div><div id="alloc"></div><div class="sum" id="totalPay">Tổng thu 0 ₫</div>`,
      'Xác nhận thu tiền',
      async () => {
        const alloc = [...document.querySelectorAll('.allocation')].map((x) => ({ id: x.dataset.id, amount: Number(x.value) })).filter((x) => x.amount !== 0);
        const state = await apiRequest('POST', '/api/receipts', {
          tenant: window.val('pt'),
          method: window.val('pm'),
          date: window.val('pd'),
          reference: window.val('pref'),
          alloc,
        });
        applyServerState(state);
        window.notify('Đã ghi nhận phiếu thu vào CSDL.');
      }
    );
    const load = () => {
      document.getElementById('alloc').innerHTML = window.table(
        ['Hóa đơn', 'Gian', 'Nợ hiện tại', 'Phân bổ (đ)'],
        window.db.invoices.filter((i) => i.tenant === window.val('pt') && window.debt(i) > 0 && !i.locked).map((i) => [i.id, i.space, window.money(window.debt(i)), `<input class="allocation" data-id="${i.id}" type="number" min="0" step="1" max="${window.debt(i)}" value="0" oninput="payPreview()">`])
      );
      window.payPreview();
    };
    document.getElementById('pt').onchange = load;
    load();
  };

  window.qReverseReceipt = function (k) {
    window.guard('payments');
    window.confirmAction('Hoàn tác phiếu thu ' + k, 'Ghi nhận hoàn tác vào CSDL và tính lại công nợ.', 'Hoàn tác ghi nhận', async (reason) => {
      const state = await apiRequest('POST', `/api/receipts/${encodeURIComponent(k)}/reverse`, { reason });
      applyServerState(state);
      window.notify('Đã hoàn tác phiếu thu ' + k);
    });
  };

  window.claimPayment = function (k) {
    window.qRequireTenant();
    const i = window.ownedInvoices().find((x) => x.id === k);
    if (!i) return;
    window.modal(
      'Thông báo thanh toán ' + k,
      `<div class="note">Báo chuyển khoản để kế toán đối chiếu.</div>${window.field('Số tiền đã chuyển (đ)', window.input('clAmount', window.debt(i), 'number', 'min="1"'))}${window.field('Mã tham chiếu giao dịch', window.input('clRef'))}${window.field('Ngày chuyển khoản', window.input('clDate', window.asOf, 'date'))}`,
      'Gửi kế toán',
      async () => {
        const state = await apiRequest('POST', '/api/tenant/claims', {
          invoice: k,
          amount: window.nval('clAmount'),
          ref: window.val('clRef'),
          date: window.val('clDate'),
        });
        applyServerState(state);
        window.notify('Đã gửi thông báo thanh toán.');
      }
    );
  };

  window.qWithdrawClaim = function (k) {
    window.qRequireTenant();
    window.confirmAction('Rút báo thanh toán ' + k, 'Chỉ rút thông báo chưa được kế toán xác nhận.', 'Rút thông báo', async (reason) => {
      const state = await apiRequest('POST', `/api/tenant/claims/${encodeURIComponent(k)}/withdraw`, { reason });
      applyServerState(state);
      window.notify('Đã rút ' + k);
    });
  };

  window.processClaim = function (k) {
    window.guard('claims');
    const c = window.db.paymentClaims.find((x) => x.id === k);
    const i = c && window.db.invoices.find((x) => x.id === c.invoice);
    if (!c || !i) return;
    window.modal(
      'Đối chiếu ' + k,
      `<p>${window.e(window.tenant(c.tenant))} · ${window.e(c.invoice)} · ${window.money(c.amount)}</p><p>Tham chiếu: ${window.e(c.ref)} · Nợ hiện tại: ${window.money(window.debt(i))}</p>${window.field('Kết quả', window.options('claimStatus', [['Đã xác nhận', 'Xác nhận đã nhận tiền'], ['Từ chối', 'Từ chối']]))}${window.field('Ghi chú', window.input('claimReply'))}`,
      'Lưu kết quả',
      async () => {
        const state = await apiRequest('POST', `/api/claims/${encodeURIComponent(k)}/process`, {
          status: window.val('claimStatus'),
          reply: window.val('claimReply'),
        });
        applyServerState(state);
        window.notify('Đã đối chiếu ' + k);
      }
    );
  };

  // --- Applications, Renewals, Maintenance, Marketing, Events, Feedback, Notices ---
  window.applyLease = function (k) {
    window.qV8Public();
    window.modal(
      'Đăng ký thuê gian ' + k,
      `<p class="muted">Gửi yêu cầu đến bộ phận kinh doanh (lưu CSDL SQLite).</p><div class="grid2">${window.field('Doanh nghiệp / thương hiệu', window.input('arName', '', 'text', 'maxlength="100"'))}${window.field('Ngành hàng', window.input('arIndustry', '', 'text', 'maxlength="100"'))}${window.field('Người liên hệ', window.input('arContact', '', 'text', 'maxlength="100"'))}${window.field('Email', window.input('arEmail', '', 'email', 'maxlength="254"'))}${window.field('Số điện thoại', window.input('arPhone', '', 'tel', 'maxlength="24"'))}${window.field('Ngày dự kiến thuê', window.input('arDate', window.asOf, 'date', 'min="' + window.asOf + '"'))}</div>${window.field('Nhu cầu bổ sung', '<textarea id="arDetail" rows="3" maxlength="2000"></textarea>')}`,
      'Gửi đăng ký',
      async () => {
        const res = await apiRequest('POST', '/api/public/requests', {
          space: k,
          name: window.val('arName'),
          industry: window.val('arIndustry'),
          contact: window.val('arContact'),
          email: window.val('arEmail'),
          phone: window.val('arPhone'),
          date: window.val('arDate'),
          detail: window.val('arDetail'),
        }, 'public');
        applyServerState(res.state);
        window.notify('Đã gửi ' + res.id + ' · Lưu mã này cùng email để tra cứu.');
      }
    );
  };

  window.qWithdrawApplication = function (k) {
    window.qV8Public();
    const email = window.qV8Email('trackEmail');
    window.confirmAction('Rút hồ sơ ' + k, 'Giữ lịch sử và báo bộ phận kinh doanh.', 'Rút đăng ký', async (reason) => {
      const state = await apiRequest('POST', `/api/public/requests/${encodeURIComponent(k)}/withdraw`, { email, reason }, 'public');
      applyServerState(state);
      window.notify('Đã rút đăng ký ' + k);
    });
  };

  window.processApplication = function (k) {
    window.guard('applications');
    const a = window.db.requests.find((x) => x.id === k);
    if (!a) return;
    if (a.status === 'Đã rút') {
      return window.modal('Hồ sơ ' + k, `<p>${window.e(a.name)} · ${window.e(a.space)} · Đã rút</p><p>${window.e(a.reply)}</p>`, null, null);
    }
    const editable = !a.leaseId && ['Chờ duyệt', 'Đã duyệt'].includes(a.status);
    window.modal(
      'Hồ sơ ' + k,
      `<p><b>${window.e(a.name)} · ${window.e(a.space)}</b></p><p>${window.e(a.contact)} · ${window.e(a.phone)} · ${window.e(a.email)}</p><p>${window.e(a.industry)} · ${window.e(a.detail)}</p>${editable ? window.field('Quyết định', window.options('apStatus', [['Chờ duyệt', 'Chờ duyệt'], ['Đã duyệt', 'Đã duyệt'], ['Từ chối', 'Từ chối']], a.status)) + window.field('Phản hồi / lý do từ chối', window.input('apReply', a.reply)) : window.e(a.reply)}`,
      editable ? 'Lưu quyết định' : null,
      editable ? async () => {
        const state = await apiRequest('POST', `/api/applications/${encodeURIComponent(k)}/process`, {
          status: window.val('apStatus'),
          reply: window.val('apReply'),
        });
        applyServerState(state);
        window.notify('Đã xử lý hồ sơ ' + k);
      } : null
    );
  };

  window.convertApplication = function (k) {
    window.guard('applications');
    const original = window.db.requests.find((x) => x.id === k);
    const s = original && window.space(original.space);
    if (!original || !s) return;
    window.modal(
      'Tạo hợp đồng nháp từ ' + k,
      `<p>${window.e(original.name)} · ${window.e(original.space)} · ${window.money(s.rate * s.area)}/tháng</p>${window.field('Mã số thuế doanh nghiệp', window.input('apTax'))}${window.field('Ngày bắt đầu', window.input('apStart', original.date, 'date'))}${window.field('Ngày kết thúc', window.input('apEnd', '2027-11-30', 'date'))}`,
      'Tạo hợp đồng',
      async () => {
        const state = await apiRequest('POST', `/api/applications/${encodeURIComponent(k)}/convert`, {
          tax: window.val('apTax'),
          start: window.val('apStart'),
          end: window.val('apEnd'),
        });
        applyServerState(state);
        window.notify('Đã tạo hợp đồng nháp từ ' + k);
      }
    );
  };

  window.qNewRenewal = function (k) {
    window.qRequireTenant();
    const l = window.ownedLeases().find((x) => x.id === k && x.status === 'Active');
    if (!l) return;
    window.modal(
      'Yêu cầu hợp đồng ' + k,
      `${window.field('Nhu cầu', window.options('qRenewType', [['Gia hạn', 'Gia hạn'], ['Trả mặt bằng', 'Trả mặt bằng']]))}${window.field('Ngày mong muốn thực hiện', window.input('qRenewDate', l.end < window.asOf ? window.asOf : l.end, 'date', 'min="' + window.asOf + '"'))}${window.field('Nội dung / lý do', '<textarea id="qRenewDetail" rows="3" maxlength="2000"></textarea>')}`,
      'Gửi kinh doanh',
      async () => {
        const state = await apiRequest('POST', '/api/tenant/renewals', {
          leaseId: k,
          type: window.val('qRenewType'),
          date: window.val('qRenewDate'),
          detail: window.val('qRenewDetail'),
        });
        applyServerState(state);
        window.notify('Đã gửi yêu cầu hợp đồng ' + k);
      }
    );
  };

  window.qWithdrawRenewal = function (k) {
    window.qRequireTenant();
    window.confirmAction('Rút yêu cầu ' + k, 'Yêu cầu được đóng và giữ lịch sử.', 'Rút yêu cầu', async (reason) => {
      const state = await apiRequest('POST', `/api/tenant/renewals/${encodeURIComponent(k)}/withdraw`, { reason });
      applyServerState(state);
      window.notify('Đã rút ' + k);
    });
  };

  window.qProcessRenewal = function (k) {
    window.guard('renewals');
    const a = window.db.renewals.find((x) => x.id === k && x.status === 'Mới');
    if (!a) return;
    window.modal(
      'Yêu cầu ' + k,
      `<p>${window.e(a.type)} · ${window.e(a.lease)} · ${window.e(a.detail)}</p>${window.field('Kết quả', window.options('qRenewStatus', [['Đã tiếp nhận', 'Đã tiếp nhận / liên hệ thương lượng'], ['Từ chối', 'Từ chối']]))}${window.field('Phản hồi', window.txt('qRenewReply'))}`,
      'Lưu phản hồi',
      async () => {
        const state = await apiRequest('POST', `/api/renewals/${encodeURIComponent(k)}/process`, {
          status: window.val('qRenewStatus'),
          reply: window.val('qRenewReply'),
        });
        applyServerState(state);
        window.notify('Đã xử lý ' + k);
      }
    );
  };

  window.newTicket = function () {
    const locations = window.ownedSpaces();
    if (!locations.length) return window.notify('Chưa có gian hàng đang quản lý.');
    window.modal(
      'Gửi yêu cầu bảo trì',
      `${window.field('Gian hàng *', window.options('tiSpace', locations.map((k) => [k, k])))}<div class="grid2">${window.field('Nhóm sự cố *', window.options('tiCat', ['Điện', 'Nước', 'Điều hòa', 'Nội thất', 'Khác'].map((s) => [s, s])))}${window.field('Mức độ *', window.options('tiPriority', ['Bình thường', 'Cao', 'Khẩn'].map((s) => [s, s])))}</div>${window.field('Tiêu đề *', window.input('tiSubject', '', 'text', 'required maxlength="160"'))}${window.field('Mô tả sự cố *', '<textarea id="tiDetail" rows="4" required maxlength="2000"></textarea>')}`,
      'Gửi yêu cầu',
      async () => {
        const state = await apiRequest('POST', '/api/tenant/tickets', {
          space: window.val('tiSpace'),
          category: window.val('tiCat'),
          priority: window.val('tiPriority'),
          subject: window.val('tiSubject'),
          detail: window.val('tiDetail'),
        });
        applyServerState(state);
        window.notify('Đã gửi yêu cầu bảo trì.');
      }
    );
  };

  window.processTicket = function (k) {
    window.guard('support');
    const t = window.db.tickets.find((x) => x.id === k);
    if (!t) return;
    const stage = Object.keys({ reception: ['Mới'], coordinator: ['Đã tiếp nhận'], tech: ['Đã phân công', 'Đang xử lý'], supervisor: ['Chờ nghiệm thu'] }).find((st) =>
      ({ reception: ['Mới'], coordinator: ['Đã tiếp nhận'], tech: ['Đã phân công', 'Đang xử lý'], supervisor: ['Chờ nghiệm thu'] })[st].includes(t.status)
    );
    const techRoster = ['Trần An · Kỹ thuật viên', 'Vũ Bình · Kỹ thuật điện', 'Đỗ Lan · Kỹ thuật nước'];
    window.modal(
      t.id + ' · Xử lý bước tiếp theo',
      `<p><b>${window.e(t.subject)}</b> · ${window.e(t.space)}</p><div class="qFeedbackText">${window.e(t.detail)}</div>${stage === 'coordinator' ? window.field('Kỹ thuật viên', window.options('v5tech', techRoster.map((n) => [n, n]))) : ''}${window.field('Ghi chú / kết quả *', '<textarea id="v5result" rows="4" required maxlength="2000"></textarea>')}`,
      'Xác nhận bước',
      async () => {
        const sel = document.getElementById('qTechnician');
        const state = await apiRequest('POST', `/api/tickets/${encodeURIComponent(k)}/advance`, {
          stage,
          note: window.val('v5result'),
          technician: document.getElementById('v5tech') ? window.val('v5tech') : '',
          activeTechnician: sel ? sel.value : t.technician || '',
        });
        applyServerState(state);
        window.notify('Đã cập nhật phiếu ' + k);
      }
    );
    if (t.status === 'Chờ nghiệm thu' && ['admin', 'supervisor'].includes(window.role)) {
      document.getElementById('modalBody').insertAdjacentHTML('beforeend', `<div class="actions">${window.btn('Không đạt · Yêu cầu làm lại', `dialog.close();qRejectInspection('${k}')`, 'danger tiny')}</div>`);
    }
  };

  window.qRejectInspection = function (k) {
    window.guard('support');
    window.confirmAction('Nghiệm thu không đạt ' + k, 'Trả phiếu về kỹ thuật viên.', 'Yêu cầu làm lại', async (reason) => {
      const state = await apiRequest('POST', `/api/tickets/${encodeURIComponent(k)}/reject-inspection`, { reason });
      applyServerState(state);
      window.notify('Đã trả phiếu ' + k + ' cho kỹ thuật viên.');
    });
  };

  window.v5Accept = function (k) {
    const t = window.db.tickets.find((x) => x.id === k);
    if (!t) return;
    window.modal('Xác nhận bàn giao ' + k, `<p>${window.e(t.reply)}</p>${window.field('Ý kiến sau khi kiểm tra', window.input('v5accept', 'Đã kiểm tra và nhận bàn giao.'))}`, 'Xác nhận hoàn thành', async () => {
      const state = await apiRequest('POST', `/api/tenant/tickets/${encodeURIComponent(k)}/action`, { action: 'accept', note: window.val('v5accept') });
      applyServerState(state);
      window.notify('Đã xác nhận hoàn thành ' + k);
    });
  };

  window.qRejectHandover = function (k) {
    window.confirmAction('Yêu cầu xử lý lại ' + k, 'Phiếu quay về kỹ thuật viên.', 'Gửi yêu cầu làm lại', async (reason) => {
      const state = await apiRequest('POST', `/api/tenant/tickets/${encodeURIComponent(k)}/action`, { action: 'reject', note: reason });
      applyServerState(state);
      window.notify('Đã gửi yêu cầu xử lý lại ' + k);
    });
  };

  window.qCancelTicket = function (k) {
    window.confirmAction('Hủy yêu cầu ' + k, 'Chỉ hủy khi chưa được tiếp nhận.', 'Hủy yêu cầu', async (reason) => {
      const state = await apiRequest('POST', `/api/tenant/tickets/${encodeURIComponent(k)}/action`, { action: 'cancel', note: reason });
      applyServerState(state);
      window.notify('Đã hủy phiếu ' + k);
    });
  };

  window.newPromo = function (k) {
    const owner = window.qRequireTenant().id;
    const existing = k ? window.db.promos.find((p) => p.id === k && p.tenant === owner) : null;
    const locations = window.stores().filter((x) => x.t.id === owner);
    if (!locations.length) return window.notify('Cần có cửa hàng đang hoạt động để đăng ưu đãi.');
    window.modal(
      k ? 'Sửa ưu đãi ' + k : 'Tạo chương trình khuyến mãi',
      `${window.field('Gian hàng áp dụng', window.options('prSpace', locations.map((x) => [x.id, window.promoLocationLabel(x)]), existing?.spaceId || ''))}${window.field('Tiêu đề', window.input('prTitle', existing?.title || ''))}${window.field('Nội dung và điều kiện áp dụng', `<textarea id="prDetail" rows="3">${window.e(existing?.detail || '')}</textarea>`)}${window.field('Ngày kết thúc', window.input('prEnd', existing?.end || '2026-12-31', 'date'))}`,
      'Lưu và chờ kiểm duyệt',
      async () => {
        const state = await apiRequest('POST', '/api/tenant/promos', {
          id: k || null,
          spaceId: window.val('prSpace'),
          title: window.val('prTitle'),
          detail: window.val('prDetail'),
          end: window.val('prEnd'),
        });
        applyServerState(state);
        window.notify(k ? 'Đã sửa ưu đãi ' + k : 'Đã gửi khuyến mãi chờ duyệt.');
      }
    );
  };
  window.editPromo = window.newPromo;

  window.qWithdrawPromo = function (k) {
    window.confirmAction('Rút ưu đãi ' + k, 'Chỉ rút trước khi marketing duyệt.', 'Rút ưu đãi', async (reason) => {
      const state = await apiRequest('POST', `/api/tenant/promos/${encodeURIComponent(k)}/withdraw`, { reason });
      applyServerState(state);
      window.notify('Đã rút ' + k);
    });
  };

  window.processPromo = function (k) {
    window.guard('marketing');
    const p = window.db.promos.find((x) => x.id === k);
    if (!p || p.status !== 'Chờ duyệt') return window.notify('Chỉ kiểm duyệt chương trình đang chờ.');
    window.modal(
      'Kiểm duyệt ' + k,
      `<p><b>${window.e(p.title)}</b></p><p>${window.e(p.detail)}</p>${window.field('Kết quả', window.options('prStatus', ['Chờ duyệt', 'Đã duyệt', 'Từ chối'].map((x) => [x, x]), p.status))}${window.field('Phản hồi', window.input('prReply', p.reply || ''))}`,
      'Lưu kết quả',
      async () => {
        const state = await apiRequest('POST', `/api/promos/${encodeURIComponent(k)}/moderate`, { status: window.val('prStatus'), reply: window.val('prReply') });
        applyServerState(state);
        window.notify('Đã kiểm duyệt ' + k);
      }
    );
  };

  window.qRevokePromo = function (k) {
    window.guard('marketing');
    window.confirmAction('Ngừng ưu đãi ' + k, 'Ưu đãi ẩn khỏi website nhưng giữ lịch sử.', 'Ngừng công khai', async (reason) => {
      const state = await apiRequest('POST', `/api/promos/${encodeURIComponent(k)}/revoke`, { reason });
      applyServerState(state);
      window.notify('Đã ngừng ưu đãi ' + k);
    });
  };

  window.editEvent = function (k) {
    window.guard('eventsAdmin');
    const s = (k && window.db.events.find((x) => x.id === k)) || { title: '', date: '2026-12-20', place: '', detail: '', capacity: 50, status: 'Nháp' };
    window.modal(
      k ? 'Sửa sự kiện nháp ' + k : 'Tạo sự kiện',
      `<div class="grid2">${window.field('Tên sự kiện', window.input('evtTitle', s.title))}${window.field('Ngày', window.input('evtDate', s.date, 'date'))}${window.field('Địa điểm', window.input('evtPlace', s.place))}${window.field('Sức chứa', window.input('evtCap', s.capacity, 'number', 'min="1" step="1"'))}${window.field('Trạng thái', window.options('evtStatus', [['Nháp', 'Lưu bản nháp'], ['Công khai', 'Công khai và nhận đăng ký']], s.status))}</div>${window.field('Nội dung', window.input('evtDetail', s.detail))}`,
      'Lưu sự kiện',
      async () => {
        const state = await apiRequest('POST', '/api/events', {
          id: k || null,
          title: window.val('evtTitle'),
          date: window.val('evtDate'),
          place: window.val('evtPlace'),
          detail: window.val('evtDetail'),
          capacity: window.nval('evtCap'),
          status: window.val('evtStatus'),
        });
        applyServerState(state);
        window.notify('Đã lưu sự kiện.');
      }
    );
  };

  window.qDeleteEvent = function (k) {
    window.guard('eventsAdmin');
    window.confirmAction('Xóa sự kiện nháp ' + k, 'Xóa bản nháp chưa có lượt đăng ký.', 'Xóa bản nháp', async (reason) => {
      const state = await apiRequest('DELETE', `/api/events/${encodeURIComponent(k)}?reason=${encodeURIComponent(reason)}`);
      applyServerState(state);
      window.notify('Đã xóa sự kiện ' + k);
    });
  };

  window.qCancelEvent = function (k) {
    window.guard('eventsAdmin');
    window.confirmAction('Hủy sự kiện ' + k, 'Sự kiện ngừng nhận đăng ký và tạo thông báo hủy.', 'Hủy sự kiện', async (reason) => {
      const state = await apiRequest('POST', `/api/events/${encodeURIComponent(k)}/cancel`, { reason });
      applyServerState(state);
      window.notify('Đã hủy sự kiện ' + k);
    });
  };

  window.registerEvent = function (k) {
    const s = window.db.events.find((x) => x.id === k);
    if (!s) return;
    window.modal('Đăng ký ' + window.e(s.title), `${window.field('Họ tên', window.input('evName'))}${window.field('Email', window.input('evEmail', '', 'email'))}<p>${window.dateText(s.date)} · ${window.e(s.place)}</p>`, 'Đăng ký', async () => {
      const state = await apiRequest('POST', `/api/public/events/${encodeURIComponent(k)}/register`, { name: window.val('evName'), email: window.val('evEmail') }, 'public');
      applyServerState(state);
      window.notify('Đăng ký sự kiện thành công.');
    });
  };

  window.newNotice = function () {
    window.guard('eventsAdmin');
    window.modal(
      'Gửi thông báo',
      `${window.field('Đối tượng', window.options('noTarget', [['Tất cả', 'Tất cả'], ['Khách tham quan', 'Khách tham quan'], ['Người thuê', 'Tất cả người thuê'], ...window.db.tenants.filter((t) => !t.inactive).map((t) => [t.id, t.name])]))}${window.field('Tiêu đề', window.input('noTitle'))}${window.field('Nội dung', window.txt('noDetail'))}`,
      'Gửi thông báo',
      async () => {
        const state = await apiRequest('POST', '/api/notices', { target: window.val('noTarget'), title: window.val('noTitle'), detail: window.val('noDetail') });
        applyServerState(state);
        window.notify('Đã gửi thông báo.');
      }
    );
  };

  window.qWithdrawNotice = function (k) {
    window.guard('eventsAdmin');
    window.confirmAction('Thu hồi thông báo ' + k, 'Ẩn nội dung khỏi trang tin, giữ lịch sử.', 'Thu hồi', async (reason) => {
      const state = await apiRequest('POST', `/api/notices/${encodeURIComponent(k)}/withdraw`, { reason });
      applyServerState(state);
      window.notify('Đã thu hồi thông báo ' + k);
    });
  };

  window.submitFeedback = async function () {
    try {
      const res = await apiRequest('POST', '/api/public/feedback', {
        name: window.val('fbName'),
        email: window.val('fbEmail'),
        type: window.val('fbType'),
        space: window.val('fbStore'),
        rating: window.nval('fbRate'),
        detail: window.val('fbDetail'),
      }, 'public');
      const sentEmail = window.val('fbEmail');
      applyServerState(res.state);
      window.render();
      const created = window.db.feedback.find((x) => x.id === res.id);
      document.getElementById('fbTrack').value = res.id;
      document.getElementById('fbTrackEmail').value = sentEmail;
      if (created) {
        document.getElementById('fbResult').innerHTML = `<p class="note">Đã gửi vào CSDL. Mã tra cứu: <b>${window.e(created.id)}</b>.</p>${window.qFeedbackBody(created, false)}`;
      }
      window.notify('Đã gửi phản hồi ' + res.id);
    } catch (err) {
      window.notify(err.message);
    }
  };

  window.processFeedback = function (k) {
    window.guard('reviews');
    const a = window.db.feedback.find((x) => x.id === k);
    if (!a) return;
    const states = a.status === 'Đã xử lý' ? ['Đã xử lý'] : a.status === 'Đang xử lý' ? ['Đang xử lý', 'Đã xử lý'] : ['Mới', 'Đang xử lý', 'Đã xử lý'];
    window.modal(
      'Phản ánh ' + k,
      `${window.qFeedbackBody(a, true)}${window.field('Trạng thái', window.options('fbStatus', states.map((x) => [x, x]), a.status))}${window.field('Phản hồi cho khách', '<textarea id="fbReply" rows="4" maxlength="2000">' + window.e(a.reply) + '</textarea>')}`,
      'Lưu phản hồi',
      async () => {
        const state = await apiRequest('POST', `/api/feedback/${encodeURIComponent(k)}/respond`, { status: window.val('fbStatus'), reply: window.val('fbReply') });
        applyServerState(state);
        window.notify('Đã cập nhật phản ánh ' + k);
      }
    );
  };

  // --- Server-Side Report Exports (XLSX, PDF with Unicode font, CSV) ---
  async function downloadServerExport(fmt) {
    try {
      window.guard('reports');
      const params = new URLSearchParams({
        fmt,
        from_date: window.qReportFrom,
        to_date: window.qReportTo,
        at_date: window.qReportAt,
        floor: String(window.qReportFloor || 0),
        tenant_id: window.qReportTenant || '',
      });
      const res = await apiRequest('GET', `/api/reports/${encodeURIComponent(window.report)}/export?${params.toString()}`, null, 'admin');
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${window.report}_BaDu.${fmt}`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      window.notify(`Đã xuất tệp ${fmt.toUpperCase()} từ Backend OOP.`);
    } catch (err) {
      window.notify('Lỗi xuất báo cáo: ' + err.message);
    }
  }

  window.qExportXlsx = () => downloadServerExport('xlsx');
  window.exportCSV = () => downloadServerExport('csv');
  window.qExportPdf = () => downloadServerExport('pdf');

  const origReports = window.reports;
  window.reports = function () {
    const html = origReports();
    return html.replace(
      '<button class="button " onclick="window.print()">In / lưu PDF</button>',
      '<button class="button " onclick="qExportPdf()">Xuất PDF (.pdf)</button><button class="button " onclick="window.print()">In trang</button>'
    );
  };

  window.resetDemo = function () {
    window.qRecoveryGuard();
    window.modal('Khôi phục dữ liệu mẫu BaDu (SQLite)', `<p>Khôi phục CSDL SQLite 3NF về dữ liệu mẫu ban đầu.</p>${window.field('Nhập BaDu để xác nhận', window.input('qResetConfirm'))}`, 'Khôi phục dữ liệu', async () => {
      window.req(window.val('qResetConfirm') === 'BaDu', 'Nhập đúng BaDu để xác nhận.');
      const state = await apiRequest('POST', '/api/admin/reset-seed', {});
      applyServerState(state);
      window.notify('Đã khôi phục dữ liệu mẫu SQLite.');
    });
  };

  async function persistReadNotifications(items, explicitRec) {
    try {
      const rec = explicitRec || (typeof window.readKey === 'function' ? window.readKey() : '');
      if (!rec || rec === 'guest' || !items || !items.length) return;
      const state = await apiRequest('POST', '/api/inbox/mark-read', { recipient: rec, items }, 'public');
      if (state && state.inboxV6) {
        window.db.inboxV6 = window.db.inboxV6 || {};
        const serverList = state.inboxV6[rec] || [];
        const serverMap = new Map(serverList.map((x) => [x.key, x]));
        const localList = window.db.inboxV6[rec] || [];
        const merged = localList.map((n) => (serverMap.get(n.key)?.read ? { ...n, read: true } : n));
        for (const sItem of serverList) {
          if (!merged.some((x) => x.key === sItem.key)) merged.push(sItem);
        }
        window.db.inboxV6[rec] = merged;
      }
    } catch (err) {
      window.notify('Chưa lưu trạng thái đã đọc thông báo: ' + err.message);
    }
  }

  const origV5ReadAll = window.v5ReadAll;
  window.v5ReadAll = function () {
    const rec = typeof window.readKey === 'function' ? window.readKey() : '';
    const items = (typeof window.notifications === 'function' ? window.notifications() : []).slice();
    if (origV5ReadAll) origV5ReadAll();
    persistReadNotifications(items, rec);
  };

  const origV6Mark = window.v6Mark;
  window.v6Mark = function (i) {
    const rec = typeof window.readKey === 'function' ? window.readKey() : '';
    const list = typeof window.visibleNotes === 'function' ? window.visibleNotes() : [];
    const target = list[i];
    if (origV6Mark) origV6Mark(i);
    if (target) persistReadNotifications([target], rec);
  };

  const origV5Read = window.v5Read;
  window.v5Read = function (i) {
    const rec = typeof window.readKey === 'function' ? window.readKey() : '';
    const list = typeof window.visibleNotes === 'function' ? window.visibleNotes() : [];
    const target = list[i];
    if (origV5Read) origV5Read(i);
    if (target && target.read) persistReadNotifications([target], rec);
  };

  // Boot from server
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', bootstrapFromServer);
  } else {
    bootstrapFromServer();
  }
})();
