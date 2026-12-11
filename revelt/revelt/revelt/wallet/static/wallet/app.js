let state = { user: null, file: null, hide: false, offers: [], selectedOffer: null, offerCategory: 'basic', referralCode: new URLSearchParams(window.location.search).get('ref') || '' };

const money = n => '$ ' + Number(n || 0).toLocaleString('es-AR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const $ = id => document.getElementById(id);
const csrf = () => document.cookie.split('; ').find(c => c.startsWith('csrftoken='))?.split('=')[1] || '';

document.addEventListener('click', event => {
  const tab = event.target.closest('.offer-category');
  if (tab) selectOfferCategory(tab.dataset.category);
});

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
  document.querySelectorAll('.screen').forEach(s => s.classList.remove('on'));
  $(id).classList.add('on');
  const tabScreen = ['s-team', 's-security', 's-missions'].includes(id) ? 's-profile' : id === 's-offer-detail' ? 's-home' : id;
  document.querySelectorAll('.tab').forEach(t => t.classList.toggle('on', t.dataset.s === tabScreen));
  window.scrollTo(0, 0);
  if (id === 's-home') renderHome();
  if (id === 's-deposit') renderDeposits();
  if (id === 's-withdraw') renderWithdraws();
  if (id === 's-activity') renderActivity();
  if (id === 's-profile') renderProfile();
  if (id === 's-team') renderTeam();
  if (id === 's-offer-detail') renderOfferDetail();
}

function authSwitch(v) {
  $('auth-login').style.display = v === 'login' ? 'block' : 'none';
  $('auth-reg').style.display = v === 'reg' ? 'block' : 'none';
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
    state.user = await api('register', { method: 'POST', json: { full_name: $('r-name').value, email: $('r-email').value, password: $('r-pass').value, referral_code: state.referralCode } });
    enter();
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
}

function toggleBal() {
  state.hide = !state.hide;
  $('eye').textContent = state.hide ? '🙈' : '👁';
  renderHome();
}

const LABEL = { pendiente: 'Pendiente', aprobado: 'Aprobado', rechazado: 'Rechazado' };
const CLS = { pendiente: 'p', aprobado: 'a', rechazado: 'r' };

function row(m) {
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
    selectOfferCategory(state.offerCategory);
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

function selectOfferCategory(category) {
  state.offerCategory = category;
  document.querySelectorAll('.offer-category').forEach(tab => {
    const selected = tab.dataset.category === category;
    tab.classList.toggle('active', selected);
    tab.setAttribute('aria-selected', selected ? 'true' : 'false');
  });
  const items = state.offers.filter(offer => offer.category === category);
  $('offers-count').textContent = `${items.length} ofertas`;
  for (const key of ['basic', 'daily', 'hot', 'superhot']) {
    const counter = $(`${key}-count`);
    if (counter) counter.textContent = `${state.offers.filter(offer => offer.category === key).length} comercios`;
  }
  const intros = {
    basic: 'La ganancia fija y el ingreso inicial se acreditan juntos al finalizar el ciclo.',
    daily: 'La ganancia fija se acredita cada día. El último día también se devuelve el ingreso inicial.',
    hot: 'Línea Hot: ganancia diaria durante el ciclo y devolución del ingreso al cierre.',
    superhot: 'Línea Súper Hot: ganancia diaria durante el ciclo y devolución del ingreso al cierre.',
  };
  $('offers-intro').textContent = intros[category] || intros.basic;
  const categoryPromo = $('category-promo');
  const promo = category === 'hot' ? ['badge-hot.jpg', 'Línea Hot']
    : category === 'superhot' ? ['badge-superhot.jpg', 'Línea Súper Hot'] : null;
  categoryPromo.hidden = !promo;
  categoryPromo.innerHTML = promo
    ? `<img src="/static/wallet/${promo[0]}" alt="${promo[1]}" loading="lazy">`
    : '';
  $('offers-list').innerHTML = items.length ? items.map((offer, index) => {
      const amountAtMaturity = Number(offer.investment) + Number(offer.gain);
      const daily = offer.daily_gain != null;
      const cardTheme = { daily: 'offer-card-daily', hot: 'offer-card-hot', superhot: 'offer-card-superhot' }[offer.category] || '';
      return `<article class="commerce-card offer-card${cardTheme ? ` ${cardTheme}` : ''}">
      <div class="commerce-art"><img src="${offer.image}" alt="${escapeHtml(offer.name)}" loading="lazy"><span class="commerce-index">${String(index + 1).padStart(2, '0')}</span></div>
      <div class="commerce-caption"><i class="commerce-accent" aria-hidden="true"></i><span>${escapeHtml(offer.name)}</span></div>
      <div class="offer-metrics"><div><small>Ingreso</small><b>${money(offer.investment)}</b></div><div><small>Ciclo</small><b>${offer.cycle_days} días</b></div></div>
      ${daily ? `<div class="offer-daily-rate"><span>Ganancia diaria</span><b>+ ${money(offer.daily_gain)}</b></div><div class="offer-gain"><span>Ganancia total · ${offer.cycle_days} días</span><b>+ ${money(offer.gain)}</b></div>` : `<div class="offer-gain"><span>Ganancia fija</span><b>+ ${money(offer.gain)}</b></div>`}
      <div class="offer-total-glow${daily ? ' daily-glow' : ''}"><small>${daily ? 'Total de créditos del ciclo' : 'Total al vencimiento'}</small><b>${money(amountAtMaturity)}</b><span>${daily ? 'Ganancias diarias + ingreso al cierre' : 'Ingreso + ganancia'}</span></div>
      <button class="btn btn-sm offer-open" onclick="openOffer('${offer.code}')">Comprar oferta</button>
    </article>`;
    }).join('') : '<div class="empty offers-empty">No hay ofertas en esta subsección.</div>';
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
  const cardTheme = { daily: 'offer-detail-daily', hot: 'offer-detail-hot', superhot: 'offer-detail-superhot' }[offer.category] || '';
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
    toast(offer.daily_gain != null
      ? `Oferta comprada. Ganancia diaria: ${money(offer.daily_gain)}. Total del ciclo: ${money(result.amount_at_maturity)}.`
      : `Oferta comprada. Al finalizar se acreditará ${money(result.amount_at_maturity)}.`, 'ok');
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
      ? d.items.map(x => `<div class="item"><div class="between">
          <div><div class="t">${money(x.amount)}</div>
          <div class="s">${new Date(x.created_at).toLocaleString('es-AR')}</div></div>
          <span class="badge ${CLS[x.status]}">${LABEL[x.status]}</span></div></div>`).join('')
      : '<div class="empty">Sin depósitos</div>';
  });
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
    ? '<b>Retiros habilitados</b><br>Estás dentro del horario de lunes (8:00 a 21:00 hs).'
    : '<b>Fuera de horario</b><br>Solo lunes de 8:00 a 21:00 hs. El pedido queda registrado.';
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
    $('team-level').textContent = `Nivel VIP ${data.level}`;
    $('team-code').textContent = state.user.referral_code;
    $('team-list').innerHTML = data.items.length ? data.items.map(x => `<div class="item"><div class="between"><div><div class="t">${escapeHtml(x.full_name)}</div><div class="s">${escapeHtml(x.email)} · ${new Date(x.created_at).toLocaleDateString('es-AR')}</div></div><span class="badge a">Nivel ${x.referral_level}</span></div></div>`).join('') : '<div class="empty">Todavía no hay registros por tu enlace.</div>';
  }).catch(e => toast(e.message, 'bad'));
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

function pickFile(inp) {
  state.file = inp.files[0] || null;
  $('d-filename').textContent = state.file ? state.file.name : 'Sin archivo seleccionado';
}

async function sendDeposit() {
  if (!state.file) return toast('Adjuntá el comprobante', 'bad');
  const fd = new FormData();
  fd.append('amount', $('d-amount').value);
  fd.append('receipt', state.file);
  try {
    await api('deposits/create', { method: 'POST', form: fd });
    $('d-amount').value = '';
    $('d-file').value = '';
    state.file = null;
    $('d-filename').textContent = 'Sin archivo seleccionado';
    toast('Ingreso enviado, queda en revisión', 'ok');
    renderDeposits();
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
        amount: $('w-amount').value,
      },
    });
    state.user.balance = r.balance;
    $('w-dest').value = '';
    $('w-name').value = '';
    $('w-amount').value = '';
    calcFee();
    toast(r.in_window ? 'Retiro solicitado' : 'Registrado. Se procesa el lunes', 'ok');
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
    const updated = await api('me');
    state.user = updated;
    const credited = Number(updated.offer_credits_posted || 0);
    if (!credited) return;
    const completed = Number(updated.offers_completed || 0);
    toast(completed ? `${completed} oferta(s) completada(s); se acreditó el cierre de ciclo.` : 'Se acreditó la ganancia diaria de una oferta.', 'ok');
    if ($('s-home').classList.contains('on')) renderHome();
    if ($('s-profile').classList.contains('on')) renderProfile();
    if ($('s-activity').classList.contains('on')) renderActivity();
    if ($('s-offer-detail').classList.contains('on')) renderOfferDetail();
  } catch (e) {}
}, 60000);
