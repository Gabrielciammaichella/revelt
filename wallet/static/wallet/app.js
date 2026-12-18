let state = { user: null, hide: false, offers: [], rewards: [], selectedOffer: null, referralCode: new URLSearchParams(window.location.search).get('ref') || '', deposit: null, depositPollTimer: null };

const money = n => '$ ' + Number(n || 0).toLocaleString('es-AR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const $ = id => document.getElementById(id);
const csrf = () => document.cookie.split('; ').find(c => c.startsWith('csrftoken='))?.split('=')[1] || '';

function toast(msg, kind) {
  const t = $('toast');
  t.textContent = msg;
  t.className = 'on ' + (kind || '');
  clearTimeout(t._t);
  t._t = setTimeout(() => (t.className = ''), 2800);
}

async function api(path, { method = 'GET', json = null, form = null } = {}) {
  const opts = { method, credentials: 'same-origin', headers: { 'X-CSRFToken': csrf() } };
  if (json) {
    opts.headers['Content-Type'] = 'application/json';
    opts.body = JSON.stringify(json);
  }
  if (form) opts.body = form;
  const r = await fetch('/api/' + path, opts);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || 'Ocurrió un error');
  return data;
}

function go(id) {
  clearTimeout(state.depositPollTimer);
  document.querySelectorAll('.screen').forEach(s => s.classList.remove('on'));
  $(id).classList.add('on');
  const tabScreen = ['s-team', 's-security', 's-missions'].includes(id) ? 's-profile' : ['s-offer-detail', 's-redemptions'].includes(id) ? 's-home' : id === 's-deposit-status' ? 's-deposit' : id;
  document.querySelectorAll('.tab').forEach(t => t.classList.toggle('on', t.dataset.s === tabScreen));
  window.scrollTo(0, 0);
  if (id === 's-home') renderHome();
  if (id === 's-deposit') renderDeposits();
  if (id === 's-deposit-status') renderDepositStatus();
  if (id === 's-withdraw') renderWithdraws();
  if (id === 's-activity') renderActivity();
  if (id === 's-profile') renderProfile();
  if (id === 's-team') renderTeam();
  if (id === 's-redemptions') renderRedemptions();
  if (id === 's-offer-detail') renderOfferDetail();
}

function authSwitch(v) {
  $('auth-login').style.display = v === 'login' ? 'block' : 'none';
  $('auth-reg').style.display = v === 'reg' ? 'block' : 'none';
  $('auth-brand').style.display = v === 'reg' ? 'none' : 'block';
  $('register-title').style.display = v === 'reg' ? 'block' : 'none';
  if (v === 'reg' && !$('r-referral').value) $('r-referral').value = state.referralCode;
}

async function doLogin() {
  try {
    state.user = await api('login', { method: 'POST', json: { email: $('l-email').value, password: $('l-pass').value } });
    enter();
  } catch (e) {
    toast(e.message, 'bad');
  }
}

async function doRegister() {
  try {
    state.user = await api('register', { method: 'POST', json: {
      first_name: $('r-first-name').value,
      last_name: $('r-last-name').value,
      username: $('r-username').value,
      email: $('r-email').value,
      phone: $('r-phone').value,
      password: $('r-pass').value,
      referral_code: $('r-referral').value
    } });
    enter();
    toast('¡Bienvenido! Recibiste 1.000 RVPOINTS.', 'ok');
  } catch (e) {
    toast(e.message, 'bad');
  }
}

async function doLogout() {
  try { await api('logout', { method: 'POST' }); } catch (e) {}
  state.user = null;
  $('tabbar').style.display = 'none';
  document.querySelectorAll('.screen').forEach(s => s.classList.remove('on'));
  $('s-auth').classList.add('on');
  authSwitch('login');
}

function enter() {
  $('tabbar').style.display = 'flex';
  $('hello-name').textContent = state.user.full_name.split(' ')[0];
  go('s-home');
  if (!showReferralPromo()) showDailyNews();
}

/* ---------- Cartel del 10% por referidos ---------- */

let referralPromoKey = '';

function referralDayKey() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

function showReferralPromo() {
  if (!state.user) return false;
  referralPromoKey = `revelt-refpromo-${state.user.id}-${referralDayKey()}`;
  try { if (localStorage.getItem(referralPromoKey) === '1') return false; } catch (e) {}
  const earned = Number(state.user.referral_commission_total || 0);
  const box = $('referral-earned');
  if (box) {
    box.hidden = !(earned > 0);
    if (earned > 0) box.textContent = `Ya cobraste ${money(earned)} por tus referidos.`;
  }
  $('referral-promo').hidden = false;
  return true;
}

function dismissReferralPromo() {
  $('referral-promo').hidden = true;
  try { localStorage.setItem(referralPromoKey, '1'); } catch (e) {}
  showDailyNews();
}

function openReferralPromo() {
  if (!state.user) return;
  referralPromoKey = `revelt-refpromo-${state.user.id}-${referralDayKey()}`;
  try { localStorage.removeItem(referralPromoKey); } catch (e) {}
  showReferralPromo();
}

async function shareReferralPromo() {
  await shareReferral();
  dismissReferralPromo();
}

/* ---------- Novedades diarias ---------- */

const dailyNews = [
  {kind:'hot', kicker:'NOVEDADES · LÍNEA HOT', title:'Descubrí la Línea Hot', copy:'Conocé los comercios de esta sección y revisá sus condiciones antes de elegir.', image:'/static/wallet/comercio-hot-01.jpg', cta:'Ver Línea Hot', destination:'hot'},
  {kind:'points', kicker:'RECOMPENSAS · RVPOINTS', title:'Invitá amigos y canjeá premios', copy:'Al registrarse y realizar su primera compra, cada amigo te suma 3.000 RVPOINTS. Canjeá 500.000 por $800.000 o llegá a 950.000 para solicitar el iPhone 17 Pro Max.', image:'/static/wallet/rewards/iphone-17-pro-max.webp', cta:'Ver premios RVPOINTS', destination:'points'},
];
let dailyNewsIndex = 0;
let dailyNewsStorageKey = '';

function showDailyNews() {
  if (!state.user) return;
  if (showNewPackagesNews()) return;
  const date = new Date();
  const dayKey = `${date.getFullYear()}-${String(date.getMonth()+1).padStart(2,'0')}-${String(date.getDate()).padStart(2,'0')}`;
  dailyNewsStorageKey = `revelt-news-${state.user.id}-${dayKey}`;
  try { dailyNewsIndex = Math.min(2, Math.max(0, Number(localStorage.getItem(dailyNewsStorageKey) || 0))); }
  catch (e) { dailyNewsIndex = 0; }
  if (dailyNewsIndex >= dailyNews.length) return;
  paintDailyNews();
  $('daily-news').hidden = false;
}

let newPackagesNewsKey = '';

function showNewPackagesNews() {
  if (!state.user) return false;
  newPackagesNewsKey = `revelt-new-packages-${state.user.id}-v1`;
  try { if (localStorage.getItem(newPackagesNewsKey) === '1') return false; } catch (e) {}
  const card = $('daily-news-card');
  const art = $('daily-news-art');
  card.dataset.newsType = 'packages';
  art.className = 'news-art news-art-packages';
  art.innerHTML = `<img src="/static/wallet/paquete-ciclo-diario-01.jpg" alt="Paquetes nuevos de ciclo diario" loading="eager"><span class="news-packages-tag">NUEVOS PAQUETES</span>`;
  $('daily-news-kicker').textContent = 'NOVEDADES · CICLO DIARIO';
  $('daily-news-title').textContent = 'Llegaron nuevos paquetes';
  $('daily-news-copy').textContent = 'Conocé los cuatro paquetes nuevos, sus ingresos y ganancias diarias. Todos tienen un ciclo de 30 días.';
  $('daily-news-cta').textContent = 'Ver nuevos paquetes';
  $('daily-news-cta').onclick = () => openNewsDestination('packages');
  $('daily-news-dots').hidden = true;
  $('daily-news').hidden = false;
  return true;
}

function paintDailyNews() {
  const card = $('daily-news-card');
  delete card.dataset.newsType;
  $('daily-news-dots').hidden = false;
  const item = dailyNews[dailyNewsIndex];
  if (!item) return;
  const art = $('daily-news-art');
  art.className = `news-art news-art-${item.kind}`;
  art.innerHTML = `<img src="${item.image}" alt="" loading="eager">${item.kind === 'points' ? '<div class="news-reward-stamp"><b>950.000</b><span>RVPOINTS</span><small>iPhone 17 Pro Max<br>$800.000 desde 500.000</small></div>' : '<span class="news-hot-tag">🔥 LÍNEA HOT</span>'}`;
  $('daily-news-kicker').textContent = item.kicker;
  $('daily-news-title').textContent = item.title;
  $('daily-news-copy').textContent = item.copy;
  $('daily-news-cta').textContent = item.cta;
  $('daily-news-cta').onclick = () => openNewsDestination(item.destination);
  $('daily-news-dots').innerHTML = dailyNews.map((_, i) => `<i class="${i === dailyNewsIndex ? 'on' : ''}"></i>`).join('');
  $('daily-news-dots').setAttribute('aria-label', `Novedad ${dailyNewsIndex + 1} de ${dailyNews.length}`);
}

function dismissDailyNews() {
  if ($('daily-news-card').dataset.newsType === 'packages') {
    $('daily-news').hidden = true;
    try { localStorage.setItem(newPackagesNewsKey, '1'); } catch (e) {}
    return;
  }
  dailyNewsIndex += 1;
  try { localStorage.setItem(dailyNewsStorageKey, String(dailyNewsIndex)); } catch (e) {}
  if (dailyNewsIndex < dailyNews.length) paintDailyNews();
  else $('daily-news').hidden = true;
}

function openNewsDestination(destination) {
  if (destination === 'packages') {
    try { localStorage.setItem(newPackagesNewsKey, '1'); } catch (e) {}
  } else {
    try { localStorage.setItem(dailyNewsStorageKey, String(dailyNews.length)); } catch (e) {}
  }
  $('daily-news').hidden = true;
  if (destination === 'points') return go('s-redemptions');
  go('s-home');
  let attempts = 0;
  const targetGroup = destination === 'packages' ? 'packages' : 'hot';
  const revealHot = () => {
    const section = document.querySelector(`.offer-group-${targetGroup}`);
    if (section) section.scrollIntoView({behavior:'smooth', block:'start'});
    else if (attempts++ < 12) setTimeout(revealHot, 250);
  };
  setTimeout(revealHot, 150);
}

document.addEventListener('keydown', event => {
  if (event.key !== 'Escape') return;
  if (!$('referral-promo').hidden) return dismissReferralPromo();
  if (!$('daily-news').hidden) dismissDailyNews();
});

function toggleBal() {
  state.hide = !state.hide;
  $('eye').textContent = state.hide ? '🙈' : '👁';
  renderHome();
}

const LABEL = { pendiente: 'Pendiente de pago', procesando: 'Pago informado', aprobado: 'Aprobado', rechazado: 'Rechazado' };
const CLS = { pendiente: 'p', aprobado: 'a', rechazado: 'r' };

function row(m) {
  if (m.kind === 'referral_commission') {
    return `<div class="item"><div class="between"><div><div class="t">Comisión por referido · 10%</div><div class="s">${escapeHtml(m.offer_name)} · ${new Date(m.created_at).toLocaleString('es-AR')}</div></div><div class="m" style="color:var(--acc)">+ ${money(m.amount)}</div></div></div>`;
  }
  if (['offer_buy', 'offer_maturity', 'offer_daily_credit'].includes(m.kind)) {
    const maturity = m.kind === 'offer_maturity';
    const dailyCredit = m.kind === 'offer_daily_credit';
    const title = dailyCredit ? 'Ganancia diaria' : maturity ? 'Cierre de ciclo' : 'Compra';
    const subtitle = dailyCredit ? `Día ${m.day_number} del ciclo` : maturity ? (m.daily ? 'Ingreso + ganancia del último día' : 'Ingreso + ganancia acreditados') : `Ingreso invertido · ${m.status === 'activa' ? 'ciclo en curso' : 'ciclo finalizado'}`;
    const positive = dailyCredit || maturity;
    return `<div class="item"><div class="between"><div><div class="t">${title} · ${escapeHtml(m.offer_name)}</div><div class="s">${subtitle} · ${new Date(m.created_at).toLocaleString('es-AR')}</div></div><div class="m">${positive ? '+' : '−'} ${money(m.amount)}</div></div></div>`;
  }
  const dep = m.kind === 'dep';
  return `<div class="item"><div class="between">
    <div><div class="t">${dep ? 'Ingreso' : 'Retiro de dinero'}</div><div class="s">${new Date(m.created_at).toLocaleString('es-AR')}</div></div>
    <div class="m">${dep ? '+' : '−'} ${money(m.amount)}</div></div>
    <div style="margin-top:8px"><span class="badge ${CLS[m.status]}">${LABEL[m.status]}</span></div></div>`;
}

function renderHome() {
  if (!state.user) return;
  $('balance').textContent = state.hide ? '••••••' : money(state.user.balance);
  $('rvpoints-home-balance').textContent = `${rvpointNum(state.user.rvpoints)} RVPOINTS`;
  renderOffers();
  api('movements').then(d => {
    const rows = d.items.slice(0, 3);
    $('home-moves').innerHTML = rows.length ? rows.map(row).join('') : '<div class="empty">Sin movimientos</div>';
  });
}

function renderOffers() {
  api('offers').then(data => {
    state.offers = data.items;
    state.user.balance = data.balance;
    $('balance').textContent = state.hide ? '••••••' : money(data.balance);
    renderOfferSections(data.items);
    $('my-offers-list').innerHTML = data.purchases.length ? data.purchases.map(p => {
      const active = p.state === 'activa';
      const due = new Date(p.matures_at).toLocaleString('es-AR');
      const isDaily = p.daily_gain != null;
      const paidGain = isDaily ? Number(p.daily_gain) * Number(p.daily_credits_count) : 0;
      const detail = isDaily
        ? `Acreditado ${money(paidGain)} de ${money(p.gain)} · ${p.daily_credits_count}/${p.cycle_days} días`
        : `Ingreso ${money(p.investment)} · Ganancia ${money(p.gain)} · Al cierre ${money(p.amount_at_maturity)}`;
      return `<div class="item"><div class="between"><div><div class="t">${escapeHtml(p.name)}</div><div class="s">${detail}${active ? `<br>Finaliza: ${due}` : ''}</div></div><span class="badge ${active ? 'p' : 'a'}">${active ? 'En ciclo' : 'Completada'}</span></div></div>`;
    }).join('') : '<div class="empty">Todavía no compraste ofertas.</div>';
  }).catch(e => toast(e.message, 'bad'));
}

function renderOfferSections(offers) {
  const groups = [
    { key: 'packages', title: 'Nuevos paquetes de ciclo diario', intro: 'Cuatro paquetes nuevos con pagos diarios y ciclos de 30 días.' },
    { key: 'proyecto', title: 'Proyectos aeronáuticos', intro: 'Revelt describe su actividad como tradeo de boletos de avión y participación en el sector aeronáutico.' },
    { key: 'basic', title: 'Básicos', intro: 'Cada comercio indica el plazo y cuándo se acreditan sus ganancias.' },
    { key: 'daily', title: 'Ganancias por ciclo diario', intro: 'La ganancia se acredita cada día. El último día también se devuelve el ingreso inicial.' },
    { key: 'hot', title: '🔥 Línea Hot', intro: 'Ganancia diaria durante el ciclo y devolución del ingreso al cierre.', badge: 'badge-hot.jpg', badgeAlt: 'Línea Hot' },
    { key: 'superhot', title: '🔥 Línea Súper Hot', intro: 'Ganancia diaria durante el ciclo y devolución del ingreso al cierre.', badge: 'badge-superhot.jpg', badgeAlt: 'Línea Súper Hot' },
  ];
  $('offers-count').textContent = `${offers.length} ofertas`;
  $('offers-list').innerHTML = groups.map(group => {
    const items = offers.filter(offer => offer.category === group.key);
    const cardTheme = { packages: 'offer-card-daily', daily: 'offer-card-daily', hot: 'offer-card-hot', superhot: 'offer-card-superhot' }[group.key] || '';
    const cards = items.map((offer, index) => {
      const amountAtMaturity = Number(offer.investment) + Number(offer.gain);
      const daily = offer.daily_gain != null;
      const art = `<div class="commerce-art"><img src="${offer.image}" alt="${escapeHtml(offer.name)}" loading="lazy"><span class="commerce-index">${String(index + 1).padStart(2, '0')}</span></div>`;
      if (group.key === 'proyecto') {
        return `<article class="commerce-card offer-card offer-preview-card">
        ${art}
        <div class="commerce-caption"><i class="commerce-accent" aria-hidden="true"></i><span>${escapeHtml(offer.name)}</span></div>
        <div class="offer-metrics"><div><small>Aporte de referencia</small><b>${money(offer.investment)}</b></div><div><small>Ciclo de referencia</small><b>${offer.cycle_days} días</b></div></div>
        <p class="offer-preview-disclaimer">Proyecto relacionado con operaciones de compraventa de boletos aéreos.</p>
        <div class="offer-preview-estimate"><span>Ganancia diaria</span><b>+ ${money(offer.daily_gain)}</b></div>
        <div class="offer-preview-estimate"><span>Total al cierre</span><b>${money(amountAtMaturity)}</b></div>
        <button class="btn btn-sm offer-open" type="button" onclick="openOffer('${offer.code}')">Ver proyecto</button>
      </article>`;
      }
      return `<article class="commerce-card offer-card${cardTheme ? ` ${cardTheme}` : ''}">
        ${art}
        <div class="commerce-caption"><i class="commerce-accent" aria-hidden="true"></i><span>${escapeHtml(offer.name)}</span></div>
        <div class="offer-metrics"><div><small>Ingreso</small><b>${money(offer.investment)}</b></div><div><small>Ciclo</small><b>${offer.cycle_days} días</b></div></div>
        ${daily ? `<div class="offer-daily-rate"><span>Ganancia diaria</span><b>+ ${money(offer.daily_gain)}</b></div><div class="offer-gain"><span>Ganancia total · ${offer.cycle_days} días</span><b>+ ${money(offer.gain)}</b></div>` : `<div class="offer-gain"><span>Ganancia fija</span><b>+ ${money(offer.gain)}</b></div>`}
        <div class="offer-total-glow${daily ? ' daily-glow' : ''}"><small>${daily ? 'Total de créditos del ciclo' : 'Total al vencimiento'}</small><b>${money(amountAtMaturity)}</b><span>${daily ? 'Ganancias diarias + ingreso al cierre' : 'Ingreso + ganancia'}</span></div>
        <button class="btn btn-sm offer-open" onclick="openOffer('${offer.code}')">Comprar oferta</button>
      </article>`;
    }).join('');
    return `<section class="offer-group offer-group-${group.key}" aria-labelledby="offers-${group.key}-title">
      <div class="offer-group-heading"><h4 id="offers-${group.key}-title">${group.title}</h4><span>${items.length} ${group.key === 'proyecto' ? 'proyectos' : group.key === 'packages' ? 'paquetes' : 'comercios'}</span></div>
      <p class="offer-group-intro">${group.intro}</p>
     
      ${group.badge ? `<div class="category-promo"><img src="/static/wallet/${group.badge}" alt="${group.badgeAlt}" loading="lazy"></div>` : ''}
      <div class="commerce-grid">${cards || '<div class="empty offers-empty">No hay ofertas en esta sección.</div>'}</div>
    </section>`;
  }).join('');
}

function openOffer(code) {
  state.selectedOffer = state.offers.find(offer => offer.code === code) || null;
  if (!state.selectedOffer) return toast('No se pudo cargar la oferta', 'bad');
  go('s-offer-detail');
}

function renderOfferDetail() {
  const offer = state.selectedOffer;
  if (!offer) return go('s-home');
  const maturityAmount = Number(offer.investment) + Number(offer.gain);
  const daily = offer.daily_gain != null;
  const cardTheme = { proyecto: 'offer-detail-proyecto', packages: 'offer-detail-daily', daily: 'offer-detail-daily', hot: 'offer-detail-hot', superhot: 'offer-detail-superhot' }[offer.category] || '';
  $('offer-detail').innerHTML = `<article class="offer-detail-card">
    <img class="offer-detail-image" src="${offer.image}" alt="${escapeHtml(offer.name)}">
    <div class="offer-detail-body ${cardTheme}">
      <span class="team-kicker">OFERTA DE COMERCIO</span>
      <h1>${escapeHtml(offer.name)}</h1>
      <p class="mut">${daily ? `La ganancia fija de ${money(offer.daily_gain)} se acredita cada día durante ${offer.cycle_days} días. El último día se acredita también el ingreso inicial.` : `Invertí en esta oferta durante ${offer.cycle_days} días. Al finalizar, se acreditan juntos el ingreso inicial y la ganancia fija.`}</p>
      <div class="offer-detail-line"><span>Ingreso de la oferta</span><b>${money(offer.investment)}</b></div>
      <div class="offer-detail-line"><span>Duración del ciclo</span><b>${offer.cycle_days} días</b></div>
      ${daily ? `<div class="offer-detail-line gain"><span>Ganancia diaria</span><b>+ ${money(offer.daily_gain)}</b></div><div class="offer-detail-line gain"><span>Ganancia total del ciclo</span><b>+ ${money(offer.gain)}</b></div>` : `<div class="offer-detail-line gain"><span>Ganancia fija al cierre</span><b>+ ${money(offer.gain)}</b></div>`}
      <div class="offer-maturity-total${daily ? ' daily-glow' : ''}"><span>${daily ? 'Total acreditado durante el ciclo' : 'Se acreditará al finalizar'}</span><b>${money(maturityAmount)}</b><small>${daily ? 'Ganancias diarias + ingreso inicial' : 'Ingreso invertido + ganancia'}</small></div>
      <div class="note" style="margin:14px 0">Saldo disponible: <b>${money(state.user.balance)}</b>. La compra descuenta ${money(offer.investment)} ahora.</div>
      <button class="btn" onclick="buyOffer()">Comprar oferta</button>
    </div>
  </article>`;
}

async function buyOffer() {
  const offer = state.selectedOffer;
  if (!offer) return;
  try {
    const result = await api(`offers/${encodeURIComponent(offer.code)}/buy`, { method: 'POST', json: {} });
    state.user.balance = result.balance;
    let msg = offer.daily_gain != null
      ? `Oferta comprada. Ganancia diaria: ${money(offer.daily_gain)}. Total del ciclo: ${money(result.amount_at_maturity)}.`
      : `Oferta comprada. Al finalizar se acreditará ${money(result.amount_at_maturity)}.`;
    if (result.referral_commission_awarded) msg += ` Tu referente cobró ${money(result.referral_commission_awarded)}.`;
    toast(msg, 'ok');
    go('s-home');
    renderActivity();
  } catch (e) {
    toast(e.message, 'bad');
  }
}

function renderActivity() {
  api('movements').then(d => {
    $('a-list').innerHTML = d.items.length ? d.items.map(row).join('') : '<div class="empty">Sin movimientos</div>';
  });
}

function renderDeposits() {
  api('deposits').then(d => {
    $('d-list').innerHTML = d.items.length
      ? d.items.map(x => `<button class="item deposit-history-item" onclick="viewDeposit(${Number(x.id)})"><span class="between">
          <span><span class="t">${money(x.amount)}</span><span class="s">${escapeHtml(x.reference)} · ${new Date(x.created_at).toLocaleString('es-AR')}</span></span>
          <span class="badge ${CLS[x.status] || 'p'}">${LABEL[x.status] || escapeHtml(x.status)}</span></span>${x.status === 'rechazado' && x.rejection_reason ? `<span class="deposit-rejection-inline">Motivo: ${escapeHtml(x.rejection_reason)}</span>` : ''}</button>`).join('')
      : '<div class="empty">Sin depósitos</div>';
    if (state.deposit) {
      const refreshed = d.items.find(x => x.id === state.deposit.id);
      if (refreshed) {
        state.deposit = refreshed;
        if (refreshed.status !== 'pendiente') {
          $('d-ticket-panel').style.display = 'none';
          $('d-create-panel').style.display = 'block';
        }
      }
    }
  });
}

async function viewDeposit(id) {
  try {
    const data = await api('deposits');
    state.deposit = data.items.find(x => x.id === id);
    if (!state.deposit) return toast('No encontramos esa solicitud', 'bad');
    if (state.deposit.status === 'procesando' || state.deposit.status === 'aprobado' || state.deposit.status === 'rechazado') go('s-deposit-status');
    else { showDepositTicket(state.deposit); window.scrollTo(0, 0); }
  } catch (e) { toast(e.message, 'bad'); }
}

function showDepositTicket(deposit) {
  state.deposit = deposit;
  $('d-create-panel').style.display = 'none';
  $('d-ticket-panel').style.display = 'block';
  $('d-ticket-ref').textContent = `Referencia ${deposit.reference}`;
  $('d-ticket-ref-copy').textContent = deposit.reference;
  $('d-ticket-amount').textContent = money(deposit.amount);
  const issueText = `Hola, quiero informar un problema con mi pago de la recarga ${deposit.reference} por ${money(deposit.amount)}.`;
  $('d-cbu-link').href = `https://wa.me/12722271359?text=${encodeURIComponent(issueText)}`;
}

function resetDepositForm() {
  state.deposit = null;
  $('d-amount').value = '';
  $('d-ticket-panel').style.display = 'none';
  $('d-create-panel').style.display = 'block';
}

async function createDepositTicket() {
  const fd = new FormData();
  fd.append('amount', $('d-amount').value);
  try {
    const data = await api('deposits/create', { method: 'POST', form: fd });
    data.created_at = new Date().toISOString();
    data.receipt = '';
    data.rejection_reason = '';
    showDepositTicket(data);
    $('d-amount').value = '';
    renderDeposits();
    toast('Solicitud creada. Transferí y luego informá el pago.', 'ok');
  } catch (e) { toast(e.message, 'bad'); }
}

async function copyDepositReference() {
  try { await navigator.clipboard.writeText(state.deposit.reference); toast('Referencia copiada', 'ok'); }
  catch (e) { toast('No se pudo copiar la referencia', 'bad'); }
}

async function copyDepositValue(id, label) {
  const value = $(id)?.dataset.copy || '';
  if (!value) return toast(`${label} no configurado`, 'bad');
  try { await navigator.clipboard.writeText(value); toast(`${label} copiado`, 'ok'); }
  catch (e) { toast(`No se pudo copiar el ${label.toLowerCase()}`, 'bad'); }
}

function renderDepositStatus() {
  if (!state.deposit) return go('s-deposit');
  const d = state.deposit;
  const approved = d.status === 'aprobado';
  const rejected = d.status === 'rechazado';
  $('d-status-logos').style.display = approved || rejected ? 'none' : 'flex';
  $('d-spinner').style.display = approved || rejected ? 'none' : 'block';
  $('d-status-title').textContent = approved ? '¡Recarga acreditada!' : rejected ? 'No pudimos aprobar la recarga' : 'Estamos procesando tu pago';
  $('d-status-copy').textContent = approved ? 'El pago fue verificado y el importe ya está acreditado en tu saldo.' : rejected ? 'La solicitud fue rechazada. Revisá el motivo y, si necesitás ayuda, contactanos.' : 'Esto puede demorar algunos minutos. Te avisaremos en esta pantalla cuando termine la verificación.';
  $('d-status-ref').textContent = `Referencia ${d.reference}`;
  $('d-status-amount').textContent = money(d.amount);
  $('d-rejection').style.display = rejected ? 'block' : 'none';
  $('d-rejection').innerHTML = rejected ? `<b>Motivo del rechazo</b><br>${escapeHtml(d.rejection_reason || 'Contactanos para más información.')}` : '';
  const steps = ['Solicitud creada', 'Pago informado', rejected ? 'Solicitud rechazada' : 'Revisión de la cuenta bancaria', 'Saldo acreditado'];
  const doneCount = approved ? 4 : rejected ? 2 : 2;
  $('d-timeline').innerHTML = steps.map((step, i) => `<li class="${i < doneCount ? 'done' : ''} ${rejected && i === 2 ? 'failed' : ''} ${!approved && !rejected && i === 2 ? 'current' : ''}"><span class="timeline-dot">${i < doneCount ? '✓' : i === 2 && rejected ? '!' : i + 1}</span><span>${escapeHtml(step)}${i === 2 && !approved && !rejected ? '<small>Estamos verificando la transferencia</small>' : ''}</span></li>`).join('');
  if (d.status === 'procesando') state.depositPollTimer = setTimeout(pollDepositStatus, 7000);
}

async function pollDepositStatus() {
  if (!$('s-deposit-status').classList.contains('on') || !state.deposit) return;
  try {
    const data = await api('deposits');
    const updated = data.items.find(x => x.id === state.deposit.id);
    if (updated) {
      const changed = state.deposit.status !== updated.status || state.deposit.rejection_reason !== updated.rejection_reason;
      state.deposit = updated;
      if (changed) renderDepositStatus();
      else state.depositPollTimer = setTimeout(pollDepositStatus, 7000);
    }
  } catch (e) { state.depositPollTimer = setTimeout(pollDepositStatus, 10000); }
}

function renderWithdraws() {
  api('withdrawals').then(d => {
    $('w-list').innerHTML = d.items.length
      ? d.items.map(x => `<div class="item"><div class="between">
          <div><div class="t">${money(x.amount)}</div>
          <div class="s">${x.dest_type} · ${x.holder}<br>comisión ${money(x.fee)}</div></div>
          <span class="badge ${CLS[x.status]}">${LABEL[x.status]}</span></div></div>`).join('')
      : '<div class="empty">Sin retiros</div>';
  });
  const open = state.user.withdrawals_open;
  $('w-status').className = open ? 'note' : 'note warn';
  $('w-status').innerHTML = open
    ? '<b>Retiros habilitados</b><br>Estás dentro del horario de lunes a viernes (10:00 a 20:00 hs).'
    : '<b>Fuera de horario</b><br>Los retiros se habilitan de lunes a viernes, de 10:00 a 20:00 hs. El pedido queda registrado para el próximo horario hábil.';
}

function renderProfile() {
  api('me').then(user => {
    state.user = user;
    $('p-name').textContent = user.full_name;
    $('p-email').textContent = user.email;
    $('p-id').textContent = `ID: ${user.id}`;
    $('p-level').textContent = `Nivel VIP ${user.referral_level}`;
    $('p-bal').textContent = money(user.balance);
    $('p-earnings').textContent = user.earnings_balance == null ? 'Sin registros' : money(user.earnings_balance);
    $('p-fee-today').textContent = money(user.commission_paid_today);
    $('p-fee-total').textContent = money(user.commission_paid_total);
    $('p-benefits').textContent = user.benefits_today == null ? '—' : money(user.benefits_today);
    $('p-income-total').textContent = money(user.approved_income_total);
    $('team-count').textContent = user.referral_count;
    $('team-level').textContent = `Nivel VIP ${user.referral_level}`;
    $('team-code').textContent = user.referral_code;
    const image = $('p-avatar');
    image.hidden = !user.avatar_url;
    image.src = user.avatar_url || '';
    $('p-avatar-fallback').hidden = !!user.avatar_url;
    $('p-avatar-fallback').textContent = (user.full_name || 'R').trim().charAt(0).toUpperCase();
    $('home-avatar').hidden = !user.avatar_url;
    $('home-avatar').src = user.avatar_url || '';
    $('home-avatar-fallback').hidden = !!user.avatar_url;
  }).catch(e => toast(e.message, 'bad'));
}

function renderTeam() {
  api('referrals').then(data => {
    $('team-count').textContent = data.count;
    $('team-qualified-caption').textContent = `${data.count} con primera compra · ${data.registered_count} registrados`;
    $('team-level').textContent = `Nivel VIP ${data.level}`;
    $('team-code').textContent = state.user.referral_code;
    $('team-list').innerHTML = data.items.length ? data.items.map(x => {
      const cobrado = Number(x.commission_generated || 0);
      const estado = x.qualified ? 'Calificado · +3.000 RVPOINTS' : 'Pendiente · requiere su primera compra';
      return `<div class="item"><div class="between"><div><div class="t">${escapeHtml(x.full_name)}</div><div class="s">${escapeHtml(x.email)} · ${new Date(x.created_at).toLocaleDateString('es-AR')}<br>${estado}${cobrado > 0 ? `<br>Comisión generada: ${money(cobrado)}` : ''}</div></div><span class="badge ${x.qualified ? 'a' : 'p'}">${x.qualified ? 'Calificado' : 'Pendiente'}</span></div></div>`;
    }).join('') : '<div class="empty">Todavía no hay registros por tu enlace.</div>';
  }).catch(e => toast(e.message, 'bad'));
}

const rvpointNum = n => Number(n || 0).toLocaleString('es-AR');
const redemptionStatus = status => ({pendiente:'En revisión',aprobado:'Aprobado',rechazado:'Rechazado · puntos reintegrados'}[status] || status);

async function renderRedemptions() {
  try {
    const data = await api('point-redemptions');
    state.user.rvpoints = data.rvpoints;
    $('rvpoints-home-balance').textContent = `${rvpointNum(data.rvpoints)} RVPOINTS`;
    $('rvpoints-page-balance').textContent = `${rvpointNum(data.rvpoints)} RVPOINTS`;
    state.rewards = data.rewards;
    const catalog = $('rvpoints-catalog');
    catalog.innerHTML = data.rewards.map(reward => {
      const eligible = Number(data.rvpoints) >= Number(reward.points);
      const featured = reward.featured ? ' rv-product-featured' : '';
      const kind = reward.kind === 'digital' ? 'DIGITAL' : 'FÍSICO';
      return `<article class="rv-product-card${featured}"><div class="rv-product-art"><img src="/static/wallet/rewards/${encodeURIComponent(reward.image)}" alt="${escapeHtml(reward.name)}" loading="lazy"></div><div class="rv-product-copy"><span>${kind}${reward.featured ? ' · PREMIO PRINCIPAL' : ''}</span><b${reward.featured ? ' class="rv-featured-phone-title"' : ''}>${escapeHtml(reward.name)}</b>${reward.description ? `<small>${escapeHtml(reward.description)}</small>` : ''}<strong>${rvpointNum(reward.points)} <small>RVPOINTS</small></strong><button class="btn btn-sm" ${eligible ? '' : 'disabled'} title="${eligible ? 'Solicitar canje' : `Necesitás ${rvpointNum(reward.points)} RVPOINTS`}" onclick="requestPointRedemption('${escapeHtml(reward.code)}')">Canjear</button></div></article>`;
    }).join('');
    document.querySelectorAll('#s-redemptions .rv-reward-cash [data-reward-code]').forEach(button => {
      const eligible = Number(data.rvpoints) >= Number(data.cash_option.points);
      button.disabled = !eligible;
      button.title = eligible ? 'Solicitar canje' : `Necesitás ${rvpointNum(data.cash_option.points)} RVPOINTS`;
    });
    $('rvpoints-redemption-list').innerHTML = data.items.length ? data.items.map(item => `<div class="item"><div class="between"><div><div class="t">${escapeHtml(item.reward_name || item.reward_code || 'Canje de RVPOINTS')}</div><div class="s">${rvpointNum(item.points)} RVPOINTS · ${new Date(item.created_at).toLocaleString('es-AR')}</div></div><span class="badge ${CLS[item.status] || 'p'}">${escapeHtml(redemptionStatus(item.status))}</span></div></div>`).join('') : '<div class="empty">Todavía no tenés solicitudes de canje.</div>';
  } catch (e) { toast(e.message, 'bad'); }
}

async function requestPointRedemption(rewardCode) {
  const reward = rewardCode === 'cash-800000' ? {name:'$800.000 al saldo real', points:500000} : stateRedemptionReward(rewardCode);
  if (!reward) return toast('No se encontró ese premio', 'bad');
  if (!window.confirm(`Vas a solicitar ${reward.name} por ${rvpointNum(reward.points)} RVPOINTS. Si se rechaza, se te reintegran los puntos. ¿Continuar?`)) return;
  const buttons = [...document.querySelectorAll('#s-redemptions .rv-reward-card .btn, #s-redemptions .rv-product-card .btn')];
  buttons.forEach(button => button.disabled = true);
  try {
    const result = await api('point-redemptions/request', {method:'POST', json:{reward_code:rewardCode}});
    state.user.rvpoints = result.rvpoints;
    toast(rewardCode === 'cash-800000' ? 'Solicitud registrada; los $800.000 se acreditan al aprobarla.' : 'Solicitud registrada; se coordinará la entrega o activación al aprobarla.', 'ok');
    await renderRedemptions();
    renderHome();
  } catch (e) {
    toast(e.message, 'bad');
    buttons.forEach(button => button.disabled = false);
  }
}

function stateRedemptionReward(code) {
  return state.rewards.find(reward => reward.code === code) || null;
}

function escapeHtml(value) {
  return String(value || '').replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
}

async function shareReferral() {
  if (!state.user?.referral_link) return toast('No se pudo cargar tu enlace', 'bad');
  try {
    if (navigator.share) await navigator.share({ title: 'Revelt Sucursal', text: 'Sumate a Revelt con mi enlace', url: state.user.referral_link });
    else { await navigator.clipboard.writeText(state.user.referral_link); toast('Enlace copiado', 'ok'); }
  } catch (e) {
    if (e.name !== 'AbortError') toast('No se pudo compartir el enlace', 'bad');
  }
}

async function uploadAvatar(input) {
  const file = input.files?.[0];
  if (!file) return;
  const form = new FormData();
  form.append('avatar', file);
  try {
    state.user = await api('profile/avatar', { method: 'POST', form });
    renderProfile();
    toast('Foto de perfil actualizada', 'ok');
  } catch (e) {
    input.value = '';
    toast(e.message, 'bad');
  }
}

async function changePassword() {
  const current = $('pw-current').value;
  const password = $('pw-new').value;
  const confirm = $('pw-confirm').value;
  if (password !== confirm) return toast('Las nuevas contraseñas no coinciden', 'bad');
  try {
    await api('profile/password', { method: 'POST', json: { current_password: current, new_password: password } });
    $('pw-current').value = $('pw-new').value = $('pw-confirm').value = '';
    toast('Contraseña actualizada', 'ok');
    go('s-profile');
  } catch (e) { toast(e.message, 'bad'); }
}

async function sendDeposit() {
  if (!state.deposit?.id) return toast('Primero creá una solicitud de recarga', 'bad');
  try {
    const data = await api(`deposits/${state.deposit.id}/inform`, { method: 'POST' });
    state.deposit.status = data.status;
    toast('Pago informado. Estamos revisando la transferencia.', 'ok');
    renderDeposits();
    go('s-deposit-status');
  } catch (e) {
    toast(e.message, 'bad');
  }
}

function typeChange() {
  const t = $('w-type').value;
  $('w-dest-label').textContent = t;
  $('w-dest').inputMode = t === 'Alias' ? 'text' : 'numeric';
}

function calcFee() {
  const a = Number($('w-amount').value) || 0;
  $('w-fee').textContent = money(a * 0.027);
  $('w-net').textContent = money(Math.max(a - a * 0.027, 0));
}

async function sendWithdraw() {
  try {
    const r = await api('withdrawals/create', {
      method: 'POST',
      json: {
        dest_type: $('w-type').value,
        destination: $('w-dest').value,
        holder: $('w-name').value,
        contact_email: $('w-email').value,
        contact_phone: $('w-phone').value,
        dni: $('w-dni').value,
        amount: $('w-amount').value,
      },
    });
    state.user.balance = r.balance;
    $('w-dest').value = '';
    $('w-name').value = '';
    $('w-email').value = '';
    $('w-phone').value = '';
    $('w-dni').value = '';
    $('w-amount').value = '';
    calcFee();
    toast(r.in_window ? 'Retiro solicitado' : 'Registrado. Se procesa en el próximo horario hábil', 'ok');
    renderWithdraws();
    renderHome();
  } catch (e) {
    toast(e.message, 'bad');
  }
}

(async () => {
  try {
    state.user = await api('me');
    enter();
  } catch (e) {}
})();

setInterval(async () => {
  if (!state.user) return;
  try {
    const previous = state.user;
    const updated = await api('me');
    state.user = updated;
    const credited = Number(updated.offer_credits_posted || 0);
    if (credited) {
      const completed = Number(updated.offers_completed || 0);
      toast(completed ? `${completed} oferta(s) completada(s); se acreditó el cierre de ciclo.` : 'Se acreditó la ganancia diaria de una oferta.', 'ok');
    }
    const walletChanged = Number(previous.balance) !== Number(updated.balance) || Number(previous.rvpoints) !== Number(updated.rvpoints);
    if (!credited && !walletChanged) return;
    if ($('s-home').classList.contains('on')) renderHome();
    if ($('s-profile').classList.contains('on')) renderProfile();
    if ($('s-team').classList.contains('on')) renderTeam();
    if ($('s-redemptions').classList.contains('on')) renderRedemptions();
    if ($('s-activity').classList.contains('on')) renderActivity();
    if ($('s-offer-detail').classList.contains('on')) renderOfferDetail();
  } catch (e) {}
}, 60000);
