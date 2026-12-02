/**
 * CoinHub — Index Page
 * Fetches coin types from the API and renders the app selection grid.
 */

const loadingState = document.getElementById('loadingState');
const errorState   = document.getElementById('errorState');
const appGrid      = document.getElementById('appGrid');

async function loadApps() {
  loadingState.classList.remove('hidden');
  errorState.classList.add('hidden');
  appGrid.innerHTML = '';

  try {
    const coins = await API.getCoins();

    loadingState.classList.add('hidden');

    if (!coins.length) {
      errorState.innerHTML = '<p>No apps available right now. Please check back later.</p>';
      errorState.classList.remove('hidden');
      return;
    }

    coins.forEach((coin, i) => {
      const card = document.createElement('a');
      card.href = `recharge.html?app=${encodeURIComponent(coin.slug)}`;
      card.className = 'app-card';
      card.style.animationDelay = `${i * 40}ms`;

      // Icon order: the uploaded icon_url, then the local icons/<slug>.png, then a letter.
      // Each source is tried only if the previous one fails to load.
      const sources = [coin.icon_url, `icons/${coin.slug}.png`].filter(Boolean);
      const initial = coin.name.charAt(0).toUpperCase();

      const img = document.createElement('img');
      img.className = 'app-card-img';
      img.alt = coin.name;
      let attempt = 0;
      img.onerror = () => {
        attempt += 1;
        if (attempt < sources.length) {
          img.src = sources[attempt];                 // try the next source
        } else {
          const placeholder = document.createElement('div');
          placeholder.className = 'app-card-img-placeholder';
          placeholder.textContent = initial;
          img.replaceWith(placeholder);               // nothing loaded: show the letter
        }
      };
      img.src = sources[0];

      const name = document.createElement('span');
      name.className = 'app-card-name';
      name.textContent = coin.name;

      card.append(img, name);
      appGrid.appendChild(card);
    });

  } catch (err) {
    loadingState.classList.add('hidden');
    errorState.classList.remove('hidden');
    console.error('Failed to load coins:', err);
  }
}

document.addEventListener('DOMContentLoaded', loadApps);
