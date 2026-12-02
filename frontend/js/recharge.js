/**
 * CoinHub — Recharge Page
 *
 * Multi-step flow:
 *   Step 1: User inputs (App User ID, phone, coin qty) + live KES preview
 *   Step 2: Confirmation summary before payment
 *   Step 3: Processing → poll status → success / fail
 */

// ── State ────────────────────────────────────────────────────────────────────
let currentCoin = null;   // CoinType object from API
let currentRef  = null;   // CoinHub order reference after POST /recharges/
let pollTimer   = null;
let pollCount   = 0;

// ── DOM refs ─────────────────────────────────────────────────────────────────
const appIcon       = document.getElementById('appIcon');
const appName       = document.getElementById('appName');
const appUserId     = document.getElementById('appUserId');
const userIdError   = document.getElementById('userIdError');
const phoneNumber   = document.getElementById('phoneNumber');
const coinQty       = document.getElementById('coinQty');
const kesAmount     = document.getElementById('kesAmount');
const btnNext       = document.getElementById('btnNext');
const btnBack       = document.getElementById('btnBack');
const btnPay        = document.getElementById('btnPay');
const btnRetry      = document.getElementById('btnRetry');

const step1 = document.getElementById('step1');
const step2 = document.getElementById('step2');
const step3 = document.getElementById('step3');
const steps = document.querySelectorAll('.step');
const stepLines = document.querySelectorAll('.step-line');

const stateProcessing = document.getElementById('stateProcessing');
const stateSuccess    = document.getElementById('stateSuccess');
const stateFailed     = document.getElementById('stateFailed');

const pollBarFill = document.getElementById('pollBarFill');
const pollHint    = document.getElementById('pollHint');

// ── Helpers ───────────────────────────────────────────────────────────────────
function showPanel(panelEl) {
  [step1, step2, step3].forEach(p => p.classList.add('hidden'));
  panelEl.classList.remove('hidden');
}

function setActiveStep(n) {
  steps.forEach((s, i) => {
    const num = i + 1;
    s.classList.remove('active', 'done');
    if (num < n) s.classList.add('done');
    if (num === n) s.classList.add('active');
  });
  stepLines.forEach((l, i) => {
    l.classList.toggle('done', i + 1 < n);
  });
}

// Exact integer maths: KES = (coins / step) * price of one step. No rounding.
function calcKes(coins) {
  if (!currentCoin || !coins || coins <= 0) return 0;
  const step = coinStep();
  if (coins % step !== 0) return 0;               // only whole steps have a price
  return (coins / step) * stepPriceKes();
}

function formatKes(n) {
  return n.toLocaleString('en-KE');
}

// Min purchase, step size and price per step all come from the API (config.js is only a fallback).
function coinMin()  { return (currentCoin && currentCoin.min_coins)  || CONFIG.COIN_MIN; }
function coinStep() { return (currentCoin && currentCoin.step_coins) || CONFIG.COIN_STEP; }
function stepPriceKes() { return Number(currentCoin && currentCoin.step_price_kes) || 0; }

// NEW: smallest valid amount that is >= n
function snapUp(n) {
  const step = coinStep();
  return Math.max(coinMin(), Math.ceil(n / step) * step);
}

// Rule text under the field
function ruleText() {
  const step = coinStep().toLocaleString('en-KE');
  return `Minimum ${coinMin().toLocaleString('en-KE')} coins, then in multiples of ${step} ` +
         `(KES ${formatKes(stepPriceKes())} per ${step} coins).`;
}

// Quick-pick buttons: 1x, 2x, 3x, 5x, 10x the minimum (fewer for very large minimums),
// each snapped up to a valid amount.
function buildChips() {
  const box = document.getElementById('coinChips');
  const multiples = coinMin() >= 100000 ? [1, 2, 3] : [1, 2, 3, 5, 10];
  const chips = multiples.map((m) => {
    const coins = snapUp(coinMin() * m);
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'coin-chip';
    btn.dataset.coins = coins;
    const top = document.createElement('span');
    top.textContent = coins.toLocaleString('en-KE');
    const sub = document.createElement('small');
    sub.textContent = `KES ${formatKes(calcKes(coins))}`;
    btn.append(top, sub);
    btn.addEventListener('click', () => { coinQty.value = coins; onCoinInput(); });
    return btn;
  });
  box.replaceChildren(...chips);
}

// soft note (not a warning), hides itself after a few seconds
let noteTimer = null;
function showNote(text) {
  const note = document.getElementById('coinHint');
  note.textContent = text;
  note.style.display = 'block';
  clearTimeout(noteTimer);
  noteTimer = setTimeout(() => { note.style.display = 'none'; }, 5000);
}
function hideNote() {
  clearTimeout(noteTimer);
  document.getElementById('coinHint').style.display = 'none';
}

// Turns what the user typed (7XX…, 07XX…, 2547XX…, +2547XX…) into the
// 9-digit national number, e.g. "712345678".
function getLocalPhone() {
  let d = phoneNumber.value.replace(/\D/g, '');   // keep digits only
  if (d.startsWith('254')) d = d.slice(3);        // drop country code if pasted
  if (d.startsWith('0'))   d = d.slice(1);        // drop leading 0 (07XX…)
  return d.slice(0, 9);
}

// Full number sent to the API, same format as before: 254 + 9 digits
function getFullPhone() {
  return '254' + getLocalPhone();
}

function validateStep1() {
  const hasId    = /^\d{1,10}$/.test(appUserId.value.trim());
  const hasPhone = /^[17]\d{8}$/.test(getLocalPhone());
  const qty      = parseInt(coinQty.value) || 0;
  const hasCoins = qty >= coinMin() && qty % coinStep() === 0; 
  btnNext.disabled = !(hasId && hasPhone && hasCoins); 
}

// ── Init: load coin from API ──────────────────────────────────────────────────
async function init() {
  const params = new URLSearchParams(window.location.search);
  const slug   = params.get('app');

  if (!slug) {
    appName.textContent = 'Unknown App';
    return;
  }

  try {
    const coins = await API.getCoins();
    currentCoin = coins.find(c => c.slug === slug);

    if (!currentCoin) {
      appName.textContent = 'App Not Found';
      return;
    }

    // Populate identity strip
    appName.textContent = currentCoin.name;
    // Icon order: the uploaded icon_url, then the local icons/<slug>.png, then hide the image.
    const iconSources = [currentCoin.icon_url, `icons/${currentCoin.slug}.png`].filter(Boolean);
    let iconAttempt = 0;
    appIcon.alt = currentCoin.name;
    appIcon.onerror = () => {
      iconAttempt += 1;
      if (iconAttempt < iconSources.length) appIcon.src = iconSources[iconAttempt];
      else appIcon.classList.add('hidden');
    };
    appIcon.src = iconSources[0];
    appIcon.classList.remove('hidden');

    document.title = `CoinHub — ${currentCoin.name} Recharge`;
    coinQty.min = coinMin();
    coinQty.step = coinStep();
    coinQty.placeholder = `e.g. ${coinMin().toLocaleString('en-KE')}`;
    document.getElementById('coinRule').textContent = ruleText();
    buildChips();
    validateStep1();

  } catch (err) {
    appName.textContent = 'Could not load app data';
    console.error(err);
  }
}

// ── Live KES calculation ───────────────────────────────────────────────────────
function onCoinInput() {
  const coins = parseInt(coinQty.value) || 0;
  const valid = coins >= coinMin() && coins % coinStep() === 0;

  // CHANGED: the price preview only shows for valid amounts ('-' while the number is not a whole pack)
  kesAmount.textContent = valid ? formatKes(calcKes(coins)) : (coins > 0 ? '-' : '0');

  // NEW: highlight the matching quick-pick button
  document.querySelectorAll('.coin-chip').forEach((b) =>
    b.classList.toggle('active', Number(b.dataset.coins) === coins));

  hideNote();    
  validateStep1();
}

coinQty.addEventListener('input', onCoinInput);

// NEW: when the user leaves the field (or presses Enter), round an invalid amount UP to the
// next whole pack and tell them softly, instead of showing an error.
coinQty.addEventListener('change', () => {
  const coins = parseInt(coinQty.value) || 0;
  if (coins <= 0) return;
  if (coins >= coinMin() && coins % coinStep() === 0) return;
  const fixed = snapUp(coins);
  coinQty.value = fixed;
  onCoinInput();
  const who = currentCoin ? currentCoin.name : 'This app';
  showNote(`Adjusted to ${fixed.toLocaleString('en-KE')} coins. ${who} has a ${coinMin().toLocaleString('en-KE')} minimum and sells in multiples of ${coinStep().toLocaleString('en-KE')}.`);
});

let errorTimeout = null;

appUserId.addEventListener('input', (e) => {
  // Check if they typed anything that isn't a digit
  if (/[^0-9]/.test(e.target.value)) {
    // Show the warning message
    userIdError.style.display = 'block';
    
    // Clear any existing timer so it doesn't vanish early
    if (errorTimeout) clearTimeout(errorTimeout);
    
    // Hide the message automatically after 1.5 seconds
    errorTimeout = setTimeout(() => {
      userIdError.style.display = 'none';
    }, 1500);
  }

  // Strip out the non-numeric characters instantly
  e.target.value = e.target.value.replace(/[^0-9]/g, '');
  validateStep1();
});


// CHANGED: sanitize the phone field while typing.
// Digits only; the length cap depends on how the user started the number:
//   7XXXXXXXX (9) | 07XXXXXXXX (10) | 2547XXXXXXXX (12)
phoneNumber.addEventListener('input', (e) => {
  const digits = e.target.value.replace(/\D/g, '');
  const maxLen = digits.startsWith('254') ? 12 : digits.startsWith('0') ? 10 : 9;
  e.target.value = digits.slice(0, maxLen);
  validateStep1();
});


// ── Step 1 → Step 2 ──────────────────────────────────────────────────────────
btnNext.addEventListener('click', () => {
  const coins = parseInt(coinQty.value);
  const kes   = calcKes(coins);
  const phone = getFullPhone();

  document.getElementById('confApp').textContent     = currentCoin.name;
  document.getElementById('confUserId').textContent  = appUserId.value.trim();
  document.getElementById('confPhone').textContent   = `+${phone}`;
  document.getElementById('confCoins').textContent   = coins.toLocaleString();
  document.getElementById('confTotal').textContent   = `KES ${formatKes(kes)}`;

  showPanel(step2);
  setActiveStep(2);
});

// ── Step 2 → Step 1 (back) ────────────────────────────────────────────────────
btnBack.addEventListener('click', () => {
  showPanel(step1);
  setActiveStep(1);
});

// ── Step 2 → Step 3: Pay ──────────────────────────────────────────────────────
btnPay.addEventListener('click', async () => {
  showPanel(step3);
  setActiveStep(3);
  showResultState('processing');

  const coins = parseInt(coinQty.value);
  const phone = getFullPhone();

  try {
    const result = await API.createRecharge({
      coin_type_slug:  currentCoin.slug,
      app_user_id:     appUserId.value.trim(),
      phone_number:    phone,
      coins_requested: coins,
    });

    currentRef = result.reference;
    startPolling();

  } catch (err) {
    console.error('Recharge failed:', err);
    let msg = 'Could not initiate payment.';
    if (err.data) {
      // Flatten DRF validation errors
      const errs = Object.values(err.data).flat();
      if (errs.length) msg = errs.join(' ');
    }
    showResultState('failed');
    document.querySelector('#stateFailed p').textContent = msg;
  }
});

// ── Retry ─────────────────────────────────────────────────────────────────────
btnRetry.addEventListener('click', () => {
  stopPolling();
  showPanel(step1);
  setActiveStep(1);
});

// ── Polling ───────────────────────────────────────────────────────────────────
function startPolling() {
  pollCount = 0;
  pollBarFill.style.width = '0%';
  pollHint.textContent = 'Waiting for confirmation…';
  poll();
}

function stopPolling() {
  if (pollTimer) { clearTimeout(pollTimer); pollTimer = null; }
}

async function poll() {
  if (!currentRef) return;
  pollCount++;

  const progress = Math.min((pollCount / CONFIG.POLL_MAX_ATTEMPTS) * 100, 95);
  pollBarFill.style.width = progress + '%';
  pollHint.textContent = `Checking… (${pollCount}/${CONFIG.POLL_MAX_ATTEMPTS})`;

  try {
    const data = await API.getPaymentStatus(currentRef);

    if (data.payment_status === 'success' || data.status === 'paid') {
      stopPolling();
      pollBarFill.style.width = '100%';
      document.getElementById('successRef').textContent     = data.reference || currentRef;
      document.getElementById('successReceipt').textContent = data.mpesa_receipt || 'Pending';
      document.getElementById('successMsg').textContent =
        `${data.coins_requested?.toLocaleString() || ''} ${currentCoin.name} coins queued for loading.`;
      showResultState('success');
      return;
    }

    if (data.payment_status === 'failed' || data.status === 'failed') {
      stopPolling();
      showResultState('failed');
      document.querySelector('#stateFailed p').textContent =
        'Your M-Pesa transaction was declined or timed out. Please try again.';
      return;
    }

  } catch (err) {
    console.warn('Poll error:', err);
  }

  if (pollCount >= CONFIG.POLL_MAX_ATTEMPTS) {
    stopPolling();
    showResultState('failed');
    document.querySelector('#stateFailed p').textContent =
      'Payment confirmation timed out. If your M-Pesa was charged, please contact support with reference: ' + currentRef;
    return;
  }

  pollTimer = setTimeout(poll, CONFIG.POLL_INTERVAL_MS);
}

function showResultState(state) {
  stateProcessing.classList.add('hidden');
  stateSuccess.classList.add('hidden');
  stateFailed.classList.add('hidden');

  if (state === 'processing') stateProcessing.classList.remove('hidden');
  if (state === 'success')    stateSuccess.classList.remove('hidden');
  if (state === 'failed')     stateFailed.classList.remove('hidden');
}

// ── Boot ──────────────────────────────────────────────────────────────────────
document.addEventListener('DOMContentLoaded', () => {
  validateStep1();   // disabled until all inputs are filled
  init();
});
