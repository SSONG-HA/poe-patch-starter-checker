/* ==========================================================================
   PoE 패치노트 스타터 검증기 v1.6.1 — 대시보드 프론트엔드
   외부 라이브러리 없이 동작하는 바닐라 JS. 로컬 서버(/api/*)와 통신한다.
   ========================================================================== */
(() => {
  'use strict';

  // ------------------------------------------------------------------ helpers
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const ESC = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
  const esc = (v) => String(v === null || v === undefined ? '' : v).replace(/[&<>"']/g, (c) => ESC[c]);
  const num = (v) => (Number.isFinite(Number(v)) ? Number(v).toLocaleString('ko-KR') : '–');
  const icon = (id, size = 15) =>
    `<svg width="${size}" height="${size}" aria-hidden="true"><use href="#${id}"/></svg>`;
  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));

  const VERDICT = {
    green: { text: '무사통과', emoji: '🟢' },
    yellow: { text: '일부 조정', emoji: '🟡' },
    red: { text: '핵심 너프', emoji: '🔴' },
  };

  const SLOT_KO = {
    'Weapon 1': '무기 1', 'Weapon 2': '무기 2', Weapon: '무기', Offhand: '보조 장비',
    Helmet: '투구', 'Body Armour': '갑옷', Gloves: '장갑', Boots: '장화', Belt: '허리띠',
    Amulet: '목걸이', Ring: '반지', 'Ring 1': '반지 1', 'Ring 2': '반지 2',
    'Flask 1': '플라스크 1', 'Flask 2': '플라스크 2', 'Flask 3': '플라스크 3',
    'Flask 4': '플라스크 4', 'Flask 5': '플라스크 5',
  };

  const FIT_FIELDS = [
    ['mapping', '맵핑'], ['bossing', '보스'], ['tankiness', '탱킹'],
    ['budget', '저자본'], ['ease', '편의'],
  ];

  const PRESETS = [
    { key: 'beginner', label: '초보 추천' },
    { key: 'ceiling', label: '고점·전환' },
    { key: 'allrounder', label: '올라운더' },
    { key: 'mapping', label: '맵핑' },
    { key: 'bossing', label: '보스' },
    { key: 'budget', label: '저자본' },
    { key: 'ease', label: '편의성' },
  ];

  // ------------------------------------------------------------------ state
  const S = {
    version: '',
    game: 'poe1',
    games: [],
    library: null,
    sync: null,
    notes: [],
    notesError: '',
    result: null,
    summary: null,
    builds: [],
    buildsMeta: { count: 0, builtin: 0, custom: 0, library_path: '' },
    view: 'dashboard',
    preset: 'ceiling',
    survival: { filter: 'all', q: '', id: null },
    guide: { id: null, data: null, stage: null, itemSet: null, q: '', variant: 'starter' },
    season: { id: '', current: '', list: [], data: null, archived: false, loaded: false },
    ai: { settings: null, buildId: null, data: null, loading: false },
    google: null,          // /api/google 연결 상태(v2.1.0)
    ceil: {},              // build_id → /api/ceiling 페이로드
    ceilOpen: {},          // 펼친 카드
    buffs: { min: 3, top: 15, kind: '', selected: 0 },
    busy: 0,
    lastStatus: '준비됨',
  };

  // ------------------------------------------------------------------ api
  async function api(path, body) {
    const opts = { headers: { 'X-App-Token': window.APP_TOKEN || '' } };
    if (body !== undefined) {
      opts.method = 'POST';
      opts.headers['Content-Type'] = 'application/json';
      opts.body = JSON.stringify(body);
    }
    let res;
    try {
      res = await fetch(path, opts);
    } catch (err) {
      throw new Error('로컬 서버와 연결이 끊겼습니다. 앱을 다시 실행해 주세요.');
    }
    let data = null;
    try {
      data = await res.json();
    } catch (err) {
      throw new Error(`서버 응답을 읽지 못했습니다 (HTTP ${res.status})`);
    }
    if (!res.ok || data.ok === false) {
      throw new Error((data && data.error) || `요청 실패 (HTTP ${res.status})`);
    }
    return data;
  }

  // ------------------------------------------------------------------ ui bits
  function toast(message, kind = 'info', ms = 4600) {
    const host = $('#toasts');
    const box = document.createElement('div');
    box.className = `toast ${kind}`;
    const ic = kind === 'error' ? 'i-alert' : kind === 'ok' ? 'i-check' : 'i-info';
    box.innerHTML = `<span class="t-ic">${icon(ic)}</span><div class="t-body">${esc(message)}</div>`;
    host.appendChild(box);
    setTimeout(() => {
      box.classList.add('out');
      setTimeout(() => box.remove(), 220);
    }, ms);
  }

  function setStatus(text, kind = '') {
    S.lastStatus = text;
    const chip = $('#chip-status-text');
    if (chip) chip.textContent = text;
    const holder = $('#chip-status');
    if (holder) holder.classList.toggle('warn', kind === 'error');
  }

  function busy(on, message = '') {
    S.busy = Math.max(0, S.busy + (on ? 1 : -1));
    const active = S.busy > 0;
    $('#progress-line').classList.toggle('on', active);
    const btn = $('#btn-analyze');
    btn.classList.toggle('loading', active);
    btn.disabled = active;
    const load = $('#ticker-loading');
    if (load) load.style.display = active ? 'inline-flex' : 'none';
    if (message) setStatus(message);
    if (!active && S.busy === 0) {
      $('#progress-line').classList.remove('on');
    }
  }

  function ticker(main, opts = {}) {
    const el = $('#ticker-main');
    el.textContent = main;
    el.classList.toggle('t-warn', !!opts.warn);
    if (opts.entry !== undefined) $('#ticker-entry').textContent = opts.entry;
    if (opts.version !== undefined) $('#ticker-version').textContent = opts.version;
  }

  const emptyState = (title, desc, ic = 'i-info') => `
    <div class="empty">
      <div class="e-icon">${icon(ic, 22)}</div>
      <h4>${esc(title)}</h4>
      <p>${esc(desc)}</p>
    </div>`;

  function stars(value) {
    const v = clamp(Number(value) || 0, 0, 5);
    return `<span class="stars" title="${v}/5">${[1, 2, 3, 4, 5]
      .map((i) => `<i class="${i <= v ? 'on' : ''}"></i>`)
      .join('')}</span>`;
  }

  function verdictPill(verdict) {
    const v = VERDICT[verdict] || { text: verdict || '미확인' };
    return `<span class="pill ${verdict}">${v.emoji || ''} ${esc(v.text)}</span>`;
  }

  function scoreColor(v) {
    if (v >= 4) return 'var(--green)';
    if (v >= 3) return 'var(--yellow)';
    return 'var(--red)';
  }

  // ------------------------------------------------------------------ modal
  let escHandler = null;

  function closeModal() {
    $('#modal-root').innerHTML = '';
    if (escHandler) {
      document.removeEventListener('keydown', escHandler);
      escHandler = null;
    }
  }

  function openModal({ title, body, footer = '', small = false, wide = false }) {
    const root = $('#modal-root');
    root.innerHTML = `
      <div class="modal-backdrop">
        <div class="modal ${small ? 'small' : ''}${wide ? ' wide' : ''}" role="dialog" aria-modal="true">
          <div class="modal-head">
            <h3>${esc(title)}</h3>
            <button class="btn ghost icon x" data-action="close-modal" title="닫기">${icon('i-close')}</button>
          </div>
          <div class="modal-body">${body}</div>
          ${footer ? `<div class="modal-foot">${footer}</div>` : ''}
        </div>
      </div>`;
    const back = $('.modal-backdrop', root);
    back.addEventListener('mousedown', (e) => {
      if (e.target === back) closeModal();
    });
    escHandler = (e) => {
      if (e.key === 'Escape') closeModal();
    };
    document.addEventListener('keydown', escHandler);
  }

  function confirmModal(title, message, okLabel = '확인') {
    return new Promise((resolve) => {
      let settled = false;
      const finish = (value) => {
        if (settled) return;
        settled = true;
        resolve(value);
      };
      openModal({
        title,
        small: true,
        body: `<p style="font-size:12.5px;color:var(--text-soft);line-height:1.65">${esc(message)}</p>`,
        footer: `<button class="btn ghost" id="modal-cancel">취소</button>
                 <button class="btn primary" id="modal-confirm">${esc(okLabel)}</button>`,
      });
      $('#modal-confirm').addEventListener('click', () => {
        finish(true);
        closeModal();
      });
      $('#modal-cancel').addEventListener('click', () => {
        finish(false);
        closeModal();
      });
      // X 버튼·바깥 클릭·ESC 로 닫힌 경우
      const observer = new MutationObserver(() => {
        if (!$('#modal-root').innerHTML) {
          observer.disconnect();
          finish(false);
        }
      });
      observer.observe($('#modal-root'), { childList: true });
    });
  }

  // ------------------------------------------------------------------ views
  const LEGACY_NAMES = {
    dashboard: '시즌 아카이브·추천',
    survival: '스타터 생존 검증',
    guide: '내 스타터·PoB 비교',
    buffs: '대폭 상향 탐지 · 내 스타터',
  };

  function showView(name) {
    S.view = name;
    $$('.view').forEach((v) => v.classList.toggle('active', v.dataset.view === name));
    $$('.nav-item').forEach((b) => b.classList.toggle('active', b.dataset.nav === name));
    $$('.tool-link').forEach((b) => b.classList.toggle('is-on', b.dataset.nav === name));
    const bar = $('#legacy-topbar');
    if (bar) {
      bar.hidden = false;
      const label = $('#legacy-name');
      if (label) label.textContent = LEGACY_NAMES[name] || '보조 도구';
    }
    const content = $('#content');
    if (content) content.scrollTop = 0;
  }

  // 위자드(2단계·3단계)로 들어오면 사이드 보조 뷰가 아니라 위자드 화면을 보여 준다.
  window.AppNav = showView;

  // ------------------------------------------------------------------ header
  function renderGames() {
    const host = $('#game-switch');
    host.innerHTML = S.games
      .map(
        (g) => `<button data-action="set-game" data-game="${esc(g.key)}"
          class="${g.key === S.game ? 'active' : ''}" role="tab"
          aria-selected="${g.key === S.game}">${esc(g.short)}</button>`
      )
      .join('');
  }

  function renderMeta() {
    const counts = (S.library && S.library.counts) || {};
    $('#chip-library-count').textContent = num(counts.total || 0);
    const game = S.games.find((g) => g.key === S.game);
    $('#foot-game').textContent = game ? game.label : S.game;
    const meta = S.buildsMeta;
    $('#foot-library').textContent = `스타터 ${num(meta.count || 0)}개 · 내 빌드 ${num(meta.custom || 0)}개`;
    $('#foot-path').textContent = meta.library_path || (S.library && S.library.path) || '';
    $('#manage-count').textContent = `내 빌드 ${num(meta.custom || 0)}`;
    const season = S.season.data;
    if (season) {
      const base = game ? game.short : S.game;
      $('#foot-game').textContent = `${base} · ${season.label}`;
    }
  }

  // ------------------------------------------------------------------ seasons
  function renderSeasons() {
    const sel = $('#season-select');
    if (!sel) return;
    if (!S.season.list.length) {
      sel.innerHTML = '<option value="">시즌 –</option>';
      return;
    }
    sel.innerHTML = S.season.list
      .map((s) => `<option value="${esc(s.id)}">${esc(s.label)}${typeof s.builds === 'number' ? ` (${s.builds})` : ''}</option>`)
      .join('');
    sel.value = S.season.id;
    sel.classList.toggle('past', !!S.season.archived);
    sel.title = S.season.data
      ? `${S.season.data.label}${S.season.data.period ? `\n${S.season.data.period}` : ''}${S.season.data.summary ? `\n${S.season.data.summary}` : ''}`
      : '시즌(리그) 선택';
  }

  async function loadSeasons() {
    try {
      const data = await api(`/api/seasons?game=${encodeURIComponent(S.game)}`);
      S.season.list = data.seasons || [];
      S.season.current = data.current || '';
      S.season.id = data.selected || data.current || '';
      S.season.data = S.season.list.find((x) => x.id === S.season.id) || null;
      S.season.archived = !!S.season.id && S.season.id !== S.season.current;
      S.season.loaded = true;
      renderSeasons();
      renderMeta();
    } catch (err) {
      toast(err.message, 'error');
    }
  }

  async function selectSeason(seasonId) {
    if (!seasonId || seasonId === S.season.id) return;
    busy(true, '시즌을 바꾸는 중…');
    try {
      const data = await api('/api/season', { game: S.game, season: seasonId });
      S.season.id = data.season;
      if (data.seasons) {
        S.season.list = data.seasons.seasons || S.season.list;
        S.season.current = data.seasons.current || S.season.current;
      }
      S.season.data = S.season.list.find((x) => x.id === S.season.id) || null;
      S.season.archived = !!S.season.id && S.season.id !== S.season.current;
      applyBuildsPayload(data.builds);
      if (S.season.archived) {
        S.guide.id = S.builds.length ? S.builds[0].id : null;
        S.guide.data = null;
        S.guide.variant = 'starter';
        if (S.guide.id) await selectGuide(S.guide.id, 'starter');
        showView('dashboard');
        ticker(`${S.season.data ? S.season.data.label : S.season.id} 아카이브 — ${num(S.builds.length)}개 빌드. 패치 생존 검증은 현재 시즌에서 합니다.`);
      } else {
        S.guide.data = null;
        renderDashboard();
        renderGuideList();
        renderGuide();
        ticker('현재 시즌으로 돌아왔습니다.');
      }
      renderSeasons();
      renderMeta();
      renderDashboard();
      renderSurvival();
      renderBuffs();
      renderGuideList();
      updateNavCounts();
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      busy(false);
    }
  }

  function applyBuildsPayload(data) {
    if (!data) return;
    S.builds = data.builds || [];
    S.buildsMeta = {
      count: data.count || 0,
      builtin: data.builtin || 0,
      custom: data.custom || 0,
      library_path: data.library_path || '',
    };
    if (data.season) S.season.data = data.season;
    if (data.season_id) S.season.id = data.season_id;
    if (typeof data.archived === 'boolean') S.season.archived = data.archived;
    renderMeta();
    updateNavCounts();
  }

  function renderSyncBadge() {
    const sync = S.sync || {};
    const updated = (sync.updated || '').trim();
    const badge = $('#sync-badge');
    badge.textContent = updated ? updated.replace(/^v/i, '') : '동봉';
    const foot = $('#foot-live');
    const liveNow = (sync.live || {});
    if (foot) {
      if (liveNow.total) {
        foot.style.display = '';
        foot.textContent = `실시간 +${num(liveNow.total)} (${liveNow.at || ''})`;
        foot.title = (liveNow.lines || []).join('\n');
      } else {
        foot.style.display = 'none';
        foot.textContent = '';
      }
    }
    const btn = $('#btn-sync');
    const live = sync.live || {};
    btn.title = `원격 카탈로그 + 실시간(EXILEFILTER·유튜브) 스타터 최신화${sync.catalog ? `\n${sync.catalog}` : ''}` +
      (sync.last_sync ? `\n마지막 동기화: ${sync.last_sync}` : '') +
      (live.summary ? `\n${live.summary}${live.at ? ` (${live.at})` : ''}` : '');
  }

  // ------------------------------------------------------------------ notes
  let notesRetry = 0;
  async function loadNotes(refresh = false) {
    const sel = $('#patch-select');
    sel.disabled = true;
    try {
      const data = await api(`/api/news?game=${encodeURIComponent(S.game)}&refresh=${refresh ? 1 : 0}`);
      S.notes = data.refs || [];
      S.notesError = data.error || '';
      if (!S.notes.length && data.loading && !refresh) {
        // 서버가 뒤에서 목록을 받아오는 중 — 화면은 먼저 뜨고 잠시 뒤 다시 확인한다.
        sel.innerHTML = '<option value="">패치노트 목록을 받아오는 중…</option>';
        ticker('패치노트 목록을 받아오는 중입니다. 화면은 그대로 쓰실 수 있어요.', { warn: false });
        if (notesRetry < 3) {
          notesRetry += 1;
          setTimeout(() => loadNotes(false), 2500 * notesRetry);
        }
      } else if (!S.notes.length) {
        sel.innerHTML = '<option value="">패치노트를 찾지 못했습니다</option>';
        ticker(
          S.notesError
            ? `패치노트 목록을 가져오지 못했습니다: ${S.notesError}`
            : '패치노트 목록이 비어 있습니다. 「붙여넣기」로 본문을 넣어 검사할 수 있습니다.',
          { warn: !!S.notesError }
        );
      } else {
        const previous = sel.value;
        sel.innerHTML = S.notes
          .map((r) => `<option value="${esc(r.url)}">${esc(r.display)}</option>`)
          .join('');
        if (previous && S.notes.some((r) => r.url === previous)) sel.value = previous;
        if (!S.result) {
          ticker(`최신 패치노트 ${S.notes.length}건을 불러왔습니다. 「분석 실행」을 눌러 주세요.`, {
            entry: '항목 –',
            version: '버전 –',
          });
        }
      }
      sel.disabled = false;
      if (refresh) toast(`패치노트 목록을 새로고침했습니다 (${S.notes.length}건)`, 'ok');
    } catch (err) {
      S.notes = [];
      sel.innerHTML = '<option value="">패치노트를 불러오지 못했습니다</option>';
      ticker(err.message, { warn: true });
      if (refresh) toast(err.message, 'error');
    } finally {
      sel.disabled = false;
    }
    updateNavCounts();
  }

  // ------------------------------------------------------------------ builds
  async function loadBuilds() {
    try {
      const season = S.season.id ? `&season=${encodeURIComponent(S.season.id)}` : '';
      const data = await api(`/api/builds?game=${encodeURIComponent(S.game)}${season}`);
      applyBuildsPayload(data);
      renderGuideList();
      renderCustomList();
      if (!S.guide.id && S.builds.length) {
        const preferred = S.builds.find((b) => b.custom) || S.builds[0];
        S.guide.id = preferred.id;
      }
      renderGuideList();
      renderDashboard();
    } catch (err) {
      toast(err.message, 'error');
    }
  }

  // ------------------------------------------------------------------ analyze
  async function analyze(textOverride) {
    if (S.busy > 0) return;
    if (S.season.archived) {
      // 패치노트 분석은 현재 시즌 기준이다 — 과거 시즌을 보다가 누르면 먼저 현재 시즌으로 돌린다.
      await selectSeason(S.season.current);
    }
    const body = { game: S.game, top: 15, min_buff: 3 };
    if (textOverride) {
      body.text = textOverride;
    } else {
      const url = $('#patch-select').value;
      if (!url) {
        toast('패치노트를 선택하거나 「붙여넣기」로 본문을 넣어 주세요.', 'error');
        return;
      }
      body.url = url;
    }
    busy(true, textOverride ? '붙여넣은 패치노트를 분석하는 중…' : '패치노트를 내려받아 분석하는 중…');
    try {
      const data = await api('/api/analyze', body);
      applyResult(data);
      const k = data.result.kpi;
      toast(`검사 완료 — 🟢 ${k.green} · 🟡 ${k.yellow} · 🔴 ${k.red} · 상향 ${k.buffs}`, 'ok');
      setStatus(`분석 완료 ${new Date().toLocaleTimeString('ko-KR', { hour: '2-digit', minute: '2-digit' })}`);
    } catch (err) {
      toast(err.message, 'error', 7000);
      setStatus('분석 실패', 'error');
    } finally {
      busy(false);
    }
  }

  function applyResult(data) {
    if (!data || !data.result) return;
    S.result = data.result;
    S.summary = data.summary;
    const ids = new Set(S.result.verdicts.map((v) => v.id));
    if (!S.survival.id || !ids.has(S.survival.id)) {
      S.survival.id = (S.result.verdicts.find((v) => v.verdict === 'red') || S.result.verdicts[0] || {}).id || null;
    }
    S.buffs.selected = 0;
    renderDashboard();
    renderSurvival();
    renderBuffs();
    renderGuideList();
    updateTicker();
    updateNavCounts();
    $('#dash-source').textContent = patchTitleKo(S.result.title || S.result.source || '패치노트');
    $('#dash-source').title = S.result.source || '';
    // v3.0.0 — 3단계 위자드도 같은 패치노트로 갱신한다.
    try {
      window.dispatchEvent(new CustomEvent('app:result', { detail: { source: S.result.source || '', title: S.result.title || '' } }));
    } catch (err) { /* 위자드 없이도 동작 */ }
  }

  function patchTitleKo(title) {
    const text = String(title || '').replace(/^Patch Notes\s*-\s*/i, '').trim();
    let m = text.match(/Content Update\s*([\d.]+[a-z]?)/i);
    if (m) return `콘텐츠 업데이트 ${m[1]}`;
    m = text.match(/^([\d.]+[a-z]?)\s*Patch Notes/i);
    if (m) return `${m[1]} 패치노트`;
    m = text.match(/^([\d.]+[a-z]?)\s*Hotfix(?:\s*(\d+))?/i);
    if (m) return `${m[1]} 핫픽스${m[2] ? ` ${m[2]}` : ''}`;
    return text;
  }

  function updateTicker() {
    if (!S.result) return;
    const k = S.result.kpi;
    const warn = (S.result.warnings || [])[0];
    ticker(
      `${patchTitleKo(S.result.title || S.result.source || '패치노트')} · ${num(S.result.entry_count)}개 항목 분석 · ` +
        `🟢 ${k.green} / 🟡 ${k.yellow} / 🔴 ${k.red}` + (warn ? ` · ⚠ ${warn}` : ''),
      {
        warn: !!warn,
        entry: `항목 ${num(S.result.entry_count)}`,
        version: S.result.version_hint ? `패치 ${S.result.version_hint}` : (S.game === 'poe2' ? 'PoE2 0.5' : 'PoE1 3.30'),
      }
    );
  }

  function updateNavCounts() {
    const total = S.result ? S.result.verdicts.length : 0;
    $('#nav-dash-count').textContent = S.result ? total : '–';
    $('#nav-survival-count').textContent = S.result ? total : '–';
    $('#nav-guide-count').textContent = S.buildsMeta.count || '–';
    $('#nav-buff-count').textContent = S.result ? S.result.kpi.buffs : '–';
  }

  // ------------------------------------------------------------------ dashboard
  function renderDashboard() {
    const view = document.querySelector('.view[data-view="dashboard"]');
    const archived = !!S.season.archived;
    if (view) view.classList.toggle('archived', archived);
    const rec = $('#rec-panel');
    if (rec) rec.hidden = archived;
    const columns = document.querySelector('.view[data-view="dashboard"] .dash-columns');
    if (columns) columns.hidden = archived;
    const panel = $('#archive-panel');
    if (panel) panel.hidden = !archived;
    renderOnboard();
    renderKpi();
    if (archived) {
      renderArchive();
      return;
    }
    renderPresets();
    renderRecs();
    renderAlerts();
    renderDashboardBuffs();
  }

  function renderKpi() {
    const host = $('#kpi-grid');
    if (!host) return;
    if (S.season.archived) {
      const rows = S.builds || [];
      const starters = rows.filter((r) => /리그 스타터/.test(r.kind || '')).length;
      const classes = new Set(rows.map((r) => r.class).filter(Boolean)).size;
      const season = S.season.data || {};
      const card = (label, value, cls, foot) => `
        <div class="kpi" style="--accent:var(--${cls})">
          <div class="kpi-top"><span>${label}</span><span class="icon-dot"></span></div>
          <div class="kpi-num">${num(value)}<small>개</small></div>
          <div class="kpi-foot">${foot}</div>
          <div class="kpi-bar"><span style="width:100%"></span></div>
        </div>`;
      host.innerHTML = [
        card('📚 시즌 빌드', rows.length, 'gold', esc(season.label || S.season.id)),
        card('🌱 리그 스타터', starters, 'green', '시즌 초반용으로 확인된 빌드'),
        card('🧬 전직 종류', classes, 'yellow', '서로 다른 전직 수'),
        card('✨ AI 가이드', rows.length, 'gold', '빌드마다 문서 생성 가능'),
      ].join('');
      return;
    }
    const k = S.result ? S.result.kpi : null;
    const total = k ? Math.max(1, k.total) : 1;
    const card = (label, value, cls, foot, bar) => `
      <div class="kpi" style="--accent:var(--${cls})">
        <div class="kpi-top"><span>${label}</span><span class="icon-dot"></span></div>
        <div class="kpi-num">${value === null ? '–' : num(value)}${value === null ? '' : '<small>개</small>'}</div>
        <div class="kpi-foot">${foot}</div>
        <div class="kpi-bar"><span style="width:${k ? bar : 0}%"></span></div>
      </div>`;
    host.innerHTML = [
      card('🟢 생존', k ? k.green : null, 'green', k ? `전체 ${num(k.total)}개 중 ${Math.round((k.green / total) * 100)}%` : '분석을 실행하면 채워집니다', k ? (k.green / total) * 100 : 0),
      card('🟡 주의', k ? k.yellow : null, 'yellow', k ? '수치 조정·일부 변경 포함' : '분석 대기', k ? (k.yellow / total) * 100 : 0),
      card('🔴 위험', k ? k.red : null, 'red', k ? (k.red ? '핵심 스킬 너프 — 대안 검토' : '핵심 너프 없음') : '분석 대기', k ? (k.red / total) * 100 : 0),
      card('⬆ 상향', k ? k.buffs : null, 'gold', k ? '이번 패치에서 오른 항목' : '분석 대기', k ? Math.min(100, (k.buffs / Math.max(12, total)) * 100) : 0),
    ].join('');
  }

  // ------------------------------------------------------ 시즌 아카이브(v2.0.0)
  function archiveCard(row) {
    const kind = row.kind || '';
    const cls = row.class_ko || row.class || '';
    const main = row.main_ko || row.main || '';
    return `<article class="archive-card" data-id="${esc(row.id)}">
      <div class="ac-top">
        <h4>${esc(row.name)}</h4>
        <span class="ac-kind">${esc(kind)}</span>
      </div>
      <div class="ac-line">${esc([cls, main, row.level ? `${row.level}레벨` : ''].filter(Boolean).join(' · '))}</div>
      ${badgeHtml(row.badges)}
      ${row.origin ? `<div class="ac-src">${esc(row.origin)}</div>` : ''}
      <div class="ac-note">${esc(row.note || '')}</div>
      <div class="ac-actions">
        <button class="btn small ai" data-action="ai-guide" data-id="${esc(row.id)}">${icon('i-spark', 13)} AI 가이드</button>
        <button class="btn small" data-action="open-archive-guide" data-id="${esc(row.id)}">${icon('i-book', 13)} PoB 가이드</button>
        <button class="btn small ghost" data-action="copy-code" data-id="${esc(row.id)}">${icon('i-copy', 13)} 코드</button>
        ${row.source ? `<button class="btn small ghost" data-action="open-source" data-url="${esc(row.source)}">${icon('i-external', 13)} 원본</button>` : ''}
      </div>
    </article>`;
  }

  function renderArchive() {
    const season = S.season.data || {};
    const source = $('#dash-source');
    if (source) source.textContent = '과거 시즌 아카이브';
    $('#archive-title').textContent = season.label ? `${season.label} 아카이브` : '시즌 아카이브';
    $('#archive-sub').textContent = season.expansion && season.expansion !== season.league
      ? `${season.league} · ${season.expansion} — 시즌 대표 스타터와 실제 PoB 코드`
      : `${season.league || '과거 시즌'} — 시즌 대표 스타터와 실제 PoB 코드`;
    const note = $('#archive-note');
    const meta = (season.meta || []).map((m) => `<span class="tag">${esc(m)}</span>`).join(' ');
    note.innerHTML = `<strong>${esc(season.summary || '과거 시즌 기록입니다.')}</strong>
      <div class="meta">${esc(season.period || '')}${season.league ? ` · ${esc(season.league)}` : ''}</div>
      ${meta ? `<div class="tag-row" style="margin-top:6px">${meta}</div>` : ''}
      <div class="meta" style="margin-top:6px">과거 시즌에는 패치 생존 검증을 하지 않습니다 — 이 화면은 빌드·PoB·AI 가이드 열람용입니다.</div>`;
    $('#archive-count').textContent = `${num((S.builds || []).length)}개`;
    const grid = $('#archive-grid');
    grid.innerHTML = (S.builds || []).length
      ? S.builds.map(archiveCard).join('')
      : emptyState('이 시즌 빌드가 없습니다', '아카이브 데이터를 찾지 못했습니다.', 'i-book');
  }

  function renderPresets() {
    const host = $('#fit-presets');
    host.innerHTML = PRESETS.map(
      (p) => `<button class="chip ${S.preset === p.key ? 'active' : ''}" data-action="preset" data-key="${p.key}">${p.label}</button>`
    ).join('');
  }

  function easeReason(entry) {
    const fit = entry.fit || {};
    const bits = [`편의 ${fit.ease}`, `저자본 ${fit.budget}`, `탱킹 ${fit.tankiness}`];
    const tags = (fit.tags || []).slice(0, 2).join(' · ');
    const patch = entry.buffs || entry.nerfs ? `패치 상향 ${entry.buffs} · 너프 ${entry.nerfs}` : '패치 영향 없음';
    return `${bits.join(' · ')} · ${patch}${tags ? ` · ${tags}` : ''}`;
  }

  // ---------------------------------------------------------- 초보 UX(v2.2.0)
  // 함정 경고 배지 — 서버(badges.py)가 계산한 것을 카드 겉면에 붙인다.
  function badgeHtml(badges) {
    const rows = badges || [];
    if (!rows.length) return '';
    return `<div class="rec-badges">${rows
      .map((b) => `<span class="b-badge ${b.tone || 'info'}" title="${esc(b.tip || '')}">${esc(b.label)}</span>`)
      .join('')}</div>`;
  }

  // 용어 마우스 오버 툴팁 — 초보가 헷갈리는 핵심 스탯 이름에 점선 밑줄 + 설명을 붙인다.
  const TERMS = {
    'EHP': '유효 체력(EHP) — 피해를 막는 방어력까지 계산해 「실제로 버티는 총량」. 숫자가 클수록 한 방에 죽기 어렵다.',
    '유효 체력': '유효 체력(EHP) — 피해를 막는 방어력까지 계산해 「실제로 버티는 총량」. 숫자가 클수록 한 방에 죽기 어렵다.',
    '유효 생명력': '유효 생명력(EHP) — 피해를 막는 방어력까지 계산해 「실제로 버티는 총량」. 숫자가 클수록 한 방에 죽기 어렵다.',
    'DPS': '초당 피해(DPS) — 1초 동안 내는 피해량. 보스 잡는 속도를 보려면 단일 대상 DPS를 본다.',
    '도트 DPS': '지속 피해 DPS — 중독·점화·감전처럼 「시간이 지나며 쌓이는 피해」의 초당량.',
    '방어도': '방어도(Armour) — 맞는 피해를 깎아 주는 수치. 큰 일격(한 방에 크게 맞는 공격)에는 효과가 줄어든다.',
    '회피': '회피(Evasion) — 공격을 아예 안 맞을 확률. 운이 나쁘면 연속으로 맞을 수 있어 생명력도 함께 채운다.',
    '에너지 보호막': '에너지 보호막(ES) — 생명력 위에 얹는 보호막. 카오스 피해만은 그대로 통과한다.',
    '주문 피해 억제': '주문 피해 억제(Spell Suppression) — 적 주문 피해를 절반 수준으로 깎아 맞는 능력. 회피와 세트로 보는 방어 수치다.',
    '점유': '점유(Reservation) — 오라·전령을 켜 두는 데 쓰는 생명력/마나 비율. 점유를 다 쓰면 그 자원으로 다른 스킬을 못 쓴다.',
    '막기': '막기(Block) — 공격·주문을 방패로 막아 피해를 크게 줄이는 확률.',
  };

  function termTip(label) {
    const tip = TERMS[label];
    return tip
      ? `<span class="term-tip" tabindex="0" title="${esc(tip)}">${esc(label)}</span>`
      : esc(label);
  }

  // 첫 화면 3단계 안내 배너 — 닫으면 localStorage 에 기억되어 다시 뜨지 않는다.
  const ONBOARD_STORE = 'pobStarterChecker.onboardDismissed';

  function onboardDismissed() {
    try {
      return localStorage.getItem(ONBOARD_STORE) === '1';
    } catch (err) {
      return false;
    }
  }

  function renderOnboard() {
    const host = $('#onboard-banner');
    if (!host) return;
    host.hidden = onboardDismissed();
    host.innerHTML = `
      <div class="ob-steps">
        <div class="ob-step"><em>1</em><span><b>게임·시즌 선택</b> — 위에서 PoE1/PoE2 와 시즌을 고른다</span></div>
        <div class="ob-step"><em>2</em><span><b>추천 스타터 클릭</b> — 「초보 추천」 필터에서 카드를 누른다</span></div>
        <div class="ob-step"><em>3</em><span><b>가이드 탭에서 액트 따라하기</b> — 액트 체크리스트를 한 줄씩 지운다</span></div>
      </div>
      <button class="ob-close" data-action="dismiss-onboard" title="이 안내를 다시 보지 않기">${icon('i-close', 14)} 닫기</button>`;
  }

  // 액트(캠페인) 구간 실전 체크리스트 — localStorage 저장 + 진행률 표시.
  const ACT_STORE = 'pobStarterChecker.actChecklist';

  const ACT_LIST = [
    { no: 1, title: '액트 1', items: [
      { text: '네사에서 주력 젬·서포트 젬 구매 (퀘스트 보상 젬 포함)', vendor: '네사' },
      { text: '생명력 위주 장비로 갈아입기 — 방어력 수치는 아직 부담 없이', warn: false },
      { text: '이동속도 10% 이상 장화 확보', warn: false },
    ]},
    { no: 2, title: '액트 2', items: [
      { text: '이이나에서 서포트 젬 보충 — 주력기와 맞는 서포트 위주', vendor: '이이나' },
      { text: '화염·번개 저항 장비 착 시작 — 저항이 0%면 맵에서 갑자기 죽는다', warn: true },
      { text: '주력 링크를 3링크로 맞추기', warn: false },
    ]},
    { no: 3, title: '액트 3', items: [
      { text: '클라리사·시조사에서 주력 젬 상위 레벨 구매', vendor: '클라리사 · 시조사' },
      { text: '저항 3종 30% 이상 유지 — 액트 5 부터 −30% 패널티가 온다', warn: true },
      { text: '생명력 2,500 목표 — 트리에서 생명력 노드 우선', warn: false },
    ]},
    { no: 4, title: '액트 4', items: [
      { text: '4링크 전환 — 서포트 젬 하나를 더 얹는다', warn: false },
      { text: '저항 보강 — 냉기 저항까지 챙기기', warn: false },
    ]},
    { no: 5, title: '액트 5', items: [
      { text: '클리어 직후 저항 −30% 패널티 — 장비에서 저항을 다시 75%까지 채우기', warn: true },
      { text: '생명력 3,500 목표', warn: false },
    ]},
    { no: 6, title: '액트 6', items: [
      { text: '릴리 로스 상점 확인 — 놓친 주력·서포트 젬을 여기서 한 번에 구매', vendor: '릴리 로스' },
      { text: '저항 재점검 — −30% 패널티 상태에서 75% 유지', warn: true },
    ]},
    { no: 7, title: '액트 7', items: [
      { text: '생명력 4,000 목표 — 부족하면 트리·장비에서 생명력 보강', warn: false },
      { text: '이동기 업그레이드 — 이동 속도가 파밍 속도다', warn: false },
    ]},
    { no: 8, title: '액트 8', items: [
      { text: '저항 75% 재점검 — 빠진 부위 하나씩 교체', warn: false },
      { text: '플라스크 세팅 — 저항 플라스크·생명력 플라스크 확보', warn: false },
    ]},
    { no: 9, title: '액트 9', items: [
      { text: '생명력 5,000 목표', warn: false },
      { text: '주력 젬 레벨 19+ 확인 — 상인·보상으로 교체', warn: false },
    ]},
    { no: 10, title: '액트 10', items: [
      { text: '클리어 직후 저항 −60% 패널티 — 최종 저항 75% 재달성', warn: true },
      { text: '판테온 설정 — 주신·소신 하나씩', warn: false },
      { text: '릴리 로스에서 최종 젬 세트 구매', vendor: '릴리 로스' },
    ]},
  ];

  function actChecks(buildId) {
    try {
      return JSON.parse(localStorage.getItem(ACT_STORE) || '{}')[buildId] || {};
    } catch (err) {
      return {};
    }
  }

  function actSaveCheck(buildId, key, on) {
    let all = {};
    try {
      all = JSON.parse(localStorage.getItem(ACT_STORE) || '{}');
    } catch (err) {
      all = {};
    }
    const row = all[buildId] || {};
    if (on) row[key] = 1;
    else delete row[key];
    all[buildId] = row;
    try {
      localStorage.setItem(ACT_STORE, JSON.stringify(all));
    } catch (err) { /* 저장 실패는 무시(체크 상태만 남지 않는다) */ }
    return row;
  }

  function actProgress(buildId) {
    const total = ACT_LIST.reduce((sum, act) => sum + act.items.length, 0);
    let done = 0;
    const saved = actChecks(buildId);
    done = Object.keys(saved).length;
    return { total, done: Math.min(done, total), pct: total ? Math.round((Math.min(done, total) / total) * 100) : 0 };
  }

  // 주력 링크의 젬 색깔 → 필요 홈(소켓) 색깔 조합 (예: R-R-G)
  const COLOR_LETTER = { red: 'R', green: 'G', blue: 'B', white: 'W' };
  const COLOR_KO = { red: '빨강', green: '초록', blue: '파랑', white: '특성 없음' };

  function socketCombos(g) {
    const sets = (g.skill_sets || []).length
      ? [(g.skill_sets || []).find((s) => s.active) || (g.skill_sets || [])[0]]
      : [];
    const out = [];
    for (const set of sets) {
      for (const link of (set.links || []).slice(0, 3)) {
        const gems = (link.gems || []).slice(0, 5);
        if (gems.length < 3) continue;
        const letters = gems.map((gem) => COLOR_LETTER[gem.color] || 'W');
        const label = letters.join('-');
        const names = gems.map((gem) => gem.korean || gem.name).join(' · ');
        out.push({
          link: link.main ? '메인' : '보조',
          label,
          count: letters.length,
          names,
          colors: gems.map((gem) => gem.color || 'white'),
        });
      }
    }
    return out;
  }

  function actChecklistHtml(g) {
    const buildId = g.build_id || g.name || '';
    const prog = actProgress(buildId);
    const combos = socketCombos(g);
    const comboHtml = combos.length
      ? `<div class="ac-combo"><b>장비 홈 색깔 미리보기</b>${combos
          .map((c) => `<span class="ac-combo-chip" title="${esc(c.names)} — 이 색깔 홈이 나올 때까지 장비를 바꿔 끼운다">
            <em>${esc(c.link)} ${c.count}링크</em>
            ${c.colors.map((color) => `<i class="socket ${color}"></i>`).join('')}
            <b>${esc(c.label)}</b>
          </span>`)
          .join('')}</div>`
      : '';
    const acts = ACT_LIST.map((act) => {
      const done = act.items.filter((_, i) => actChecks(buildId)[`a${act.no}c${i}`]).length;
      return `<details class="ac-act" ${act.no === 1 ? 'open' : ''}>
        <summary><span class="ac-name">${esc(act.title)}</span><span class="ac-count">${done}/${act.items.length}</span></summary>
        <div class="ac-items">${act.items
          .map(
            (item, i) => {
              const key = `a${act.no}c${i}`;
              const on = !!actChecks(buildId)[key];
              return `<label class="ct-check ac-item ${on ? 'on' : ''} ${item.warn ? 'warn' : ''} ${item.vendor ? 'vendor' : ''}">
                <input type="checkbox" data-action="act-check" data-build="${esc(buildId)}" data-key="${key}" ${on ? 'checked' : ''}>
                <span>${item.warn ? '⚠ ' : ''}${esc(item.text)}</span>
              </label>`;
            }
          )
          .join('')}</div>
      </details>`;
    }).join('');
    return `<div class="act-check">
      <div class="ac-head">
        <div class="section-title">액트 실전 체크리스트 <span class="muted" style="font-size:10px;letter-spacing:0">액트 1~10 — 누르면 저장됩니다</span></div>
        <div class="ac-progress" title="액트 체크리스트 ${prog.done}/${prog.total}">
          <div class="cs-bar"><i style="width:${prog.pct}%"></i></div>
          <span>캠페인 진행 <b>${prog.pct}%</b> · ${prog.done}/${prog.total}</span>
        </div>
      </div>
      ${comboHtml}
      <div class="ac-acts">${acts}</div>
    </div>`;
  }

  function refreshActProgress() {
    const host = $('#guide-main .act-check .ac-progress');
    if (!host) return;
    const g = S.guide.data;
    if (!g) return;
    const prog = actProgress(g.build_id || g.name || '');
    host.title = `액트 체크리스트 ${prog.done}/${prog.total}`;
    host.innerHTML = `<div class="cs-bar"><i style="width:${prog.pct}%"></i></div>
      <span>캠페인 진행 <b>${prog.pct}%</b> · ${prog.done}/${prog.total}</span>`;
  }

  // ------------------------------------------------------- 고점·전환 상세
  const CEIL_MODE_CLASS = { keep: 'keep', swap: 'swap', respec: 'respec', estimate: 'estimate' };

  function planOf(entry) {
    if (!entry) return {};
    return entry.plan || (entry.fit && entry.fit.plan) || {};
  }

  function planForBuild(id) {
    const row = (S.builds || []).find((b) => b.id === id);
    return (row && row.plan) || {};
  }

  function ceilModeBadge(plan) {
    const mode = CEIL_MODE_CLASS[plan.mode] || 'keep';
    return `<span class="ceil-mode ${mode}">${esc(plan.mode_label || '')}</span>`;
  }

  function ceilFlowHtml(name, plan) {
    if (!plan || !plan.target) return '';
    // 카드 제목과 겹치지 않게 괄호(제작자·리그)는 빌드 이름에서만 뺀다.
    const short = String(name || '').replace(/\s*\([^)]*\)\s*$/, '').trim() || name;
    return `<div class="ceil-flow">
        <div class="cf-node">
          <em>스타터</em>
          <b>${esc(short)}</b>
        </div>
        <div class="cf-arrow" aria-hidden="true">↓</div>
        <div class="cf-node end">
          <em>고점</em>
          <b>${esc(plan.target)}</b>
        </div>
      </div>`;
  }

  function ceilDetailRows(plan, compact = false) {
    if (!plan || !plan.target) return '';
    const core = (plan.core || []).length
      ? `<div class="tag-row">${(plan.core || []).map((c) => `<span class="tag">${esc(c)}</span>`).join('')}</div>`
      : '<span class="muted">—</span>';
    // 카드 안에서는 단계별 타임라인이 같은 내용을 더 자세히 보여 주므로 요약만 남긴다.
    const rows = compact
      ? [['고점 빌드', plan.summary ? esc(plan.summary) : '—']]
      : [
          ['고점 빌드', plan.summary ? esc(plan.summary) : '—'],
          ['스타터 구간', plan.starter ? esc(plan.starter) : '—'],
          ['전환 시점 · 조건', plan.when ? esc(plan.when) : '—'],
          ['핵심 코어템', core],
          ['예상 자본', plan.budget ? esc(plan.budget) : '—'],
          ['도달 콘텐츠', plan.content ? esc(plan.content) : '—'],
        ];
    rows.push(['스타터 구간', plan.starter ? esc(plan.starter) : '—']);
    if (plan.diff) rows.push(['전환 전 → 후', esc(plan.diff)]);
    return `<dl class="cd-list">${rows
      .map(([k, v]) => `<div class="cd-row"><dt>${k}</dt><dd>${v}</dd></div>`)
      .join('')}</dl>`;
  }

  function ceilLegendHtml() {
    return `<div class="cl-title">${icon('i-diamond', 14)} 고점이 뭔가요?</div>
      <p class="cl-body">고점 = 이 스타터로 자본을 모은 뒤 도달하는 <b>최종 빌드(엔드게임 상한)</b>. 액트·초반 파밍을 이 스타터로 민 다음, 카드의 「고점 상세」를 펼치면 전환 시점·코어템·자본·도달 콘텐츠가 나온다.</p>
      <div class="cl-modes">
        <span><b class="ceil-mode keep">전직 유지 투자형</b> 같은 전직·같은 스킬에 투자만</span>
        <span><b class="ceil-mode swap">같은 전직 · 스킬 교체형</b> 전직은 그대로, 주력기를 갈아탐</span>
        <span><b class="ceil-mode respec">전직 변경</b> 같은 직업의 다른 전직 (랩 재수행)</span>
        <span><b class="ceil-mode estimate">PoB 자동 추정</b> 직접 추가한 빌드</span>
      </div>`;
  }

  // ------------------------------------------------- 고점 상세(v1.6.0)
  const CEIL_STORE = 'pobStarterChecker.ceilingCheck';

  function ceilChecks(buildId) {
    try {
      return JSON.parse(localStorage.getItem(CEIL_STORE) || '{}')[buildId] || {};
    } catch (err) {
      return {};
    }
  }

  function ceilSaveCheck(buildId, key, on) {
    let all = {};
    try {
      all = JSON.parse(localStorage.getItem(CEIL_STORE) || '{}');
    } catch (err) {
      all = {};
    }
    const row = all[buildId] || {};
    if (on) row[key] = 1;
    else delete row[key];
    all[buildId] = row;
    try {
      localStorage.setItem(CEIL_STORE, JSON.stringify(all));
    } catch (err) { /* 저장 실패는 무시(체크 상태만 남지 않는다) */ }
    return row;
  }

  function ceilCheckKeys(roadmap) {
    const keys = [];
    (roadmap.stages || []).forEach((stage) => {
      (stage.checks || []).forEach((_, i) => keys.push({ key: `s${stage.no}c${i}`, no: stage.no }));
      (stage.conditions || []).forEach((_, i) => keys.push({ key: `s${stage.no}k${i}`, no: stage.no }));
      (stage.items || []).forEach((_, i) => keys.push({ key: `s${stage.no}i${i}`, no: stage.no }));
    });
    return keys;
  }

  function ceilProgress(buildId, roadmap) {
    const keys = ceilCheckKeys(roadmap);
    const done = ceilChecks(buildId);
    const hit = keys.filter((row) => done[row.key]).length;
    return { total: keys.length, done: hit, pct: keys.length ? Math.round((hit / keys.length) * 100) : 0 };
  }

  function ceilStageProgress(buildId, stage) {
    const total = (stage.checks || []).length + (stage.conditions || []).length + (stage.items || []).length;
    if (!total) return null;
    const done = ceilChecks(buildId);
    let hit = 0;
    (stage.checks || []).forEach((_, i) => { if (done[`s${stage.no}c${i}`]) hit += 1; });
    (stage.conditions || []).forEach((_, i) => { if (done[`s${stage.no}k${i}`]) hit += 1; });
    (stage.items || []).forEach((_, i) => { if (done[`s${stage.no}i${i}`]) hit += 1; });
    return { total, done: hit, pct: Math.round((hit / total) * 100) };
  }

  function ceilCheckRow(buildId, key, text, checked) {
    return `<label class="ct-check${checked ? ' on' : ''}">
      <input type="checkbox" data-action="ceil-check" data-build="${esc(buildId)}" data-key="${esc(key)}" ${checked ? 'checked' : ''}>
      <span>${esc(text)}</span>
    </label>`;
  }

  function fmtNum(value) {
    const n = Number(value);
    if (!Number.isFinite(n) || !n) return '–';
    if (n >= 1000000) return `${(n / 1000000).toFixed(2)}M`;
    if (n >= 1000) return `${(n / 1000).toFixed(1)}K`;
    return String(Math.round(n));
  }

  function ceilCompareHtml(payload) {
    const cmp = payload.compare || {};
    const high = payload.ceiling || {};
    if (!high.available) return '';
    if (cmp.identical) {
      return `<div class="ct-sec"><div class="ct-sec-title">스타터 ↔ 고점 비교</div>
        <div class="hint">이 PoB는 <b>고점 구성 그 자체</b>입니다(제작자 최종 PoB). 장비·젬 교체 표는 없고,
        아래 3단계 로드맵의 구매 순서를 따라가면 됩니다.</div></div>`;
    }
    const resistRow = cmp.resists
      ? `<tr><td>저항(화염/냉기/번개)</td><td class="num">${esc(cmp.resists.starter)}</td>
         <td class="num gold">${esc(cmp.resists.ceiling)}</td><td class="num">–</td></tr>`
      : '';
    const stats = (cmp.stats || []).length || resistRow
      ? `<table class="ct-cmp stats">
          <thead><tr><th>항목${cmp.stats_source === 'pob' ? ' · PoB 계산' : ''}</th><th>스타터 PoB</th><th>고점 PoB</th><th>배수</th></tr></thead>
          <tbody>${(cmp.stats || []).map((row) => `<tr>
            <td>${termTip(row.label)}</td>
            <td class="num">${fmtNum(row.starter)}</td>
            <td class="num gold">${fmtNum(row.ceiling)}</td>
            <td class="num">${row.ratio ? `×${row.ratio >= 100 ? Math.round(row.ratio) : Number(row.ratio).toFixed(2)}` : '–'}</td>
          </tr>`).join('')}${resistRow}</tbody>
        </table>
        ${cmp.stats_note ? `<div class="hint" style="margin:-2px 0 8px">${esc(cmp.stats_note)}</div>` : ''}`
      : `<div class="hint">${esc(cmp.stats_note || '고점 수치는 PoB에서 계산해야 합니다.')}</div>`;
    const gemsOut = (cmp.gems_out || []).map((g) => `<span class="gem-pill out">− ${esc(g.name)}</span>`).join('');
    const gemsIn = (cmp.gems_in || []).map((g) => `<span class="gem-pill in">+ ${esc(g.name)}</span>`).join('');
    const gemBlock = gemsOut || gemsIn
      ? `<div class="ct-gems"><div class="ct-gems-side"><b>빠지는 젬</b><div>${gemsOut || '<span class="muted">없음</span>'}</div></div>
         <div class="ct-gems-side"><b>들어오는 젬</b><div>${gemsIn || '<span class="muted">없음</span>'}</div></div></div>`
      : '<div class="hint">주력 링크의 젬 구성이 같습니다.</div>';
    const treeNote = cmp.tree_note ? `<div class="hint" style="margin:-2px 0 8px">${esc(cmp.tree_note)}</div>` : '';
    const items = (cmp.items || []).length
      ? `<table class="ct-cmp items"><thead><tr><th>부위</th><th>스타터</th><th>고점</th></tr></thead><tbody>
          ${cmp.items.map((row) => `<tr><td>${esc(row.slot)}</td>
            <td>${row.from ? esc(row.from) : '<span class="muted">비어 있음</span>'}</td>
            <td class="gold">${row.to ? esc(row.to) : '<span class="muted">비어 있음</span>'}</td></tr>`).join('')}
        </tbody></table>`
      : '<div class="hint">장비 구성이 같습니다.</div>';
    const keystones = ((cmp.keystones_in || []).length || (cmp.keystones_out || []).length)
      ? `<div class="tag-row" style="margin-top:6px">
          ${(cmp.keystones_out || []).map((k) => `<span class="gem-pill out">− ${esc(k)}</span>`).join('')}
          ${(cmp.keystones_in || []).map((k) => `<span class="gem-pill in">+ ${esc(k)}</span>`).join('')}
        </div>`
      : '';
    return `<div class="ct-sec"><div class="ct-sec-title">스타터 ↔ 고점 비교</div>
      ${stats}${treeNote}${gemBlock}${items}${keystones}</div>`;
  }

  function ceilTradeHtml(payload) {
    const trade = payload.trade || {};
    const rows = (trade.items || []).filter((row) => row.url);
    if (!rows.length) return '';
    const extras = (trade.extras || []).filter((row) => row.url).slice(0, 8);
    return `<div class="ct-sec"><div class="ct-sec-title">코어템 거래소 (${esc(trade.league || '')})</div>
      <div class="ct-trade">${rows.map((row) => `
        <a class="trade-badge" href="#" data-action="open-source" data-url="${esc(row.url)}" title="${esc(row.detail || row.name)} 검색">
          ${esc(row.name)}${row.cost ? `<em>${esc(row.cost)}</em>` : ''}
        </a>`).join('')}</div>
      ${extras.length ? `<div class="ct-trade-sub">고점 PoB의 다른 고유 아이템</div>
      <div class="ct-trade">${extras.map((row) => `
        <a class="trade-badge ghost" href="#" data-action="open-source" data-url="${esc(row.url)}" title="${esc(row.name)} 검색">
          ${esc(row.name)}
        </a>`).join('')}</div>` : ''}
      <div class="hint">누르면 한국 공식 거래소에서 그 아이템의 온라인 매물이 열립니다.</div>
    </div>`;
  }

  function ceilFarmHtml(payload) {
    const rm = payload.roadmap || {};
    const farm = rm.farm || [];
    const avoid = rm.avoid || [];
    if (!farm.length && !avoid.length) return '';
    return `<div class="ct-sec ct-farm">
      ${farm.length ? `<div class="ct-farm-row ok"><b>잘 맞는 파밍</b>${farm.map((f) => `<span class="badge ok">${esc(f)}</span>`).join('')}</div>` : ''}
      ${avoid.length ? `<div class="ct-farm-row bad"><b>피할 지도 모드</b>${avoid.map((f) => `<span class="badge bad">${esc(f)}</span>`).join('')}</div>` : ''}
    </div>`;
  }

  function ceilStagesHtml(payload) {
    const rm = payload.roadmap || {};
    const stages = rm.stages || [];
    if (!stages.length) return '';
    const buildId = payload.build_id;
    const done = ceilChecks(buildId);
    return `<div class="ct-sec"><div class="ct-sec-title">단계별 로드맵</div>
      <ol class="ct-timeline">${stages.map((stage) => {
        const prog = ceilStageProgress(buildId, stage);
        const checks = (stage.checks || []).map((text, i) => ceilCheckRow(buildId, `s${stage.no}c${i}`, text, done[`s${stage.no}c${i}`])).join('');
        const conds = (stage.conditions || []).map((text, i) => ceilCheckRow(buildId, `s${stage.no}k${i}`, text, done[`s${stage.no}k${i}`])).join('');
        const items = (stage.items || []).map((item, i) => ceilCheckRow(buildId, `s${stage.no}i${i}`, `${item.name}${item.cost ? ` · ${item.cost}` : ''}`, done[`s${stage.no}i${i}`])).join('');
        const steps = (stage.steps || []).length
          ? `<ol class="ct-steps">${stage.steps.map((step) => `<li>${esc(step)}</li>`).join('')}</ol>` : '';
        return `<li class="ct-stage">
          <div class="ct-head">
            <span class="ct-no">${stage.no}</span>
            <b>${esc(stage.title)}</b>
            <span class="pill gold">${esc(stage.budget || '')}</span>
            ${prog ? `<span class="ct-prog"><i style="width:${prog.pct}%"></i><em>${prog.done}/${prog.total}</em></span>` : ''}
          </div>
          <p class="ct-goal">${esc(stage.goal || '')}</p>
          ${checks ? `<div class="ct-list"><div class="ct-list-title">필수 하한선</div>${checks}</div>` : ''}
          ${conds ? `<div class="ct-list"><div class="ct-list-title">전환 전 조건</div>${conds}</div>` : ''}
          ${items ? `<div class="ct-list"><div class="ct-list-title">${stage.no === 2 ? '구매 우선순위 · 예상 자본' : '최종 업그레이드'}</div>${items}</div>` : ''}
          ${steps}
          ${stage.expect ? `<div class="ct-expect">목표: ${esc(stage.expect)}</div>` : ''}
        </li>`;
      }).join('')}</ol></div>`;
  }

  function ceilPitfallHtml(payload) {
    const rows = (payload.roadmap || {}).pitfalls || [];
    if (!rows.length) return '';
    return `<div class="ct-sec ct-pitfall"><div class="ct-sec-title">전환 주의사항</div>
      <ul>${rows.map((row) => `<li>${esc(row)}</li>`).join('')}</ul></div>`;
  }

  function ceilDetailHtml(payload) {
    const buildId = payload.build_id;
    const high = payload.ceiling || {};
    const prog = ceilProgress(buildId, payload.roadmap || {});
    return `<div class="ct-top">
        <div class="ct-progress">
          <div class="ct-progress-bar"><i style="width:${prog.pct}%"></i></div>
          <span>전환 준비 <b>${prog.pct}%</b> · ${prog.done}/${prog.total}</span>
        </div>
        <div class="ct-top-actions">
          ${high.available ? `<button class="btn small primary" data-action="ceil-guide" data-id="${esc(buildId)}">${icon('i-book', 13)} 고점 PoB 가이드 보기</button>
          <button class="btn small" data-action="ceil-copy" data-id="${esc(buildId)}">${icon('i-copy', 13)} 고점 PoB 코드 복사</button>` : ''}
        </div>
      </div>
      ${high.available ? `<div class="ct-ceil-note"><b>고점 PoB</b> ${esc(high.label || '')}
        <span class="pill">${esc(high.kind_label || '')}</span>
        ${high.level ? `<span class="pill">${high.level}레벨</span>` : ''}
        ${high.set_title ? `<span class="muted">세트: ${esc(high.set_title)}</span>` : ''}
        ${high.computed ? '<span class="pill gold">PoB 계산</span>' : ''}
        <div class="hint">${esc(high.note || '')}</div></div>` : ''}
      ${ceilStagesHtml(payload)}
      ${ceilPitfallHtml(payload)}
      ${ceilFarmHtml(payload)}
      ${ceilCompareHtml(payload)}
      ${ceilTradeHtml(payload)}`;
  }

  async function loadCeilDetail(buildId, slot) {
    if (S.ceil[buildId]) {
      slot.innerHTML = ceilDetailHtml(S.ceil[buildId]);
      return;
    }
    slot.innerHTML = '<div class="loading-note"><span class="spinner"></span> 고점 로드맵·비교를 불러오는 중…</div>';
    try {
      const data = await api(`/api/ceiling?build_id=${encodeURIComponent(buildId)}`);
      S.ceil[buildId] = data.ceiling;
      slot.innerHTML = ceilDetailHtml(data.ceiling);
    } catch (err) {
      slot.innerHTML = `<div class="hint">${esc(err.message)}</div>`;
    }
  }

  function refreshCeilProgress(card) {
    const buildId = card.dataset.build;
    const surface = card.querySelector('.cs-progress');
    if (surface) {
      // 카드 겉면(v1.6.1): 체크할 때마다 접힌 진행률도 같이 올라간다.
      const total = Number(surface.dataset.total || 0);
      const done = Object.keys(ceilChecks(buildId)).length;
      if (total) {
        const pct = Math.round((Math.min(done, total) / total) * 100);
        const bar = surface.querySelector('.cs-bar i');
        const label = surface.querySelector('span');
        if (bar) bar.style.width = `${pct}%`;
        if (label) label.innerHTML = `전환 준비 <b>${pct}%</b> · ${Math.min(done, total)}/${total}`;
      }
    }
    const payload = S.ceil[buildId];
    if (!payload) return;
    const prog = ceilProgress(buildId, payload.roadmap || {});
    const bar = card.querySelector('.ct-progress-bar i');
    const label = card.querySelector('.ct-progress span');
    if (bar) bar.style.width = `${prog.pct}%`;
    if (label) label.innerHTML = `전환 준비 <b>${prog.pct}%</b> · ${prog.done}/${prog.total}`;
    (payload.roadmap.stages || []).forEach((stage) => {
      const el = card.querySelector(`.ct-stage:nth-child(${stage.no}) .ct-prog`);
      const p = ceilStageProgress(buildId, stage);
      if (el && p) {
        el.innerHTML = `<i style="width:${p.pct}%"></i><em>${p.done}/${p.total}</em>`;
      }
    });
  }

  async function openCeilGuide(buildId) {
    S.guide.variant = 'high';
    await selectGuide(buildId, 'high');
  }

  async function copyCeilCode(buildId) {
    try {
      const data = await api(`/api/guide/code?build_id=${encodeURIComponent(buildId)}&variant=high`);
      await copyText(data.code, '고점 PoB 코드를');
    } catch (err) {
      toast(err.message, 'error');
    }
  }

  function ceilSurfaceHtml(entry) {
    // 카드 겉면(v1.6.1) — 접힌 상태에서도 코어템 거래소·예상 자본·체크 진행률이 보인다.
    const s = entry.surface || {};
    const total = Number(s.checks_total) || 0;
    const core = (s.core || []).filter((row) => row.url);
    if (!total && !core.length && !s.budget) return '';
    let done = 0;
    try {
      done = Object.keys(JSON.parse(localStorage.getItem(CEIL_STORE) || '{}')[entry.id] || {}).length;
    } catch (err) {
      done = 0;
    }
    if (total) done = Math.min(done, total);
    const pct = total ? Math.round((done / total) * 100) : 0;
    const trade = core.length
      ? `<div class="cs-trade">${core
          .map(
            (row) =>
              `<a class="trade-badge" href="#" data-action="open-source" data-url="${esc(row.url)}" title="${esc(row.detail || row.name)} — 한국 거래소에서 온라인 매물 열기">${esc(row.name)}${row.cost ? `<em>${esc(row.cost)}</em>` : ''}</a>`
          )
          .join('')}</div>`
      : '';
    return `<div class="ceil-surface">
      ${total ? `<div class="cs-progress" data-total="${total}" title="고점 상세 체크리스트 ${done}/${total}">
        <div class="cs-bar"><i style="width:${pct}%"></i></div>
        <span>전환 준비 <b>${pct}%</b> · ${done}/${total}</span>
      </div>` : ''}
      ${trade}
      ${s.budget ? `<div class="cs-budget">예상 자본 <b>${esc(s.budget)}</b>${s.league ? ` <span class="muted">· 거래소 ${esc(s.league)}</span>` : ''}</div>` : ''}
    </div>`;
  }

  function presetRows() {
    if (!S.result || !S.result.recommend) return [];
    const rec = S.result.recommend;
    if (S.preset === 'ease') {
      const rows = (rec.entries || []).filter((e) => !e.error).slice();
      rows.sort((a, b) => (b.fit.ease - a.fit.ease) || (b.fit.budget - a.fit.budget) || (b.scores.allrounder - a.scores.allrounder));
      return rows.map((e) => ({ entry: e, score: e.fit.ease, max: 5 }));
    }
    if (S.preset === 'beginner') {
      // 초보 추천(v2.2.0): 쉬움·튼튼·무자본 가중치 — 편한 조작을 가장 크게 본다.
      const rows = (rec.entries || []).filter((e) => !e.error).slice();
      const beginnerScore = (e) => e.fit.ease * 0.45 + e.fit.tankiness * 0.35 + e.fit.budget * 0.20;
      rows.sort((a, b) => (beginnerScore(b) - beginnerScore(a)) || (b.scores.allrounder - a.scores.allrounder));
      return rows.map((e) => ({ entry: e, score: beginnerScore(e), max: 5 }));
    }
    const cat = (rec.categories && rec.categories[S.preset]) || { rows: [] };
    return (cat.rows || []).map((e) => ({ entry: e, score: e.scores[S.preset] || 0, max: 5 }));
  }

  function renderRecs() {
    const host = $('#rec-grid');
    const sub = $('#rec-sub');
    const legend = $('#ceil-legend');
    if (legend) {
      const show = S.preset === 'ceiling' && !!S.result;
      legend.hidden = !show;
      legend.innerHTML = show ? ceilLegendHtml() : '';
    }
    if (!S.result) {
      host.innerHTML = emptyState(
        '아직 분석 결과가 없습니다',
        '위에서 패치노트를 고르고 「분석 실행」을 누르면 콘텐츠 적합도와 패치 보정을 합친 추천 TOP 이 채워집니다.',
        'i-grid'
      );
      sub.textContent = '콘텐츠 적합도 × 패치 보정 점수';
      return;
    }
    const preset = PRESETS.find((p) => p.key === S.preset) || PRESETS[0];
    sub.textContent =
      S.preset === 'beginner'
        ? '처음 시작하기 좋은 순 (편한 조작 → 튼튼 → 저자본)'
        : S.preset === 'ease'
          ? '손이 편한 순 (편의 → 저자본 → 올라운더)'
          : S.preset === 'ceiling'
            ? '새로 키우지 않고 상위 빌드로 전환 가능하거나 고점이 높은 스타터 우선'
            : `${preset.label} 적합도 × 이번 패치 보정`;
    // 「고점·전환」은 스타터→고점 경로를 훑는 탭이라 한 화면에 더 많이 보여 준다(v1.6.1).
    const rows = presetRows().slice(0, S.preset === 'ceiling' ? 18 : 12);
    host.classList.toggle('ceil', S.preset === 'ceiling');
    if (!rows.length) {
      host.innerHTML = emptyState('추천할 빌드가 없습니다', '이 게임의 스타터가 라이브러리에 없거나 모두 읽지 못했습니다.', 'i-alert');
      return;
    }
    host.innerHTML = rows
      .map(({ entry, score, max }, i) => {
        const pct = clamp((score / max) * 100, 4, 100);
        const isCeiling = S.preset === 'ceiling';
        const plan = planOf(entry);
        const fitBits = (isCeiling
          ? [['ceiling', '고점'], ['transition', '무재육성 전환']]
          : FIT_FIELDS
        ).map(
          ([k, label]) => `<span>${label} ${stars(entry.fit[k] !== undefined ? entry.fit[k] : entry[k])}</span>`
        ).join('');
        const tags = (entry.fit.tags || []).slice(0, 3).map((t) => `<span class="tag">${esc(t)}</span>`).join('');
        const flow = isCeiling ? ceilFlowHtml(entry.name, plan) : '';
        const surface = isCeiling ? ceilSurfaceHtml(entry) : '';
        const detail = isCeiling && plan.target
          ? `<div class="ceil-detail-wrap">
               <button class="btn small primary ceil-toggle" data-action="toggle-ceil" aria-expanded="false">${icon('i-diamond', 13)} 고점 상세 보기 ${icon('i-chevron', 13)}</button>
               <button class="ceil-quick" data-action="ceil-guide" data-id="${esc(entry.id)}" title="고점 PoB 가이드 열기">${icon('i-book', 13)} 고점 가이드</button>
             </div>
             <div class="ceil-detail" hidden data-action="ceiling-hold" data-build="${esc(entry.id)}">
               <div class="ceil-detail-plan">${ceilDetailRows(plan, true)}</div>
               <div class="ceil-slot" data-ceil-slot></div>
             </div>`
          : '';
        const hint = !isCeiling && plan.target
          ? `<div class="rec-ceil-hint" title="전환 시점·코어템·자본은 「고점·전환」 탭에서">고점 → ${esc(plan.target)}</div>`
          : '';
        const mode = isCeiling && plan.target ? ceilModeBadge(plan) : '';
        return `
          <article class="rec-card${isCeiling ? ' ceil-card' : ''}" data-action="open-guide" data-id="${esc(entry.id)}" data-build="${esc(entry.id)}" title="가이드 열기">
            <span class="rec-rank">#${i + 1}</span>
            <div class="rec-gauge" style="--p:${pct}"><b>${S.preset === 'ease' ? Number(score).toFixed(0) : Number(score).toFixed(2)}</b></div>
            <div class="rec-body">
              <div class="rec-head"><div class="rec-name">${esc(entry.name)}</div></div>
              <div class="rec-meta">${verdictPill(entry.verdict)}${mode}
                ${entry.kind ? `<span>${esc(entry.kind)}</span>` : ''}
                ${entry.origin ? `<span>· ${esc(entry.origin)}</span>` : ''}
              </div>
              ${badgeHtml(entry.badges)}
              ${flow}
              ${surface}
              <div class="rec-reason">${esc(S.preset === 'ease' ? easeReason(entry) : (entry.reasons[S.preset] || entry.reasons.allrounder || ''))}</div>
              <div class="rec-fit">${fitBits}</div>
              <div class="rec-meta" style="margin-top:6px">${tags}</div>
              <div class="rec-ai"><button class="btn small ai" data-action="ai-guide" data-id="${esc(entry.id)}" title="이 빌드의 AI 가이드 문서 생성">${icon('i-spark', 12)} AI 가이드</button></div>
              ${hint}
              ${detail}
            </div>
          </article>`;
      })
      .join('');
  }

  function renderAlerts() {
    const host = $('#dash-alerts');
    const count = $('#alert-count');
    if (!S.result) {
      count.textContent = '';
      host.innerHTML = emptyState('분석 대기', '패치노트를 분석하면 위험·주의 빌드가 여기에 모입니다.', 'i-alert');
      return;
    }
    const risky = S.result.verdicts
      .filter((v) => v.verdict !== 'green')
      .sort((a, b) => (a.verdict === 'red' ? -1 : 1) - (b.verdict === 'red' ? -1 : 1) || b.nerfs - a.nerfs);
    count.textContent = risky.length ? `${risky.length}건` : '이상 없음';
    if (!risky.length) {
      host.innerHTML = emptyState('위험 신호 없음', '이번 패치에서 핵심 스킬 너프를 맞은 스타터가 없습니다.', 'i-check');
      return;
    }
    host.innerHTML = risky
      .slice(0, 7)
      .map(
        (v) => `<div class="compact-row" data-action="open-survival" data-id="${esc(v.id)}">
          <span class="dot ${v.verdict}" style="width:8px;height:8px;border-radius:50%;background:var(--${v.verdict})"></span>
          <span class="c-name">${esc(v.name)}</span>
          <span class="c-sub">${esc(v.headline)}</span>
          <span class="c-num">${v.nerfs ? `−${v.nerfs}` : '조정'}</span>
        </div>`
      )
      .join('');
  }

  function renderDashboardBuffs() {
    const host = $('#dash-buffs');
    const count = $('#buff-count');
    if (!S.result) {
      count.textContent = '';
      host.innerHTML = emptyState('분석 대기', '패치노트를 분석하면 크게 상향된 항목이 여기에 나옵니다.', 'i-bolt');
      return;
    }
    const rows = (S.result.buffs || []).slice(0, 7);
    count.textContent = rows.length ? `상위 ${rows.length}건` : '없음';
    if (!rows.length) {
      host.innerHTML = emptyState('상향 항목 없음', '수치 상향·정성 상향 항목을 찾지 못했습니다.', 'i-bolt');
      return;
    }
    host.innerHTML = rows
      .map(
        (b, i) => `<div class="compact-row" data-action="open-buff" data-index="${i}">
          <span class="c-num" style="color:var(--muted-2)">${String(i + 1).padStart(2, '0')}</span>
          <span class="c-name">${esc(b.korean || b.name)}${b.korean && b.korean !== b.name ? ` <span class="muted" style="font-size:10px">${esc(b.name)}</span>` : ''}</span>
          <span class="c-sub">${esc(b.kind)}</span>
          <span class="c-num" style="color:var(--green)">${b.qualitative ? '정성' : `${b.score > 0 ? '+' : ''}${b.score.toFixed(1)}%`}</span>
        </div>`
      )
      .join('');
  }

  // ------------------------------------------------------------------ survival
  function renderSurvival() {
    renderSurvivalList();
    renderSurvivalDetail();
    const sum = $('#survival-summary');
    sum.textContent = S.season.archived
      ? '과거 시즌 아카이브 — 패치 생존 검증은 현재 시즌에서'
      : S.result
        ? `🔴 ${S.result.kpi.red} · 🟡 ${S.result.kpi.yellow} · 🟢 ${S.result.kpi.green}`
        : '';
  }

  function filteredVerdicts() {
    if (!S.result) return [];
    const q = S.survival.q.trim().toLowerCase();
    return S.result.verdicts.filter((v) => {
      if (S.survival.filter === 'custom' && !v.mine) return false;
      if (['green', 'yellow', 'red'].includes(S.survival.filter) && v.verdict !== S.survival.filter) return false;
      if (!q) return true;
      return (
        v.name.toLowerCase().includes(q) ||
        (v.class || '').toLowerCase().includes(q) ||
        (v.ascendancy || '').toLowerCase().includes(q) ||
        (v.tags || []).some((t) => t.name.toLowerCase().includes(q))
      );
    });
  }

  function renderSurvivalList() {
    const host = $('#survival-list');
    if (S.season.archived) {
      host.innerHTML = emptyState('과거 시즌 아카이브', '과거 시즌 빌드는 패치노트 생존 판정 대신 「PoB 가이드」와 「AI 가이드」로 열람합니다.', 'i-shield');
      $('#survival-filters').innerHTML = '';
      return;
    }
    const filters = $('#survival-filters');
    const k = S.result ? S.result.kpi : null;
    const defs = [
      ['all', '전체', k ? k.total : ''],
      ['green', '🟢', k ? k.green : ''],
      ['yellow', '🟡', k ? k.yellow : ''],
      ['red', '🔴', k ? k.red : ''],
      ['custom', '내 빌드', S.result ? S.result.verdicts.filter((v) => v.mine).length : ''],
    ];
    filters.innerHTML = defs
      .map(
        ([key, label, n]) =>
          `<button class="chip ${S.survival.filter === key ? 'active' : ''}" data-action="survival-filter" data-key="${key}">${label}${n !== '' ? ` <span class="n">${n}</span>` : ''}</button>`
      )
      .join('');
    if (!S.result) {
      host.innerHTML = emptyState('분석 대기', '패치노트를 분석하면 빌드별 생존 판정이 표시됩니다.', 'i-shield');
      return;
    }
    const rows = filteredVerdicts();
    if (!rows.length) {
      host.innerHTML = emptyState('조건에 맞는 빌드가 없습니다', '검색어나 필터를 바꿔 보세요.', 'i-search');
      return;
    }
    host.innerHTML = rows
      .map(
        (v) => `<div class="row ${S.survival.id === v.id ? 'active' : ''}" data-action="survival-select" data-id="${esc(v.id)}">
          <span class="dot ${v.verdict}"></span>
          <div class="row-main">
            <div class="row-title">${esc(v.name)}${v.mine ? ' <span class="pill gold" style="height:17px;font-size:9px">내 빌드</span>' : ''}</div>
            <div class="row-sub">${esc(v.headline)}</div>
          </div>
          <div class="row-side">
            <div class="sc">${v.nerfs ? `−${v.nerfs}` : v.buffs ? `+${v.buffs}` : '0'}</div>
            <div>${v.level ? `${v.level}레벨` : '–'}</div>
          </div>
        </div>`
      )
      .join('');
  }

  function renderSurvivalDetail() {
    const host = $('#survival-detail');
    if (S.season.archived) {
      host.innerHTML = emptyState('과거 시즌 아카이브', '현재 시즌으로 돌아가면 패치노트와 대조한 생존 판정을 볼 수 있습니다.', 'i-shield');
      return;
    }
    if (!S.result) {
      host.innerHTML = emptyState('빌드를 선택하세요', '왼쪽 목록에서 빌드를 고르면 적용된 패치 항목과 영향 태그를 보여줍니다.', 'i-shield');
      return;
    }
    const v = S.result.verdicts.find((x) => x.id === S.survival.id) || S.result.verdicts[0];
    if (!v) {
      host.innerHTML = emptyState('빌드가 없습니다', '이 게임의 스타터를 라이브러리에 추가해 주세요.', 'i-shield');
      return;
    }
    const stats = v.stats || {};
    const statBits = [];
    if (stats.dps) statBits.push(['DPS', num(stats.dps), 100]);
    if (stats.dot_dps) statBits.push(['도트 DPS', num(stats.dot_dps), 100]);
    if (stats.ehp) statBits.push(['EHP', num(stats.ehp), 100]);
    const maxStat = Math.max(1, ...statBits.map((x) => Number(String(x[1]).replace(/,/g, '')) || 0));
    const tagSections = ['skill', 'support', 'unique', 'ascendancy', 'keystone']
      .map((type) => {
        const rows = (v.tags || []).filter((t) => t.type === type);
        if (!rows.length) return '';
        const label = rows[0].label;
        return `<div class="section">
          <div class="section-title">${esc(label)} <span class="muted" style="font-size:10px;letter-spacing:0">${rows.length}</span></div>
          <div class="tag-row">
            ${rows
              .map(
                (t) => `<span class="tag ${t.affected || ''}">${esc(t.korean || t.name)}${t.korean && t.korean !== t.name ? `<span class="ko">${esc(t.name)}</span>` : ''}
                  ${t.affected ? `<b style="font-size:9px">${t.affected === 'nerf' ? '너프' : t.affected === 'buff' ? '상향' : '조정'}</b>` : ''}</span>`
              )
              .join('')}
          </div>
        </div>`;
      })
      .join('');

    const hits = (v.hits || [])
      .map(
        (h) => `<div class="hit">
          <div class="hit-head">
            <span class="hit-kind">${esc(h.kind)}</span>
            <span class="hit-name">${esc(h.korean || h.name)}${h.korean && h.korean !== h.name ? `<span class="ko"> ${esc(h.name)}</span>` : ''}${h.alias ? `<span class="ko"> (${esc(h.alias)})</span>` : ''}</span>
            <span class="pill ${h.direction === 'buff' ? 'green' : h.direction === 'nerf' ? 'red' : 'yellow'}">${esc(h.direction_label)}${h.score ? ` ${h.score > 0 ? '+' : ''}${h.score.toFixed(1)}%` : ''}</span>
            ${h.core ? '<span class="mini">핵심</span>' : ''}
          </div>
          <ul class="hit-lines">${(h.lines || []).map((line) => `<li>${esc(line)}</li>`).join('')}</ul>
        </div>`
      )
      .join('');

    host.innerHTML = `
      <div class="inspector-inner">
        <div class="insp-head">
          <div>
            <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
              ${verdictPill(v.verdict)}
              <span class="insp-title">${esc(v.name)}</span>
            </div>
            <div class="insp-sub">${esc([v.ascendancy_ko || v.ascendancy || v.class_ko || v.class, v.level ? `${v.level}레벨` : '', v.tree ? `트리 ${v.tree}` : ''].filter(Boolean).join(' · '))}</div>
          </div>
          <div class="insp-actions">
            <button class="btn small" data-action="open-guide" data-id="${esc(v.id)}">${icon('i-book', 14)} PoB 가이드</button>
            <button class="btn small" data-action="copy-code" data-id="${esc(v.id)}">${icon('i-copy', 14)} 코드 복사</button>
          </div>
        </div>

        <div class="meta-grid">
          <div class="meta-box"><div class="k">판정</div><div class="v">${esc(v.label)}</div></div>
          <div class="meta-box"><div class="k">출처</div><div class="v" title="${esc(v.source_label)}">${esc(v.origin || v.kind || '–')}</div></div>
          <div class="meta-box"><div class="k">너프 / 상향</div><div class="v num">${v.nerfs} / ${v.buffs}</div></div>
          <div class="meta-box"><div class="k">패치 일치</div><div class="v num">${(v.hits || []).length}건</div></div>
        </div>

        ${v.error ? `<div class="patch-banner red" style="margin-top:14px">
          <div class="pb-icon">${icon('i-alert')}</div>
          <div><div class="pb-title">빌드를 읽지 못했습니다</div><div class="pb-desc">${esc(v.error)}</div></div>
        </div>` : ''}

        ${statBits.length ? `<div class="section">
          <div class="section-title">PoB 수치</div>
          <div class="bars">${statBits
            .map(
              ([k, val]) => `<div class="bar-row"><span>${termTip(k)}</span>
                <div class="bar-track"><div class="bar-fill" style="width:${clamp(((Number(String(val).replace(/,/g, '')) || 0) / maxStat) * 100, 3, 100)}%"></div></div>
                <span class="val">${val}</span></div>`
            )
            .join('')}</div>
        </div>` : ''}

        <div class="section">
          <div class="section-title">한 줄 요약</div>
          <div style="font-size:12.5px;color:var(--text-soft);line-height:1.65">${esc(v.headline)}</div>
        </div>

        ${tagSections}

        <div class="section">
          <div class="section-title">적용된 패치 항목</div>
          ${hits || `<div class="hint">패치노트에서 이 빌드의 구성 요소와 일치하는 항목을 찾지 못했습니다. (변경 없음의 근거로 쓰기 전에 패치노트 형식을 확인하세요.)</div>`}
        </div>
      </div>`;
  }

  // ------------------------------------------------------------------ guide
  function renderGuideList() {
    const host = $('#guide-list');
    const q = S.guide.q.trim().toLowerCase();
    const rows = S.builds.filter(
      (b) =>
        !q ||
        b.name.toLowerCase().includes(q) ||
        (b.class || '').toLowerCase().includes(q) ||
        (b.main || '').toLowerCase().includes(q)
    );
    $('#guide-count').textContent = `${rows.length} / ${S.builds.length}`;
    const verdicts = new Map((S.result ? S.result.verdicts : []).map((v) => [v.id, v.verdict]));
    if (!rows.length) {
      host.innerHTML = emptyState('빌드가 없습니다', '「상향 탐지 & 내 스타터」에서 PoB 코드를 추가해 보세요.', 'i-book');
      return;
    }
    host.innerHTML = rows
      .map(
        (b) => `<div class="row ${S.guide.id === b.id ? 'active' : ''}" data-action="guide-select" data-id="${esc(b.id)}">
          <span class="dot ${verdicts.get(b.id) || ''}"></span>
          <div class="row-main">
            <div class="row-title">${esc(b.name)}${b.mine ? ' <span class="pill gold" style="height:17px;font-size:9px">내 빌드</span>' : ''}${b.archived ? ' <span class="pill" style="height:17px;font-size:9px">아카이브</span>' : ''}</div>
            <div class="row-sub">${esc([b.class_ko || b.class, b.level ? `${b.level}레벨` : '', b.kind].filter(Boolean).join(' · '))}${b.error ? ' · ⚠ 읽기 오류' : ''}</div>
            ${(b.badges || []).length ? `<div class="row-badges">${(b.badges || []).map((bd) => `<span class="b-badge ${bd.tone || 'info'}" title="${esc(bd.tip || '')}">${esc(bd.label)}</span>`).join('')}</div>` : ''}
          </div>
          <div class="row-side">
            <div class="sc">${esc(b.tree || '')}</div>
            <button class="btn small ai row-ai" data-action="ai-guide" data-id="${esc(b.id)}" title="AI 가이드 문서 생성">${icon('i-spark', 12)}</button>
          </div>
        </div>`
      )
      .join('');
  }

  async function selectGuide(id, variant) {
    S.guide.id = id;
    S.guide.variant = variant === 'high' ? 'high' : 'starter';
    S.guide.stage = null;
    S.guide.itemSet = null;
    renderGuideList();
    showView('guide');
    const host = $('#guide-main');
    host.innerHTML = `<div class="inspector-inner"><div class="loading-note"><span class="spinner"></span> ${esc(
      (S.builds.find((b) => b.id === id) || {}).name || '빌드'
    )} ${S.guide.variant === 'high' ? '고점 ' : ''}가이드를 만드는 중…</div></div>`;
    try {
      const q = S.guide.variant === 'high' ? '&variant=high' : '';
      const data = await api(`/api/guide?build_id=${encodeURIComponent(id)}${q}`);
      S.guide.data = data.guide;
      const stages = S.guide.data.stages || [];
      let stageKey = stages.length ? stages[0].key : 'basic';
      if (S.guide.variant === 'high') {
        // 고점 PoB 는 제작자가 지정한 엔드게임 스킬 세트가 활성 상태다 — 그 세트가 속한 단계를 먼저 연다.
        const activeSkill = (S.guide.data.skill_sets || []).find((set) => set.active);
        const hit = activeSkill && stages.find((st) => (st.sets || []).some((set) => set.id === activeSkill.id));
        if (hit) stageKey = hit.key;
      }
      S.guide.stage = stageKey;
      if (S.guide.variant === 'high') {
        // 고점 가이드는 활성 장비 세트(제작자가 지정한 엔드게임 세트)를 먼저 보여 준다.
        const activeSet = (S.guide.data.item_sets || []).find((s) => s.active);
        S.guide.itemSet = (activeSet && activeSet.id) || null;
      } else {
        S.guide.itemSet = preferredItemSet().id || null;
      }
      renderGuide();
      $('#guide-summary').textContent =
        `${S.guide.data.game_label} · 스킬 세트 ${S.guide.data.skill_sets.length} · 장비 세트 ${S.guide.data.item_sets.length}`;
    } catch (err) {
      host.innerHTML = `<div class="inspector-inner">${emptyState('가이드를 만들지 못했습니다', err.message, 'i-alert')}</div>`;
      toast(err.message, 'error');
    }
  }

  function activeStage() {
    const g = S.guide.data;
    if (!g) return null;
    const stages = g.stages || [];
    const found = stages.find((s) => s.key === S.guide.stage);
    if (found) return found;
    // 액트 단계처럼 스킬 세트가 없는 단계도 선택할 수 있어야 한다(v1.6.1).
    const build = (g.build_stages || []).find((s) => s.key === S.guide.stage);
    if (build) return { key: build.key, label: build.label, sets: [] };
    return stages[0] || null;
  }

  function preferredItemSet() {
    const g = S.guide.data;
    if (!g) return {};
    const stages = g.stages || [];
    const stage = activeStage();
    const sets = (stage && stage.sets) || [];
    const linked = sets.length ? sets[0].linked_items : '';
    return (
      (g.item_sets || []).find((s) => s.id === S.guide.itemSet) ||
      (g.item_sets || []).find((s) => s.id === linked) ||
      (g.item_sets || []).find((s) => stage && s.stage === stage.key) ||
      (stage && ['act1', 'act2'].includes(stage.key)
        ? (g.item_sets || []).find((s) => s.stage === 'campaign')
        : null) ||
      (g.item_sets || [])[0] ||
      {}
    );
  }

  function gemChip(gem) {
    const color = gem.color || 'white';
    const label = gem.korean || gem.name;
    const en = gem.korean && gem.korean !== gem.name ? `<span class="ko">${esc(gem.name)}</span>` : '';
    const lv = gem.level_label ? `<span class="lv">${esc(gem.level_label)}</span>` : '';
    const count = Number(gem.count) > 1 ? `<span class="lv">×${gem.count}</span>` : '';
    const corr = gem.corrupted ? '<span class="corr">타락</span>' : '';
    return `<span class="gem ${gem.support ? '' : 'active-gem'} ${gem.enabled ? '' : 'off'}" title="${esc(gem.name)}">
      <span class="socket ${color}"></span><span>${esc(label)}</span>${en}${lv}${count}${corr}
    </span>`;
  }

  function renderGuide() {
    const host = $('#guide-main');
    const g = S.guide.data;
    if (!g) {
      host.innerHTML = emptyState('빌드를 선택하세요', '왼쪽에서 빌드를 고르면 PoB 가이드가 여기에 렌더링됩니다.', 'i-book');
      return;
    }
    const stage = activeStage();
    const stages = g.stages || [];
    const itemSet = preferredItemSet();
    const patch = g.patch;
    const fit = g.fit;

    const buildStages = g.build_stages || [];
    const stageTabs = !buildStages.length && stages.length > 1
      ? `<div class="stage-tabs">${stages
          .map(
            (s) =>
              `<button class="stage-tab ${stage && s.key === stage.key ? 'active' : ''}" data-action="guide-stage" data-key="${esc(s.key)}">${esc(s.label)}
                <span class="muted" style="font-size:10px">${s.sets.length}</span></button>`
          )
          .join('')}</div>`
      : '';

    // 빌드업 단계(v1.6.1): 액트 1~3 → 액트 4~10 → 초반 맵핑 → 엔드게임을 한줄로 보여 준다.
    const coverage = g.stage_coverage || {};
    const stageMeta = buildStages.find((s) => s.key === (stage && stage.key)) || null;
    const buildStageStrip = buildStages.length
      ? `<div class="build-stages">
          <div class="bs-title">${icon('i-chevron', 14)} 빌드업 단계
            <span class="muted">액트 1~3 → 액트 4~10 → 초반 맵핑 → 엔드게임</span></div>
          <div class="bs-rows">${buildStages
            .map(
              (s) => `<button class="bs-row ${s.key === (stage && stage.key) ? 'active' : ''}" data-action="guide-stage" data-key="${esc(s.key)}">
                <span class="bs-k">${esc(s.label)}</span>
                <span class="bs-hint">${esc(s.hint || '')}</span>
                <span class="bs-counts">${[
                  s.trees.length ? `트리 ${s.trees.length}` : '',
                  s.skills.length ? `스킬 ${s.skills.length}` : '',
                  s.items.length ? `장비 ${s.items.length}` : '',
                ].filter(Boolean).map((x) => `<em>${esc(x)}</em>`).join('')}</span>
              </button>`
            )
            .join('')}</div>
          ${coverage.split
            ? ''
            : '<div class="hint" style="margin-top:6px">이 PoB에는 액트 1~3·액트 4~10 세트가 따로 나뉘어 있지 않다 — 한 구성으로 캠페인부터 밀고, 이후 투자는 「고점·전환」 로드맵을 따른다.</div>'}
        </div>`
      : '';
    const stageItemIds = new Set(((stageMeta && stageMeta.items) || []).map((row) => row.id));
    const stageTreeIndexes = new Set(((stageMeta && stageMeta.trees) || []).map((row) => Number(row.index)));

    const stageSkillSets = (stage && stage.sets) || [];
    const fallbackSkill = (g.skill_sets || []).find((s) => s.stage === 'campaign') || (g.skill_sets || [])[0];
    const shownSkillSets = stageSkillSets.length ? stageSkillSets : (fallbackSkill ? [fallbackSkill] : []);
    const skillFallbackHint = stageSkillSets.length || !fallbackSkill
      ? ''
      : `<div class="hint" style="margin-bottom:6px">이 단계는 PoB에 스킬 세트가 따로 없다 — 「${esc(fallbackSkill.title || fallbackSkill.name || '기본')}」 세트를 그대로 쓴다.</div>`;
    const linksHtml = skillFallbackHint + shownSkillSets
      .map((set) => {
        const active = set.active ? ' · 활성 세트' : '';
        const rows = (set.links || [])
          .map(
            (link) => `<div class="link-row ${link.main ? 'main' : ''}">
              <div style="width:74px;flex:0 0 74px;font-size:10.5px;color:var(--muted-2)">${esc(link.slot_ko || link.slot || (link.main ? '메인 링크' : '보조 링크'))}</div>
              <div class="link-gems">${(link.gems || []).map(gemChip).join('')}</div>
              <div class="link-side">${link.main ? '메인' : ''}${link.enabled === false ? '비활성' : ''}</div>
            </div>`
          )
          .join('');
        return `<div class="set-block">
          <div class="set-head"><span>${esc(set.title || set.name)}</span><span class="set-meta">스킬 세트 ${esc(set.id)}${active}</span></div>
          ${rows || '<div class="hint" style="padding:10px 13px">스킬 링크가 없습니다.</div>'}
        </div>`;
      })
      .join('');

    const allItemSets = (g.item_sets || []).slice();
    allItemSets.sort((a, b) => (stageItemIds.has(b.id) ? 1 : 0) - (stageItemIds.has(a.id) ? 1 : 0));
    const itemSetChoices = allItemSets.length > 1
      ? `<div class="chips" style="margin-bottom:9px">${allItemSets
          .map(
            (s) =>
              `<button class="chip ${itemSet.id === s.id ? 'active' : ''}${stageItemIds.has(s.id) ? ' stage' : ''}" data-action="guide-itemset" data-id="${esc(s.id)}" title="${stageItemIds.has(s.id) ? '지금 단계의 장비 세트' : '다른 단계의 장비 세트'}">${esc(s.title || s.name)}</button>`
          )
          .join('')}</div>`
      : '';
    const stageItemHint = stageMeta && !stageMeta.items.length
      ? `<div class="hint" style="margin-bottom:8px">이 단계는 PoB에 장비 세트가 따로 없다 — 가장 가까운 장비 세트를 그대로 쓴다.</div>`
      : '';

    const slots = ((itemSet && itemSet.items) || [])
      .map((it) => {
        const flags = (it.flags_ko || it.flags || []).map((f) => `<span>${esc(f)}</span>`).join('');
        const props = (it.properties_ko || []).map((p) => `<span>${esc(p)}</span>`).join('');
        const mods = (it.key_mods || []).slice(0, 4);
        const title = it.title || (it.name && !/^new item/i.test(it.name) ? it.name : (it.base || it.name));
        const subtitle = it.subtitle || '';
        const slotName = it.slot_ko || SLOT_KO[it.slot] || it.slot;
        const en = it.korean && it.name && it.korean !== it.name ? ` title="${esc(it.name)}"` : '';
        return `<div class="slot ${it.kind}">
          <div class="s-slot">${esc(slotName)}</div>
          <div class="s-name"${en}>${esc(title)}</div>
          ${subtitle ? `<div class="s-base">${esc(subtitle)}</div>` : ''}
          ${props ? `<div class="slot-flags">${props}</div>` : ''}
          ${mods.length ? `<ul class="s-mods">${mods.map((m) => `<li>${esc(m)}</li>`).join('')}</ul>` : ''}
          ${flags ? `<div class="slot-flags">${flags}</div>` : ''}
        </div>`;
      })
      .join('');

    const specRows = (g.specs || []).slice();
    if (stageTreeIndexes.size) {
      specRows.sort((a, b) => (stageTreeIndexes.has(Number(b.index)) ? 1 : 0) - (stageTreeIndexes.has(Number(a.index)) ? 1 : 0));
    }
    const specHtml = specRows
      .map(
        (sp) => `<div class="meta-box${stageTreeIndexes.has(Number(sp.index)) ? ' stage' : ''}"><div class="k">${esc(sp.name)}${sp.tree_version ? ` · ${esc(sp.tree_version)}` : ''}</div>
          <div class="v">${sp.nodes ? `${num(sp.nodes)} 노드` : '–'}</div>
          ${(sp.keystones_ko || sp.keystones || []).length ? `<div class="tag-row" style="margin-top:5px">${(sp.keystones_ko || sp.keystones)
            .map((k) => `<span class="tag">${esc(k)}</span>`)
            .join('')}</div>` : ''}</div>`
      )
      .join('');

    const notesHtml = (g.notes_blocks || []).length
      ? (g.notes_blocks || [])
          .map((b) => `<div class="note-block ${b.kind === 'heading' ? 'heading' : ''}">${esc(b.text)}</div>`)
          .join('')
      : g.notes_length
        ? `<div class="note-block">${esc((g.notes || g.note || '').slice(0, 4000) || '메모 본문은 PoB 안에서 확인하세요.')}</div>`
        : '';

    const patchHtml = patch
      ? `<div class="patch-banner ${patch.verdict}">
          <div class="pb-icon">${icon(patch.verdict === 'red' ? 'i-alert' : patch.verdict === 'green' ? 'i-check' : 'i-info')}</div>
          <div>
            <div class="pb-title">${esc(patch.label)} — ${esc(patch.headline)}</div>
            <div class="pb-desc">상향 ${patch.buff_count} · 너프 ${patch.nerf_count}${patch.source ? ` · 근거: ${esc(patch.source)}` : ''}</div>
            ${(patch.advice || []).length ? `<ul class="hit-lines">${patch.advice.map((a) => `<li>${esc(a)}</li>`).join('')}</ul>` : ''}
          </div>
        </div>`
      : '';

    const fitHtml = fit
      ? `<div class="rec-fit" style="margin-top:10px">${FIT_FIELDS.map(
          ([k, label]) => `<span>${label} ${stars(fit[k])}</span>`
        ).join('')}${(fit.tags || []).map((t) => `<span class="tag">${esc(t)}</span>`).join('')}</div>`
      : '';

    const isHigh = g.variant === 'high';
    const highInfo = g.ceiling || {};
    const highBanner = isHigh
      ? `<div class="guide-high-banner">
          <div class="ghb-top">
            <span class="pill gold">고점 PoB</span>
            <b>${esc(highInfo.label || '')}</b>
            ${highInfo.kind_label ? `<span class="pill">${esc(highInfo.kind_label)}</span>` : ''}
            ${highInfo.level ? `<span class="pill">${highInfo.level}레벨</span>` : ''}
          </div>
          <div class="ghb-note">${esc(highInfo.note || '')}</div>
          ${g.stats_note ? `<div class="hint">${esc(g.stats_note)}</div>` : ''}
          <div class="ghb-actions">
            <button class="btn small ghost" data-action="guide-variant" data-variant="starter">${icon('i-chevron', 13)} 스타터 구성으로</button>
          </div>
        </div>`
      : '';
    const plan = planForBuild(g.build_id);
    const planHtml = plan && plan.target
      ? `<details class="guide-plan">
          <summary>
            <span class="gp-title">${icon('i-diamond', 14)} 고점 · 전환 플랜</span>
            ${ceilModeBadge(plan)}
            <span class="gp-target">${esc(plan.target)}</span>
          </summary>
          ${ceilFlowHtml(g.name, plan)}
          ${ceilDetailRows(plan)}
        </details>`
      : '';

    // 핵심 5줄 요약(v2.2.0) — PoB XML 만으로 만든 초보 요약.
    const qs = g.quick_summary || [];
    const quickSummaryHtml = qs.length
      ? `<div class="qs-box">
          <div class="qs-title">${icon('i-info', 14)} 핵심 5줄 요약</div>
          <ol class="qs-lines">${qs
            .map((row) => `<li><b>${esc(row.label)}</b><span>${esc(row.text)}</span></li>`)
            .join('')}</ol>
        </div>`
      : '';
    // 용어 툴팁 띠(v2.2.0) — 초보가 헷갈리는 스탯 이름에 마우스를 얹으면 설명이 나온다.
    const termStripHtml = `<div class="term-strip">${['유효 체력', '방어도', '회피', '주문 피해 억제', '점유']
      .map((label) => `<span class="term-chip">${termTip(label)}${icon('i-info', 11)}</span>`)
      .join('')}<span class="muted" style="font-size:10px">용어에 마우스를 얹으면 설명이 나옵니다</span></div>`;

    host.innerHTML = `
      <div class="guide-hero">
        ${highBanner}
        <div style="display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap">
          <div>
            <div class="guide-title">${esc(g.name)}${isHigh ? ' <span class="pill gold">고점 구성</span>' : ''}</div>
            <div class="guide-sub">${esc([g.game_label, g.headline, g.kind, g.origin].filter(Boolean).join(' · '))}</div>
            <div class="guide-sub" style="margin-top:4px">PoB 코드 ${num(g.pob_code_length)}자${g.source ? ` · <a href="#" data-action="open-source" data-url="${esc(g.source)}">pobb.in 원본</a>` : ''}</div>
          </div>
          <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:flex-start">
            ${g.season_label ? `<span class="pill gold">${esc(g.season_label)}</span>` : ''}
            ${g.has_pob_code ? `<span class="pill gold">PoB 코드 포함</span>` : '<span class="pill">코드 없음</span>'}
            ${g.tree_version ? `<span class="pill">트리 ${esc(g.tree_version)}</span>` : ''}
          </div>
        </div>
        <div class="guide-hero-actions">
          <button class="btn primary" data-action="copy-code" data-id="${esc(g.build_id)}">${icon('i-copy')} PoB 코드 복사</button>
          <button class="btn ai" data-action="ai-guide" data-id="${esc(g.build_id)}">${icon('i-spark')} AI 가이드 문서 생성</button>
          <button class="btn" data-action="open-browser" data-id="${esc(g.build_id)}">${icon('i-external')} 브라우저로 크게 보기</button>
          <button class="btn" data-action="print-guide" title="인쇄 창에서 「PDF로 저장」을 고르면 파일이 남는다">${icon('i-save')} 인쇄 / PDF 저장</button>
          ${g.source ? `<button class="btn ghost" data-action="open-source" data-url="${esc(g.source)}">pobb.in 열기 ${icon('i-external', 13)}</button>` : ''}
        </div>
        ${quickSummaryHtml}
        ${termStripHtml}
        ${fitHtml}
        ${planHtml}
      </div>
      <div class="guide-body">
        ${patchHtml}
        ${buildStageStrip}
        ${stageTabs}
        ${actChecklistHtml(g)}
        ${linksHtml || '<div class="hint">스킬 세트가 없습니다.</div>'}

        <div class="section">
          <div class="section-title">장비</div>
          ${stageItemHint}
          ${itemSetChoices}
          <div class="slots">${slots || '<div class="hint">장비 세트가 없습니다.</div>'}</div>
        </div>

        <div class="section">
          <div class="section-title">전직 · 스펙 · 키스톤</div>
          <div class="meta-grid">
            <div class="meta-box"><div class="k">클래스</div><div class="v">${esc(g.class_ko || g.class || '–')}</div></div>
            <div class="meta-box"><div class="k">전직</div><div class="v">${esc(g.ascendancy_ko || g.ascendancy || '–')}</div></div>
            <div class="meta-box"><div class="k">레벨</div><div class="v num">${g.level || '–'}</div></div>
            ${specHtml}
          </div>
          ${(g.keystones_ko || g.keystones || []).length ? `<div class="tag-row" style="margin-top:8px">${(g.keystones_ko || g.keystones)
            .map((k) => `<span class="tag">${esc(k)}</span>`)
            .join('')}</div>` : ''}
        </div>

        <div class="section">
          <div class="section-title">메모 · 이번 패치 주의사항</div>
          ${notesHtml || '<div class="hint">제작자 메모가 비어 있습니다.</div>'}
          ${(g.warnings || []).length ? `<div class="hint" style="margin-top:8px">⚠ ${esc(g.warnings.join(' / '))}</div>` : ''}
        </div>
      </div>`;
  }

  // ------------------------------------------------------------------ buffs
  function filteredBuffs() {
    if (!S.result) return [];
    const min = Number(S.buffs.min) || 0;
    const kind = S.buffs.kind;
    return (S.result.buffs || []).filter(
      (b) => (b.qualitative || b.score >= min) && (!kind || b.kind === kind)
    );
  }

  function renderBuffs() {
    const host = $('#buff-list');
    if (S.season.archived) {
      host.innerHTML = emptyState('과거 시즌 아카이브', '패치 상향 탐지는 현재 시즌에서 돌립니다. 지금은 빌드·PoB·AI 가이드를 열람할 수 있습니다.', 'i-bolt');
      $('#buff-detail').innerHTML = emptyState('과거 시즌', '왼쪽 시즌 선택에서 현재 시즌으로 돌아가면 패치노트 분석을 쓸 수 있습니다.', 'i-bolt');
      $('#buff-summary').textContent = '';
      return;
    }
    const kinds = ['', ...new Set((S.result ? S.result.buffs : []).map((b) => b.kind))];
    $('#buff-kind').innerHTML = kinds
      .map((k) => `<option value="${esc(k)}" ${S.buffs.kind === k ? 'selected' : ''}>${k || '전체'}</option>`)
      .join('');
    $('#buff-min').value = S.buffs.min;
    $('#buff-top').value = S.buffs.top;
    $('#buff-summary').textContent = S.result ? `상향 후보 ${S.result.buffs.length}건` : '';

    if (!S.result) {
      host.innerHTML = emptyState('분석 대기', '패치노트를 분석하면 대폭 상향 항목이 순위로 표시됩니다.', 'i-bolt');
      $('#buff-detail').innerHTML = emptyState('항목을 선택하세요', '왼쪽 목록에서 상향 항목을 고르면 근거 문장과 패치 원문을 보여줍니다.', 'i-bolt');
      return;
    }
    const rows = filteredBuffs().slice(0, S.buffs.top);
    if (!rows.length) {
      host.innerHTML = emptyState('조건에 맞는 항목이 없습니다', '최소 상향률을 낮추거나 유형을 전체로 바꿔 보세요.', 'i-bolt');
    } else {
      host.innerHTML = rows
        .map(
          (b, i) => `<div class="buff-row ${S.buffs.selected === i ? 'active' : ''}" data-action="buff-select" data-index="${i}">
            <span class="buff-rank">${String(i + 1).padStart(2, '0')}</span>
            <div class="buff-main">
              <div class="buff-name">${esc(b.korean || b.name)}${b.korean && b.korean !== b.name ? `<span class="ko"> ${esc(b.name)}</span>` : ''}</div>
              <div class="buff-sub">${esc(b.kind)}${b.occurrences > 1 ? ` · ${b.occurrences}건` : ''}${b.seeds.length ? ` · ${esc(b.seeds.slice(0, 2).join(', '))}` : ''}</div>
            </div>
            <span class="buff-score ${b.mixed ? 'mixed' : ''} ${b.qualitative ? 'qual' : ''}">${b.qualitative ? '정성' : `${b.score > 0 ? '+' : ''}${b.score.toFixed(1)}%`}</span>
          </div>`
        )
        .join('');
    }
    if (S.buffs.selected >= rows.length) S.buffs.selected = 0;
    renderBuffDetail(rows);
  }

  function renderBuffDetail(rows) {
    const host = $('#buff-detail');
    const list = rows || filteredBuffs().slice(0, S.buffs.top);
    const b = list[S.buffs.selected];
    if (!b) {
      host.innerHTML = emptyState('항목을 선택하세요', '왼쪽 목록에서 상향 항목을 고르세요.', 'i-bolt');
      return;
    }
    host.innerHTML = `
      <div class="inspector-inner">
        <div class="insp-head">
          <div>
            <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
              <span class="pill green">${esc(b.direction_label)}</span>
              <span class="insp-title">${esc(b.korean || b.name)}</span>
            </div>
            <div class="insp-sub">${esc(b.kind)}${b.korean && b.korean !== b.name ? ` · ${esc(b.korean)}` : ''}${b.mixed ? ' · 혼합 조정' : ''}</div>
          </div>
          <div class="insp-actions">
            <button class="btn small" data-action="open-source" data-url="${esc(b.poedb)}">poedb ${icon('i-external', 13)}</button>
            ${b.ninja ? `<button class="btn small" data-action="open-source" data-url="${esc(b.ninja)}">poe.ninja ${icon('i-external', 13)}</button>` : ''}
          </div>
        </div>
        <div class="meta-grid">
          <div class="meta-box"><div class="k">최대 상향</div><div class="v num">${b.qualitative ? '정성' : `${b.score > 0 ? '+' : ''}${b.score.toFixed(1)}%`}</div></div>
          <div class="meta-box"><div class="k">합산</div><div class="v num">${b.total > 0 ? '+' : ''}${b.total.toFixed(1)}%</div></div>
          <div class="meta-box"><div class="k">발생</div><div class="v num">${b.occurrences}건</div></div>
          <div class="meta-box"><div class="k">시드 빌드</div><div class="v">${b.seeds.length ? esc(b.seeds.slice(0, 3).join(', ')) : '–'}</div></div>
        </div>
        <div class="section">
          <div class="section-title">근거 문장</div>
          ${(b.evidence || []).length
            ? `<ul class="hit-lines">${b.evidence.map((e) => `<li>${esc(e)}</li>`).join('')}</ul>`
            : '<div class="hint">근거 문장을 추출하지 못했습니다.</div>'}
        </div>
        <div class="section">
          <div class="section-title">패치노트 원문</div>
          ${(b.lines || []).length
            ? `<div class="hit">${b.lines.map((l) => `<div style="font-size:11.5px;color:var(--muted);line-height:1.7">${esc(l)}</div>`).join('')}</div>`
            : '<div class="hint">원문이 없습니다.</div>'}
        </div>
      </div>`;
  }

  function renderCustomList() {
    const host = $('#custom-list');
    const custom = S.builds.filter((b) => b.custom);
    if (!custom.length) {
      host.innerHTML = emptyState('내 빌드가 없습니다', 'pobb.in 주소나 PoB 코드를 붙여넣어 추가하면 여기에 표시됩니다.', 'i-plus');
      return;
    }
    host.innerHTML = custom
      .map(
        (b) => `<div class="custom-item">
          <div class="ci-name" title="${esc(b.name)}">${esc(b.name)}</div>
          <div class="ci-meta">${esc([b.class_ko || b.class, b.level ? `${b.level}레벨` : ''].filter(Boolean).join(' · ') || b.kind)}</div>
          <button class="btn small ghost" data-action="open-guide" data-id="${esc(b.id)}">가이드</button>
          <button class="btn small danger" data-action="remove-build" data-id="${esc(b.id)}" data-name="${esc(b.name)}" title="삭제">${icon('i-trash', 13)}</button>
        </div>`
      )
      .join('');
  }

  // ------------------------------------------------------------- AI 가이드(v2.0.0)
  function buildName(buildId) {
    const row = (S.builds || []).find((b) => b.id === buildId);
    return row ? row.name : '빌드';
  }

  async function refreshAISettings() {
    try {
      const data = await api('/api/settings');
      S.ai.settings = data.settings || null;
      if (S.ai.settings) S.ai.settings.version = data.version || '';
    } catch (err) {
      // 설정을 못 읽어도 가이드 화면은 열린다.
    }
    return S.ai.settings;
  }

  function aiKeyHint(settings) {
    if (!settings) return '설정을 읽지 못했습니다.';
    if (!settings.has_key) return '아직 저장된 키가 없습니다.';
    return `저장된 키: ${settings.key_hint || '••••'} · 이 PC에만 저장되어 있습니다.`;
  }

  async function openSettings(prefillMessage) {
    if (!S.google) await refreshGoogle();
    const settings = S.ai.settings || {};
    const models = settings.models && settings.models.length ? settings.models : ['gemini-3.5-flash', 'gemini-flash-latest', 'gemini-3-flash-preview'];
    const google = S.google || null;
    const body = `<div class="settings-form">
      <div>
        <label for="gemini-key">Gemini API 키</label>
        <div class="settings-row">
          <input type="password" id="gemini-key" autocomplete="off" spellcheck="false"
            placeholder="${settings.has_key ? '새 키로 바꿀 때만 입력' : 'AIza… 로 시작하는 API 키'}">
        </div>
        <div class="hint-line" id="ai-key-hint">${esc(aiKeyHint(settings))}</div>
      </div>
      <div>
        <label for="gemini-model">모델</label>
        <select id="gemini-model">${models.map((m) => `<option value="${esc(m)}" ${m === settings.model ? 'selected' : ''}>${esc(m)}${m === settings.default_model ? ' (기본)' : ''}</option>`).join('')}</select>
        <div class="hint-line">기본 <b>gemini-3.5-flash</b>. 404·503 이면 gemini-flash-latest → gemini-3-flash-preview 로 자동 폴백합니다.</div>
      </div>
      <div class="settings-row">
        <button class="btn" data-action="settings-test" id="btn-test-ai">${icon('i-bolt', 13)} 연결 테스트</button>
        <span class="settings-status" id="ai-status">${prefillMessage ? esc(prefillMessage) : ''}</span>
      </div>
      <div class="privacy">
        키는 소스·<code>.exe</code>·git 에 넣지 않고 <code>${esc(settings.config_path || 'config.json')}</code> 에만 저장합니다.
        가이드를 만들 때 PoB 파싱 정보(전직·젬 링크·장비·스탯)와 시즌 정보가 제미나이로 전송되며, 결과는 이 PC에 캐시됩니다.
        키는 화면으로 다시 보여 주지 않습니다.
      </div>
      ${googlePanelHtml(google, prefillMessage)}
    </div>`;
    openModal({
      title: '설정 · 제미나이 AI 가이드 · Google Drive',
      body,
      footer: `<button class="btn ghost" data-action="close-modal">닫기</button>
               <button class="btn primary" data-action="settings-save">저장</button>`,
    });
  }

  // ------------------------------------------------- Google Drive (v2.1.0)
  function googleChip(google) {
    if (!google) return '<span class="chip">상태 확인 안 됨</span>';
    if (google.connected) return `<span class="chip green">연결됨${google.email ? ` · ${esc(google.email)}` : ''}</span>`;
    if (google.configured) return '<span class="chip">클라이언트 준비됨 · 계정 미연결</span>';
    return '<span class="chip">미설정</span>';
  }

  function googlePanelHtml(google, prefillMessage = '') {
    const steps = (google && google.help) || [
      '① console.cloud.google.com → 새 프로젝트',
      '② 「API 및 서비스」 → 라이브러리 → Google Drive API 사용 설정',
      '③ OAuth 동의 화면 → 외부 → 테스트 사용자에 본인 Gmail 추가',
      '④ 사용자 인증 정보 → OAuth 클라이언트 ID → 애플리케이션 유형 데스크톱 앱',
      '⑤ JSON 다운로드 → 아래에서 불러오기',
    ];
    return `<div class="gd-panel">
      <div class="gd-head">
        <span class="gd-title">${icon('i-folder', 13)} Google Drive · Docs로 추가</span>
        ${googleChip(google)}
      </div>
      <div class="hint-line">AI 가이드를 Google Docs 문서로 만들어 드라이브에 저장합니다. 연결은 이 PC에서 한 번만 하면 됩니다.</div>
      <ol class="gd-steps">${steps.map((s) => `<li>${esc(s)}</li>`).join('')}</ol>
      <div class="settings-row">
        <input type="file" id="gd-file" accept=".json,application/json" hidden>
        <button class="btn" data-action="gd-pick-file">client_secret.json 불러오기</button>
        <span class="settings-status" id="gd-status">${prefillMessage ? esc(prefillMessage) : (google && google.client_hint ? `등록된 클라이언트 ${esc(google.client_hint)}` : '')}</span>
      </div>
      <details class="gd-manual">
        <summary>또는 Client ID / 보안 비밀번호 직접 입력</summary>
        <div class="settings-row"><input id="gd-client-id" placeholder="…apps.googleusercontent.com" autocomplete="off" spellcheck="false"></div>
        <div class="settings-row"><input id="gd-secret" type="password" placeholder="클라이언트 보안 비밀번호" autocomplete="off"><button class="btn small" data-action="gd-save-client">저장</button></div>
      </details>
      <div class="settings-row">
        <button class="btn primary" data-action="gd-connect">Google 계정 연결</button>
        <button class="btn ghost" data-action="gd-disconnect">연결 해제</button>
      </div>
      <div class="hint-line">연결 파일: <code>${esc((google && google.token_path) || 'google_token.json')}</code> · 권한은 <code>drive.file</code>(이 앱이 만든 파일만)만 받습니다.
      OAuth 클라이언트·토큰은 이 PC에만 저장하고 소스·<code>.exe</code>에는 넣지 않습니다.</div>
    </div>`;
  }

  async function refreshGoogle() {
    try {
      const data = await api('/api/google');
      S.google = data.google || null;
    } catch (err) { /* 상태를 못 읽어도 설정 화면은 열린다 */ }
    return S.google;
  }

  async function saveGoogleClient(payload) {
    const status = $('#gd-status');
    busy(true, 'Google 클라이언트 저장 중…');
    if (status) { status.className = 'settings-status'; status.textContent = '저장 중…'; }
    try {
      const data = await api('/api/google/client', payload);
      S.google = data.google;
      toast('OAuth 클라이언트를 저장했습니다. 이제 「Google 계정 연결」을 눌러 주세요.', 'ok');
      openSettings();
    } catch (err) {
      if (status) { status.className = 'settings-status err'; status.textContent = err.message; }
      toast(err.message, 'error');
    } finally {
      busy(false);
    }
  }

  async function connectGoogle() {
    const status = $('#gd-status');
    busy(true, '브라우저에서 Google 승인을 기다리는 중…');
    if (status) { status.className = 'settings-status'; status.textContent = '브라우저 창에서 Google 계정으로 승인해 주세요…'; }
    try {
      const data = await api('/api/google/connect', {});
      S.google = data.google;
      toast(data.google && data.google.email ? `Google 계정 연결됨 · ${data.google.email}` : 'Google 계정을 연결했습니다.', 'ok');
      openSettings();
    } catch (err) {
      if (status) { status.className = 'settings-status err'; status.textContent = err.message; }
      toast(err.message, 'error', 8000);
    } finally {
      busy(false);
    }
  }

  async function disconnectGoogle() {
    busy(true, 'Google 연결을 해제하는 중…');
    try {
      const data = await api('/api/google/disconnect', {});
      S.google = data.google;
      toast('Google 연결을 해제했습니다.', 'ok');
      openSettings();
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      busy(false);
    }
  }

  async function openDriveSave(buildId) {
    await refreshGoogle();
    const google = S.google || {};
    const body = google.connected
      ? `<div class="settings-form">
          <div class="hint-line">${esc(google.email || 'Google 계정')} 계정의 드라이브에 <b>Google Docs 문서</b>로 저장합니다.</div>
          <div><label for="gd-folder">저장할 폴더 이름 (비우면 내 드라이브 최상위)</label>
            <input id="gd-folder" placeholder="예: PoE 가이드" value="${esc(google.folder || '')}"></div>
          <div class="privacy">문서 제목은 「[시즌] 빌드 이름 — PoE AI 가이드」로 만들어지고, 다 만들어지면 링크를 바로 띄웁니다.
          이 앱은 <code>drive.file</code> 권한만 받아 직접 만든 파일만 건드립니다.</div>
          <div id="gd-result" class="gd-result"></div>
        </div>`
      : `<div class="ai-empty"><span class="big">${icon('i-folder')}</span>
          <b>Google Drive 연결이 아직 없습니다.</b>
          <div>설정에서 client_secret.json 을 불러오고 「Google 계정 연결」을 한 번만 하면,
          이 버튼으로 AI 가이드를 Google Docs 문서로 바로 저장할 수 있습니다.</div>
          <div style="margin-top:14px"><button class="btn primary" data-action="open-settings">${icon('i-gear', 13)} 설정 열기</button></div>
        </div>`;
    openModal({
      title: '구글 드라이브에 Docs로 추가',
      body,
      footer: google.connected
        ? `<button class="btn ghost" data-action="close-modal">닫기</button>
           <button class="btn ai" data-action="gd-upload" data-id="${esc(buildId)}">${icon('i-spark', 13)} 업로드</button>`
        : `<button class="btn ghost" data-action="close-modal">닫기</button>`,
    });
  }

  async function uploadToDrive(buildId) {
    const folder = ($('#gd-folder') || {}).value ? $('#gd-folder').value.trim() : '';
    const result = $('#gd-result');
    busy(true, 'Google Docs 문서를 만드는 중…');
    if (result) result.innerHTML = '<div class="hint-line">드라이브에 올리는 중입니다…</div>';
    try {
      const data = await api('/api/ai-guide/drive', { build_id: buildId, folder });
      S.google = data.google || S.google;
      if (result) {
        result.innerHTML = `<div class="gd-done">${icon('i-check', 14)} <b>${esc(data.name || '문서')}</b> 를 만들었습니다.
          <div><a href="${esc(data.link)}" target="_blank" rel="noopener">${esc(data.link)}</a></div>
          <div style="margin-top:10px"><button class="btn small" data-action="open-source" data-url="${esc(data.link)}">Google Docs 열기 ${icon('i-external', 12)}</button></div></div>`;
      }
      toast('Google Docs 문서를 만들었습니다.', 'ok', 8000);
    } catch (err) {
      if (result) result.innerHTML = `<div class="ai-warning">⚠ ${esc(err.message)}</div>`;
      toast(err.message, 'error', 8000);
    } finally {
      busy(false);
    }
  }

  async function saveSettings() {
    const key = ($('#gemini-key') || {}).value ? $('#gemini-key').value.trim() : '';
    const model = ($('#gemini-model') || {}).value || '';
    const status = $('#ai-status');
    const payload = { model };
    if (key) payload.api_key = key;
    busy(true, '설정 저장 중…');
    if (status) { status.className = 'settings-status'; status.textContent = '저장 중…'; }
    try {
      const data = await api('/api/settings', payload);
      S.ai.settings = data.settings;
      if ($('#gemini-key')) $('#gemini-key').value = '';
      if ($('#ai-key-hint')) $('#ai-key-hint').textContent = aiKeyHint(data.settings);
      if (status) status.textContent = data.settings.has_key
        ? '저장했습니다. 이제 AI 가이드를 만들 수 있습니다.'
        : '모델을 저장했습니다. AI 가이드를 만들려면 Gemini API 키를 입력해 주세요.';
      toast('Gemini 설정을 저장했습니다.', 'ok');
    } catch (err) {
      if (status) { status.className = 'settings-status err'; status.textContent = err.message; }
      toast(err.message, 'error');
    } finally {
      busy(false);
    }
  }

  async function testAI() {
    const keyInput = $('#gemini-key');
    const model = ($('#gemini-model') || {}).value || '';
    const status = $('#ai-status');
    const payload = { model };
    if (keyInput && keyInput.value.trim()) payload.api_key = keyInput.value.trim();
    if (status) { status.className = 'settings-status'; status.textContent = '제미나이에 연결하는 중…'; }
    busy(true, '연결 테스트 중…');
    try {
      const data = await api('/api/settings/test', payload);
      if (status) status.textContent = `연결됨 · ${data.model} (${data.seconds}초)${data.note ? ` · ${data.note}` : ''}`;
      if (data.settings) S.ai.settings = data.settings;
      toast('제미나이 연결에 성공했습니다.', 'ok');
    } catch (err) {
      if (status) { status.className = 'settings-status err'; status.textContent = err.message; }
      toast(err.message, 'error');
    } finally {
      busy(false);
    }
  }

  function aiMetaHtml(payload, guide) {
    const parts = [
      payload.season_label ? `<span><b>시즌</b> ${esc(payload.season_label)}</span>` : '',
      guide && guide.model ? `<span><b>모델</b> ${esc(guide.model)}</span>` : '',
      guide && guide.created_at ? `<span><b>생성</b> ${esc(guide.created_at.replace('T', ' '))}</span>` : '',
      guide && guide.cached ? '<span class="ai-model-chip">캐시</span>' : '',
    ].filter(Boolean);
    return `<div class="ai-meta">${parts.join('')}</div>`;
  }

  function aiActionsHtml(buildId, hasGuide) {
    return `<div class="ai-actions">
      ${hasGuide ? `<button class="btn ai" data-action="ai-regenerate" data-regenerate="1" data-id="${esc(buildId)}">${icon('i-spark', 13)} 다시 생성</button>` : `<button class="btn ai" data-action="ai-regenerate" data-regenerate="0" data-id="${esc(buildId)}">${icon('i-spark', 13)} AI 가이드 생성</button>`}
      ${hasGuide ? `<button class="btn drive" data-action="ai-drive" data-id="${esc(buildId)}">${icon('i-folder', 13)} 구글 드라이브에 Docs로 추가</button>` : ''}
      ${hasGuide ? `<button class="btn" data-action="ai-export" data-id="${esc(buildId)}" data-format="html">${icon('i-save', 13)} .html 내보내기</button>` : ''}
      ${hasGuide ? `<button class="btn" data-action="ai-export" data-id="${esc(buildId)}" data-format="md">${icon('i-save', 13)} .md 내보내기</button>` : ''}
      ${hasGuide ? `<button class="btn ghost" data-action="ai-copy" data-id="${esc(buildId)}">${icon('i-copy', 13)} 복사</button>` : ''}
      ${!hasGuide && S.ai.settings && !S.ai.settings.has_key ? `<button class="btn" data-action="open-settings">${icon('i-gear', 13)} API 키 설정</button>` : ''}
    </div>`;
  }

  // 구간별 PoB — 어느 PoB의 어느 세트를 여는가 (v2.1.0)
  function stagePanelHtml(stages, buildId) {
    if (!stages || !stages.stages || !stages.stages.length) return '';
    const kindOrder = [['tree', '트리'], ['skill', '스킬'], ['item', '장비']];
    const rows = stages.stages.map((st) => {
      const chips = kindOrder.map(([kind]) => {
        const titles = (st.names && st.names[kind]) || [];
        if (!titles.length) return '';
        return `<span class="setchip ${kind}">${esc(kind === 'tree' ? '트리' : kind === 'skill' ? '스킬' : '장비')} <b>${titles.map((t) => esc(t)).join('</b> / <b>')}</b></span>`;
      }).join('');
      const link = st.pob_link
        ? `<div class="slink"><a href="#" data-action="open-source" data-url="${esc(st.pob_link)}">pobb.in 열기 ${icon('i-external', 11)}</a></div>`
        : '';
      const code = `<button class="btn small" data-action="stage-copy" data-id="${esc(buildId)}" data-variant="${st.pob_kind === 'ceiling' ? 'high' : 'starter'}" title="이 구간 PoB 코드를 클립보드로 복사">${icon('i-copy', 12)} 코드</button>`;
      return `<tr class="${st.empty ? 'stage-empty-row' : ''}">
        <td class="sname"><b>${esc(st.label)}</b><div class="sgoal">${esc(st.goal || '')}</div></td>
        <td class="spob">${esc(st.pob_label)}${link}</td>
        <td class="ssets">${chips || '<span class="snone">전용 세트 없음</span>'}${st.note ? `<div class="snote">↳ ${esc(st.note)}</div>` : ''}</td>
        <td class="sact">${code}</td>
      </tr>`;
    }).join('');
    const single = stages.single_set
      ? `<div class="stage-single">이 PoB는 <b>최종 단일 세트</b>입니다 — 구간마다 세트를 바꿔 열지 말고, 아래 가이드의
         <b>패시브 1·2·3순위</b>와 <b>젬/장비 교체 표</b>를 그대로 따라가세요.</div>` : '';
    const ceiling = stages.ceiling
      ? `<span class="sbadge">고점 PoB · ${esc(stages.ceiling.final_set || stages.ceiling.set_title || stages.ceiling.label || '')}</span>` : '';
    return `<div class="pob-stages">
      <div class="ps-head"><b>구간별 PoB — 어느 세트를 여는가</b>${ceiling}
        <span class="ps-sub">세트 이름은 제작자 PoB에 들어 있는 그대로입니다.</span></div>
      ${single}
      <table class="stage-table"><thead><tr><th>구간</th><th>열어 볼 PoB</th><th>트리 / 스킬 / 장비 세트</th><th></th></tr></thead><tbody>${rows}</tbody></table>
      ${stages.how_to ? `<div class="ps-howto">${esc(stages.how_to)}</div>` : ''}
    </div>`;
  }

  async function copyPobCode(buildId, variant) {
    try {
      const q = variant === 'high' ? '&variant=high' : '';
      const data = await api(`/api/guide/code?build_id=${encodeURIComponent(buildId)}${q}`);
      await copyText(data.code, variant === 'high' ? '고점 PoB 코드를' : 'PoB 코드를');
    } catch (err) {
      toast(err.message, 'error');
    }
  }

  function renderAIModal(payload, state, error) {
    const host = $('#ai-modal-body');
    if (!host) return;
    const buildId = payload ? payload.build_id : S.ai.buildId;
    if (state === 'loading') {
      host.innerHTML = `<div class="ai-loading"><span class="spinner"></span>
        <div><b>${esc(buildName(buildId))}</b> 의 AI 가이드를 쓰는 중입니다.</div>
        <div class="hint">PoB 파싱 정보를 정리해 제미나이에 보냈습니다. 보통 20~60초 걸립니다.</div></div>`;
      return;
    }
    if (error) {
      host.innerHTML = `<div class="ai-empty"><span class="big">⚠️</span>${esc(error)}
        <div style="margin-top:14px">${aiActionsHtml(buildId, false)}</div></div>`;
      return;
    }    const guide = payload && payload.guide;
    if (!guide) {
      host.innerHTML = `${stagePanelHtml(payload.stages, buildId)}
        <div class="ai-empty"><span class="big">✨</span>
        <b>${esc(payload ? payload.build_name : buildName(buildId))}</b>
        <div>아직 AI 가이드가 없습니다. PoB의 전직·젬 링크·장비·스탯과 시즌 정보를 묶어
        자급자족형 가이드 문서(레벨링·맵핑·코어템·고점·금지 모드)를 만듭니다.</div>
        <div class="hint" style="margin-top:6px">생성한 문서는 이 PC에 캐시되어 다음에 API 호출 없이 열립니다.</div>
        <div style="margin-top:14px">${aiActionsHtml(buildId, false)}</div></div>`;
      return;
    }
    host.innerHTML = `${stagePanelHtml(payload.stages, buildId)}
      ${aiMetaHtml(payload, guide)}
      ${guide && guide.warning ? `<div class="ai-warning">⚠ ${esc(guide.warning)}</div>` : ''}
      ${guide ? `<div class="ai-body">${mdToHtml(guide.content || '')}</div>` : ''}
      ${aiActionsHtml(buildId, !!guide)}`;
  }

  async function openAIGuide(buildId) {
    S.ai.buildId = buildId;
    if (!S.ai.settings) await refreshAISettings();
    openModal({
      title: '✨ AI 가이드 문서',
      body: `<div id="ai-modal-body"><div class="ai-loading"><span class="spinner"></span>저장된 가이드를 확인하는 중…</div></div>`,
      footer: `<button class="btn ghost" data-action="close-modal">닫기</button>`,
      wide: true,
    });
    try {
      const data = await api(`/api/ai-guide?build_id=${encodeURIComponent(buildId)}&season=${encodeURIComponent(S.season.id || '')}`);
      S.ai.settings = data.settings || S.ai.settings;
      renderAIModal(data, data.guide ? 'ready' : 'empty');
    } catch (err) {
      renderAIModal({ build_id: buildId, build_name: buildName(buildId) }, 'error', err.message);
    }
  }

  async function generateAIGuide(buildId, regenerate) {
    S.ai.buildId = buildId;
    const body = $('#ai-modal-body');
    if (!body) {
      openModal({
        title: '✨ AI 가이드 문서',
        body: `<div id="ai-modal-body"></div>`,
        footer: `<button class="btn ghost" data-action="close-modal">닫기</button>`,
        wide: true,
      });
    }
    renderAIModal({ build_id: buildId, build_name: buildName(buildId) }, 'loading');
    busy(true, 'AI 가이드 생성 중…');
    try {
      const data = await api('/api/ai-guide/generate', {
        build_id: buildId,
        regenerate: !!regenerate,
        season: S.season.id || '',
      });
      S.ai.settings = data.settings || S.ai.settings;
      renderAIModal(data, 'ready');
      toast(regenerate ? 'AI 가이드를 다시 만들었습니다.' : 'AI 가이드를 만들었습니다.', 'ok');
    } catch (err) {
      renderAIModal({ build_id: buildId, build_name: buildName(buildId) }, 'error', err.message);
      toast(err.message, 'error');
    } finally {
      busy(false);
    }
  }

  async function exportAIGuide(buildId, format) {
    busy(true, '가이드를 내보내는 중…');
    try {
      const data = await api('/api/ai-guide/export', { build_id: buildId, format });
      toast(`저장했습니다: ${data.path}`, 'ok', 7000);
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      busy(false);
    }
  }

  async function copyAIGuide(buildId) {
    try {
      const data = await api(`/api/ai-guide?build_id=${encodeURIComponent(buildId)}&season=${encodeURIComponent(S.season.id || '')}`);
      if (!data.guide || !data.guide.content) {
        toast('복사할 AI 가이드가 없습니다.', 'error');
        return;
      }
      await copyText(data.guide.content, 'AI 가이드를');
    } catch (err) {
      toast(err.message, 'error');
    }
  }

  function inlineMd(text) {
    let s = esc(text);
    s = s.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
    s = s.replace(/`(.+?)`/g, '<code>$1</code>');
    s = s.replace(/\[([^\]]+)\]\(([^)]+)\)/g, (m, label, href) => {
      const safe = /^https?:\/\//.test(href) ? href.replace(/"/g, '&quot;') : '';
      return safe ? `<a href="${safe}" target="_blank" rel="noopener">${label}</a>` : label;
    });
    return s;
  }

  // 서버와 같은 규칙의 가벼운 마크다운 렌더러(제목·목록·표·인용·체크리스트).
  function mdToHtml(markdown) {
    const lines = String(markdown || '').replace(/\r\n/g, '\n').split('\n');
    const out = [];
    let list = '';
    let table = false;
    let para = [];
    let code = false;
    const flushPara = () => {
      if (para.length) { out.push(`<p>${para.map(inlineMd).join('<br>')}</p>`); para = []; }
    };
    const closeList = () => { if (list) { out.push(`</${list}>`); list = ''; } };
    const closeTable = () => { if (table) { out.push('</tbody></table>'); table = false; } };
    for (let lineIndex = 0; lineIndex < lines.length; lineIndex += 1) {
      const raw = lines[lineIndex];
      const line = raw.replace(/\s+$/, '');
      if (/^```/.test(line)) {
        flushPara(); closeList(); closeTable();
        out.push(code ? '</code></pre>' : '<pre><code>');
        code = !code;
        continue;
      }
      if (code) { out.push(esc(line)); continue; }
      if (!line.trim()) {
        flushPara();
        const following = lines.slice(lineIndex + 1).find((x) => x.trim()) || '';
        if (list && /^\s*(?:[-*]|\d+[.)])\s+/.test(following)) continue;
        closeList(); closeTable(); continue;
      }
      const h = line.match(/^(#{1,4})\s+(.*)$/);
      if (h) {
        flushPara(); closeList(); closeTable();
        const n = h[1].length;
        out.push(`<h${n}>${inlineMd(h[2].trim())}</h${n}>`);
        continue;
      }
      if (/^\s*([-*_])\1{2,}\s*$/.test(line)) {
        flushPara(); closeList(); closeTable(); out.push('<hr>'); continue;
      }
      if (line.startsWith('>')) {
        flushPara(); closeList(); closeTable();
        out.push(`<blockquote>${inlineMd(line.replace(/^>\s?/, '').trim())}</blockquote>`);
        continue;
      }
      if (/^\s*\|.*\|\s*$/.test(line)) {
        const cells = line.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map((c) => c.trim());
        if (cells.every((c) => /^:?-{2,}:?$/.test(c))) continue;
        flushPara(); closeList();
        if (!table) {
          out.push(`<table><thead><tr>${cells.map((c) => `<th>${inlineMd(c)}</th>`).join('')}</tr></thead><tbody>`);
          table = true;
        } else {
          out.push(`<tr>${cells.map((c) => `<td>${inlineMd(c)}</td>`).join('')}</tr>`);
        }
        continue;
      }
      closeTable();
      const check = line.match(/^\s*[-*]\s+\[([ xX])\]\s+(.*)$/);
      if (check) {
        flushPara();
        if (list !== 'ul') { closeList(); out.push('<ul class="check">'); list = 'ul'; }
        const mark = check[1].toLowerCase() === 'x' ? '☑' : '☐';
        out.push(`<li><span class="box">${mark}</span>${inlineMd(check[2])}</li>`);
        continue;
      }
      const bullet = line.match(/^\s*[-*]\s+(.*)$/);
      const ordered = line.match(/^\s*\d+[.)]\s+(.*)$/);
      if (bullet || ordered) {
        flushPara();
        const want = ordered ? 'ol' : 'ul';
        if (list !== want) { closeList(); out.push(`<${want}>`); list = want; }
        out.push(`<li>${inlineMd((bullet || ordered)[1])}</li>`);
        continue;
      }
      para.push(line.trim());
    }
    flushPara(); closeList(); closeTable();
    return out.join('\n');
  }

  // ------------------------------------------------------------------ actions
  async function copyText(text, label = '내용을') {
    if (!text) {
      toast('복사할 내용이 없습니다.', 'error');
      return false;
    }
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(text);
        toast(`${label} 클립보드에 복사했습니다.`, 'ok');
        return true;
      }
    } catch (err) { /* 폴백 */ }
    try {
      const ta = document.createElement('textarea');
      ta.value = text;
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.select();
      const ok = document.execCommand('copy');
      ta.remove();
      if (ok) {
        toast(`${label} 클립보드에 복사했습니다.`, 'ok');
        return true;
      }
    } catch (err) { /* 폴백 */ }
    try {
      const data = await api('/api/clipboard', { text });
      if (data.copied) {
        toast(`${label} 클립보드에 복사했습니다.`, 'ok');
        return true;
      }
    } catch (err) { /* 아래 실패 안내 */ }
    toast('클립보드에 복사하지 못했습니다. 코드를 직접 선택해 복사해 주세요.', 'error');
    return false;
  }

  async function copyGuideCode(buildId) {
    try {
      const q = S.guide.variant === 'high' ? '&variant=high' : '';
      const data = await api(`/api/guide/code?build_id=${encodeURIComponent(buildId)}${q}`);
      await copyText(data.code, S.guide.variant === 'high' ? '고점 PoB 코드를' : 'PoB 코드를');
    } catch (err) {
      toast(err.message, 'error');
    }
  }

  function openExternal(url) {
    if (!url) return;
    if (window.pywebview && window.pywebview.api && window.pywebview.api.open_url) {
      window.pywebview.api.open_url(url);
      return;
    }
    window.open(url, '_blank', 'noopener');
  }

  async function openGuideBrowser(buildId) {
    const variant = S.guide.variant === 'high' ? 'high' : '';
    try {
      if (window.pywebview && window.pywebview.api && window.pywebview.api.open_guide) {
        const res = await window.pywebview.api.open_guide(buildId, variant);
        if (res && res.ok) {
          toast(`브라우저로 열었습니다: ${res.path}`, 'ok');
          return;
        }
        if (res && res.error) toast(res.error, 'error');
      }
      const data = await api('/api/guide/open', { build_id: buildId, variant });
      toast(`브라우저로 열었습니다: ${data.path}`, 'ok');
    } catch (err) {
      toast(err.message, 'error');
    }
  }

  async function openPatchFile() {
    if (window.pywebview && window.pywebview.api && window.pywebview.api.pick_patch_file) {
      try {
        const res = await window.pywebview.api.pick_patch_file();
        if (!res || res.cancelled) return;
        if (res.error) return toast(res.error, 'error');
        openPasteModal(res.text || '', res.name || '패치노트 파일');
      } catch (err) {
        toast(String(err), 'error');
      }
      return;
    }
    const input = document.createElement('input');
    input.type = 'file';
    input.accept = '.txt,.md,text/plain';
    input.addEventListener('change', async () => {
      const file = input.files && input.files[0];
      if (!file) return;
      const text = await file.text();
      openPasteModal(text, file.name);
    });
    input.click();
  }

  async function openBuildFile() {
    if (window.pywebview && window.pywebview.api && window.pywebview.api.pick_build_file) {
      try {
        const res = await window.pywebview.api.pick_build_file();
        if (!res || res.cancelled) return;
        if (res.error) return toast(res.error, 'error');
        $('#add-source').value = res.text || '';
        $('#add-name').value = $('#add-name').value || (res.name || '').replace(/\.xml$/i, '');
        $('#add-source').focus();
        toast(`${res.name} 을(를) 읽었습니다. 「추가」를 눌러 라이브러리에 넣으세요.`, 'ok');
      } catch (err) {
        toast(String(err), 'error');
      }
      return;
    }
    const input = document.createElement('input');
    input.type = 'file';
    input.accept = '.xml,.txt,text/xml,application/xml';
    input.addEventListener('change', async () => {
      const file = input.files && input.files[0];
      if (!file) return;
      $('#add-source').value = await file.text();
      $('#add-name').value = $('#add-name').value || file.name.replace(/\.xml$/i, '');
      toast(`${file.name} 을(를) 읽었습니다. 「추가」를 눌러 주세요.`, 'ok');
    });
    input.click();
  }

  function openPasteModal(text = '', sourceName = '붙여넣은 텍스트') {
    openModal({
      title: '패치노트 본문으로 검사',
      body: `
        <div class="field">
          <label>패치노트 본문 (${esc(sourceName)})</label>
          <textarea id="paste-text" rows="14" style="min-height:240px">${esc(text)}</textarea>
        </div>
        <p class="hint">공식 포럼 글을 붙여넣거나 파일 내용을 그대로 넣으면 됩니다. 「이 본문으로 분석」을 누르면 바로 검사합니다.</p>`,
      footer: `<button class="btn ghost" data-action="close-modal">취소</button>
               <button class="btn primary" id="paste-run">${icon('i-play', 14)} 이 본문으로 분석</button>`,
    });
    const area = $('#paste-text');
    setTimeout(() => area && area.focus(), 60);
    $('#paste-run').addEventListener('click', async () => {
      const value = area.value.trim();
      if (!value) {
        toast('패치노트 본문을 붙여넣어 주세요.', 'error');
        return;
      }
      closeModal();
      await analyze(value);
    });
  }

  function openSaveModal() {
    if (!S.result) {
      toast('먼저 검사를 실행해 주세요.', 'error');
      return;
    }
    openModal({
      title: '검사 결과 저장',
      body: `
        <div class="format-list">
          <button class="format-option" data-action="save-format" data-format="md">
            <span class="fo-ext">md</span>
            <span><span class="fo-title">Markdown 리포트</span><br><span class="fo-desc">읽기 좋은 문서 — 노션·위키에 그대로 붙여넣기</span></span>
          </button>
          <button class="format-option" data-action="save-format" data-format="json">
            <span class="fo-ext">json</span>
            <span><span class="fo-title">JSON 데이터</span><br><span class="fo-desc">다른 도구·스크립트로 넘길 때</span></span>
          </button>
          <button class="format-option" data-action="save-format" data-format="txt">
            <span class="fo-ext">txt</span>
            <span><span class="fo-title">텍스트 리포트</span><br><span class="fo-desc">터미널·메모장에서 바로 보는 원문</span></span>
          </button>
        </div>`,
      footer: `<button class="btn ghost" data-action="close-modal">취소</button>`,
    });
  }

  function downloadBlob(content, filename) {
    const blob = new Blob([content], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 4000);
  }

  async function saveReport(fmt) {
    closeModal();
    try {
      if (window.pywebview && window.pywebview.api && window.pywebview.api.save_report) {
        const res = await window.pywebview.api.save_report(fmt);
        if (!res || res.cancelled) return;
        if (res.error) return toast(res.error, 'error');
        toast(`저장했습니다: ${res.path}`, 'ok', 7000);
        return;
      }
      if (window.pywebview) {
        const data = await api('/api/export', { format: fmt, save: true });
        toast(`저장했습니다: ${data.path}`, 'ok', 7000);
        return;
      }
      const data = await api('/api/export', { format: fmt });
      downloadBlob(data.content, data.filename);
      toast(`${data.filename} 다운로드를 시작했습니다.`, 'ok');
    } catch (err) {
      toast(err.message, 'error');
    }
  }

  async function syncStarters() {
    if (S.busy > 0) return;
    const ok = await confirmModal(
      '스타터 최신화',
      '① 저장소의 원격 카탈로그와 ② EXILEFILTER·유튜브의 실시간 새 시즌 빌드(Zero to Hero·리그 스타터)를 함께 받아 라이브러리에 병합합니다. 직접 추가한 빌드는 보존됩니다.',
      '최신화 실행'
    );
    if (!ok) return;
    let remote = null;
    let live = null;
    let errors = 0;
    try {
      busy(true, '① 원격 카탈로그에서 스타터를 받는 중…');
      remote = await api('/api/sync', {});
      errors += (remote.errors || []).length;
      S.sync = {
        catalog: remote.catalog,
        updated: remote.catalog_updated,
        last_sync: new Date().toLocaleString('ko-KR'),
        live: S.sync ? S.sync.live : {},
      };
      renderSyncBadge();
      await refreshState();
      await loadSeasons();
      await loadBuilds();
    } catch (err) {
      errors += 1;
      toast(`원격 카탈로그 최신화 실패: ${err.message}`, 'error', 7000);
    } finally {
      busy(false);
    }
    try {
      busy(true, '② EXILEFILTER·유튜브에서 새 시즌 빌드를 찾는 중… (최대 1~2분)');
      live = await api('/api/sync/live', {});
      errors += (live.errors || []).length;
      await refreshState();
      await loadBuilds();
    } catch (err) {
      errors += 1;
      toast(`실시간 빌드 수집 실패: ${err.message}`, 'error', 7000);
    } finally {
      busy(false);
    }
    const changed = !!((remote && remote.changed) || (live && live.changed));
    if (changed) {
      S.result = null;
      renderDashboard();
      renderSurvival();
      renderBuffs();
    }
    const parts = [];
    if (remote) parts.push(`원격 카탈로그 추가 ${remote.added.length}·갱신 ${remote.updated.length}`);
    if (live) parts.push(live.summary);
    if (!parts.length) parts.push('최신화하지 못했습니다');
    toast(parts.join(' / ') + (changed ? ' · 다시 분석하면 반영됩니다.' : ''), errors ? 'error' : 'ok', 9000);
    setStatus('스타터 최신화 완료');
  }

  async function addBuild() {
    const source = $('#add-source').value.trim();
    const name = $('#add-name').value.trim();
    if (!source) {
      toast('pobb.in 주소나 PoB 코드를 입력해 주세요.', 'error');
      $('#add-source').focus();
      return;
    }
    const btn = $('#btn-add-build');
    btn.disabled = true;
    busy(true, '빌드를 확인하고 라이브러리에 추가하는 중…');
    try {
      const data = await api('/api/library/add', { source, name, game: S.game, season: S.season.id || '' });
      $('#add-source').value = '';
      $('#add-name').value = '';
      toast(`추가했습니다: ${data.name}`, 'ok');
      const hadResult = !!S.result;
      await refreshState();
      await loadSeasons();
      await loadBuilds();
      S.guide.id = data.id;
      await selectGuide(data.id);
      if (hadResult) {
        S.result = null;
        renderDashboard();
        renderSurvival();
        renderBuffs();
        toast('빌드 목록이 바뀌어 이전 분석 결과를 비웠습니다. 「분석 실행」을 다시 눌러 주세요.', 'info', 6500);
      }
    } catch (err) {
      toast(err.message, 'error', 7000);
    } finally {
      btn.disabled = false;
      busy(false);
    }
  }

  async function removeBuild(id, name) {
    const ok = await confirmModal(
      '빌드 삭제',
      `'${name}' 을(를) 라이브러리에서 삭제할까요? 원본 PoB 파일은 건드리지 않습니다.`,
      '삭제'
    );
    if (!ok) return;
    try {
      await api('/api/library/remove', { id });
      toast(`삭제했습니다: ${name}`, 'ok');
      if (S.guide.id === id) {
        S.guide.id = null;
        S.guide.data = null;
      }
      await loadBuilds();
      if (!S.guide.id && S.builds.length) await selectGuide(S.builds[0].id);
      else renderGuide();
      if (S.result) {
        try {
          const full = await api('/api/result');
          if (full.result) applyResult(full);
        } catch (err) { /* 무시 */ }
      }
    } catch (err) {
      toast(err.message, 'error');
    }
  }

  async function refreshState() {
    try {
      const st = await api('/api/state');
      S.library = st.library;
      S.sync = st.sync;
      S.games = st.games;
      S.game = st.game;
      S.version = st.app.version;
      renderMeta();
      renderSyncBadge();
      renderGames();
    } catch (err) { /* 상태 갱신 실패는 치명적이지 않다 */ }
  }

  async function setGame(game) {
    if (game === S.game) return;
    S.game = game;
    S.result = null;
    S.summary = null;
    S.survival.id = null;
    S.guide.id = null;
    S.guide.data = null;
    renderGames();
    renderMeta();
    renderDashboard();
    renderSurvival();
    renderBuffs();
    $('#guide-main').innerHTML = emptyState('빌드를 선택하세요', '왼쪽에서 빌드를 고르면 PoB 가이드가 여기에 렌더링됩니다.', 'i-book');
    $('#dash-source').textContent = '패치노트 미선택';
    ticker('패치노트 목록을 불러오는 중…', { entry: '항목 –', version: '버전 –' });
    try {
      await api('/api/game', { game });
    } catch (err) { /* 무시 */ }
    await loadSeasons();
    await Promise.all([loadNotes(false), loadBuilds()]);
    if (S.builds.length && !S.guide.id) {
      S.guide.id = S.builds[0].id;
      renderGuideList();
    }
    renderDashboard();
  }

  // ------------------------------------------------------------------ events
  function bind() {
    // client_secret.json 파일 선택 → 내용을 서버로 보내 저장한다(v2.1.0).
    document.addEventListener('change', async (e) => {
      const input = e.target;
      if (!input || input.id !== 'gd-file' || !input.files || !input.files.length) return;
      const file = input.files[0];
      if (file.size > 64 * 1024) {
        toast('client_secret.json 파일이 너무 큽니다. 클라우드 콘솔에서 받은 파일을 그대로 선택해 주세요.', 'error');
        return;
      }
      try {
        const text = await file.text();
        await saveGoogleClient({ client_json: text });
      } catch (err) {
        toast('파일을 읽지 못했습니다: ' + err.message, 'error');
      } finally {
        input.value = '';
      }
    });
    document.addEventListener('click', (e) => {
      const el = e.target.closest('[data-action]');
      if (!el) return;
      const act = el.dataset.action;
      if (act === 'close-modal') {
        e.preventDefault();
        closeModal();
        return;
      }
      if (act === 'nav') {
        showView(el.dataset.nav);
        if (el.dataset.nav === 'guide' && !S.guide.data && S.guide.id) selectGuide(S.guide.id);
        return;
      }
      if (act === 'set-game') {
        setGame(el.dataset.game);
        return;
      }
      if (act === 'ai-guide') {
        e.preventDefault();
        e.stopPropagation();
        openAIGuide(el.dataset.id);
        return;
      }
      if (act === 'open-archive-guide') {
        e.preventDefault();
        selectGuide(el.dataset.id, 'starter');
        return;
      }
      if (act === 'open-settings') {
        e.preventDefault();
        openSettings();
        return;
      }
      if (act === 'settings-save') {
        e.preventDefault();
        saveSettings();
        return;
      }
      if (act === 'settings-test') {
        e.preventDefault();
        testAI();
        return;
      }
      if (act === 'ai-regenerate') {
        e.preventDefault();
        e.stopPropagation();
        generateAIGuide(el.dataset.id, el.dataset.regenerate === '1');
        return;
      }
      if (act === 'ai-export') {
        e.preventDefault();
        exportAIGuide(el.dataset.id, el.dataset.format || 'html');
        return;
      }
      if (act === 'ai-copy') {
        e.preventDefault();
        copyAIGuide(el.dataset.id);
        return;
      }
      if (act === 'stage-copy') {
        e.preventDefault();
        copyPobCode(el.dataset.id, el.dataset.variant || 'starter');
        return;
      }
      if (act === 'ai-drive') {
        e.preventDefault();
        e.stopPropagation();
        openDriveSave(el.dataset.id);
        return;
      }
      if (act === 'gd-upload') {
        e.preventDefault();
        uploadToDrive(el.dataset.id);
        return;
      }
      if (act === 'gd-pick-file') {
        e.preventDefault();
        const input = $('#gd-file');
        if (input) input.click();
        return;
      }
      if (act === 'gd-save-client') {
        e.preventDefault();
        saveGoogleClient({
          client_id: ($('#gd-client-id') || {}).value || '',
          client_secret: ($('#gd-secret') || {}).value || '',
        });
        return;
      }
      if (act === 'gd-connect') {
        e.preventDefault();
        connectGoogle();
        return;
      }
      if (act === 'gd-disconnect') {
        e.preventDefault();
        disconnectGoogle();
        return;
      }
      if (act === 'preset') {
        S.preset = el.dataset.key;
        renderPresets();
        renderRecs();
        return;
      }
      if (act === 'dismiss-onboard') {
        e.preventDefault();
        try {
          localStorage.setItem(ONBOARD_STORE, '1');
        } catch (err) { /* 저장 실패 시 다음 접속에서 다시 뜬다 */ }
        const host = $('#onboard-banner');
        if (host) host.hidden = true;
        return;
      }
      if (act === 'act-check') {
        e.stopPropagation();
        const buildId = el.dataset.build;
        const on = el.checked;
        actSaveCheck(buildId, el.dataset.key, on);
        const label = el.closest('.ac-item');
        if (label) label.classList.toggle('on', on);
        refreshActProgress();
        return;
      }
      if (act === 'print-guide') {
        e.preventDefault();
        document.body.classList.add('printing-guide');
        // 접힌 액트 체크리스트도 인쇄물에 모두 들어가게 펼친다.
        const openedActs = $$('#guide-main .ac-act').filter((d) => !d.open);
        openedActs.forEach((d) => { d.open = true; });
        window.print();
        setTimeout(() => {
          openedActs.forEach((d) => { d.open = false; });
          document.body.classList.remove('printing-guide');
        }, 500);
        return;
      }
      if (act === 'toggle-ceil') {
        e.preventDefault();
        e.stopPropagation();
        const card = el.closest('.rec-card');
        const panel = card && card.querySelector('.ceil-detail');
        if (!panel) return;
        const open = panel.hidden;
        panel.hidden = !open;
        const toggle = card.querySelector('.ceil-toggle');
        if (toggle) {
          toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
          toggle.classList.toggle('open', open);
        }
        card.classList.toggle('open', open);
        if (open) {
          const slot = panel.querySelector('[data-ceil-slot]');
          if (slot) loadCeilDetail(panel.dataset.build || card.dataset.build, slot);
        }
        return;
      }
      if (act === 'ceil-guide') {
        e.preventDefault();
        e.stopPropagation();
        openCeilGuide(el.dataset.id);
        return;
      }
      if (act === 'ceil-copy') {
        e.preventDefault();
        e.stopPropagation();
        copyCeilCode(el.dataset.id);
        return;
      }
      if (act === 'ceil-check') {
        e.stopPropagation();
        const buildId = el.dataset.build;
        const on = el.checked;
        ceilSaveCheck(buildId, el.dataset.key, on);
        const label = el.closest('.ct-check');
        if (label) label.classList.toggle('on', on);
        const card = el.closest('.rec-card');
        if (card) refreshCeilProgress(card);
        return;
      }
      if (act === 'guide-variant') {
        e.preventDefault();
        selectGuide(S.guide.id, el.dataset.variant || 'starter');
        return;
      }
      if (act === 'ceiling-hold') {
        // 상세 안쪽 클릭이 카드(가이드 열기)로 번지지 않게 한다.
        return;
      }
      if (act === 'open-guide') {
        e.preventDefault();
        selectGuide(el.dataset.id);
        return;
      }
      if (act === 'open-survival') {
        S.survival.id = el.dataset.id;
        S.survival.filter = 'all';
        showView('survival');
        renderSurvival();
        return;
      }
      if (act === 'survival-select') {
        S.survival.id = el.dataset.id;
        renderSurvivalList();
        renderSurvivalDetail();
        return;
      }
      if (act === 'survival-filter') {
        S.survival.filter = el.dataset.key;
        renderSurvivalList();
        return;
      }
      if (act === 'guide-select') {
        selectGuide(el.dataset.id);
        return;
      }
      if (act === 'guide-stage') {
        S.guide.stage = el.dataset.key;
        S.guide.itemSet = null;
        renderGuide();
        return;
      }
      if (act === 'guide-itemset') {
        S.guide.itemSet = el.dataset.id;
        renderGuide();
        return;
      }
      if (act === 'copy-code') {
        copyGuideCode(el.dataset.id);
        return;
      }
      if (act === 'open-browser') {
        openGuideBrowser(el.dataset.id);
        return;
      }
      if (act === 'open-source') {
        e.preventDefault();
        openExternal(el.dataset.url);
        return;
      }
      if (act === 'buff-select') {
        S.buffs.selected = Number(el.dataset.index);
        renderBuffs();
        return;
      }
      if (act === 'open-buff') {
        S.buffs.selected = Number(el.dataset.index);
        S.buffs.min = 0;
        S.buffs.kind = '';
        showView('buffs');
        renderBuffs();
        return;
      }
      if (act === 'save-format') {
        saveReport(el.dataset.format);
        return;
      }
      if (act === 'remove-build') {
        removeBuild(el.dataset.id, el.dataset.name);
        return;
      }
    });

    $$('.nav-item').forEach((btn) => {
      btn.addEventListener('click', () => {
        showView(btn.dataset.nav);
        if (btn.dataset.nav === 'guide' && !S.guide.data && S.guide.id) selectGuide(S.guide.id);
      });
    });

    $('#btn-refresh-notes').addEventListener('click', () => loadNotes(true));
    $('#btn-analyze').addEventListener('click', () => analyze());
    $('#btn-paste').addEventListener('click', () => openPasteModal('', '붙여넣은 텍스트'));
    $('#btn-open-file').addEventListener('click', openPatchFile);
    $('#btn-save').addEventListener('click', openSaveModal);
    $('#btn-sync').addEventListener('click', syncStarters);
    $('#btn-add-build').addEventListener('click', addBuild);
    $('#btn-pick-build').addEventListener('click', openBuildFile);
    $('#btn-settings').addEventListener('click', () => openSettings());
    $('#season-select').addEventListener('change', (e) => selectSeason(e.target.value));
    $('#btn-ai-guide').addEventListener('click', () => {
      const id = S.guide.id || (S.builds[0] && S.builds[0].id);
      if (id) openAIGuide(id);
      else toast('먼저 빌드를 골라 주세요.', 'error');
    });

    let searchTimer = null;
    $('#survival-search').addEventListener('input', (e) => {
      clearTimeout(searchTimer);
      const value = e.target.value;
      searchTimer = setTimeout(() => {
        S.survival.q = value;
        renderSurvivalList();
      }, 120);
    });
    $('#guide-search').addEventListener('input', (e) => {
      S.guide.q = e.target.value;
      renderGuideList();
    });
    const applyBuffFilters = () => {
      S.buffs.min = Math.max(0, Number($('#buff-min').value) || 0);
      S.buffs.top = clamp(Number($('#buff-top').value) || 15, 1, 100);
      S.buffs.kind = $('#buff-kind').value;
      S.buffs.selected = 0;
      renderBuffs();
    };
    $('#buff-apply').addEventListener('click', applyBuffFilters);
    $('#buff-min').addEventListener('change', applyBuffFilters);
    $('#buff-kind').addEventListener('change', applyBuffFilters);
    $('#buff-top').addEventListener('change', applyBuffFilters);
    $('#add-source').addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) addBuild();
    });

    // pywebview 준비 이벤트(있으면)
    window.addEventListener('pywebviewready', () => {
      document.documentElement.classList.add('native');
    });
  }

  // ------------------------------------------------------------------ boot
  async function boot() {
    bind();
    renderDashboard();
    renderBuffs();
    $('#guide-main').innerHTML = emptyState('빌드를 선택하세요', '왼쪽에서 빌드를 고르면 PoB 가이드가 여기에 렌더링됩니다.', 'i-book');
    $('#survival-detail').innerHTML = emptyState('빌드를 선택하세요', '패치노트를 분석하면 빌드별 판정이 표시됩니다.', 'i-shield');
    $('#buff-detail').innerHTML = emptyState('항목을 선택하세요', '패치노트를 분석하면 상향 항목이 표시됩니다.', 'i-bolt');
    try {
      const st = await api('/api/state');
      S.version = st.app.version;
      S.games = st.games || [];
      S.game = st.game || 'poe1';
      S.library = st.library;
      S.sync = st.sync;
      if (st.seasons) {
        S.season.list = st.seasons.seasons || [];
        S.season.current = st.seasons.current || '';
        S.season.id = st.seasons.selected || st.seasons.current || '';
        S.season.data = S.season.list.find((x) => x.id === S.season.id) || null;
        S.season.archived = !!S.season.id && S.season.id !== S.season.current;
        S.season.loaded = true;
      }
      S.ai.settings = st.ai || null;
      renderGames();
      renderSeasons();
      renderMeta();
      renderSyncBadge();
      if (st.result) {
        const full = await api('/api/result');
        if (full.result) applyResult(full);
      }
    } catch (err) {
      toast(err.message, 'error', 9000);
      return;
    }
    await Promise.all([loadNotes(false), loadBuilds()]);
    if (S.builds.length) {
      renderGuideList();
    }
    updateNavCounts();
    setStatus('준비됨');
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
})();
