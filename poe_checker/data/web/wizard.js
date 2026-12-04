/* ==========================================================================
   v3.1.1 — 3단계 위자드 (블랙&화이트 · 좌→우 선택 흐름 · 한국어 카드)
   1단계: 전직 ↔ 스킬 양방향 추천 (마스터-디테일)
   2단계: 빌드 요약 → 패치 판정 → 코어템·예상 비용
   3단계: 5단계 탭 + 단계별 젬 링크(소켓 색)·PoB 복사
   ========================================================================== */
(() => {
  'use strict';

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const ESC = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
  const esc = (v) => String(v === null || v === undefined ? '' : v).replace(/[&<>"']/g, (c) => ESC[c]);
  const num = (v) => (Number.isFinite(Number(v)) ? Number(v).toLocaleString('ko-KR') : '–');
  const icon = (id, size = 15) =>
    `<svg width="${size}" height="${size}" aria-hidden="true"><use href="#${id}"/></svg>`;

  const BADGE_CLASS = {
    '🔥 버프': 'b-buff',
    '⚠️ 너프': 'b-nerf',
    '🔄 리워크': 'b-rework',
    '🔀 혼합': 'b-mixed',
    '📝 변경': 'b-change',
    '🛡️ 변동 없음': 'b-unchanged',
  };
  const badge = (text, extra = '') =>
    `<span class="badge ${BADGE_CLASS[text] || ''} ${extra}">${esc(text)}</span>`;

  const W = {
    game: 'poe1',
    season: '',
    url: '',
    step: 1,
    data1: null,
    mode: 'skill',
    selType: '',
    selName: '',
    skill: '',
    data2: null,
    ascend: '',
    ascendHint: '',
    data3: null,
    stage: 0,
    q: '',
    cat: 'all',
    flag: 'all',
    limit: 40,
    loading: false,
    ai: null,
    userPicked: false,
  };

  // ------------------------------------------------------------------ api
  async function api(path, body) {
    const init = {
      method: body ? 'POST' : 'GET',
      headers: { 'X-App-Token': window.APP_TOKEN || '', 'Content-Type': 'application/json' },
      cache: 'no-store',
    };
    if (body) init.body = JSON.stringify(body);
    const res = await fetch(path, init);
    let data = null;
    try {
      data = await res.json();
    } catch (err) {
      data = { ok: false, error: '서버 응답을 읽지 못했습니다.' };
    }
    if (!res.ok || data.ok === false) {
      const error = new Error(data.error || `요청 실패 (${res.status})`);
      error.status = res.status;
      throw error;
    }
    return data;
  }

  function toast(message, kind = 'ok', ms = 3600) {
    let host = $('#toasts');
    if (!host) return;
    const el = document.createElement('div');
    el.className = `toast ${kind}`;
    el.textContent = message;
    host.appendChild(el);
    setTimeout(() => {
      el.classList.add('out');
      setTimeout(() => el.remove(), 260);
    }, ms);
  }

  async function copyText(text, okMessage = '복사했습니다.') {
    try {
      await navigator.clipboard.writeText(text);
      toast(okMessage);
      return true;
    } catch (err) {
      try {
        await api('/api/clipboard', { text });
        toast(okMessage);
        return true;
      } catch (err2) {
        toast('복사하지 못했습니다. 내용을 직접 선택해 주세요.', 'error');
        return false;
      }
    }
  }

  function busy(el, on, text = '불러오는 중…') {
    if (!el) return;
    el.hidden = !on;
    el.classList.remove('is-error');
    el.innerHTML = on ? `<span class="spinner"></span><span>${esc(text)}</span>` : '';
  }

  function errorState(el, message, retryLabel = '다시 시도') {
    if (!el) return;
    el.hidden = false;
    el.classList.add('is-error');
    el.innerHTML = `${icon('i-alert', 16)}<span>${esc(message)}</span>` +
      `<button class="btn small" type="button" data-wiz-retry="1">${esc(retryLabel)}</button>`;
  }

  // ------------------------------------------------------------------ navigation
  function showStep(step) {
    W.step = step;
    $$('.view').forEach((v) => v.classList.toggle('active', v.dataset.view === `step${step}`));
    $$('.step').forEach((b) => b.classList.toggle('is-active', Number(b.dataset.step) === step));
    $$('.nav-item').forEach((b) => b.classList.remove('active'));
    $$('.tool-link').forEach((b) => b.classList.remove('is-on'));
    const bar = $('#legacy-topbar');
    if (bar) bar.hidden = true;
    const content = $('#content');
    if (content) content.scrollTop = 0;
  }

  const LEGACY_NAMES = {
    dashboard: '시즌 아카이브·추천',
    survival: '스타터 생존 검증',
    guide: '내 스타터·PoB 비교',
    buffs: '대폭 상향 탐지 · 내 스타터',
  };

  function showLegacy(view) {
    $$('.view').forEach((v) => v.classList.toggle('active', v.dataset.view === view));
    $$('.nav-item').forEach((b) => b.classList.toggle('active', b.dataset.nav === view));
    $$('.tool-link').forEach((b) => b.classList.toggle('is-on', b.dataset.nav === view));
    $$('.step').forEach((b) => b.classList.remove('is-active'));
    const bar = $('#legacy-topbar');
    if (bar) {
      bar.hidden = false;
      const name = $('#legacy-name');
      if (name) name.textContent = LEGACY_NAMES[view] || '보조 도구';
    }
    const viewEl = $(`.view[data-view="${view}"]`);
    if (viewEl) viewEl.scrollTop = 0;
    const content = $('#content');
    if (content) content.scrollTop = 0;
  }

  function currentGame() {
    const btn = $('#game-switch button.active');
    return (btn && btn.dataset.game) || W.game || 'poe1';
  }

  function currentSeason() {
    const sel = $('#season-select');
    if (sel && sel.value) return sel.value;
    return W.season || '';
  }

  function syncPatchSelect(url) {
    const sel = $('#patch-select');
    if (!sel || !url) return;
    const option = Array.from(sel.options).find((o) => o.value === url);
    if (option) sel.value = url;
  }

  async function pickPatchUrl(game, season) {
    const sel = $('#patch-select');
    if (W.userPicked && sel && sel.value && !sel.value.startsWith('불러오는')) return sel.value;
    let refs = [];
    try {
      const data = await api(`/api/news?game=${encodeURIComponent(game)}`);
      refs = (data.refs || []).filter((r) => r.is_patch);
    } catch (err) {
      refs = [];
    }
    if (!refs.length) return '';
    const seasonKey = (season || '').replace(/^poe2-/, '').trim();
    const inSeason = seasonKey ? refs.filter((r) => r.title.includes(seasonKey)) : [];
    const pool = inSeason.length ? inSeason : refs;
    const major = pool.find((r) => /content update/i.test(r.title));
    return (major || pool[0]).url;
  }

  function markSteps() {
    const s1 = $$('.step')[0];
    const s2 = $$('.step')[1];
    const s3 = $$('.step')[2];
    if (s1) s1.classList.toggle('is-done', !!W.data1);
    if (s2) s2.classList.toggle('is-done', !!W.data2);
    if (s3) s3.classList.toggle('is-done', !!W.data3);
  }

  // ================================================================== Step 1
  async function loadStep1(options = {}) {
    if (W.loading) return;
    W.loading = true;
    const stateEl = $('#w1-state');
    const game = currentGame();
    const season = currentSeason();
    W.game = game;
    W.season = season;
    busy(stateEl, true, '최신 패치노트를 내려받아 분석하는 중… (처음 한 번은 10초 안팎 걸립니다)');
    try {
      const url = options.useResult ? '' : (options.url || (await pickPatchUrl(game, season)));
      if (!url && !options.text && !options.useResult) {
        throw new Error('패치노트 주소를 찾지 못했습니다. 위쪽에서 패치노트를 골라 주세요.');
      }
      W.url = url;
      const data = await api('/api/wizard/step1', { url, text: options.text || '', game });
      W.data1 = data;
      syncPatchSelect(url);
      stateEl.hidden = true;
      $('#w1-summary').hidden = false;
      $('#w1-split').hidden = false;
      const groups = $('#w1-groups-wrap');
      if (groups) groups.hidden = false;
      renderStep1();
      markSteps();
      const label = data.patch.label_ko || '패치노트';
      toast(`패치노트 분석 완료 — ${label}`, 'ok');
    } catch (err) {
      errorState(stateEl, err.message);
    } finally {
      W.loading = false;
    }
  }

  function renderStep1() {
    const d = W.data1;
    if (!d) return;
    const c = d.counts || {};
    const s = d.skill_stats || {};
    const ac = c.ascendancy || {};
    const av = c.active || {};
    const su = c.support_unique || {};
    $('#w1-source').textContent = d.patch.label_ko || (d.patch.title || '패치노트').replace(/^Patch Notes - /, '');
    $('#w1-source').title = d.patch.source || '';

    $('#w1-summary').innerHTML = [
      kpi('i-shield', '전직 변경', ac.total || 0, `버프 ${ac.buff || 0} · 너프 ${ac.nerf || 0}`),
      kpi('i-bolt', '주력 스킬 변경', av.total || 0, `버프 ${av.buff || 0} · 너프 ${av.nerf || 0}`),
      kpi('i-diamond', '보조·고유 변경', su.total || 0, `버프 ${su.buff || 0} · 너프 ${su.nerf || 0}`),
      kpi('i-check', '변동 없음 스킬', d.unchanged_count || 0, `전체 ${num(s.total || 0)}종 중`, 'is-safe'),
    ].join('');

    $('#w1-groups').innerHTML = [
      column('전직', (d.groups || {}).ascendancy || [], '전직 노드 변경'),
      column('주력 스킬', (d.groups || {}).active || [], '스킬 젬 변경'),
      column('보조 젬·고유 장비', (d.groups || {}).support_unique || [], '지원 젬·유니크 변경'),
    ].join('');

    renderMode();
    renderFilters();
    renderList();
    if (W.selName && W.selType === W.mode) selectItem(W.selType, W.selName);
    else {
      // 처음 열 때는 목록 맨 위(변동·검증 우선) 항목을 골라 둔다 — 빈 패널로 시작하지 않게.
      const rows = listRows();
      if (rows.length) selectItem(W.mode, rows[0].name || rows[0].key);
      else renderDetailEmpty();
    }
  }

  function kpi(iconId, label, value, sub, cls = '') {
    return `<div class="wiz-kpi ${cls}">
      <div class="k-label">${icon(iconId, 13)} ${esc(label)}</div>
      <div class="k-value">${num(value)}</div>
      <div class="k-sub">${esc(sub)}</div>
    </div>`;
  }

  function column(title, rows, emptyText) {
    const body = rows.length
      ? rows.map((row) => changeRow(row)).join('')
      : `<div class="wiz-col-empty">${esc(emptyText)} — 이번 패치에는 없습니다.</div>`;
    return `<div class="wiz-col">
      <div class="wiz-col-head"><h3>${esc(title)}</h3><span class="count">${rows.length}건</span></div>
      <div class="wiz-col-body">${body}</div>
    </div>`;
  }

  // 한국어 요약(카드 본문)과 영문 원문(접이식). 카드에는 한국어가 먼저 나온다.
  function koLines(summary, cls = 'wiz-ko-line') {
    return (summary || []).filter(Boolean)
      .map((line) => `<div class="${cls}">${esc(line)}</div>`).join('');
  }

  function rawDetails(evidence, ko, label = '영문 원문', open = false) {
    const raw = (evidence || []).filter(Boolean)
      .map((line) => `<div class="wiz-raw-line">${esc(line)}</div>`).join('');
    if (!raw) return '';
    const koText = koLines(ko, 'wiz-raw-ko');
    return `<details class="wiz-raw"${open ? ' open' : ''}><summary>${esc(label)}</summary>
      <div class="wiz-raw-body">${koText}${raw}</div></details>`;
  }

  function changeRow(row) {
    const scope = row.scope_ko ? badge(row.scope_ko, 'b-scope') : '';
    const go = row.kind === 'active'
      ? `<button class="wiz-row-go" type="button" data-skill="${esc(row.name)}">2단계: 스타일 보기 →</button>`
      : '';
    const ko = koLines(row.summary_ko);
    const changed = ko
      ? `<div class="wiz-ko">${ko}</div>`
      : '<div class="wiz-row-metrics"><span class="wiz-metric-note">문구 변경 — 영문 원문 참고</span></div>';
    return `<div class="wiz-row">
      <div class="wiz-row-top">${badge(row.badge)}${scope}<span class="wiz-row-name">${esc(row.name_ko)}</span></div>
      ${changed}
      ${rawDetails(row.evidence, null, '영문 원문', !ko)}
      ${go}
    </div>`;
  }

  function renderMode() {
    const host = $('#w1-mode');
    if (!host) return;
    const counts = { asc: (W.data1.ascendancies || []).length, skill: (W.data1.skills || []).length };
    host.innerHTML = [
      ['asc', `전직 ${counts.asc}`],
      ['skill', `스킬 ${num(counts.skill)}`],
    ].map(([key, label]) =>
      `<button type="button" data-mode="${key}" class="${W.mode === key ? 'is-on' : ''}">${esc(label)}</button>`
    ).join('');
  }

  function renderFilters() {
    const d = W.data1;
    if (!d) return;
    const flags = W.mode === 'skill'
      ? [['all', '전체'], ['beginner', '⭐ 입문 추천'], ['changed', '변동 있음'], ['buff', '🔥 버프'],
        ['nerf', '⚠️ 너프'], ['unchanged', '🛡️ 변동 없음']]
      : [['all', '전체'], ['changed', '변동 있음'], ['unchanged', '변동 없음']];
    $('#w1-flags').innerHTML = flags.map(([key, label]) =>
      `<button class="chip ${W.flag === key ? 'active' : ''}" type="button" data-flag="${esc(key)}">${esc(label)}</button>`
    ).join('');
    const cats = W.mode === 'skill'
      ? [{ key: 'all', label: '전체 분류' }].concat(
        ((d.skill_stats && d.skill_stats.by_category) || []).map((row) => ({ key: row.key, label: `${row.label} ${row.count}` })))
      : [];
    const host = $('#w1-cats');
    host.hidden = !cats.length;
    host.innerHTML = cats.map((row) =>
      `<button class="chip ${W.cat === row.key ? 'active' : ''}" type="button" data-cat="${esc(row.key)}">${esc(row.label)}</button>`
    ).join('');
  }

  function listRows() {
    const d = W.data1;
    if (!d) return [];
    const q = W.q.trim().toLowerCase();
    if (W.mode === 'asc') {
      let rows = (d.ascendancies || []).slice();
      if (W.flag === 'changed') rows = rows.filter((a) => a.changed > 0);
      if (W.flag === 'unchanged') rows = rows.filter((a) => !a.changed);
      if (q) rows = rows.filter((a) => (a.name_ko || '').toLowerCase().includes(q)
        || (a.name || '').toLowerCase().includes(q) || (a.class_ko || '').toLowerCase().includes(q));
      return rows;
    }
    let rows = (d.skills || []).slice();
    if (W.cat !== 'all') rows = rows.filter((s) => s.category === W.cat);
    if (W.flag === 'beginner') rows = rows.filter((s) => s.beginner);
    else if (W.flag === 'changed') rows = rows.filter((s) => s.direction !== 'unchanged');
    else if (W.flag === 'unchanged') rows = rows.filter((s) => s.direction === 'unchanged');
    else if (W.flag === 'buff') rows = rows.filter((s) => s.badge === '🔥 버프');
    else if (W.flag === 'nerf') rows = rows.filter((s) => s.badge === '⚠️ 너프');
    if (q) rows = rows.filter((s) =>
      (s.name_ko || '').toLowerCase().includes(q) || (s.name || '').toLowerCase().includes(q));
    rows.sort((a, b) => {
      const changed = (x) => (x.direction === 'unchanged' ? 1 : 0);
      return changed(a) - changed(b) || (b.verified ? 1 : 0) - (a.verified ? 1 : 0) ||
        String(a.name_ko).localeCompare(String(b.name_ko), 'ko');
    });
    return rows;
  }

  function renderList() {
    const rows = listRows();
    const shown = rows.slice(0, W.limit);
    $('#w1-list').innerHTML = shown.length
      ? shown.map((row) => (W.mode === 'asc' ? ascRow(row) : skillRow(row))).join('')
      : `<div class="wiz-col-empty">조건에 맞는 항목이 없습니다.</div>`;
    const more = $('#w1-more');
    if (more) {
      const left = rows.length - shown.length;
      more.hidden = left <= 0;
      more.textContent = left > 0 ? `더 보기 (${num(left)}개 남음)` : '더 보기';
    }
  }

  function ensureSelection() {
    const rows = listRows();
    if (!rows.length) {
      W.selType = '';
      W.selName = '';
      renderDetailEmpty();
      return;
    }
    if (W.selType === W.mode && rows.some((row) => row.name === W.selName)) return;
    selectItem(W.mode, rows[0].name);
  }

  function ascRow(a) {
    const on = W.selType === 'asc' && W.selName === a.name;
    return `<button class="w1-item ${on ? 'is-on' : ''}" type="button" data-pick-asc="${esc(a.name)}">
      <span class="i-top"><span class="i-name">${esc(a.name_ko)}</span>
        ${a.changed ? badge(a.badge) : ''}</span>
      <span class="i-sub">${esc(a.class_ko)} → ${esc(a.name_ko)}</span>
      <span class="i-meta">${a.verified_total ? `검증 스타터 ${a.verified_total}종` : `추천 스킬 ${a.skills_total}종`}</span>
    </button>`;
  }

  function skillRow(s) {
    const on = W.selType === 'skill' && W.selName === s.name;
    return `<button class="w1-item ${on ? 'is-on' : ''}" type="button" data-pick-skill="${esc(s.name)}">
      <span class="i-top"><span class="i-name">${esc(s.name_ko)}</span>${badge(s.badge)}</span>
      <span class="i-sub">${esc(s.category_label)} · ${esc(s.control || '')}</span>
      <span class="i-meta">${s.beginner ? '<span class="b-beginner">⭐ 입문 추천</span>' : ''}
        ${s.verified ? '<span class="b-verified">검증 스타터</span>' : ''}</span>
    </button>`;
  }

  function selectItem(type, name) {
    W.selType = type;
    W.selName = name;
    renderList();
    const cx = $('#w1-connector');
    if (cx) {
      cx.classList.remove('is-pulse');
      void cx.offsetWidth;
      cx.classList.add('is-pulse');
    }
    const active = $('.w1-item.is-on');
    if (active) active.scrollIntoView({ block: 'nearest' });
    const d = W.data1;
    if (!d) return;
    if (type === 'asc') {
      const asc = (d.ascendancies || []).find((a) => a.name === name);
      if (asc) renderDetailAsc(asc);
    } else {
      const skill = (d.skills || []).find((s) => s.name === name);
      if (skill) renderDetailSkill(skill);
    }
  }

  function renderDetailEmpty() {
    $('#w1-detail').innerHTML = `<div class="w1-empty">
      <div class="e-icon">${icon('i-search', 22)}</div>
      <p>왼쪽에서 <b>전직</b>이나 <b>스킬</b>을 고르면 여기에 추천이 나옵니다.</p>
    </div>`;
  }

  function renderDetailAsc(a) {
    const skills = (a.skills || []).map((s) => `
      <button class="d-skill" type="button" data-skill="${esc(s.name)}">
        <span class="d-top">${badge(s.badge)}${s.beginner ? '<span class="b-beginner">⭐ 입문</span>' : ''}</span>
        <span class="d-name">${esc(s.name_ko)}</span>
        <span class="d-meta">${esc(s.category_label)} · ${esc(s.control || '')} · ${esc(s.cost || '')}</span>
        <span class="d-go">2단계 →</span>
      </button>`).join('');
    const changes = (W.data1.groups || {}).ascendancy || [];
    const mine = changes.filter((c) => c.owner && c.owner === a.name);
    const patchBlock = mine.length
      ? `<div class="d-patch">${mine.slice(0, 4).map((c) => `
          <div class="d-patch-row">
            <div class="d-pr-top">${badge(c.badge)}<span class="d-pr-name">${esc(c.name_ko)}</span></div>
            ${koLines(c.summary_ko)}
            ${rawDetails(c.evidence, c.evidence_ko, '영문 원문', !(c.summary_ko || []).length)}
          </div>`).join('')}</div>`
      : `<div class="d-note">${icon('i-info', 14)} 이번 패치에 이 전직 노드 변경은 없습니다.</div>`;

    $('#w1-detail').innerHTML = `
      <div class="d-head">
        <div class="d-kicker">전직 · 시작 직업</div>
        <h2>${esc(a.name_ko)}</h2>
        <div class="d-line">${esc(a.class_ko)} → ${esc(a.name_ko)} ${a.changed ? badge(a.badge) : ''}</div>
      </div>
      <p class="d-lead">이 전직으로 굴리는 스타터입니다. 카드를 누르면 바로 2단계(코어템·예상 비용)로 넘어갑니다.</p>
      ${patchBlock}
      ${a.skills_total ? `<div class="d-skill-grid">${skills}</div>` : `<div class="w1-empty" style="height:220px">
        <div class="e-icon">${icon('i-info', 20)}</div>
        <p>이 전직으로 등록된 검증 스타터가 아직 없습니다.<br>왼쪽 위 <b>스킬</b> 탭에서 스킬을 골라 이 전직이 추천되는지 확인해 보세요.</p>
      </div>`}`;
  }

  function renderDetailSkill(s) {
    const asc = (s.ascendancies || []).map((a) => `
      <button class="d-asc" type="button" data-skill="${esc(s.name)}" data-asc="${esc(a.name)}">
        <span class="d-top">${a.asc_badge ? badge(a.asc_badge) : '<span class="badge b-unchanged">🛡️ 변동 없음</span>'}
          <span class="badge b-scope">${esc(a.basis === '검증' ? '검증 스타터' : a.basis === '정리' ? '정리' : '추론')}</span></span>
        <span class="d-name">${esc(a.name_ko)}</span>
        <span class="d-line">${esc(a.class_line || a.class_ko || '')}</span>
        <span class="d-meta">${esc(a.reason || '')}</span>
        <span class="d-go">이 전직으로 2단계 →</span>
      </button>`).join('');
    const patch = s.direction === 'unchanged'
      ? `<div class="d-note">${icon('i-info', 14)} 이번 패치노트에 이 스킬 변경이 없습니다 — 안전한 선택입니다.</div>`
      : `<div class="d-patch"><div class="d-patch-row">
          <div class="d-pr-top">${badge(s.badge)}<span class="d-pr-name">이번 패치 변경</span></div>
          ${koLines(s.summary_ko) || '<span class="wiz-metric-note">문구 변경 — 영문 원문 참고</span>'}
          ${rawDetails(s.evidence, s.evidence_ko)}
        </div></div>`;

    $('#w1-detail').innerHTML = `
      <div class="d-head">
        <div class="d-kicker">스킬 · 추천 전직</div>
        <h2>${esc(s.name_ko)} <span class="d-en">${esc(s.name)}</span></h2>
        <div class="d-chips">
          <span class="chip-static">${esc(s.category_label)}</span>
          <span class="chip-static">${esc(s.control || '')}</span>
          <span class="chip-static">${esc(s.difficulty || '')}</span>
          <span class="chip-static">${esc(s.cost || '')}</span>
          ${s.beginner ? '<span class="chip-static gold">⭐ 입문 추천</span>' : ''}
        </div>
      </div>
      ${patch}
      <h3 class="d-h3">추천 전직 <span>${(s.ascendancies || []).length}</span></h3>
      <div class="d-asc-grid">${asc || '<div class="wiz-col-empty">추천 전직 데이터가 없습니다.</div>'}</div>
      <div class="d-cta">
        <button class="btn primary" type="button" data-skill="${esc(s.name)}">2단계: 스타일·코어템 보기 →</button>
      </div>`;
  }

  // ================================================================== Step 2
  async function openStep2(name, ascend = '') {
    const game = currentGame();
    W.game = game;
    W.skill = name;
    W.ascendHint = ascend || '';
    W.data3 = null;
    W.ai = null;
    showStep(2);
    const host = $('#w2-body');
    const stateEl = $('#w2-state');
    host.innerHTML = '';
    busy(stateEl, true, '스타일과 코어템을 계산하는 중…');
    try {
      const data = await api(`/api/wizard/step2?skill=${encodeURIComponent(name)}&game=${encodeURIComponent(game)}`);
      W.data2 = data;
      const picks = data.ascendancies || [];
      const hinted = picks.find((a) => a.name === W.ascendHint);
      W.ascend = (hinted || picks.find((a) => a.name === (data.skill.ascendancies[0] || {}).name) || picks[0] || {}).name || '';
      stateEl.hidden = true;
      renderStep2();
      markSteps();
    } catch (err) {
      errorState(stateEl, err.message);
    }
  }

  function renderStep2() {
    const d = W.data2;
    if (!d) return;
    const s = d.skill;
    const st = s.style || {};
    const ind = d.indirect || {};
    const direct = d.direct || {};
    const core = d.core || {};
    const picks = d.ascendancies || [];
    const startClass = (picks.find((a) => a.name === W.ascend) || {}).class_ko || '';

    const ascChips = picks.map((a) => `
      <button class="w2-asc ${W.ascend === a.name ? 'is-on' : ''}" type="button" data-asc-pick="${esc(a.name)}">
        <span class="a-top">${esc(a.class_ko)} →</span>
        <span class="a-name">${esc(a.name_ko)}</span>
        ${a.asc_badge ? badge(a.asc_badge) : ''}
      </button>`).join('');

    const verdictIcon = { nerf: '!', buff: '↑', mixed: '↕', caution: '?', watch: 'i', none: '✓', unknown: '?' }[ind.verdict] || '✓';
    const directLine = direct.direction === 'unchanged'
      ? `<span class="v-line">${icon('i-info', 13)} 이번 패치에 이 스킬 직접 변경 없음</span>`
      : `<div class="v-line v-direct">${badge(direct.badge)}
          <div class="wiz-ko">${koLines(direct.summary_ko) || '<div class="wiz-metric-note">문구 변경 — 영문 원문 참고</div>'}</div>
          ${rawDetails(direct.evidence, direct.evidence_ko)}
        </div>`;

    const items = (core.uniques || []).map((u) => `
      <div class="cost-row ${u.known ? '' : 'is-unknown'}">
        <span class="c-name">${esc(u.name_ko)} ${u.core ? '<em>코어</em>' : ''}</span>
        <span class="c-ver">${esc(u.verified || '')}</span>
        <span class="c-price">${esc(u.price_label || '시세 미조회')}</span>
        <a class="c-link" href="${esc(u.search_url)}" target="_blank" rel="noreferrer" title="거래소에서 이 아이템 검색">거래소</a>
      </div>`).join('');
    const cost = core.cost || {};
    const totalLabel = cost.total_chaos != null
      ? `${num(cost.total_chaos)} 카오스${cost.total_divine != null ? ` · ${cost.total_divine} 디바인` : ''}`
      : '시세 미조회 (거래소 확인 필요)';
    const supports = (core.supports || []).map((x) =>
      `<span class="gem-chip">${esc(x.name_ko)}${x.badge ? ` <em class="gem-note">${esc(x.badge)}</em>` : ''}</span>`).join('');
    const keystones = (core.keystones || []).map((x) => `<span class="gem-chip">${esc(x.name_ko)}</span>`).join('');

    $('#w2-body').innerHTML = `
      <div class="w2-head">
        <button class="w2-back" type="button" data-wiz-back="1">← 1단계로</button>
        <div>
          <h2>${esc(s.name_ko)} <span class="en">${esc(s.name)}</span> ${badge(direct.badge || '🛡️ 변동 없음')}</h2>
          <p class="sub">${esc(s.category_label)} · ${esc(st.control || '')} · ${s.has_verified_build ? '검증 스타터 있음' : '검증 스타터 없음(태그 추론)'}</p>
        </div>
      </div>

      <!-- ① 빌드 한눈 요약 -->
      <section class="w2-block">
        <h3><span class="blk-no">1</span> 빌드 한눈 요약</h3>
        <div class="w2-hero">
          <div class="hero-main">
            <div class="hero-k">시작 직업 → 전직</div>
            <div class="hero-v">${esc(startClass || '–')} → ${esc(ascendancyLabel())}</div>
            <div class="hero-chips">
              <span>조작감 <b>${esc(st.control || '–')}</b></span>
              <span>난이도 <b>${esc(st.difficulty || '–')}</b></span>
              <span>예상 자본 <b>${esc(st.cost || '–')}</b></span>
              <span>피해 <b>${esc((s.damage_types || []).join('·') || '–')}</b></span>
            </div>
          </div>
          <div class="hero-asc">
            <div class="hero-k">추천 전직 (하나 고르세요)</div>
            <div class="w2-asc-row">${ascChips || '<span class="wiz-col-empty">추천 전직 데이터가 없습니다.</span>'}</div>
          </div>
        </div>
        <div class="w2-summary"><b>맵핑</b> ${esc(st.mapping || '–')}<br><b>보스전</b> ${esc(st.bossing || '–')}</div>
        ${defenseCard(d.defense)}
        ${(st.red_flags || []).length ? `<ul class="w2-flags">${st.red_flags.map((f) => `<li>${esc(f)}</li>`).join('')}</ul>` : ''}
      </section>

      <!-- ② 패치 · 간접 너프 판정 -->
      <section class="w2-block">
        <h3><span class="blk-no">2</span> 패치 · 간접 너프 판정</h3>
        <div class="w2-verdict v-${esc(ind.verdict || 'none')}">
          <div class="icon dot">${verdictIcon}</div>
          <div class="txt"><strong>${esc(ind.label || '간접 영향 정보 없음')}</strong>
            <span>${esc(ind.has_dependency_data
              ? `코어 구성 ${ind.hits.length}건을 패치노트와 대조했습니다.`
              : '내장 검증 스타터가 없어 스킬 자체 변경만 반영했습니다.')}</span>
            ${directLine}
          </div>
        </div>
        <div class="w2-hits">${(ind.hits || []).slice(0, 6).map((h) => hitCard(h)).join('')
          || `<div class="wiz-col-empty">${esc(ind.has_dependency_data ? '함께 쓰는 코어 구성 중 이번 패치에서 바뀐 것이 없습니다.' : '의존성 데이터가 없습니다.')}</div>`}</div>
      </section>

      <!-- ③ 코어템 미리보기 · 예상 비용 -->
      <section class="w2-block">
        <h3><span class="blk-no">3</span> 코어템 미리보기 · 예상 비용</h3>
        <div class="cost-head">
          <div>
            <div class="cost-k">예상 비용 ${core.band ? `<em>${esc(core.band)}</em>` : ''}</div>
            <div class="cost-total ${cost.total_chaos != null ? '' : 'is-unknown'}">${esc(totalLabel)}</div>
            <div class="cost-note">${esc(cost.note || '')} <span class="cost-league">${esc((cost.league || {}).label || '')}</span></div>
          </div>
          <button class="btn small" type="button" data-refresh-price="1">${icon('i-refresh', 13)} 실시간 시세 조회</button>
        </div>
        <div class="cost-list">${items || `<div class="wiz-col-empty">검증된 코어 고유 장비가 없습니다 — 희귀 장비로 직접 맞춥니다.</div>`}</div>
        ${!items ? similarRow(d.similar) : ''}
        ${supports ? `<div class="cost-sub"><span class="cs-k">주요 보조 젬</span><div class="gem-row">${supports}</div></div>` : ''}
        ${keystones ? `<div class="cost-sub"><span class="cs-k">키스톤</span><div class="gem-row">${keystones}</div></div>` : ''}
        ${!s.has_verified_build ? `<div class="d-note">${icon('i-info', 14)} 이 스킬은 검증 스타터가 없어 코어템이 젬 태그 기준 추론입니다.</div>` : ''}
      </section>

      <div class="w2-next">
        <div class="txt"><strong>3단계: 액트 1부터 하이엔드까지</strong>
          단계별 젬 링크(소켓 색)·전환 타이밍·각 단계 PoB 코드를 만듭니다.</div>
        <button class="btn primary big" type="button" data-wiz-next="3">빌드 가이드 만들기 →</button>
      </div>`;
  }

  function similarRow(rows) {
    const list = (rows || []).slice(0, 4);
    if (!list.length) return '';
    return `<div class="cost-sub"><span class="cs-k">비슷한 대안</span><div class="gem-row">
      ${list.map((x) => `<button class="gem-chip link" type="button" data-skill="${esc(x.name)}">
        <b>${esc(x.name_ko)}</b><em>${esc(x.control || '')}</em></button>`).join('')}
    </div></div>`;
  }

  function hitCard(h) {
    const core = h.core ? '<span class="badge b-nerf">코어</span>' : '';
    const basis = h.total ? `${h.basis} ${h.count}/${h.total}` : h.basis || '';
    const title = h.node && h.node !== h.name_ko ? h.node : h.name_ko;
    const sub = h.node && h.node !== h.name_ko ? h.name_ko : '';
    const ko = koLines(h.summary_ko);
    return `<div class="w2-hit">
      <div class="h-top">${badge(h.badge)}${core}<span class="h-kind">${esc(h.kind_label)}</span></div>
      <div class="h-name">${esc(title)}</div>
      ${sub ? `<div class="h-sub">${esc(sub)}</div>` : ''}
      ${ko ? `<div class="wiz-ko">${ko}</div>` : '<div class="h-emph">문구만 변경 — 아래 영문 원문 참고</div>'}
      ${rawDetails((h.evidence || []).slice(0, 2), h.evidence_ko, '영문 원문', !ko)}
      <div class="h-basis">${esc(basis)}</div>
    </div>`;
  }

  function ascendancyLabel() {
    const d = W.data2;
    if (!d) return W.ascend || '';
    const hit = (d.ascendancies || []).find((a) => a.name === W.ascend);
    return hit ? hit.name_ko : (W.ascend || '전직 미정');
  }

  function currentAscend() {
    if (W.ascend) return W.ascend;
    const picks = (W.data2 && W.data2.ascendancies) || [];
    return (picks[0] || {}).name || '';
  }

  async function refreshPrice() {
    const btn = $('[data-refresh-price]');
    if (btn) { btn.disabled = true; btn.textContent = '조회 중…'; }
    try {
      const data = await api(`/api/wizard/price?skill=${encodeURIComponent(W.skill)}&game=${encodeURIComponent(currentGame())}&refresh=1`);
      if (W.data2) W.data2.core = data.core;
      renderStep2();
      const st = data.core.cost || {};
      toast(st.status === 'priced' ? '시세를 불러왔습니다.' : '시세를 불러오지 못했습니다 — 거래소에서 확인해 주세요.',
        st.status === 'priced' ? 'ok' : 'warn', 5000);
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      const again = $('[data-refresh-price]');
      if (again) again.disabled = false;
    }
  }

  // ================================================================== Step 3
  async function openStep3() {
    if (!W.skill) {
      toast('먼저 2단계에서 스킬을 골라 주세요.', 'error');
      return;
    }
    showStep(3);
    const stateEl = $('#w3-state');
    busy(stateEl, true, '5단계 가이드와 PoB 코드를 만드는 중…');
    try {
      const q = `skill=${encodeURIComponent(W.skill)}&ascend=${encodeURIComponent(currentAscend())}&game=${encodeURIComponent(currentGame())}`;
      const data = await api(`/api/wizard/step3?${q}`);
      W.data3 = data;
      W.stage = 0;
      stateEl.hidden = true;
      renderStep3();
      markSteps();
    } catch (err) {
      errorState(stateEl, err.message);
    }
  }

  function defenseCard(row) {
    if (!row || !row.label) return '';
    return `<div class="w2-defense">
      <div class="df-head">${icon('i-shield', 15)} <b>방어구 베이스</b>
        <span class="df-pick">${esc(row.label)}</span>
        <span class="df-bases">${esc(row.bases || '')}</span>
        <span class="df-src">${esc(row.source || '')}</span>
      </div>
      <div class="df-tip">${esc(row.tip || '')}</div>
      ${row.detail ? `<div class="df-detail">${esc(row.detail)}</div>` : ''}
    </div>`;
  }

  function buildupBlock(b) {
    if (!b) return '';
    const steps = (b.steps || []).map((row) => `
      <div class="bd-step">
        <span class="bd-lv">${esc(row.lv)}</span>
        <span class="bd-gems">${(row.gems || []).map((g) =>
          `<span class="bd-gem">${esc(g.dots || '')} ${esc(g.name_ko)}</span>`).join('<i>→</i>')}</span>
        ${row.note ? `<span class="bd-note">${esc(row.note)}</span>` : ''}
      </div>`).join('');
    const also = (b.also || []).map((g) => gemChip(g)).join('');
    return `
      <div class="w3-buildup">
        <div class="bd-head">
          <span class="bd-badge">${esc(b.badge || '🛠️ 초반 빌드업 스킬 (전환 전)')}</span>
          <span class="bd-src">${esc(b.source_label || '')}</span>
        </div>
        <div class="bd-why"><b>왜 이 스킬로 미나</b> ${esc(b.why || '')}</div>
        ${b.node_reason ? `<div class="bd-node">${esc(b.node_reason)}</div>` : ''}
        ${steps ? `<div class="bd-steps">${steps}</div>` : ''}
        ${also ? `<div class="bd-also"><span class="bd-k">함께 쓰는 스킬</span>${also}</div>` : ''}
        <div class="bd-swap">
          <span class="bd-swap-badge">${esc(b.swap_badge || '🔄 전환 조건')}</span>
          ${b.swap_at ? `<span class="bd-swap-at">${esc(b.swap_at)}</span>` : ''}
          <span class="bd-swap-txt">${esc(b.swap_text || '')}</span>
        </div>
      </div>`;
  }

  function gemChip(g) {
    const dots = (g.colors || []).map((c) => `<i class="socket s-${esc(c)}" title="${esc(g.color_ko || '')}"></i>`).join('');
    const cls = g.support ? 'gem-chip support' : 'gem-chip main';
    const supportMark = g.support && !String(g.name_ko || '').endsWith('보조') ? '<em>보조</em>' : '';
    return `<span class="${cls}" title="${esc(g.name)}${g.badge ? ' · ' + esc(g.badge) : ''}">
      ${dots}<b>${esc(g.name_ko)}</b>${supportMark}
      ${g.badge ? `<span class="gem-badge">${esc(g.badge)}</span>` : ''}
      ${g.note ? `<span class="gem-src">${esc(g.note)}</span>` : ''}
    </span>`;
  }

  function renderStep3() {
    const g = W.data3;
    if (!g) return;
    const s = g.skill;
    const st = s.style || {};
    const stages = g.stages || [];
    const plan = g.pob_plan || {};
    const tabs = stages.map((stage, i) => `
      <button class="w3-tab ${W.stage === i ? 'is-on' : ''}" type="button" data-stage="${i}">
        <span class="t-no">${i + 1}</span>
        <span class="t-label">${esc(stage.label)}</span>
        <span class="t-lv">${esc(stage.level_range)}</span>
      </button>`).join('');
    const summary = (g.summary || []).map((line) => `<li>${esc(line)}</li>`).join('');

    $('#w3-body').innerHTML = `
      <div class="w3-head">
        <button class="w2-back" type="button" data-wiz-back="2">← 2단계로</button>
        <div class="w3-title">
          <h2>${esc(s.name_ko)} <span class="en">${esc(s.name)}</span> ${badge((g.direct || {}).badge || '🛡️ 변동 없음')}</h2>
          <p class="sub">${esc((g.ascendancy || {}).class_ko || '')} → ${esc((g.ascendancy || {}).name_ko || '')} · ${esc(s.category_label)} · ${esc(st.control || '')}</p>
        </div>
        <div class="w3-tools">
          <button class="btn subtle" type="button" data-wiz-copy-md="1">${icon('i-copy', 13)} 가이드 전체 복사</button>
          <button class="btn subtle" type="button" data-wiz-print="1">${icon('i-save', 13)} 인쇄/PDF</button>
          <button class="btn subtle" type="button" data-wiz-drive="1">${icon('i-folder', 13)} Google Docs</button>
          ${g.pob && g.pob.ninja_url ? `<a class="btn subtle" href="${esc(g.pob.ninja_url)}" target="_blank" rel="noreferrer">${icon('i-external', 13)} poe.ninja</a>` : ''}
        </div>
      </div>

      <div class="w3-summary"><b>핵심 5줄</b><ol>${summary}</ol></div>

      <div class="w3-tabs">${tabs}</div>
      <div id="w3-stage-panel"></div>

      <div class="w3-sub">
        <details class="w3-acc" open>
          <summary>${icon('i-diamond', 14)} 코어 구성 · 예상 비용</summary>
          ${coreBlock(g)}
        </details>
        <details class="w3-acc" open>
          <summary>${icon('i-shield', 14)} 방어구 베이스 (방어도 · 회피 · 에쉴)</summary>
          ${defenseCard(g.defense)}
        </details>
        <details class="w3-acc">
          <summary>${icon('i-book', 14)} 액트별 젬 입수처</summary>
          ${gemSources(g)}
        </details>
        <details class="w3-acc">
          <summary>${icon('i-check', 14)} 액트 체크리스트</summary>
          ${checks(g)}
        </details>
        <details class="w3-acc">
          <summary>${icon('i-play', 14)} PoB · 검증 스타터</summary>
          <div class="pob-plan-note">${esc(plan.note || '')}</div>
          ${pobList(g)}
        </details>
        <details class="w3-acc">
          <summary>${icon('i-info', 14)} 처음 나오는 용어</summary>
          <div class="w3-glossary">${(g.glossary || []).map((row) => `<div class="g"><b>${esc(row.term)}</b><span>${esc(row.desc)}</span></div>`).join('')}</div>
        </details>
        <details class="w3-acc">
          <summary>${icon('i-spark', 14)} AI 가이드 문장 다듬기</summary>
          <div class="w3-ai-head">
            <span class="mini">검증 뼈대·패치 변경점을 프롬프트에 넣고 생성합니다. 키가 없으면 위 기본 가이드로 충분합니다.</span>
            <button class="btn ai" type="button" data-wiz-ai="1">AI로 다듬기</button>
          </div>
          <div class="w3-ai-body" id="w3-ai-body">${W.ai && W.ai.html ? W.ai.html : ''}</div>
        </details>
      </div>`;

    renderStage(W.stage);
  }

  function pobMeta(pob) {
    const points = pob.points ? `${pob.points}포인트` : '';
    const title = String(pob.title || '');
    if (!title) return points;
    if (points && title.includes(points)) return title;
    return points ? `${points} · ${title}` : title;
  }

  function renderStage(index) {
    const g = W.data3;
    if (!g) return;
    const stages = g.stages || [];
    const stage = stages[index];
    if (!stage) return;
    W.stage = index;
    $$('.w3-tab').forEach((b) => b.classList.toggle('is-on', Number(b.dataset.stage) === index));
    const links = stage.links || {};
    const gems = (links.gems || []).map(gemChip).join('');
    const pob = stage.pob || {};
    const plan = g.pob_plan || {};
    const kindBadge = pob.label ? `<span class="pob-kind ${plan.skeleton ? 'is-skeleton' : ''}">${esc(pob.label)}</span>` : '';
    const transitions = (stage.transitions || []).map((t) => `<span class="w3-chip">${esc(t)}</span>`).join('');
    const pobNote = plan.skeleton
      ? `<div class="pob-warn">${icon('i-alert', 14)} 이 스킬은 내장 PoB 가 없습니다 — <b>동종 전직/피해 유형 레벨링 뼈대 PoB</b>입니다(직접 커스텀 참고).</div>`
      : '';

    $('#w3-stage-panel').innerHTML = `
      <div class="w3-stage">
        <div class="w3-stage-head">
          <span class="w3-stage-no">${index + 1}</span>
          <div><strong>${esc(stage.label)}</strong> <span class="lv">${esc(stage.level_range)}</span></div>
          <span class="goal">${esc(stage.goal)}</span>
        </div>
        <div class="w3-stage-grid">
          <div class="w3-links">
            ${buildupBlock(links.buildup)}
            <div class="w3-sub-h">이 단계 스킬 링크 <span>${esc(links.label || '')}</span></div>
            <div class="gem-row">${gems || '<span class="wiz-col-empty">링크 정보가 없습니다.</span>'}</div>
            ${links.availability && !links.buildup ? `<div class="w3-socket-tip">${icon('i-info', 13)} ${esc(links.availability)}</div>` : ''}
            ${links.note ? `<div class="w3-socket-tip">${icon('i-info', 13)} ${esc(links.note)}</div>` : ''}
            <ul class="w3-notes">${(stage.notes || []).map((n) => `<li>${esc(n)}</li>`).join('')}</ul>
            <div class="w3-sub-h">전환 타이밍</div>
            <div class="w3-chips">${transitions}</div>
          </div>
          <aside class="w3-pob-card">
            <div class="pc-top"><b>이 단계 PoB</b>${kindBadge}</div>
            <div class="pc-points">${esc(pobMeta(pob))}</div>
            <button class="btn primary block" type="button" data-copy-stage="${index}" ${pob.available ? '' : 'disabled'}>
              ${icon('i-copy', 14)} 이 단계 PoB 복사
            </button>
            <div class="pc-note">${esc(pob.note || '')}</div>
            ${pobNote}
            ${pob.code ? `<details class="pc-preview"><summary>코드 미리보기</summary>
              <pre>${esc(pob.code.slice(0, 220))}…</pre></details>` : ''}
            <details class="pc-howto">
              <summary>PoB 처음이라면? (붙여넣기 3줄 안내)</summary>
              <ol>
                <li>PoB 를 실행하고 <b>Import(가져오기)</b> 탭을 엽니다.</li>
                <li>복사한 코드를 붙여넣고 <b>Import</b> 를 누릅니다.</li>
                <li><b>Passive Tree</b> 가 이 단계 노드로 채워집니다.</li>
              </ol>
            </details>
          </aside>
        </div>
      </div>`;
  }

  function coreBlock(g) {
    const core = g.core || {};
    const cost = core.cost || {};
    const rows = (core.items || core.uniques || []).map((u) => `
      <div class="cost-row ${u.known ? '' : 'is-unknown'}">
        <span class="c-name">${esc(u.name_ko)} ${u.core ? '<em>코어</em>' : ''}</span>
        <span class="c-ver">${esc(u.verified || (u.total ? `${u.count}/${u.total}` : ''))}</span>
        <span class="c-price">${esc(u.price_label || '시세 미조회')}</span>
        ${u.search_url ? `<a class="c-link" href="${esc(u.search_url)}" target="_blank" rel="noreferrer">거래소</a>` : ''}
      </div>`).join('');
    const total = cost.total_chaos != null
      ? `${num(cost.total_chaos)} 카오스${cost.total_divine != null ? ` · ${cost.total_divine} 디바인` : ''}`
      : '시세 미조회 (거래소 확인 필요)';
    const supports = (core.supports || []).map((x) => `<span class="gem-chip">${esc(x.name_ko)}</span>`).join('');
    const keys = (core.keystones || []).map((x) => `<span class="gem-chip">${esc(x.name_ko)}</span>`).join('');
    return `<div class="cost-head"><div><div class="cost-k">예상 비용 ${core.band ? `<em>${esc(core.band)}</em>` : ''}</div>
        <div class="cost-total ${cost.total_chaos != null ? '' : 'is-unknown'}">${esc(total)}</div>
        <div class="cost-note">${esc(cost.note || '')}</div></div></div>
      <div class="cost-list">${rows || '<div class="wiz-col-empty">검증된 코어 고유 장비가 없습니다.</div>'}</div>
      ${supports ? `<div class="cost-sub"><span class="cs-k">보조 젬</span><div class="gem-row">${supports}</div></div>` : ''}
      ${keys ? `<div class="cost-sub"><span class="cs-k">키스톤</span><div class="gem-row">${keys}</div></div>` : ''}`;
  }

  function gemSources(g) {
    const rows = (g.gem_sources || []).map((row) => `
      <tr><td><b>${esc(row.act)}</b></td><td>${esc(row.where)}</td><td>${esc(row.note)}</td></tr>`).join('');
    return rows ? `<table class="w3-table"><thead><tr><th>액트</th><th>상인·위치</th><th>메모</th></tr></thead><tbody>${rows}</tbody></table>`
      : '<div class="wiz-col-empty">이 게임은 젬 상점이 없습니다 — 잘린 젬 드랍으로 해금합니다.</div>';
  }

  function checks(g) {
    return `<div class="w3-check">${(g.act_checks || []).map((row) => `
      <div class="box"><strong>${esc(row.act)}</strong>
        <ul>${(row.items || []).map((i) => `<li>${esc(i)}</li>`).join('')}</ul></div>`).join('')}</div>`;
  }

  function pobList(g) {
    const rows = (g.pob && g.pob.related) || [];
    if (!rows.length) return '<div class="wiz-col-empty">이 스킬로 등록된 검증 스타터가 없습니다.</div>';
    return `<div class="w3-pob-list">${rows.map((row) => `
      <div class="w3-pob">
        <span class="nm">${esc(row.name)}</span>
        <span class="src">${row.source ? 'pobb.in 코드' : '코드 내장'}</span>
        ${row.has_code ? `<button class="btn small" type="button" data-copy-code="${esc(row.id)}">코드 복사</button>` : ''}
        ${row.source && row.source.startsWith('http') ? `<a class="btn small" href="${esc(row.source)}" target="_blank" rel="noreferrer">열기</a>` : ''}
      </div>`).join('')}</div>`;
  }

  // ------------------------------------------------------------------ actions
  async function copyStagePob(index) {
    const stage = (W.data3 && W.data3.stages || [])[index];
    if (!stage || !stage.pob || !stage.pob.code) {
      toast('이 단계 PoB 코드가 없습니다.', 'error');
      return;
    }
    await copyText(stage.pob.code, `${stage.label} PoB 코드를 복사했습니다. PoB 「Import」에 붙여 넣으세요.`);
  }

  async function copyGuide() {
    try {
      const q = `skill=${encodeURIComponent(W.skill)}&ascend=${encodeURIComponent(currentAscend())}&game=${encodeURIComponent(currentGame())}`;
      const data = await api(`/api/wizard/guide.txt?${q}`);
      await copyText(data.markdown, '가이드 전체를 복사했습니다. Google Docs·메모장에 붙여 넣으세요.');
    } catch (err) {
      toast(err.message, 'error');
    }
  }

  async function copyBuildCode(buildId) {
    try {
      const data = await api(`/api/guide/code?build_id=${encodeURIComponent(buildId)}`);
      await copyText(data.code || '', 'PoB 코드를 복사했습니다. PoB에서 「Import」에 붙여 넣으세요.');
    } catch (err) {
      toast(err.message, 'error');
    }
  }

  async function uploadDrive() {
    const btn = $('[data-wiz-drive]');
    if (btn) btn.disabled = true;
    try {
      const data = await api('/api/wizard/drive', {
        skill: W.skill, ascend: currentAscend(), game: currentGame(),
      });
      toast('Google Docs 문서를 만들었습니다.', 'ok');
      if (data.url) window.open(data.url, '_blank', 'noreferrer');
      else if (data.webViewLink) window.open(data.webViewLink, '_blank', 'noreferrer');
    } catch (err) {
      toast(err.message, 'error', 7000);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  async function generateAI() {
    const btn = $('[data-wiz-ai]');
    const host = $('#w3-ai-body');
    if (btn) { btn.disabled = true; btn.textContent = '생성 중…'; }
    if (host) host.innerHTML = '<div class="wiz-state"><span class="spinner"></span><span>제미나이가 가이드를 쓰고 있습니다…</span></div>';
    try {
      const data = await api('/api/wizard/ai', { skill: W.skill, ascend: currentAscend(), game: currentGame() });
      W.ai = data.ai;
      if (host) host.innerHTML = data.ai.html || `<pre>${esc(data.ai.content || '')}</pre>`;
      if (data.ai.warning) toast(data.ai.warning, 'warn', 5000);
      else toast('AI 가이드를 생성했습니다.', 'ok');
    } catch (err) {
      if (host) host.innerHTML = `<div class="wiz-col-empty">${esc(err.message)}</div>`;
      toast(err.message, 'error', 7000);
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = 'AI로 다듬기'; }
    }
  }

  // ------------------------------------------------------------------ events
  function bind() {
    $$('.step').forEach((btn) => {
      btn.addEventListener('click', () => {
        const step = Number(btn.dataset.step);
        if (step === 2) {
          if (W.skill && W.data2) showStep(2);
          else if (W.skill) openStep2(W.skill);
          else toast('1단계에서 스킬을 먼저 고르세요.', 'info');
          return;
        }
        if (step === 3) {
          if (W.skill) openStep3();
          else toast('1단계에서 스킬을 먼저 고르세요.', 'info');
          return;
        }
        showStep(1);
      });
    });

    document.addEventListener('click', (e) => {
      if (e.target.closest('[data-wiz-home]')) {
        showStep(1);
        if (!W.data1) loadStep1({});
        return;
      }
      const navBtn = e.target.closest('.tool-link[data-nav]');
      if (navBtn && navBtn.dataset.nav) {
        if (typeof window.AppNav === 'function') window.AppNav(navBtn.dataset.nav);
        showLegacy(navBtn.dataset.nav);
        return;
      }
      const mode = e.target.closest('#w1-mode [data-mode]');
      if (mode) {
        W.mode = mode.dataset.mode;
        W.flag = 'all';
        W.cat = 'all';
        W.limit = 40;
        W.selType = '';
        W.selName = '';
        renderMode();
        renderFilters();
        renderList();
        const rows = listRows();
        if (rows.length) selectItem(W.mode, rows[0].name);
        else renderDetailEmpty();
        return;
      }
      const pickAsc = e.target.closest('[data-pick-asc]');
      if (pickAsc) { selectItem('asc', pickAsc.dataset.pickAsc); return; }
      const pickSkill = e.target.closest('[data-pick-skill]');
      if (pickSkill) { selectItem('skill', pickSkill.dataset.pickSkill); return; }
      const ascPick = e.target.closest('[data-asc-pick]');
      if (ascPick) {
        W.ascend = ascPick.dataset.ascPick;
        renderStep2();
        return;
      }
      const skillBtn = e.target.closest('[data-skill]');
      if (skillBtn) {
        e.preventDefault();
        openStep2(skillBtn.dataset.skill, skillBtn.dataset.asc || '');
        return;
      }
      const back = e.target.closest('[data-wiz-back]');
      if (back) { showStep(Number(back.dataset.wizBack) === 2 ? 2 : 1); return; }
      if (e.target.closest('[data-wiz-next]')) { openStep3(); return; }
      const stageTab = e.target.closest('[data-stage]');
      if (stageTab) { renderStage(Number(stageTab.dataset.stage)); return; }
      const copyStage = e.target.closest('[data-copy-stage]');
      if (copyStage) { copyStagePob(Number(copyStage.dataset.copyStage)); return; }
      if (e.target.closest('[data-refresh-price]')) { refreshPrice(); return; }
      if (e.target.closest('[data-wiz-copy-md]')) { copyGuide(); return; }
      if (e.target.closest('[data-wiz-print]')) { window.print(); return; }
      if (e.target.closest('[data-wiz-drive]')) { uploadDrive(); return; }
      if (e.target.closest('[data-wiz-ai]')) { generateAI(); return; }
      const codeBtn = e.target.closest('[data-copy-code]');
      if (codeBtn) { copyBuildCode(codeBtn.dataset.copyCode); return; }
      const retry = e.target.closest('[data-wiz-retry]');
      if (retry) {
        if (W.step === 1) loadStep1({ refresh: true });
        else if (W.step === 2 && W.skill) openStep2(W.skill);
        else if (W.step === 3) openStep3();
        return;
      }
    });

    document.addEventListener('click', (e) => {
      const flag = e.target.closest('#w1-flags [data-flag]');
      if (flag) {
        W.flag = flag.dataset.flag;
        W.limit = 40;
        renderFilters();
        renderList();
        ensureSelection();
        return;
      }
      const cat = e.target.closest('#w1-cats [data-cat]');
      if (cat) {
        W.cat = cat.dataset.cat;
        W.limit = 40;
        renderFilters();
        renderList();
        ensureSelection();
      }
    });
    document.addEventListener('input', (e) => {
      if (e.target.id === 'w1-search') {
        W.q = e.target.value;
        W.limit = 40;
        renderList();
        ensureSelection();
      }
    });
    const more = $('#w1-more');
    if (more) more.addEventListener('click', () => {
      W.limit += 80;
      renderList();
    });
    const reload = $('#w1-reload');
    if (reload) reload.addEventListener('click', () => {
      W.limit = 40;
      const sel = $('#patch-select');
      W.userPicked = true;
      loadStep1({ url: sel && sel.value ? sel.value : '', refresh: true });
    });
    const patchSel = $('#patch-select');
    if (patchSel) patchSel.addEventListener('change', () => { W.userPicked = true; });

    document.addEventListener('click', (e) => {
      const gameBtn = e.target.closest('[data-action="set-game"]');
      if (!gameBtn) return;
      setTimeout(() => {
        W.data1 = null; W.skill = ''; W.data2 = null; W.data3 = null;
        W.selType = ''; W.selName = '';
        showStep(1);
        loadStep1({});
      }, 400);
    });
    const seasonSel = $('#season-select');
    if (seasonSel) seasonSel.addEventListener('change', () => {
      setTimeout(() => { W.data1 = null; loadStep1({}); }, 400);
    });

    window.addEventListener('app:result', (event) => {
      if (!W.data1) return;
      const source = (event && event.detail && event.detail.source) || '';
      if (source && !/^https?:/i.test(source)) {
        W.userPicked = false;
        W.data1 = null;
        loadStep1({ useResult: true });
        return;
      }
      W.userPicked = true;
      const sel = $('#patch-select');
      const url = source || (sel && sel.value) || '';
      if (url && url !== W.url) {
        W.data1 = null;
        loadStep1({ url });
      }
    });
  }

  function boot() {
    bind();
    setTimeout(() => loadStep1({}), 600);
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
