/* ==========================================================================
   v3.0.0 — 3단계 위자드 프론트엔드
   Step 1 패치 확인 → Step 2 스타일·간접 너프 → Step 3 액트~하이엔드 가이드
   app.js(대시보드·라이브러리·설정)와 같은 서버 API 를 쓰되 상태는 따로 둔다.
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
    skill: '',
    data2: null,
    ascend: '',
    data3: null,
    q: '',
    cat: 'all',
    flag: 'all',
    limit: 48,
    loading: false,
    ai: null,
    userPicked: false,
  };

  // ------------------------------------------------------------------ api
  async function api(path, body, options = {}) {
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
    $$('.wizard-view').forEach((v) => v.classList.toggle('active', v.dataset.view === `step${step}`));
    $$('.step').forEach((b) => b.classList.toggle('is-active', Number(b.dataset.step) === step));
    $$('.nav-item').forEach((b) => b.classList.remove('active'));
    const view = $(`.view[data-view="step${step}"]`);
    if (view) view.scrollTop = 0;
    const content = $('#content');
    if (content) content.scrollTop = 0;
  }

  function showLegacy(view) {
    $$('.view').forEach((v) => v.classList.toggle('active', v.dataset.view === view));
    $$('.nav-item').forEach((b) => b.classList.toggle('active', b.dataset.nav === view));
    $$('.step').forEach((b) => b.classList.remove('is-active'));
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
    // 헤더에서 사용자가 **직접 고른** 패치가 있으면 그것을 존중한다.
    // (첫 화면에서는 app.js 가 채운 기본값이 핫픽스일 수 있어 무시하고 시즌 콘텐츠 업데이트를 고른다.)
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
    // 같은 시즌이면 내용이 가장 많은 '콘텐츠 업데이트'를 기본으로 — 핫픽스만 보여 주지 않는다.
    const major = pool.find((r) => /content update/i.test(r.title));
    return (major || pool[0]).url;
  }

  // ------------------------------------------------------------------ Step 1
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
      $('#w1-groups').hidden = false;
      $('#w1-skills').hidden = false;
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

  function markSteps() {
    const s1 = $$('.step')[0];
    const s2 = $$('.step')[1];
    const s3 = $$('.step')[2];
    if (s1) s1.classList.toggle('is-done', !!W.data1);
    if (s2) s2.classList.toggle('is-done', !!W.data2);
    if (s3) s3.classList.toggle('is-done', !!W.data3);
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
      kpi('i-shield', '전직 변경', (ac.total || 0), `버프 ${ac.buff || 0} · 너프 ${ac.nerf || 0}`),
      kpi('i-bolt', '주력 스킬 변경', (av.total || 0), `버프 ${av.buff || 0} · 너프 ${av.nerf || 0}`),
      kpi('i-diamond', '보조 젬·고유 장비', (su.total || 0), `버프 ${su.buff || 0} · 너프 ${su.nerf || 0}`),
      kpi('i-check', '변동 없음 스킬', (d.unchanged_count || 0), `전체 ${num(s.total || 0)}종 중`, 'is-safe'),
    ].join('');

    const groups = d.groups || {};
    $('#w1-groups').innerHTML = [
      column('전직', groups.ascendancy || [], '전직 노드 변경'),
      column('주력 스킬', groups.active || [], '스킬 젬 변경'),
      column('보조 젬·고유 장비', groups.support_unique || [], '지원 젬·유니크 변경'),
    ].join('');

    $('#w1-skill-count').textContent = `· ${num(s.total || 0)}종`;
    renderFilters();
    renderSkills();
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

  function changeRow(row) {
    const scope = row.scope_ko ? badge(row.scope_ko, 'b-scope') : '';
    const go = row.kind === 'active'
      ? `<button class="wiz-row-go" type="button" data-skill="${esc(row.name)}">2단계: 스타일 보기 →</button>`
      : '';
    const metrics = (row.summary_ko || []).map((m) => `<span class="wiz-metric">${esc(m)}</span>`).join('');
    const changed = metrics
      ? `<div class="wiz-row-metrics">${metrics}<span class="wiz-metric-note">수치 변경</span></div>`
      : '<div class="wiz-row-metrics"><span class="wiz-metric-note">정성 변경</span></div>';
    const raw = (row.evidence || []).map((line) => `<div class="wiz-raw-line">${esc(line)}</div>`).join('');
    const rawBlock = raw
      ? `<details class="wiz-raw"><summary>원문 보기</summary><div class="wiz-raw-body">${raw}</div></details>`
      : '';
    return `<div class="wiz-row">
      <div class="wiz-row-top">${badge(row.badge)}${scope}<span class="wiz-row-name">${esc(row.name_ko)}</span></div>
      ${changed}
      ${rawBlock}
      ${go}
    </div>`;
  }

  function renderFilters() {
    const d = W.data1;
    if (!d) return;
    const cats = [{ key: 'all', label: '전체' }].concat(
      ((d.skill_stats && d.skill_stats.by_category) || []).map((row) => ({ key: row.key, label: `${row.label} ${row.count}` }))
    );
    $('#w1-cats').innerHTML = cats.map((row) =>
      `<button class="chip ${W.cat === row.key ? 'active' : ''}" type="button" data-cat="${esc(row.key)}">${esc(row.label)}</button>`
    ).join('');
    const flags = [
      ['all', '전체'], ['changed', '변동 있음'], ['🔥 버프', '🔥 버프'], ['⚠️ 너프', '⚠️ 너프'],
      ['🔄 리워크', '🔄 리워크'], ['unchanged', '🛡️ 변동 없음'],
    ];
    $('#w1-badges').innerHTML = flags.map(([key, label]) =>
      `<button class="chip ${W.flag === key ? 'active' : ''}" type="button" data-flag="${esc(key)}">${esc(label)}</button>`
    ).join('');
  }

  function filteredSkills() {
    const d = W.data1;
    if (!d) return [];
    const q = W.q.trim().toLowerCase();
    let rows = (d.skills || []).slice();
    if (W.cat !== 'all') rows = rows.filter((s) => s.category === W.cat);
    if (W.flag === 'changed') rows = rows.filter((s) => s.direction !== 'unchanged');
    else if (W.flag === 'unchanged') rows = rows.filter((s) => s.direction === 'unchanged');
    else if (W.flag !== 'all') rows = rows.filter((s) => s.badge === W.flag);
    if (q) rows = rows.filter((s) =>
      (s.name_ko || '').toLowerCase().includes(q) || (s.name || '').toLowerCase().includes(q));
    rows.sort((a, b) => {
      const changed = (x) => (x.direction === 'unchanged' ? 1 : 0);
      return changed(a) - changed(b) || (b.verified ? 1 : 0) - (a.verified ? 1 : 0) ||
        String(a.name_ko).localeCompare(String(b.name_ko), 'ko');
    });
    return rows;
  }

  function renderSkills() {
    const rows = filteredSkills();
    const shown = rows.slice(0, W.limit);
    $('#w1-list').innerHTML = shown.length
      ? shown.map((s) => skillCard(s)).join('')
      : `<div class="wiz-col-empty">조건에 맞는 스킬이 없습니다.</div>`;
    const more = $('#w1-more');
    if (more) {
      const left = rows.length - shown.length;
      more.hidden = left <= 0;
      more.textContent = left > 0 ? `더 보기 (${num(left)}개 남음)` : '더 보기';
    }
  }

  function skillCard(s) {
    const metrics = (s.summary_ko || []).length
      ? `<div class="s-metric">${esc((s.summary_ko || []).join(' · '))} 수치 변경</div>`
      : '';
    return `<button class="wiz-skill" type="button" data-skill="${esc(s.name)}" title="2단계에서 스타일과 간접 영향을 봅니다">
      <div class="s-top">${badge(s.badge)}${s.verified ? '<span class="badge b-scope">검증</span>' : ''}</div>
      <div class="s-name">${esc(s.name_ko)}</div>
      <div class="s-meta"><span>${esc(s.category_label)}</span><span>·</span><span>${esc(s.control)}</span></div>
      ${metrics}
    </button>`;
  }

  // ------------------------------------------------------------------ Step 2
  async function openStep2(name) {
    const game = currentGame();
    W.game = game;
    W.skill = name;
    W.data3 = null;
    W.ai = null;
    showStep(2);
    const host = $('#w2-body');
    const stateEl = $('#w2-state');
    $$('.step').forEach((b) => b.classList.toggle('is-active', b.dataset.step === '2'));
    busy(stateEl, true, '스타일과 간접 영향을 계산하는 중…');
    host.innerHTML = '';
    try {
      const data = await api(`/api/wizard/step2?skill=${encodeURIComponent(name)}&game=${encodeURIComponent(game)}`);
      W.data2 = data;
      W.ascend = (data.skill.ascendancies[0] || {}).name || '';
      stateEl.hidden = true;
      renderStep2();
      markSteps();
    } catch (err) {
      errorState(stateEl, err.message);
    }
  }

  function directLine(direct) {
    if (!direct) return '';
    if (direct.direction === 'unchanged') {
      return '<div class="w2-direct"><span class="badge b-unchanged">🛡️ 변동 없음</span><span class="d-text">이번 패치노트에 이 스킬 변경이 없습니다.</span></div>';
    }
    const metrics = (direct.summary_ko || []).map((m) => `<span class="wiz-metric">${esc(m)}</span>`).join('');
    const raw = (direct.evidence || []).map((line) => `<div class="wiz-raw-line">${esc(line)}</div>`).join('');
    return `<div class="w2-direct">${badge(direct.badge)}${metrics}
      <span class="d-text">스킬 자체 변경</span>
      ${raw ? `<details class="wiz-raw"><summary>원문 보기</summary><div class="wiz-raw-body">${raw}</div></details>` : ''}</div>`;
  }

  function renderStep2() {
    const d = W.data2;
    if (!d) return;
    const s = d.skill;
    const st = s.style || {};
    const ind = d.indirect || {};
    const direct = d.direct || {};
    const verdictIcon = { nerf: '⚠️', buff: '🔥', mixed: '🔀', caution: '🟡', watch: 'ℹ️', none: '🛡️', unknown: '❔' }[ind.verdict] || '🛡️';
    const verdictSub = ind.has_dependency_data
      ? `코어 구성 ${ind.hits.length}건을 패치노트와 대조했습니다.`
      : '이 스킬은 내장 검증 스타터가 없어 의존성 대조를 할 수 없습니다(스킬 자체 변경만 반영).';

    const hits = (ind.hits || []).map((h) => hitCard(h)).join('') ||
      `<div class="wiz-col-empty">${esc(ind.has_dependency_data ? '함께 쓰는 코어 구성 중 이번 패치에서 바뀐 것이 없습니다.' : '의존성 데이터가 없습니다.')}</div>`;

    const ascOpts = (s.ascendancies || []).map((a) => `
      <label class="w2-asc-opt ${W.ascend === a.name ? 'is-on' : ''}">
        <input type="radio" name="w2-asc" value="${esc(a.name)}" ${W.ascend === a.name ? 'checked' : ''}>
        <span>
          <span class="t">${esc(a.name_ko)} <span class="badge b-scope">${a.basis === '검증' ? '검증 스타터' : a.basis === '정리' ? '정리' : '추론'}</span></span>
          <span class="r">${esc(a.reason)}</span>
        </span>
      </label>`).join('') || '<div class="wiz-col-empty">추천 전직 데이터가 없습니다. 3단계에서 전직을 직접 정할 수 있습니다.</div>';

    const similar = (d.similar || []).map((x) =>
      `<button class="w3-chip" type="button" data-skill="${esc(x.name)}"><b>${esc(x.name_ko)}</b> · ${esc(x.control)}</button>`
    ).join('');

    $('#w2-body').innerHTML = `
      <div class="w2-head">
        <button class="w2-back" type="button" data-wiz-back="1">← 1단계로</button>
        <div>
          <h2>${esc(s.name_ko)} <span class="en">${esc(s.name)}</span> ${badge(direct.badge || '🛡️ 변동 없음')}</h2>
          <p class="sub">${esc(s.category_label)} · ${esc(st.control || '')} · ${s.has_verified_build ? '검증 스타터 있음' : '검증 스타터 없음(태그 추론)'}</p>
          ${directLine(direct)}
        </div>
      </div>

      <div class="w2-grid">
        <div class="w2-card">
          <h3>${icon('i-play', 14)} 플레이 스타일</h3>
          <div class="w2-style">
            <div class="cell"><div class="l">조작감</div><div class="v">${esc(st.control || '–')}</div></div>
            <div class="cell"><div class="l">난이도</div><div class="v">${esc(st.difficulty || '–')}</div></div>
            <div class="cell"><div class="l">예상 자본</div><div class="v">${esc(st.cost || '–')}</div></div>
            <div class="cell"><div class="l">피해 유형</div><div class="v">${esc((s.damage_types || []).join(' · ') || '–')}</div></div>
          </div>
          <div class="w2-summary"><b>맵핑</b> — ${esc(st.mapping || '–')}<br><b>보스전</b> — ${esc(st.bossing || '–')}</div>
          ${st.summary ? `<div class="w2-summary">${esc(st.summary)}</div>` : ''}
          ${(st.red_flags || []).length ? `<ul class="w2-flags">${st.red_flags.map((f) => `<li>${esc(f)}</li>`).join('')}</ul>` : ''}
        </div>

        <div class="w2-card">
          <h3>${icon('i-diamond', 14)} 추천 전직 <span class="mini">2단계에서 하나를 고르세요</span></h3>
          <div class="w2-asc" id="w2-asc">${ascOpts}</div>
          ${similar ? `<h3 style="margin-top:14px">${icon('i-grid', 14)} 비슷한 대안</h3><div class="w3-chips">${similar}</div>` : ''}
        </div>
      </div>

      <div class="w2-verdict v-${esc(ind.verdict || 'none')}">
        <div class="icon">${verdictIcon}</div>
        <div class="txt"><strong>${esc(ind.label || '간접 영향 정보 없음')}</strong><span>${esc(verdictSub)}</span></div>
      </div>
      <div class="w2-hits">${hits}</div>

      <div class="w2-next">
        <div class="txt"><strong>3단계: 액트 1부터 하이엔드까지 가이드를 만듭니다</strong>
          선택한 전직(${esc(ascendancyLabel())})과 코어 구성·패치 변경점을 반영합니다.</div>
        <button class="btn primary" type="button" data-wiz-next="3">3단계: 빌드 제작 →</button>
      </div>`;

    $$('#w2-asc input').forEach((input) => {
      input.addEventListener('change', () => {
        W.ascend = input.value;
        $$('.w2-asc-opt').forEach((el) => el.classList.toggle('is-on', el.contains(input) && input.checked));
      });
    });
  }

  function hitCard(h) {
    const core = h.core ? '<span class="badge b-nerf">코어</span>' : '';
    const basis = h.total ? `${h.basis} ${h.count}/${h.total}` : h.basis || '';
    const node = h.node && h.node !== h.name_ko ? `<div class="h-node">${esc(h.node)}</div>` : '';
    const metrics = (h.summary_ko || []).map((m) => `<span class="wiz-metric">${esc(m)}</span>`).join('');
    const changed = metrics
      ? `<div class="wiz-row-metrics">${metrics}<span class="wiz-metric-note">수치 변경</span></div>`
      : '<div class="wiz-row-metrics"><span class="wiz-metric-note">정성 변경</span></div>';
    const raw = (h.evidence || []).slice(0, 2).map((line) => `<div class="wiz-raw-line">${esc(line)}</div>`).join('');
    const rawBlock = raw
      ? `<details class="wiz-raw"><summary>원문 보기</summary><div class="wiz-raw-body">${raw}</div></details>`
      : '';
    return `<div class="w2-hit">
      <div class="h-top">${badge(h.badge)}${core}<span class="h-kind">${esc(h.kind_label)}</span></div>
      <div class="h-name">${esc(h.name_ko)}</div>
      ${node}
      ${changed}
      ${rawBlock}
      <div class="h-basis">${esc(basis)}</div>
    </div>`;
  }

  function ascendancyLabel() {
    const s = W.data2 && W.data2.skill;
    if (!s) return W.ascend || '';
    const hit = (s.ascendancies || []).find((a) => a.name === W.ascend);
    return hit ? hit.name_ko : W.ascend || '전직 미정';
  }

  function currentAscend() {
    if (W.ascend) return W.ascend;
    const s = W.data2 && W.data2.skill;
    return (s && s.ascendancies && s.ascendancies[0] && s.ascendancies[0].name) || '';
  }

  // ------------------------------------------------------------------ Step 3
  async function openStep3() {
    if (!W.skill) {
      toast('먼저 2단계에서 스킬을 골라 주세요.', 'error');
      return;
    }
    showStep(3);
    const stateEl = $('#w3-state');
    busy(stateEl, true, '5단계 가이드를 만드는 중…');
    try {
      const q = `skill=${encodeURIComponent(W.skill)}&ascend=${encodeURIComponent(currentAscend())}&game=${encodeURIComponent(currentGame())}`;
      const data = await api(`/api/wizard/step3?${q}`);
      W.data3 = data;
      stateEl.hidden = true;
      renderStep3();
      markSteps();
    } catch (err) {
      errorState(stateEl, err.message);
    }
  }

  function renderStep3() {
    const g = W.data3;
    if (!g) return;
    const s = g.skill;
    const st = s.style || {};
    const core = g.core || {};
    const summary = (g.summary || []).map((line) => `<li>${esc(line)}</li>`).join('');
    const stages = (g.stages || []).map((stage, i) => `
      <div class="w3-stage">
        <div class="w3-stage-head">
          <span class="w3-stage-no">${i + 1}</span>
          <div><strong>${esc(stage.label)}</strong> <span class="lv">${esc(stage.level_range)}</span></div>
          <span class="goal">${esc(stage.goal)}</span>
        </div>
        <div class="w3-stage-body">
          <div>
            <div class="w3-link">${esc(stage.link)}</div>
            <ul>${(stage.notes || []).map((n) => `<li>${esc(n)}</li>`).join('')}</ul>
          </div>
          <div>
            <div class="w3-sub">전환 타이밍</div>
            <div class="w3-chips">
              ${(stage.transitions || []).map((t) => `<span class="w3-chip">${esc(t)}</span>`).join('')}
            </div>
          </div>
        </div>
      </div>`).join('');

    const uniqRows = (core.uniques || []).map((u) => `
      <tr><td>${esc(u.name_ko)}</td><td>${u.total ? `${u.count}/${u.total}` : '–'}</td>
      <td>${u.core ? '<span class="badge b-nerf">코어</span>' : '<span class="badge b-scope">함께 사용</span>'}</td></tr>`).join('');
    const supportChips = (core.supports || []).map((x) => `<span class="w3-chip">${esc(x.name_ko)}</span>`).join('');
    const keystoneChips = (core.keystones || []).map((x) => `<span class="w3-chip">${esc(x.name_ko)}</span>`).join('');

    const gemRows = (g.gem_sources || []).map((row) => `
      <tr><td><b>${esc(row.act)}</b></td><td>${esc(row.where)}</td><td>${esc(row.note)}</td></tr>`).join('');
    const checks = (g.act_checks || []).map((row) => `
      <div class="box"><strong>${esc(row.act)}</strong><ul>${(row.items || []).map((i) => `<li>${esc(i)}</li>`).join('')}</ul></div>`).join('');
    const gloss = (g.glossary || []).map((row) => `<div class="g"><b>${esc(row.term)}</b><span>${esc(row.desc)}</span></div>`).join('');

    const pobRows = (g.pob && g.pob.related || []).map((row) => `
      <div class="w3-pob">
        <span class="nm">${esc(row.name)}</span>
        <span class="src">${row.source ? 'pobb.in 코드' : '코드 내장'}</span>
        ${row.has_code ? `<button class="btn small" type="button" data-copy-code="${esc(row.id)}">코드 복사</button>` : ''}
        ${row.source && row.source.startsWith('http') ? `<a class="btn small" href="${esc(row.source)}" target="_blank" rel="noreferrer">열기</a>` : ''}
      </div>`).join('') || '<div class="wiz-col-empty">이 스킬로 등록된 검증 스타터가 없습니다. 아래 AI 가이드와 액트 체크리스트를 참고하세요.</div>';

    $('#w3-body').innerHTML = `
      <div class="w3-head">
        <button class="w2-back" type="button" data-wiz-back="2">← 2단계로</button>
        <h2 style="margin-top:10px">${esc(s.name_ko)} <span class="en">${esc(s.name)}</span> ${badge(g.direct.badge || '🛡️ 변동 없음')}</h2>
        <p class="sub">${esc(g.ascendancy.name_ko)} · ${esc(s.category_label)} · ${esc(st.control || '')}</p>
        <div class="w3-tools">
          <button class="btn subtle" type="button" data-wiz-copy-md="1">${icon('i-copy', 13)} 가이드 전체 복사</button>
          <button class="btn subtle" type="button" data-wiz-print="1">${icon('i-save', 13)} 인쇄 / PDF</button>
          <button class="btn subtle" type="button" data-wiz-drive="1">${icon('i-folder', 13)} Google Docs 업로드</button>
          ${g.pob && g.pob.ninja_url ? `<a class="btn subtle" href="${esc(g.pob.ninja_url)}" target="_blank" rel="noreferrer">${icon('i-external', 13)} poe.ninja 빌드</a>` : ''}
        </div>
      </div>

      <div class="w3-summary"><h3>핵심 5줄 요약</h3><ol>${summary}</ol></div>
      <div class="w3-stages">${stages}</div>

      <div class="w3-cols">
        <div class="w3-card">
          <h3>${icon('i-diamond', 14)} 코어 구성 (검증 스타터 기준)</h3>
          ${uniqRows ? `<table><thead><tr><th>고유 장비</th><th>사용</th><th>구분</th></tr></thead><tbody>${uniqRows}</tbody></table>` : '<div class="wiz-col-empty">검증된 고유 장비 데이터가 없습니다.</div>'}
          ${supportChips ? `<h3 style="margin-top:12px">보조 젬</h3><div class="w3-chips">${supportChips}</div>` : ''}
          ${keystoneChips ? `<h3 style="margin-top:12px">키스톤</h3><div class="w3-chips">${keystoneChips}</div>` : ''}
        </div>
        <div class="w3-card">
          <h3>${icon('i-book', 14)} 액트별 젬 입수처</h3>
          ${gemRows ? `<table><thead><tr><th>액트</th><th>상인</th><th>메모</th></tr></thead><tbody>${gemRows}</tbody></table>` : '<div class="wiz-col-empty">이 게임은 젬 상점이 없습니다 — 잘린 젬(Uncut) 드랍으로 해금합니다.</div>'}
        </div>
      </div>

      <div class="w3-card">
        <h3>${icon('i-check', 14)} 액트 체크리스트</h3>
        <div class="w3-check">${checks}</div>
      </div>

      <div class="w3-card" style="margin-top:14px">
        <h3>${icon('i-play', 14)} PoB · 검증 스타터</h3>
        <p class="sub" style="margin-bottom:10px">${esc((g.pob && g.pob.search_hint) || '')}</p>
        <div class="w3-pob-list">${pobRows}</div>
      </div>

      <div class="w3-ai">
        <div class="w3-ai-head">
          <h3>${icon('i-spark', 14)} AI 가이드 문장 다듬기</h3>
          <span class="mini">검증된 뼈대·패치 변경점을 프롬프트에 넣고 생성합니다. 키가 없으면 위 기본 가이드로 충분합니다.</span>
          <button class="btn ai" type="button" data-wiz-ai="1">AI로 다듬기</button>
        </div>
        <div class="w3-ai-body" id="w3-ai-body">${W.ai && W.ai.html ? W.ai.html : ''}</div>
      </div>

      <div class="w3-card" style="margin-top:14px">
        <h3>${icon('i-info', 14)} 처음 나오는 용어</h3>
        <div class="w3-glossary">${gloss}</div>
      </div>`;
  }

  // ------------------------------------------------------------------ actions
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
    if (btn) {
      btn.disabled = true;
      btn.textContent = '생성 중…';
    }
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
      if (btn) {
        btn.disabled = false;
        btn.textContent = 'AI로 다듬기';
      }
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
      const navBtn = e.target.closest('.nav-item, .tool-link[data-nav]');
      if (navBtn && navBtn.dataset.nav) {
        // 상단 보조 탭은 왼쪽 사이드바 버튼을 그대로 눌러 app.js 의 화면 전환·가이드 로딩을 함께 탄다.
        if (navBtn.classList.contains('tool-link')) {
          const mirror = document.querySelector(`.nav-item[data-nav="${navBtn.dataset.nav}"]`);
          if (mirror) {
            mirror.click();
            return;
          }
        }
        showLegacy(navBtn.dataset.nav);
        return;
      }
      const skillBtn = e.target.closest('[data-skill]');
      if (skillBtn) {
        e.preventDefault();
        openStep2(skillBtn.dataset.skill);
        return;
      }
      const back = e.target.closest('[data-wiz-back]');
      if (back) {
        showStep(Number(back.dataset.wizBack) === 2 ? 2 : 1);
        return;
      }
      if (e.target.closest('[data-wiz-next]')) {
        openStep3();
        return;
      }
      if (e.target.closest('[data-wiz-copy-md]')) {
        copyGuide();
        return;
      }
      if (e.target.closest('[data-wiz-print]')) {
        window.print();
        return;
      }
      if (e.target.closest('[data-wiz-drive]')) {
        uploadDrive();
        return;
      }
      if (e.target.closest('[data-wiz-ai]')) {
        generateAI();
        return;
      }
      const codeBtn = e.target.closest('[data-copy-code]');
      if (codeBtn) {
        copyBuildCode(codeBtn.dataset.copyCode);
        return;
      }
      const retry = e.target.closest('[data-wiz-retry]');
      if (retry) {
        if (W.step === 1) loadStep1({ refresh: true });
        else if (W.step === 2 && W.skill) openStep2(W.skill);
        else if (W.step === 3) openStep3();
        return;
      }
    });

    // Step 1 필터·검색
    document.addEventListener('click', (e) => {
      const cat = e.target.closest('#w1-cats [data-cat]');
      if (cat) {
        W.cat = cat.dataset.cat;
        W.limit = 48;
        renderFilters();
        renderSkills();
        return;
      }
      const flag = e.target.closest('#w1-badges [data-flag]');
      if (flag) {
        W.flag = flag.dataset.flag;
        W.limit = 48;
        renderFilters();
        renderSkills();
      }
    });
    document.addEventListener('input', (e) => {
      if (e.target.id === 'w1-search') {
        W.q = e.target.value;
        W.limit = 48;
        renderSkills();
      }
    });
    const more = $('#w1-more');
    if (more) more.addEventListener('click', () => {
      W.limit += 96;
      renderSkills();
    });
    const reload = $('#w1-reload');
    if (reload) reload.addEventListener('click', () => {
      W.limit = 48;
      const sel = $('#patch-select');
      W.userPicked = true;
      loadStep1({ url: sel && sel.value ? sel.value : '', refresh: true });
    });
    const patchSel = $('#patch-select');
    if (patchSel) patchSel.addEventListener('change', () => { W.userPicked = true; });

    // 게임·시즌이 바뀌면 위자드도 다시 읽는다.
    document.addEventListener('click', (e) => {
      const gameBtn = e.target.closest('[data-action="set-game"]');
      if (!gameBtn) return;
      setTimeout(() => {
        W.data1 = null;
        W.skill = '';
        W.data2 = null;
        W.data3 = null;
        showStep(1);
        loadStep1({});
      }, 400);
    });
    const seasonSel = $('#season-select');
    if (seasonSel) seasonSel.addEventListener('change', () => {
      setTimeout(() => {
        W.data1 = null;
        loadStep1({});
      }, 400);
    });

    // 헤더의 「분석 실행」이 끝나면 위자드도 같은 패치노트로 갱신된다.
    window.addEventListener('app:result', (event) => {
      if (!W.data1) return;
      const source = (event && event.detail && event.detail.source) || '';
      // 붙여넣은 본문으로 분석한 경우: 서버의 최근 분석 결과를 그대로 위자드에 옮긴다.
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
    // app.js 가 패치노트 목록을 채울 시간을 조금 준다(선택값을 존중하려고).
    setTimeout(() => loadStep1({}), 600);
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
