/* Liturgical Calendar — client-side scripts */

// ---------------------------------------------------------------------------
// Scripture popup — fetches text from BibleGateway via a proxy-free approach:
// opens BibleGateway in a sandboxed iframe if possible; otherwise falls back
// to showing the reference and a direct link.
// ---------------------------------------------------------------------------

function getTranslationPref() {
  return localStorage.getItem('lcms_translation') || 'ESV';
}

// The German orders have their own translation setting; its default is Luther 1912 (public domain).
function getGermanTranslationPref() {
  return localStorage.getItem('lcms_translation_german') || 'LUT1912';
}

// English book name (as the German reference parser writes it) -> the German name bible-api.com
// uses for its "luther1912" text.
const LUTHER_BOOKS = {
  'Genesis': '1. Mose', 'Exodus': '2. Mose', 'Leviticus': '3. Mose', 'Numbers': '4. Mose', 'Deuteronomy': '5. Mose',
  'Joshua': 'Josua', 'Judges': 'Richter', 'Ruth': 'Rut', '1 Samuel': '1. Samuel', '2 Samuel': '2. Samuel',
  '1 Kings': '1. Könige', '2 Kings': '2. Könige', '1 Chronicles': '1. Chronik', '2 Chronicles': '2. Chronik',
  'Ezra': 'Esra', 'Nehemiah': 'Nehemia', 'Esther': 'Ester', 'Job': 'Ijob', 'Psalm': 'Psalmen', 'Psalms': 'Psalmen',
  'Proverbs': 'Sprüche', 'Ecclesiastes': 'Prediger', 'Song of Songs': 'Hoheslied', 'Song of Solomon': 'Hoheslied',
  'Isaiah': 'Jesaja', 'Jeremiah': 'Jeremia', 'Lamentations': 'Klagelieder', 'Ezekiel': 'Ezechiel', 'Daniel': 'Daniel',
  'Hosea': 'Hosea', 'Joel': 'Joel', 'Amos': 'Amos', 'Obadiah': 'Obadja', 'Jonah': 'Jona', 'Micah': 'Micha',
  'Nahum': 'Nahum', 'Habakkuk': 'Habakuk', 'Zephaniah': 'Zefanja', 'Haggai': 'Haggai', 'Zechariah': 'Sacharja',
  'Malachi': 'Maleachi', 'Matthew': 'Matthäus', 'Mark': 'Markus', 'Luke': 'Lukas', 'John': 'Johannes',
  'Acts': 'Apostelgeschichte', 'Romans': 'Römer', '1 Corinthians': '1. Korinther', '2 Corinthians': '2. Korinther',
  'Galatians': 'Galater', 'Ephesians': 'Epheser', 'Philippians': 'Philipper', 'Colossians': 'Kolosser',
  '1 Thessalonians': '1. Thessalonicher', '2 Thessalonians': '2. Thessalonicher', '1 Timothy': '1. Timotheus',
  '2 Timothy': '2. Timotheus', 'Titus': 'Titus', 'Philemon': 'Philemon', 'Hebrews': 'Hebräer', 'James': 'Jakobusbrief',
  '1 Peter': '1. Petrus', '2 Peter': '2. Petrus', '1 John': '1. Johannes', '2 John': '2. Johannes', '3 John': '3. Johannes',
  'Jude': 'Judas', 'Revelation': 'Offenbarung',
};

// "James 5:7-8 (9-11)" -> "Jakobusbrief 5:7-8, 9-11": German book name, optional verses included,
// half-verse letters dropped (the service has whole verses only). Returns null if the book is unknown.
function lutherRef(apiRef) {
  const m = apiRef.match(/^((?:[123] )?[A-Za-z]+(?: of [A-Za-z]+)?) (.+)$/);
  if (!m || !LUTHER_BOOKS[m[1]]) return null;
  const verses = normalizeRef(m[2]).replace(/\s*\(([^)]*)\)\s*/g, ', $1, ')
    .replace(/\s+/g, ' ').replace(/(, )+/g, ', ').replace(/^, |, $/g, '').replace(/,\s*$/, '');
  return LUTHER_BOOKS[m[1]] + ' ' + verses;
}

// Lectionary references use half-verse suffixes (e.g. "Matthew 10:5a",
// "Psalm 16:9b") that no Bible API understands — bible-api.com 404s on them
// and the ESV API silently drops the partial verse. Strip the trailing letter
// so the whole verse is fetched (the closest the APIs can serve).
function normalizeRef(ref) {
  return ref.replace(/(\d)[a-z]\b/g, '$1');
}

// bible-api.com (KJV, ASV) refuses brackets, antiphons and titles. Same rules as
// clean_passage_for_bible_gateway() in liturgical_calendar/utils.py; tests hold the two together.
//   "Luke 2:22-32 (33-40)"         "Luke 2:22-32, 33-40"
//   "Psalm 122 (antiphon: v. 6)"   "Psalm 122"
function cleanPassage(ref) {
  const canticles = { 'the song of moses and israel': 'Exodus 15:1-18', 'the song of moses': 'Exodus 15:1-18' };
  const canticle = canticles[ref.trim().toLowerCase()];
  if (canticle) return canticle;
  return ref
    .replace(/\s*\(\s*antiphon:[^)]*\)/gi, '')
    .replace(/\s*\(([^)]+)\)/g, (all, inside) => (/[e-uw-z]{2,}/i.test(inside) || /[a-z]{4,}/i.test(inside)) ? '' : all)
    .replace(/:\s*\(\s*([^)]+)\)\s*/g, ':$1, ')
    .replace(/\s+\(\s*([^)]+)\)/g, ', $1')
    .replace(/\(([^)]+)\)/g, ', $1')
    .replace(/ \| /g, '; ')
    .replace(/\s+or\s+/gi, '; ')
    .replace(/[–—]/g, '-')
    .replace(/(\d+)[a-z]\b/gi, '$1')
    .replace(/\s+/g, ' ')
    .replace(/,\s*,/g, ',')
    .replace(/:\s*,/g, ':')
    .replace(/;\s*;/g, ';')
    .trim().replace(/^,+|,+$/g, '').replace(/^;+|;+$/g, '').trim();
}

// bible-api.com (KJV, ASV) refuses some kinds of reference. This gives the
// request or requests to make instead; every other reference is asked for as it stands.
//   "Psalm 1-4"              each psalm by itself, under its own heading
//   "Jude 1-25"              "Jude 1:1-25": a book of one chapter needs the chapter
//   "Isaiah 52:13-54:10"     three chapters or more: whole chapters, the first and last cut to their verses
//   "Acts 11:19-30; 13:1-3"  two chapters of one book: each by itself
//   "Isaiah 45:8; Psalm 19:1" two places, as in an introit: each by itself
//   "Genesis 16:1-9, 15-17:22"  verses that run on into another chapter: each piece by itself
function bibleApiParts(ref) {
  // "1:1-5, 6-10 11-12" and "Leviticus, 18:1-5 19:9-18": what is left when brackets are taken out
  ref = ref.replace(/^((?:[123] )?[A-Za-z ]+), (?=\d)/, '$1 ').replace(/(\d) (?=\d)/g, '$1, ');
  const run = ref.includes(';') ? null : /^((?:[123] )?[A-Za-z ]+) (\d+:.+)$/.exec(ref);
  if (run) {
    const segments = run[2].split(', ');
    const crosses = segments[0].split(':').length > 2;
    if (segments.length > 1 && (crosses || segments.slice(1).some(s => s.includes(':')))) {
      let chapter = '';
      return segments.flatMap(s => {
        const verses = /^\d+:/.test(s) ? s : chapter + ':' + s;
        const last = /^.*?(\d+):[^:]*$/.exec(verses);
        if (last) chapter = last[1];
        return bibleApiParts(run[1] + ' ' + verses);
      });
    }
  }
  const pieces = ref.split(/;\s*/);
  const book = /^((?:[123] )?[A-Za-z ]+) \d/.exec(ref);
  if (pieces.length > 1 && book && pieces.slice(1).every(p => /^(?:(?:[123] )?[A-Za-z ]+ )?\d+:/.test(p))) {
    return pieces.flatMap((p, i) => bibleApiParts(i && /^\d+:/.test(p) ? book[1] + ' ' + p : p));
  }
  let m = /^Psalm (\d+)-(\d+)$/.exec(ref);
  if (m) {
    const parts = [];
    for (let n = +m[1]; n <= +m[2]; n++) parts.push({ query: 'Psalm ' + n, heading: 'Psalm ' + n });
    return parts;
  }
  m = /^(Obadiah|Philemon|2 John|3 John|Jude) (\d+(?:-\d+)?)$/.exec(ref);
  if (m) return [{ query: m[1] + ' 1:' + m[2] }];
  m = /^(.+) (\d+):(\d+)-(\d+):(\d+)$/.exec(ref);
  if (m && +m[4] - +m[2] > 1) {
    const parts = [];
    for (let c = +m[2]; c <= +m[4]; c++) {
      const p = { query: m[1] + ' ' + c };
      if (c === +m[2]) p.from = +m[3];
      if (c === +m[4]) p.to = +m[5];
      parts.push(p);
    }
    return parts;
  }
  return [{ query: ref }];
}

// apiRef: the English form of a German reference ("Jes 63,15–64,3" -> "Isaiah 63:15-64:3"),
// passed for the German orders; the popup still shows the German reference.
function showScripture(event, ref, bgUrl, apiRef) {
  if (event) event.preventDefault();
  const modal   = document.getElementById('scripture-modal');
  const refEl   = document.getElementById('modal-ref');
  const bodyEl  = document.getElementById('modal-body');
  const linkEl  = document.getElementById('modal-link');

  // apiRef is passed only for the German orders: they use their own translation setting (Luther 1912
  // unless changed in Settings).
  const german = !!apiRef;
  const trans = german ? getGermanTranslationPref() : getTranslationPref();
  // BibleGateway has no Luther 1912; its nearest public-domain Luther text is the 1545.
  bgUrl = bgUrl.replace(/version=[A-Za-z0-9]+/, 'version=' + (trans === 'LUT1912' ? 'LUTH1545' : trans));

  refEl.textContent  = ref + ' — ' + (trans === 'LUT1912' ? 'Luther 1912' : trans);
  bodyEl.textContent = '';
  linkEl.href        = bgUrl;
  modal.style.display = 'flex';

  apiRef = normalizeRef(apiRef || ref);

  if (trans === 'LUT1912') {
    const lref = lutherRef(apiRef);
    if (!lref) { showLutherFallback(bodyEl, ref); return; }
    fetch('https://bible-api.com/' + encodeURIComponent(lref) + '?translation=luther1912')
      .then(r => { if (!r.ok) throw new Error('unavailable'); return r.json(); })
      .then(data => {
        if (data.verses && data.verses.length) {
          bodyEl.textContent = data.verses.map(v => '[' + v.verse + '] ' + v.text.trim()).join(' ');
        } else showLutherFallback(bodyEl, ref);
      })
      .catch(() => showLutherFallback(bodyEl, ref));
    return;
  }

  if (trans === 'KJV' || trans === 'ASV') {
    // Public-domain translations — bible-api.com serves them without a key
    Promise.all(bibleApiParts(cleanPassage(apiRef)).map(p =>
      fetch('https://bible-api.com/' + encodeURIComponent(p.query) + '?translation=' + trans.toLowerCase())
        .then(r => { if (!r.ok) throw new Error('unavailable'); return r.json(); })
        .then(data => {
          const text = (p.from || p.to)
            ? (data.verses || []).filter(v => v.verse >= (p.from || 1) && v.verse <= (p.to || Infinity)).map(v => v.text).join('')
            : data.text;
          if (!text) throw new Error('empty');
          return (p.heading ? p.heading + '\n\n' : '') + text.trim();
        })))
      .then(texts => { bodyEl.textContent = texts.join('\n\n'); })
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

function showLutherFallback(bodyEl, ref) {
  bodyEl.innerHTML =
    `<em>The Luther 1912 text could not be loaded just now.<br>` +
    `Click the link below to read <strong>${escHtml(ref)}</strong> in the Luther Bible of 1545 at BibleGateway.</em>`;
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
