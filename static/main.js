/* Liturgical Calendar — client-side scripts */

// ---------------------------------------------------------------------------
// Scripture popup — fetches text from BibleGateway via a proxy-free approach:
// opens BibleGateway in a sandboxed iframe if possible; otherwise falls back
// to showing the reference and a direct link.
// ---------------------------------------------------------------------------

function getTranslationPref() {
  return localStorage.getItem('lcms_translation') || 'ESV';
}

// Lectionary references use half-verse suffixes (e.g. "Matthew 10:5a",
// "Psalm 16:9b") that no Bible API understands — bible-api.com 404s on them
// and the ESV API silently drops the partial verse. Strip the trailing letter
// so the whole verse is fetched (the closest the APIs can serve).
function normalizeRef(ref) {
  return ref.replace(/(\d)[a-z]\b/g, '$1');
}

// apiRef: the English form of a German reference ("Jes 63,15–64,3" -> "Isaiah 63:15-64:3"),
// passed for the German orders; the popup still shows the German reference.
function showScripture(event, ref, bgUrl, apiRef) {
  if (event) event.preventDefault();
  const modal   = document.getElementById('scripture-modal');
  const refEl   = document.getElementById('modal-ref');
  const bodyEl  = document.getElementById('modal-body');
  const linkEl  = document.getElementById('modal-link');

  const trans = getTranslationPref();
  bgUrl = bgUrl.replace(/version=[A-Za-z]+/, 'version=' + trans);

  refEl.textContent  = ref + ' — ' + trans;
  bodyEl.textContent = '';
  linkEl.href        = bgUrl;
  modal.style.display = 'flex';

  apiRef = normalizeRef(apiRef || ref);

  if (trans === 'KJV' || trans === 'ASV') {
    // Public-domain translations — bible-api.com serves them without a key
    fetch('https://bible-api.com/' + encodeURIComponent(apiRef) + '?translation=' + trans.toLowerCase())
      .then(r => { if (!r.ok) throw new Error('unavailable'); return r.json(); })
      .then(data => {
        if (data.text) bodyEl.textContent = data.text.trim();
        else showFallback(bodyEl, ref, bgUrl);
      })
      .catch(() => showFallback(bodyEl, ref, bgUrl));
    return;
  }

  // Try ESV API (free key — replace with your own from api.esv.org)
  const ESV_API_KEY = '146f3dcaf64091437ccf1e1268b999e901c6c4c8';
  // include-short-copyright=true appends the "(ESV)" attribution the Crossway
  // API license requires whenever ESV text is displayed.
  const apiUrl = `https://api.esv.org/v3/passage/text/?q=${encodeURIComponent(apiRef)}&include-headings=false&include-footnotes=false&include-verse-numbers=true&include-short-copyright=true`;

  fetch(apiUrl, {
    headers: { 'Authorization': `Token ${ESV_API_KEY}` }
  })
  .then(r => {
    if (!r.ok) throw new Error('API unavailable');
    return r.json();
  })
  .then(data => {
    const passages = data.passages;
    if (passages && passages.length > 0) {
      // A discontiguous reference (e.g. "Matthew 10:5a, 21-33") comes back as
      // one passage string per contiguous range — render them all, not just
      // the first.
      bodyEl.textContent = passages.map(p => p.trim()).join('\n\n');
    } else {
      showFallback(bodyEl, ref, bgUrl);
    }
  })
  .catch(() => {
    showFallback(bodyEl, ref, bgUrl);
  });
}

function showFallback(bodyEl, ref, bgUrl) {
  bodyEl.innerHTML =
    `<em>Scripture preview requires an ESV API key.<br>` +
    `Click the link below to read <strong>${escHtml(ref)}</strong> at BibleGateway.</em>`;
}

function escHtml(text) {
  return text.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}

function closeScripture() {
  document.getElementById('scripture-modal').style.display = 'none';
}

// Close modal on backdrop click
document.addEventListener('DOMContentLoaded', () => {
  const modal = document.getElementById('scripture-modal');
  if (modal) {
    modal.addEventListener('click', e => {
      if (e.target === modal) closeScripture();
    });
  }
  // Point BibleGateway hrefs at the preferred translation
  const trans = getTranslationPref();
  if (trans !== 'ESV') {
    document.querySelectorAll('a.scripture-link[href*="biblegateway"]').forEach(a => {
      a.href = a.href.replace(/version=[A-Za-z]+/, 'version=' + trans);
    });
  }
  // Keep lcms_commemorations cookie synced with localStorage so server-rendered
  // pages reflect the Settings preference without changing markup when off.
  const commPref = localStorage.getItem('lcms_commemorations');
  const hasCommCookie = /(?:^|;\s*)lcms_commemorations=1(?:;|$)/.test(document.cookie);
  if (commPref === '1' && !hasCommCookie) {
    document.cookie = 'lcms_commemorations=1; path=/; max-age=31536000; SameSite=Lax';
    if (!location.pathname.startsWith('/settings')) location.reload();
  } else if (commPref !== '1' && hasCommCookie) {
    document.cookie = 'lcms_commemorations=0; path=/; max-age=31536000; SameSite=Lax';
  }
});

// Close on Escape key
document.addEventListener('keydown', e => {
  if (e.key === 'Escape') closeScripture();
});
