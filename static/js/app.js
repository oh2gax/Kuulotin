/* Kuulotin: theme, the sidebar's status, the What's new / Guides window, the level meter, the start form and the result page. */
const RT = (function () {
    'use strict';
    const $ = id => document.getElementById(id);

    /* ── Theme: Auto / Dark / Light, as in WSPR Logger ── */
    const THEME_KEY = 'rt_theme_mode';
    const THEME_ICON = { auto: '🌓', dark: '🌙', light: '☀️' };
    const THEME_LABEL = { auto: 'Auto (follows the system)', dark: 'Dark', light: 'Light' };
    const sysLight = window.matchMedia ? window.matchMedia('(prefers-color-scheme: light)') : null;
    let themeMode = 'auto';

    function applyTheme() {
        const dark = themeMode === 'dark' || (themeMode === 'auto' && !(sysLight && sysLight.matches));
        document.documentElement.classList.toggle('light', !dark);
        const b = $('themeBtn');
        if (b) { b.textContent = THEME_ICON[themeMode]; b.title = 'Theme: ' + THEME_LABEL[themeMode]; }
    }
    function initTheme() {
        try { const s = localStorage.getItem(THEME_KEY); if (s === 'dark' || s === 'light') themeMode = s; } catch (e) {}
        applyTheme();
        if (sysLight && sysLight.addEventListener) sysLight.addEventListener('change', applyTheme);
        const b = $('themeBtn');
        if (b) b.addEventListener('click', function () {
            themeMode = themeMode === 'auto' ? 'dark' : themeMode === 'dark' ? 'light' : 'auto';
            try { localStorage.setItem(THEME_KEY, themeMode); } catch (e) {}
            applyTheme();
        });
    }

    /* ── Helpers ── */
    function wholeMinutes(v) {
        const max = parseFloat($('recMinutes').max) || 120;
        return Math.min(max, Math.max(1, Math.round(v)));
    }

    function clock(sec) {
        sec = Math.max(0, Math.floor(sec));
        return Math.floor(sec / 60) + ':' + String(sec % 60).padStart(2, '0');
    }
    function took(sec) {
        if (sec == null) return '';
        return sec < 60 ? sec.toFixed(sec < 10 ? 1 : 0) + ' s' : clock(sec) + ' min';
    }
    /* A length of time in words: 38 s, 7 min 35 s, 1 h 04 min. */
    function tookLong(sec) {
        if (sec == null) return '';
        const s = Math.round(sec);
        if (s < 1) return 'under 1 s';
        if (s < 60) return s + ' s';
        if (s < 3600) return Math.floor(s / 60) + ' min ' + String(s % 60).padStart(2, '0') + ' s';
        return Math.floor(s / 3600) + ' h ' + String(Math.floor(s % 3600 / 60)).padStart(2, '0') + ' min';
    }
    function el(tag, cls, text) {
        const e = document.createElement(tag);
        if (cls) e.className = cls;
        if (text != null) e.textContent = text;
        return e;
    }
    const STEP_NAMES = { record: 'Recording', live: 'Live transcription', audio: 'Preparing the audio', whisper: 'Transcribing', lines: 'Translating the lines', llm: 'Translating', summary: 'Summarising' };
    /* Bytes in the units that du, df and free use. */
    function sizeText(n) {
        if (typeof n !== 'number') return '';
        const units = [['GiB', 1073741824], ['MiB', 1048576], ['KiB', 1024]];
        for (const [u, step] of units) if (n >= step) { const v = n / step; return (v >= 100 ? v.toFixed(0) : v.toFixed(1)) + ' ' + u; }
        return n + ' B';
    }
    /* The frequency in the name of a recording, in kHz, or null: a number with its unit, or a number
       before the mode as receivers write it. The same rules as frequency_from_name() in core/radio.py. */
    function frequencyInName(name) {
        const units = { hz: 0.001, khz: 1, mhz: 1000, ghz: 1000000 }, rates = [8, 11.025, 12, 16, 22.05, 24, 32, 44.1, 48, 88.2, 96, 192];
        const fit = v => (v > 0 && v <= 3000000 ? Math.round(v * 1000) / 1000 : null);
        const withUnit = /(?<![\d.,])(\d+(?:[.,]\d+)?)[ _]?(hz|khz|mhz|ghz)(?![a-z])/gi;
        let m;
        while ((m = withUnit.exec(name)) !== null) {
            const unit = m[2].toLowerCase(), khz = fit(parseFloat(m[1].replace(',', '.')) * units[unit]);
            if (khz != null && !(unit === 'khz' && rates.indexOf(khz) >= 0)) return khz;
        }
        const beforeMode = /(?<![\d.,])(\d{3,9}(?:\.\d{1,3})?|\d{1,2}\.\d{1,3})[ _-](?:am|amn|amw|sam|sal|sau|sas|qam|usb|usn|lsb|lsn|ssb|cw|cwn|cwu|cwl|nbfm|nnfm|nfm|wfm|fm|iq|drm|dsb|ecss|rtty|fsk|fax)(?![a-z\d])/gi;
        while ((m = beforeMode.exec(name)) !== null) {
            const v = parseFloat(m[1]), khz = fit(m[1].indexOf('.') < 0 && v > 60000 ? v / 1000 : v);
            if (khz != null) return khz;
        }
        return null;
    }

    /* How the places were chosen where a long transcript was cut into parts. */
    function cutsText(job) {
        const cuts = job.llm_cuts || [], bits = [];
        const n = how => cuts.filter(c => c.how === how).length;
        if (n('pause')) bits.push(n('pause') + ' at a pause');
        if (n('sentence')) bits.push(n('sentence') + ' at the end of a sentence');
        if (n('model')) bits.push(n('model') + ' where the language model saw a sentence begin');
        if (n('size')) bits.push(n('size') + ' by size alone');
        return bits.length ? ' (cut ' + bits.join(', ') + ')' : '';
    }
    const CHANNEL_NAMES = { both: 'left and right mixed', left: 'left channel only', right: 'right channel only' };

    /* ── Sidebar status ── */
    function setCheck(id, ok, yes, no) {
        const d = $(id), t = $(id + 'T');
        if (!d) return;
        d.className = 'dot' + (ok ? '' : ' dead');
        t.textContent = ok ? yes : no;
    }
    async function pollStatus() {
        try {
            const r = await fetch('/api/status', { cache: 'no-store' });
            const s = await r.json();
            const dot = $('statusDot'), txt = $('statusText');
            const rec = s.recording;
            if (s.busy) {
                dot.className = 'dot busy';
                txt.textContent = (STEP_NAMES[s.step] || 'Working') + (s.waiting ? ' · ' + s.waiting + ' waiting' : '') + (rec ? (rec.stored === false ? ' · text only' : ' · recording') : '');
            } else if (rec) {
                dot.className = 'dot busy';
                txt.textContent = 'Recording ' + clock(rec.seconds);
            } else {
                dot.className = 'dot';
                txt.textContent = 'Ready';
            }
            const j = $('sbJob');
            j.textContent = '';
            if (s.busy) { const a = el('a', null, s.job_title); a.href = '/job/' + s.job_id; j.appendChild(a); }
            else j.textContent = 'Nothing';
            $('sbWaiting').textContent = s.waiting ? s.waiting + (s.waiting === 1 ? ' recording' : ' recordings') : 'None';
            const sr = $('sbRec');
            sr.textContent = '';
            if (rec && rec.stored !== false) { const a = el('a', null, rec.title || 'Sound device'); a.href = '/job/' + rec.job_id; sr.appendChild(a); }
            else sr.textContent = 'Nothing';
            // Monitoring goes on from page to page: said here, with the way to where it is switched off.
            const mon = s.monitor, sm = $('sbMon');
            if (sm) {
                sm.hidden = $('sbMonLbl').hidden = !mon;
                sm.textContent = '';
                if (mon) {
                    const a = el('a', null, mon.input + ' \u2192 ' + mon.output);
                    a.href = '/';
                    a.title = 'This input is played on the machine while a page of Kuulotin is open. It is switched off on New transcription.';
                    sm.appendChild(a);
                }
            }
            setCheck('ckArecord', s.checks.arecord, 'found', 'not found');
            const inp = s.input, ir = $('ckInputRow');
            if (ir) {
                ir.hidden = !inp;
                if (inp) {
                    $('ckInput').className = 'dot' + (inp.ok ? '' : ' dead');
                    $('ckInputT').textContent = inp.text;
                    ir.title = inp.problem || (inp.label + ': ' + inp.text);
                }
            }
            document.dispatchEvent(new CustomEvent('kuulotin-input', { detail: inp }));
            const g = s.gpu || {}, gd = $('ckGpu'), gt = $('ckGpuT');
            if (gd) {
                gd.className = 'dot' + (g.state === 'ok' ? '' : g.state === 'lost' ? ' dead' : ' stale');
                gt.textContent = g.state === 'ok' ? (g.temp != null ? Math.round(g.temp) + ' \u00b0C' : 'answers')
                    : g.state === 'lost' ? 'does not answer' : g.state === 'none' ? 'none found' : g.state === 'off' ? 'not watched' : '\u2026';
            }
            setCheck('ckWhisper', s.checks.whisper, 'found', 'not found');
            setCheck('ckLlama', s.checks.llama, 'answers', 'no answer');
            setCheck('ckFfmpeg', s.checks.ffmpeg, 'found', 'not found');
            $('sbJobs').textContent = s.jobs;
            $('sbAudio').textContent = s.audio_min + ' min';
            if ($('sbArchived')) $('sbArchived').textContent = s.archived;
            if ($('sbDisk')) {
                $('sbDisk').textContent = s.disk ? s.disk.text : '\u2014';
                $('sbDisk').classList.toggle('warn', !!(s.disk && s.disk.low));
                $('sbDiskCard').title = s.disk && s.disk.low ? 'Little disk space is left where the results are kept. Archiving results frees their audio.' : 'Free disk space where the results are kept';
            }
        } catch (e) {
            $('statusDot').className = 'dot dead';
            $('statusText').textContent = 'No connection to the program';
        }
    }

    /* ── What's new / Guides / About: three tabs of one window, as in WSPR Logger ── */
    const APP = window.RT_APP || { name: 'Kuulotin', callsign: '' };
    const SEEN_KEY = 'rt_seen_version';
    let wnData = null, infoTab = 'whatsnew';

    function esc(t) {
        return String(t).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
    }
    // **bold**, *italic* and `code` of the notes; everything else is shown as plain text
    function inlineMd(t) {
        return esc(t).replace(/`([^`]+)`/g, '<code>$1</code>')
                     .replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>')
                     .replace(/\*([^*]+)\*/g, '<em>$1</em>');
    }
    async function loadWhatsNew() {
        try { wnData = await (await fetch('/api/whatsnew', { cache: 'no-store' })).json(); } catch (e) { return; }
        const badge = $('navVersion');
        badge.textContent = wnData.version || '';
        let seen = null;
        try { seen = localStorage.getItem(SEEN_KEY); } catch (e) {}
        badge.classList.toggle('new', !!wnData.version && seen !== wnData.version);
    }
    function whatsNewHtml() {
        const d = wnData || { entries: [] };
        if (!d.entries.length) return '<div class="wn-ver">No notes are available.</div>';
        let html = '<div class="wn-ver">Short notes for users, newest first. Each version is one day of development.</div>';
        for (const e of d.entries) {
            const nice = new Date(e.date + 'T00:00:00Z').toLocaleDateString('en-GB',
                { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' });
            html += '<div class="wn-version"><span class="wn-vnum">' + esc(e.version) + '</span><span class="wn-vdate">' + nice + '</span></div>';
            if (e.headline) html += '<div class="wn-headline">' + inlineMd(e.headline) + '</div>';
            html += '<ul class="wn-notes">' + e.items.map(i =>
                '<li>' + (i.lead ? '<b>' + inlineMd(i.lead) + '</b>' + (i.text ? ' &mdash; ' : '') : '') + inlineMd(i.text) + '</li>').join('') + '</ul>';
        }
        return html + '<div class="wn-foot">The technical history is in CHANGELOG.md in the project folder.</div>';
    }
    async function guidesHtml() {
        let list = [];
        try { list = (await (await fetch('/api/guides', { cache: 'no-store' })).json()).guides || []; }
        catch (e) { return '<div class="wn-ver">The guides could not be loaded.</div>'; }
        if (!list.length) return '<div class="wn-ver">No guides yet. PDF documents placed in the doc folder appear here.</div>';
        let html = '<div class="wn-ver">The study log and other documents written about this station and its experiments</div>';
        for (const g of list) {
            const url = '/doc/' + encodeURIComponent(g.file);
            const meta = [g.version && 'Version ' + g.version, g.date, 'PDF', g.size_kb + ' kB'].filter(Boolean).join(' · ');
            html += '<div class="gd-item"><div class="gd-title">' + esc(g.title) + '</div>' +
                    (g.description ? '<div class="gd-desc">' + esc(g.description) + '</div>' : '') +
                    '<div class="gd-meta">' + esc(meta) + '</div>' +
                    '<div class="gd-links"><a href="' + url + '" target="_blank" rel="noopener">Open</a>' +
                    '<a href="' + url + '" download>Download</a></div></div>';
        }
        return html;
    }
    function aboutHtml() {
        const ver = wnData && wnData.version ? esc(wnData.version) : '';
        const row = (l, v) => '<div class="about-row"><div class="about-lbl">' + l + '</div><div>' + v + '</div></div>';
        return (APP.callsign ? row('Station', esc(APP.callsign)) : '') +
            row('What it is', esc(APP.name) + ' turns recordings of radio traffic into text and, where the method has it, into English or Finnish.' +
                '<div class="about-note">Every step runs on this machine; no recording or text leaves the home network.</div>') +
            row('Speech to text', 'whisper.cpp with the Whisper large-v3 models, and Silero voice activity detection in front. For live transcription the model stays loaded in whisper-server.') +
            row('Translation', 'A local language model through llama.cpp (llama-server)') +
            row('Audio', 'ffmpeg, for the conversion to 16 kHz mono and the filters; arecord (ALSA), for recording from a sound device of this machine') +
            row('Good to know', 'Listening is allowed, but content that is not meant for the public, such as air traffic control, ship or military traffic, is not to be published. ' +
                'Broadcasts and amateur traffic are not affected.' +
                '<div class="about-note">A translation is the work of a language model: check numbers, names and corrected words against the transcript.</div>') +
            row('Software', esc(APP.name) + ' ' + ver) +
            row('Licence', 'Free software under the GNU General Public License, version 3. ' +
                'The source is at <a href="https://github.com/oh2gax/Kuulotin" target="_blank" rel="noopener">github.com/oh2gax/Kuulotin</a>.');
    }
    const INFO_TABS = [['whatsnew', "What's new"], ['guides', 'Guides'], ['about', 'About']];
    async function renderInfo() {
        const tabs = '<div class="info-tabs">' + INFO_TABS.map(([k, t]) =>
            '<button class="info-tab' + (infoTab === k ? ' on' : '') + '" type="button" data-tab="' + k + '">' + t + '</button>').join('') + '</div>';
        const tab = infoTab, body = $('modalBody');
        $('modalTitle').textContent = INFO_TABS.find(t => t[0] === tab)[1];
        body.innerHTML = tabs + '<div class="wn-ver">Loading&hellip;</div>';
        const html = tab === 'whatsnew' ? whatsNewHtml() : tab === 'guides' ? await guidesHtml() : aboutHtml();
        if (tab !== infoTab) return;                         // the user switched tab while loading
        body.innerHTML = tabs + html;
        body.querySelectorAll('.info-tab').forEach(b => b.addEventListener('click', () => { infoTab = b.dataset.tab; renderInfo(); }));
        if (tab === 'whatsnew' && wnData && wnData.version) {
            try { localStorage.setItem(SEEN_KEY, wnData.version); } catch (e) {}
            $('navVersion').classList.remove('new');
        }
    }
    async function openInfo(tab) {
        if (!wnData) await loadWhatsNew();
        infoTab = tab;
        $('modalBack').style.display = 'flex';
        renderInfo();
    }
    function closeInfo() { $('modalBack').style.display = 'none'; }
    function initInfo() {
        loadWhatsNew();
        const wn = $('navWhatsNew');
        wn.addEventListener('click', () => openInfo('whatsnew'));
        wn.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); openInfo('whatsnew'); } });
        $('navGuides').addEventListener('click', e => { e.preventDefault(); openInfo('guides'); });
        $('modalX').addEventListener('click', closeInfo);
        $('modalBack').addEventListener('click', e => { if (e.target === $('modalBack')) closeInfo(); });
        document.addEventListener('keydown', e => { if (e.key === 'Escape') closeInfo(); });
    }

    /* ── Level meter of a sound device: peaks in dB below full scale, left and right ── */
    const DB_MIN = -60, GOOD_LOW = -12, GOOD_HIGH = -3;
    const dbPos = db => Math.max(0, Math.min(100, (db - DB_MIN) / -DB_MIN * 100));
    const dbText = db => (db <= -89.9 ? 'silent' : db.toFixed(1).replace('-', '\u2212') + ' dB');

    function makeMeter(box) {
        box.className = 'meter';
        box.textContent = '';
        const rows = ['Left', 'Right'].map(name => {
            const row = el('div', 'meter-row');
            row.appendChild(el('span', 'meter-ch', name));
            const track = el('div', 'meter-track');
            const zone = el('i', 'meter-zone');
            zone.style.left = dbPos(GOOD_LOW) + '%';
            zone.style.width = (dbPos(GOOD_HIGH) - dbPos(GOOD_LOW)) + '%';
            const fill = el('i', 'meter-fill'), hold = el('i', 'meter-hold');
            track.appendChild(zone); track.appendChild(fill); track.appendChild(hold);
            row.appendChild(track);
            const num = el('span', 'meter-num', '\u2014');
            row.appendChild(num);
            box.appendChild(row);
            return { row, fill, hold, num };
        });
        const scale = el('div', 'meter-scale');
        [-60, -48, -36, -24, -12, -3].forEach(db => {
            const t = el('span', null, String(db).replace('-', '\u2212'));
            t.style.left = dbPos(db) + '%';
            scale.appendChild(t);
        });
        box.appendChild(scale);
        const verdict = el('div', 'meter-verdict');
        box.appendChild(verdict);

        /* st: the answer of /api/capture/level, or null. channel: both, left or right. */
        return function update(st, channel) {
            const listening = st && st.active && st.started;
            const used = [channel !== 'right', channel !== 'left'];
            let top = -90;
            rows.forEach((r, i) => {
                r.row.classList.toggle('unused', !used[i]);
                r.row.classList.toggle('clip', !!(listening && st.clip && st.hold_db[i] > -0.2));
                r.fill.style.width = (listening ? dbPos(st.peak_db[i]) : 0) + '%';
                r.hold.style.left = (listening ? dbPos(st.hold_db[i]) : 0) + '%';
                r.hold.hidden = !listening;
                r.num.textContent = listening ? dbText(st.hold_db[i]) : '\u2014';
                if (listening && used[i]) top = Math.max(top, st.hold_db[i]);
            });
            let kind = 'idle', text = 'Not listening.';
            if (st && st.error) { kind = 'bad'; text = st.error; }
            else if (st && st.active && !st.started) text = 'Opening the device\u2026';
            else if (listening) {
                if (st.clip && top > -0.2) { kind = 'bad'; text = 'Too loud: the peaks are cut off. Turn the source down.'; }
                else if (top > GOOD_HIGH) { kind = 'warn'; text = 'Very close to the limit. Turn the source down a little.'; }
                else if (top >= GOOD_LOW) { kind = 'good'; text = 'Good level.'; }
                else if (top >= -24) { kind = 'warn'; text = 'A little quiet, but usable. Raise the source for a better result.'; }
                else if (top >= -50) { kind = 'warn'; text = 'Too quiet. Raise the source, or the gain of this input.'; }
                else { kind = 'warn'; text = 'No signal. Is the cable connected, and is the right input selected on the device?'; }
            }
            verdict.className = 'meter-verdict ' + kind;
            verdict.textContent = text;
        };
    }

    /* ── Start form ── */
    /* The search of the Method card: shows the methods that hold every word typed, in their name,
       their description or the other names of their language. The chosen method stays chosen when
       it is not among them, and a note says so. */
    function initMethodFind(byId) {
        const box = $('methodFind'), note = $('methodFindNote'), grid = $('methods');
        if (!box) return;
        const cards = Array.from(grid.querySelectorAll('.method'));
        const run = () => {
            const words = box.value.toLowerCase().split(/\s+/).filter(Boolean);
            let shown = 0;
            cards.forEach(c => {
                const hit = words.every(w => c.dataset.find.includes(w));
                c.hidden = !hit;
                if (hit) shown++;
            });
            grid.classList.toggle('finding', words.length > 0);
            // a group whose methods are all hidden hides its heading too
            grid.querySelectorAll('.method-group').forEach(g => { g.hidden = !g.querySelector('.method:not([hidden])'); });
            const chosen = grid.querySelector('input[name=profile]:checked');
            const away = chosen && chosen.closest('.method').hidden;
            let text = '';
            if (words.length) {
                text = shown ? shown + ' of ' + cards.length + ' methods.' : 'No method has ' +
                    (words.length > 1 ? 'all of these words' : 'this word') + '. Clear the search to see all ' + cards.length + '.';
                if (away) text += ' The chosen method is still ' + byId[chosen.value].name + '.';
            }
            note.textContent = text;
            note.hidden = !text;
        };
        box.addEventListener('input', run);
        grid.addEventListener('change', run);
        box.addEventListener('keydown', e => {
            if (e.key === 'Enter') {                 // never starts the transcription
                e.preventDefault();
                const left = cards.filter(c => !c.hidden);
                if (box.value.trim() && left.length === 1) {       // one method left: Enter chooses it
                    const radio = left[0].querySelector('input');
                    radio.checked = true;
                    radio.dispatchEvent(new Event('change', { bubbles: true }));
                }
            } else if (e.key === 'Escape' && box.value) {
                e.preventDefault();
                box.value = '';
                run();
            }
        });
    }

    function initStartForm(profiles, reuseSettings, only, picked) {
        const byId = {};
        profiles.forEach(p => { byId[p.id] = p; });
        const radios = document.querySelectorAll('input[name=profile]');
        let first = true;

        function setSelect(id, value) {
            const s = $(id);
            if ([...s.options].some(o => o.value === value)) s.value = value;
        }
        const recall = k => { try { return localStorage.getItem(k); } catch (e) { return null; } };
        const remember = (k, v) => { try { localStorage.setItem(k, v); } catch (e) {} };
        /* The cards of the methods carry the names alone. What the chosen method is for stands
           under the cards; "Descriptions" puts it on every card instead, and that choice is
           remembered in this browser. */
        const methodGrid = $('methods'), methodAbout = $('methodAbout'), methodMore = $('methodMore');
        function showAbout() {
            if (!methodAbout) return;
            methodAbout.textContent = '';
            if (methodGrid.classList.contains('full')) return;
            const p = byId[document.querySelector('input[name=profile]:checked').value];
            methodAbout.appendChild(el('strong', null, p.name));
            methodAbout.appendChild(el('span', null, p.summary));
        }
        if (methodMore) {
            const setFull = full => {
                methodGrid.classList.toggle('full', full);
                methodMore.setAttribute('aria-pressed', full ? 'true' : 'false');
                showAbout();
            };
            methodMore.addEventListener('click', () => {
                const full = !methodGrid.classList.contains('full');
                remember('rt_methods_full', full ? '1' : '');
                setFull(full);
            });
            setFull(recall('rt_methods_full') === '1');
        }
        // Live translation is offered for a live session with a method that has a translation,
        // unless the text is wanted in the language that is spoken: then there is nothing to translate.
        function liveTrState() {
            const p = byId[document.querySelector('input[name=profile]:checked').value];
            const on = !!p.llm && !!p.live_model && !!$('source') && $('source').value === 'live'
                && $('target').value !== (p.language === 'auto' ? $('language').value : p.language);
            $('liveTrField').hidden = !on;
            if (!on) $('liveTr').checked = false;
            $('liveTrModelBox').hidden = !$('liveTr').checked;
        }
        $('liveTr').addEventListener('change', liveTrState);
        // The lines of a transcript that is translated again: offered unless the translation is
        // wanted in the language that is spoken.
        function linesState() {
            if (!$('linesField')) return;
            const on = $('target').value !== $('linesField').dataset.spoken;
            $('linesField').hidden = !on;
            $('linesTr').disabled = !on;
            $('linesModelBox').hidden = !$('linesTr').checked;
        }
        if ($('linesField')) {
            setSelect('linesModel', $('linesModel').dataset.first);
            $('linesTr').addEventListener('change', linesState);
        }
        $('target').addEventListener('change', () => { remember('rt_target', $('target').value); liveTrState(); linesState(); });
        $('language').addEventListener('change', liveTrState);
        $('liveLlmModel').addEventListener('change', () => remember('rt_live_model', $('liveLlmModel').value));
        function apply() {
            const p = byId[document.querySelector('input[name=profile]:checked').value];
            showAbout();
            const keep = first && reuseSettings;         // "Run again": start from that run's settings
            $('contextLbl').textContent = p.context_label;
            $('contextHint').textContent = p.context_hint;
            $('context').placeholder = p.context_placeholder;
            $('llmField').hidden = !p.llm;
            liveTrState();
            if (p.live_model) setSelect('liveLlmModel', recall('rt_live_model') || p.live_model);
            $('llmModelField').hidden = !p.llm;
            $('llmLbl').textContent = p.llm_label;
            // The language of the translation: offered when the method has more than one.
            // The language of an earlier result counts only if that result used it: without a translation
            // it was never chosen, and the one used last is the better guess.
            const tsel = $('target'), wanted = keep && reuseSettings.llm_on && reuseSettings.target ? reuseSettings.target : recall('rt_target');
            tsel.textContent = '';
            (p.targets || []).forEach(t => { const o = el('option', null, t.name); o.value = t.id; tsel.appendChild(o); });
            tsel.hidden = (p.targets || []).length < 2;
            if (wanted && (p.targets || []).some(t => t.id === wanted)) tsel.value = wanted;
            // A method that lets Whisper detect the language also lets it be chosen by hand.
            $('languageField').hidden = p.language !== 'auto';
            setSelect('language', keep && p.language === 'auto' && reuseSettings.language ? reuseSettings.language : 'auto');
            liveTrState();
            linesState();
            $('llmOn').checked = only ? true : keep ? !!reuseSettings.llm_on : p.llm_on;
            $('llmOn').disabled = !!only;                // a transcript translated again: there is nothing else to do
            setSelect('whisperModel', keep ? reuseSettings.whisper_model : p.whisper_model);
            // A model the method offers with a tick box (its file is installed). The box and the list
            // under "Settings of the method" show the same choice.
            const offer = only ? null : p.offer;
            $('offerField').hidden = !offer;
            $('offerLbl').textContent = offer ? offer.label : '';
            $('offerHint').textContent = offer ? offer.hint : '';
            $('offerOn').checked = !!offer && $('whisperModel').value === offer.model;
            setSelect('vadModel', keep ? reuseSettings.vad_model : p.vad_model);
            $('vadThreshold').value = Number(keep ? reuseSettings.vad_threshold : p.vad_threshold).toFixed(2);
            $('prompt').value = keep ? reuseSettings.prompt : p.prompt;
            setSelect('llmModel', keep && reuseSettings.llm_model ? reuseSettings.llm_model : p.llm_model);
            $('llmThinking').checked = keep && reuseSettings.llm_thinking !== undefined ? !!reuseSettings.llm_thinking : p.llm_thinking;
            $('llmThinkTokens').value = keep && reuseSettings.llm_think_tokens !== undefined ? reuseSettings.llm_think_tokens : p.llm_think_tokens;
            $('llmCarry').checked = keep && reuseSettings.llm_carry !== undefined ? !!reuseSettings.llm_carry : p.llm_carry;
            if (keep) $('adv').open = true;
            first = false;
        }
        radios.forEach(r => r.addEventListener('change', apply));
        $('offerOn').addEventListener('change', () => {
            const p = byId[document.querySelector('input[name=profile]:checked').value];
            if (p.offer) setSelect('whisperModel', $('offerOn').checked ? p.offer.model : p.whisper_model);
        });
        $('whisperModel').addEventListener('change', () => {
            const p = byId[document.querySelector('input[name=profile]:checked').value];
            $('offerOn').checked = !!p.offer && $('whisperModel').value === p.offer.model;
        });
        apply();
        initMethodFind(byId);

        /* The station list: what it has on the frequency in the field, to pick from. A pick fills
           in the station and the context and chooses the method for the language. What was typed
           by hand is kept; what an earlier pick filled in is replaced. */
        let skedLookup = () => {};
        (function () {
            const box = $('skedBox'), freq = $('frequency'), station = $('station'), context = $('context');
            if (!box) return;
            const rowsEl = $('skedRows'), title = $('skedTitle'), note = $('skedNote'), all = $('skedAll');
            const STATE = { on: 'on air', maybe: 'maybe', off: '', out: 'not in use' };
            let timer = null, asked = 0, keepNote = '';
            [station, context].forEach(f => f.addEventListener('input', () => { delete f.dataset.auto; }));
            // For the length of a recording: until when a picked entry is on the air.
            const onUntil = r => r.state !== 'on' || r.ends_in == null ? ''
                : ' It is on the air until ' + r.until + ' UTC, another ' + (r.ends_in < 60 ? r.ends_in + ' min'
                    : Math.floor(r.ends_in / 60) + ' h' + (r.ends_in % 60 ? ' ' + (r.ends_in % 60) + ' min' : '')) + '.';
            function chooseMethod(r) {
                if (only || !r.method) return only ? '' : r.why;
                const radio = document.querySelector('input[name=profile][value="' + r.method + '"]');
                if (!radio) return '';
                if (!radio.checked) {
                    radio.checked = true;
                    radio.dispatchEvent(new Event('change', { bubbles: true }));
                }
                if (byId[r.method].language === 'auto') {      // also back to detection after an earlier pick
                    setSelect('language', r.set_language || 'auto');
                    $('language').dispatchEvent(new Event('change'));
                }
                return r.why;
            }
            function use(r, btn) {
                const filled = [];
                [[station, r.station, 'station'], [context, r.context, 'context']].forEach(([f, v, name]) => {
                    if (!f.value.trim() || f.dataset.auto) { f.value = v; f.dataset.auto = '1'; filled.push(name); }
                });
                const why = chooseMethod(r);
                rowsEl.querySelectorAll('.sked-row').forEach(b => b.classList.toggle('picked', b === btn));
                note.textContent = (filled.length ? 'Filled in from the list: ' + filled.join(' and ') + '. '
                    : 'Station and context are kept as you wrote them. ') + why + onUntil(r);
            }
            function draw(d) {
                rowsEl.textContent = '';
                if (!d.ready || d.khz == null) { box.hidden = true; return; }
                box.hidden = false;
                title.textContent = d.rows.length
                    ? 'In the station list near ' + d.frequency + ' kHz (' + d.source + '; it is ' + d.utc + ' UTC)'
                    : 'The station list has nothing within 2 kHz of ' + d.frequency + ' kHz.';
                all.href = box.dataset.page + '?q=' + encodeURIComponent(d.frequency) + '&on=0';   // every time of day, as in this list
                d.rows.forEach(r => {
                    const b = el('button', 'sked-row sk-' + r.state);
                    b.type = 'button';
                    b.title = 'Fill in this station and choose the method for its language';
                    b.appendChild(el('span', 'onair' + (r.state === 'maybe' ? ' maybe' : r.state === 'out' ? ' out' : ''), STATE[r.state]));
                    b.appendChild(el('span', 'sk-time', r.frequency + ' · ' + r.time + (r.days ? ' ' + r.days : '')));
                    b.appendChild(el('span', 'sk-st', r.station));
                    b.appendChild(el('span', null, r.language));
                    b.appendChild(el('span', null, r.to ? '→ ' + r.to : ''));
                    b.addEventListener('click', () => use(r, b));
                    rowsEl.appendChild(b);
                });
                note.textContent = keepNote || (!d.rows.length ? ''
                    : d.found > d.rows.length ? 'The first ' + d.rows.length + ' of ' + d.found + ' entries; Stations shows them all. Pick one to fill in the station and the context' + (only ? '.' : ' and to choose the method for its language.')
                    : 'Pick an entry to fill in the station and the context' + (only ? '.' : ' and to choose the method for its language.'));
                keepNote = '';
            }
            function ask() {
                const text = freq.value.trim(), mine = ++asked;
                if (!text) { box.hidden = true; return; }
                fetch(box.dataset.url + '?f=' + encodeURIComponent(text))
                    .then(r => r.json()).then(d => { if (mine === asked) draw(d); })
                    .catch(() => { if (mine === asked) box.hidden = true; });
            }
            skedLookup = () => { clearTimeout(timer); timer = setTimeout(ask, 350); };
            freq.addEventListener('input', skedLookup);
            if (picked) {                            // came from "Use" on the page Stations: the fields are filled in already
                station.dataset.auto = '1';
                context.dataset.auto = '1';
                keepNote = 'Filled in from the station list: frequency, station and context. ' + chooseMethod(picked) + onUntil(picked);
            }
            if (freq.value.trim()) ask();
        })();

        const input = $('recording'), drop = $('drop');
        if (input) {
            // The frequency a receiver wrote into the file's name is put into its field, unless one was typed.
            const freq = $('frequency'), logHint = $('logHint'), logText = logHint.textContent;
            freq.addEventListener('input', () => { delete freq.dataset.auto; logHint.textContent = logText; });
            const show = () => {
                const f = input.files[0];
                if (!f) return;
                drop.classList.add('has');
                $('dropMain').textContent = f.name;
                $('dropSub').textContent = (f.size / 1048576).toFixed(1) + ' MB. Click to choose another one.';
                if (!freq.value.trim() || freq.dataset.auto) {
                    const khz = frequencyInName(f.name);
                    freq.value = khz == null ? '' : String(khz);
                    if (khz == null) delete freq.dataset.auto; else freq.dataset.auto = '1';
                    logHint.textContent = khz == null ? logText : 'The frequency was read from the name of the file; change it if it is wrong. ' + logText;
                    skedLookup();
                }
            };
            input.addEventListener('change', show);
            ['dragenter', 'dragover'].forEach(n => drop.addEventListener(n, e => { e.preventDefault(); drop.classList.add('over'); }));
            ['dragleave', 'drop'].forEach(n => drop.addEventListener(n, e => { e.preventDefault(); drop.classList.remove('over'); }));
            drop.addEventListener('drop', e => {
                if (e.dataTransfer.files.length) { input.files = e.dataTransfer.files; show(); }
            });
        }
        /* Where the recording comes from: a file, or a sound device of the machine. */
        const source = $('source'), devSel = $('device');
        const meter = $('startMeter') ? makeMeter($('startMeter')) : null;
        const pageName = Math.random().toString(36).slice(2, 10);   // tells two open start pages apart
        let levelTimer = null, otherRecording = false;
        const SRC_TEXT = {
            file: only ? { button: only, sending: 'Starting…',        // only: the name of the button, as the result page has it
                           hint: 'The page moves on to the new result and shows the text as it is written.' }
                       : { button: 'Start transcription', sending: 'Sending the recording…',
                           hint: 'The page moves on to the result and shows the text as it is written.' },
            device: { button: 'Start recording', sending: 'Starting the recording…',
                      hint: 'The page moves on and shows the recording. The transcription starts when the recording ends.',
                      about: 'Records first, then transcribes the whole recording at once. This is the more accurate way.',
                      length: 'The recording ends by itself after this time, %MAX% minutes at most. It can be ended earlier on the next page.' },
            live: { button: 'Start live transcription', sending: 'Starting…',
                    hint: 'The page moves on and shows the text a few seconds behind the audio.',
                    about: 'Transcribes while it listens, piece by piece, and records at the same time unless Text only is ticked below. The graphics card is taken for the whole session, so other jobs wait. A translation, if ticked below, is made when the session ends.',
                    length: 'The session ends by itself after this time, %MAX% minutes at most. It can be ended earlier on the next page.' },
        };
        function startState() {
            const b = $('startBtn'), kind = source ? source.value : 'file', dev = kind !== 'file';
            b.textContent = SRC_TEXT[kind].button;
            b.disabled = dev && (!devSel || !devSel.value || otherRecording);
            $('startHint').textContent = SRC_TEXT[kind].hint;
        }
        async function pollLevel() {
            levelTimer = null;
            if (!meter || source.value === 'file' || document.hidden) return;
            let st = null;
            if (devSel.value) {
                try {
                    st = await (await fetch('/api/capture/level', {
                        method: 'POST', cache: 'no-store', headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ device: devSel.value, page: pageName }) })).json();
                } catch (e) { st = { error: 'No connection to the program.' }; }
            }
            otherRecording = !!(st && st.recording);
            const note = $('deviceNote');
            if (otherRecording) {
                note.textContent = '';
                const a = el('a', null, 'A recording is running');
                a.href = '/job/' + st.job_id;
                note.appendChild(a);
                note.appendChild(document.createTextNode('. A second one can start when it has ended. '));
            } else if (devSel.options.length) note.textContent = '';
            meter(st, $('recChannel').value);
            startState();
            if (!levelTimer) levelTimer = setTimeout(pollLevel, 250);
        }
        function setSource(kind) {
            if (kind === 'live' && $('srcTabLive').disabled) kind = 'device';
            source.value = kind;
            const dev = kind !== 'file';
            $('srcFile').hidden = dev;
            $('srcDevice').hidden = !dev;
            [['srcTabFile', 'file'], ['srcTabDevice', 'device'], ['srcTabLive', 'live']].forEach(([id, k]) => {
                $(id).classList.toggle('on', k === kind);
                $(id).setAttribute('aria-selected', k === kind ? 'true' : 'false');
            });
            if (dev && $('srcHint')) {
                $('srcHint').textContent = SRC_TEXT[kind].about;
                $('lengthHint').textContent = SRC_TEXT[kind].length.replace('%MAX%', $('lengthHint').dataset.max);
            }
            if (input) input.required = !dev;
            if ($('liveTextOnlyField')) $('liveTextOnlyField').hidden = kind !== 'live';
            startState();
            liveTrState();
            if (dev && !levelTimer) pollLevel();
        }
        async function refreshDevices() {
            let list = [], why = '';
            try {
                const d = await (await fetch('/api/capture/devices', { cache: 'no-store' })).json();
                list = d.devices || []; why = d.why_none || '';
            } catch (e) { return; }
            const was = devSel.value;
            devSel.textContent = '';
            list.forEach(d => { const o = el('option', null, d.label + ' (' + d.id + ')'); o.value = d.id; devSel.appendChild(o); });
            if (list.some(d => d.id === was)) devSel.value = was;
            $('deviceNote').textContent = list.length ? '' : (why || 'No input was found. Connect the device, then look again. ');
            startState();
        }
        if (source) {
            $('srcTabFile').addEventListener('click', () => { setSource('file'); remember('rt_source', 'file'); });
            $('srcTabDevice').addEventListener('click', () => { setSource('device'); remember('rt_source', 'device'); });
            $('srcTabLive').addEventListener('click', () => { setSource('live'); remember('rt_source', 'live'); });
            if (devSel) {
                // The input socket and gain of the chosen device, read from the machine and set from here.
                let gainTimer = null;
                function showMixer(mx) {
                    $('mixerBox').hidden = !mx;
                    if (!mx) return;
                    const ss = $('mixerSource'), src = mx.source;
                    $('mixerSourceField').hidden = !src;
                    if (src) {
                        ss.textContent = '';
                        src.items.forEach(i => { const o = el('option', null, i); o.value = i; ss.appendChild(o); });
                        ss.value = src.current;
                    }
                    const g = mx.gain;
                    $('mixerGainField').hidden = !g;
                    if (g) {
                        const r = $('mixerGain');
                        if (document.activeElement !== r) { r.min = g.min; r.max = g.max; r.value = g.value; }
                        $('mixerGainText').textContent = g.value + ' of ' + g.max + (g.db != null ? ' (' + (g.db >= 0 ? '+' : '\u2212') + Math.abs(g.db).toFixed(1) + ' dB)' : '') + (g.on ? '' : ', switched off');
                    }
                    const note = $('mixerNote');
                    note.textContent = '';
                    [mx.note, mx.hint].filter(Boolean).forEach(t => { const b = el('strong', null, t + ' '); note.appendChild(b); });
                }
                async function loadMixer() {
                    if (!devSel.value) { showMixer(null); return; }
                    try { showMixer((await (await fetch('/api/capture/mixer?device=' + encodeURIComponent(devSel.value), { cache: 'no-store' })).json()).mixer); }
                    catch (e) { showMixer(null); }
                }
                async function setMixer(change) {
                    try {
                        const r = await fetch('/api/capture/mixer', { method: 'POST', headers: { 'Content-Type': 'application/json' },
                            body: JSON.stringify(Object.assign({ device: devSel.value }, change)) });
                        if (r.ok) showMixer((await r.json()).mixer);
                    } catch (e) {}
                }
                $('mixerSource').addEventListener('change', () => setMixer({ source: $('mixerSource').value }));
                $('mixerGain').addEventListener('input', () => {
                    $('mixerGainText').textContent = $('mixerGain').value + ' of ' + $('mixerGain').max;
                    clearTimeout(gainTimer);
                    gainTimer = setTimeout(() => setMixer({ gain: Number($('mixerGain').value) }), 180);
                });
                devSel.addEventListener('change', loadMixer);
                // Monitoring: the input played to an output of the machine, so that it can be heard.
                let volumeTimer = null;
                function showMonitor(mo) {
                    $('monitorBox').hidden = !mo || !mo.outputs.length;
                    if (!mo || !mo.outputs.length) return;
                    const os = $('monitorOutput');
                    os.textContent = '';
                    mo.outputs.forEach(o => { const e = el('option', null, o.label); e.value = o.id; os.appendChild(e); });
                    os.value = mo.output;
                    $('monitorOn').checked = mo.on;
                    $('monitorOn').disabled = !mo.available;
                    const v = mo.volume;
                    $('monitorVolumeField').hidden = !v;
                    if (v) {
                        if (document.activeElement !== $('monitorVolume')) $('monitorVolume').value = v.pct;
                        $('monitorVolumeText').textContent = v.pct + ' %' + (v.muted ? ', muted' : '');
                    }
                    const note = $('monitorNote');
                    note.textContent = '';
                    const say = !mo.available ? 'The program aplay was not found on this machine (package alsa-utils).'
                        : mo.error ? mo.error
                        : mo.on && mo.playing ? 'Playing now.'
                        : mo.on ? 'It starts with the level meter.' : '';
                    if (say) note.appendChild(el('strong', null, say + ' '));
                }
                async function loadMonitor() {
                    if (!devSel.value) { showMonitor(null); return; }
                    try { showMonitor((await (await fetch('/api/capture/monitor?device=' + encodeURIComponent(devSel.value), { cache: 'no-store' })).json()).monitor); }
                    catch (e) { showMonitor(null); }
                }
                async function setMonitor(change) {
                    try {
                        const r = await fetch('/api/capture/monitor', { method: 'POST', headers: { 'Content-Type': 'application/json' },
                            body: JSON.stringify(Object.assign({ device: devSel.value }, change)) });
                        if (r.ok) showMonitor((await r.json()).monitor);
                        // aplay needs a moment to say that it cannot play: look once more.
                        setTimeout(loadMonitor, 1200);
                    } catch (e) {}
                }
                $('monitorOn').addEventListener('change', () => setMonitor({ on: $('monitorOn').checked }));
                $('monitorOutput').addEventListener('change', () => setMonitor({ output: $('monitorOutput').value }));
                $('monitorVolume').addEventListener('input', () => {
                    $('monitorVolumeText').textContent = $('monitorVolume').value + ' %';
                    clearTimeout(volumeTimer);
                    volumeTimer = setTimeout(() => setMonitor({ volume: Number($('monitorVolume').value) }), 180);
                });
                devSel.addEventListener('change', loadMonitor);
                $('srcTabDevice').addEventListener('click', () => setTimeout(loadMonitor, 700));
                $('srcTabLive').addEventListener('click', () => setTimeout(loadMonitor, 700));
                setTimeout(loadMonitor, 700);
                /* The sidebar's check found the input changed: read it again here, which also sets it back. */
                let inputWasOk = true;
                document.addEventListener('kuulotin-input', e => {
                    const inp = e.detail, ok = !inp || inp.ok;
                    if (ok !== inputWasOk && source.value !== 'file') {
                        refreshDevices().then(() => {
                            /* A device that came back is chosen again, if it was the one in use. */
                            const want = [recall('rt_device'), inp && inp.card ? inp.card + ':0' : null]
                                .find(v => v && [...devSel.options].some(o => o.value === v));
                            if (ok && want && inp && want.indexOf(inp.card + ':') === 0) devSel.value = want;
                            loadMixer();
                        });
                    }
                    inputWasOk = ok;
                });
                $('srcTabDevice').addEventListener('click', loadMixer);
                $('srcTabLive').addEventListener('click', loadMixer);
                const d = recall('rt_device'), c = recall('rt_channel'), m = parseFloat(recall('rt_minutes'));
                if (d && [...devSel.options].some(o => o.value === d)) devSel.value = d;
                if (c) setSelect('recChannel', c);
                if (m > 0) $('recMinutes').value = wholeMinutes(m);
                devSel.addEventListener('change', () => remember('rt_device', devSel.value));
                $('recChannel').addEventListener('change', () => remember('rt_channel', $('recChannel').value));
                $('recMinutes').addEventListener('change', () => {
                    // Whole minutes only: the arrows then step 5, 6, 7 and never 5.1, 6.1.
                    const v = parseFloat($('recMinutes').value);
                    if (v > 0) $('recMinutes').value = wholeMinutes(v);
                    remember('rt_minutes', $('recMinutes').value);
                });
                $('liveTextOnly').checked = recall('rt_text_only') === '1';
                $('liveTextOnly').addEventListener('change', () => remember('rt_text_only', $('liveTextOnly').checked ? '1' : '0'));
                $('deviceRefresh').addEventListener('click', e => { e.preventDefault(); refreshDevices(); });
                document.addEventListener('visibilitychange', () => { if (!document.hidden && !levelTimer) pollLevel(); });
                loadMixer();
            }
            setSource(['device', 'live'].indexOf(recall('rt_source')) >= 0 ? recall('rt_source') : 'file');
        }
        $('startForm').addEventListener('submit', () => {
            const b = $('startBtn');
            b.disabled = true;
            b.textContent = SRC_TEXT[source ? source.value : 'file'].sending;
        });
    }

    // Copy buttons: a text goes to the clipboard, without a download.
    // The clipboard of the browser is open to pages served over https or from the machine itself;
    // a page read over the home network gets the older way, through a text field off the screen.
    async function toClipboard(text) {
        try {
            if (navigator.clipboard && window.isSecureContext) { await navigator.clipboard.writeText(text); return true; }
        } catch (e) {}
        const ta = document.createElement('textarea');
        ta.value = text;
        ta.setAttribute('readonly', '');
        ta.style.cssText = 'position:fixed;top:0;left:0;width:1px;height:1px;opacity:0';
        document.body.appendChild(ta);
        ta.select();
        let ok = false;
        try { ok = document.execCommand('copy'); } catch (e) {}
        ta.remove();
        return ok;
    }

    /* ── Status page: the whole page as text, to the clipboard ── */
    function initStatus() {
        const btn = $('statusCopy');
        if (!btn) return;
        btn.addEventListener('click', async () => {
            let ok = false;
            try {
                const r = await fetch(btn.dataset.url, { cache: 'no-store' });
                if (r.ok) ok = await toClipboard(await r.text());
            } catch (e) {}
            const was = 'Copy as text';
            btn.textContent = ok ? 'Copied' : 'Not copied';
            btn.classList.toggle('done', ok);
            setTimeout(() => { btn.textContent = was; btn.classList.remove('done'); }, 1600);
        });
    }

    /* ── Result page ── */
    function initJob(jobId) {
        const player = $('player');
        let shown = 0, audioSet = false, timer = null, lastSegs = [], recMeter = null, archiveBytes = 0;
        // A result without audio: a session kept as text only, or a result that was archived.
        const gone = job => !!(job.no_audio || job.archived || job.translate_of);
        const whyGone = job => job.archived ? 'The audio has been archived.'
            : job.translate_of ? 'The audio is with the result this one was made from.' : 'The audio was not recorded.';

        // The frequency and the station: two optional notes, saved without loading the page anew.
        $('logForm').addEventListener('submit', async e => {
            e.preventDefault();
            const note = $('logNote'), btn = $('logSave');
            btn.disabled = true;
            let said = 'It could not be saved: the page did not reach the server.', bad = true;
            try {
                const r = await fetch($('logForm').dataset.url, { method: 'POST', headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ frequency: $('logFrequency').value, station: $('logStation').value }) });
                const d = await r.json();
                if (r.ok && d.ok) {
                    $('logFrequency').value = (d.frequency_text || '').replace(' kHz', '');
                    $('logStation').value = d.station || '';
                    $('logLine').textContent = (d.frequency_text ? ' · ' + d.frequency_text : '') + (d.station ? ' · ' + d.station : '');
                    said = d.frequency_text || d.station ? 'Saved.' : 'Saved: nothing is noted.';
                    bad = false;
                } else said = d.error || 'It could not be saved.';
            } catch (err) { /* said as above */ }
            note.textContent = said;
            note.classList.toggle('bad', bad);
            btn.disabled = false;
        });

        // Newest line: the list goes to its end and follows again, and the page is moved so that the
        // lower edge of the transcript card is at the lower edge of the window. The button is there
        // for the whole session, and is marked while the list is scrolled back and does not follow.
        $('followBtn').addEventListener('click', () => {
            const box = $('segs'), page = box.closest('.page'), card = box.closest('.card');
            box.scrollTop = box.scrollHeight;
            $('followBtn').classList.remove('paused');
            if (page && card) {
                const still = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
                page.scrollBy({ top: card.getBoundingClientRect().bottom - page.getBoundingClientRect().bottom + 10, behavior: still ? 'auto' : 'smooth' });
            }
        });
        $('segs').addEventListener('scroll', () => {
            const box = $('segs');
            if (box.classList.contains('live'))
                $('followBtn').classList.toggle('paused', box.scrollHeight - box.scrollTop - box.clientHeight >= 48);
        });
        $('discardForm').addEventListener('submit', e => {
            if (!confirm('Throw this recording away? Nothing of it is kept.')) e.preventDefault();
        });
        // Moving the end of a running recording later or earlier: sent without loading the page anew.
        $('extendBox').addEventListener('click', async e => {
            const btn = e.target.closest('button[data-minutes]');
            if (!btn || btn.disabled) return;
            const body = new FormData();
            body.append('minutes', btn.dataset.minutes);
            let said = '';
            try {
                const r = await fetch($('extendBox').dataset.url, { method: 'POST', body });
                if (!r.ok) said = r.status === 409 ? 'That could not be done: the recording has ended, or less time is left than that.' : 'The time could not be changed.';
            } catch (err) { said = 'The time could not be changed: no answer from Kuulotin.'; }
            if (said) $('recHint').textContent = said;
            clearTimeout(timer);
            load();
        });

        $('deleteForm').addEventListener('submit', e => {
            if (!confirm($('deleteForm').dataset.archived ? 'Delete this archived result with its texts from the server?'
                                                          : 'Delete this result and its recording from the server?')) e.preventDefault();
        });
        $('archiveForm').addEventListener('submit', e => {
            if (!confirm(archiveBytes
                ? 'Archive this result? Its audio (' + sizeText(archiveBytes) + ') is deleted from the server and cannot be brought back. The transcript, the translation and the summary are kept.'
                : 'Move this result to the Archive? It has no audio; its texts are kept.')) e.preventDefault();
        });

        // results made before the field llm_stopped existed say it in their warning
        const llmStopped = job => !!job.llm_stopped || /^The (translation|tidying) was stopped\.$/.test(job.warning || '');

        function renderSteps(job) {
            const box = $('steps');
            box.textContent = '';
            const order = job.steps.live ? (job.no_audio ? ['live', 'llm'] : ['live', 'audio', 'llm'])
                        : (job.steps.record ? ['record'] : []).concat(['audio', 'whisper'], job.steps.lines ? ['lines'] : [], ['llm']);
            order.forEach(name => {
                const st = job.steps[name], cap = job.capture;
                // a step the user stopped is not a failed one: the whole job, or the translation alone
                const halted = st.state === 'error' && (!!job.stopped || (name === 'llm' && llmStopped(job)));
                const d = el('div', 'step ' + (halted ? 'stopped' : st.state));
                d.appendChild(el('div', 'step-name', name === 'llm' && job.settings.llm_title ? 'Tidying the text' : STEP_NAMES[name]));
                let text = '';
                if (st.state === 'wait') text = job.status === 'recorded' || (name === 'llm' && job.llm_later && job.status === 'done') ? 'Not started' : 'Waiting';
                else if (st.reused) text = 'From the earlier result';
                else if (st.state === 'skip') text = 'Not asked for';
                else if (st.state === 'error') text = halted ? 'Stopped' : name === 'lines' && st.note ? st.note : 'Failed';
                else if (st.state === 'done' && name === 'record') text = clock(st.seconds) + ' recorded';
                else if (st.state === 'done' && name === 'live') text = clock(st.audio_s) + ' heard · ' + st.lines + (st.lines === 1 ? ' line' : ' lines');
                else if (name === 'live') {
                    text = st.note || (cap ? clock(cap.seconds) + ' of ' + clock(cap.limit_s) : 'Starting');
                    if (st.listening) text += ' · ' + (st.lines || 0) + (st.lines === 1 ? ' line' : ' lines') +
                        (st.waiting > 1 ? ' · ' + st.waiting + ' pieces waiting' : '') +
                        (st.tr_on ? ' · ' + (job.settings.live_target_name || job.settings.target_name || 'English') + ' for ' + (st.tr_done || 0) : '');
                }
                else if (st.state === 'done') {
                    text = 'Done in ' + took(st.seconds);
                    if (name === 'whisper' && job.speed) text += ' · ' + job.speed + ' × real time';
                    if (name === 'lines') text += ' · ' + st.lines + ' of ' + st.total + ' lines';
                } else if (name === 'record') {
                    text = cap ? clock(cap.seconds) + ' of ' + clock(cap.limit_s) : 'Running';
                } else if (name === 'whisper') {
                    text = st.note || (job.audio_seconds ? clock(st.progress * job.audio_seconds) + ' of ' + clock(job.audio_seconds) : 'Running');
                } else if (name === 'lines') {
                    text = st.note || (st.asked || 0) + ' of ' + (st.total || 0) + ' lines';
                } else if (name === 'llm') {
                    text = st.note || 'Running';
                    if (st.thinking && text.indexOf('Thinking') >= 0) text += ' · ' + st.thinking + ' characters of reasoning';
                    else if (st.chars) text += ' · ' + st.chars + ' characters';
                } else text = 'Running';
                d.appendChild(el('div', 'step-state', text));
                if ((name === 'whisper' || name === 'record' || name === 'live' || name === 'lines') && st.state !== 'skip' && !st.reused) {
                    const bar = el('div', 'bar'), fill = el('i');
                    const part = name === 'whisper' ? st.progress || 0 : name === 'lines' ? (st.total ? (st.asked || 0) / st.total : 0)
                               : (cap && cap.limit_s ? cap.seconds / cap.limit_s : 0);
                    fill.style.width = Math.round((st.state === 'done' ? 1 : part) * 100) + '%';
                    bar.appendChild(fill);
                    d.appendChild(bar);
                }
                box.appendChild(d);
            });
        }

        /* One line under the steps: how long the work on this recording took in all. */
        function renderTotal(job) {
            const box = $('totalLine'), t = job.timing || {};
            box.textContent = '';
            const live = !!job.steps.live, llm = job.steps.llm || {};
            const done = job.status === 'done' || job.status === 'error';
            const listening = job.status === 'recording' || (job.status === 'running' && job.step === 'live');
            if (t.work != null && done) {
                const what = job.status === 'error' ? 'Worked on it for '
                    : live ? (llm.state === 'done' ? (job.settings.llm_title ? 'Tidied after the session in ' : 'Translated after the session in ') : 'Finished after the session in ')
                    : job.translate_of ? (job.settings.llm_title ? 'Tidied again in ' : 'Translated again in ')
                    : llm.state === 'done' ? (job.settings.llm_title ? 'Transcribed and tidied in ' : 'Transcribed and translated in ') : 'Transcribed in ';
                box.appendChild(document.createTextNode(what));
                box.appendChild(el('b', null, tookLong(t.work)));
                box.appendChild(document.createTextNode(job.status === 'error' ? ' before it stopped.' : job.audio_seconds
                    ? ' for ' + clock(job.audio_seconds) + ' of audio' +
                      (t.ratio != null ? ', ' + (t.ratio < 10 ? t.ratio.toFixed(1) : Math.round(t.ratio)) + ' times its length.' : '.')
                    : '.'));
            } else if (t.work != null && job.status === 'running' && !listening) {
                box.appendChild(document.createTextNode('Working on it for '));
                box.appendChild(el('b', null, tookLong(t.work)));
                box.appendChild(document.createTextNode(' so far.'));
            }
            const more = [];
            if (!listening && t.record != null) more.push((live ? 'listening ' : 'recording ') + tookLong(t.record));
            if (!listening && t.wait != null && t.wait >= 5) more.push('waited ' + tookLong(t.wait) + ' for its turn');
            if (done && t.whole != null && more.length) more.push(tookLong(t.whole) + ' from start to end');
            if (more.length && box.childNodes.length) box.appendChild(el('span', 'sub', ' Besides that: ' + more.join(', ') + '.'));
            box.hidden = !box.childNodes.length;
        }

        /* The view of a live session. Two choices of the reader, kept in this browser: the transcript
           over both columns with larger letters, and colours for the lines of the transcript and of
           the live translation. While the session runs the page opens as the reader last had it.
           When the session ends the page goes back to its two cards by itself, which also tells
           the reader that the translation has begun. From then on Wide view is a choice for the
           open page only: ticked again, it brings back the wide view, during the translation or on
           the finished result. The colours are not touched by the end of the session: they stay
           as chosen, in the two cards as well, on every result of a live session. */
        const viewRecall = k => { try { return localStorage.getItem(k); } catch (e) { return null; } };
        const viewKeep = (k, v) => { try { localStorage.setItem(k, v); } catch (e) {} };
        let viewJob = null, viewLive = false, viewReady = false, viewAfter = false;
        function liveView(job, liveNow) {
            viewJob = job; viewLive = liveNow;
            const grid = $('resultGrid'), box = $('segs');
            const keepEnd = fn => {                 // the newest line stays in view over a change of size
                const atEnd = box.scrollHeight - box.scrollTop - box.clientHeight < 48;
                fn();
                if (viewLive && atEnd) box.scrollTop = box.scrollHeight;
            };
            if (!viewReady) {
                viewReady = true;
                $('liveColours').checked = viewRecall('rt_live_colours') === '1';
                [['liveCx', 'rt_live_cx'], ['liveCe', 'rt_live_ce']].forEach(([id, key]) => {
                    const v = viewRecall(key);
                    if (v && Array.from($(id).options).some(o => o.value === v)) $(id).value = v;
                    $(id).addEventListener('change', () => { viewKeep(key, $(id).value); liveView(viewJob, viewLive); });
                });
                $('liveWide').addEventListener('change', () => keepEnd(() => {
                    if (viewLive) viewKeep('rt_live_wide', $('liveWide').checked ? '1' : '');
                    else viewAfter = $('liveWide').checked;
                    if ($('liveWide').checked) trWide = false;      // one of the two cards is wide, not both
                    liveView(viewJob, viewLive);
                    trView();
                }));
                $('liveColours').addEventListener('change', () => keepEnd(() => {
                    viewKeep('rt_live_colours', $('liveColours').checked ? '1' : '');
                    liveView(viewJob, viewLive);
                }));
            }
            // after the session: only for a session that left lines to read; and for a transcript
            // translated again whose lines were translated too
            const after = !liveNow && (!!job.steps.live || !!job.steps.lines) && (job.segments || []).length > 0;
            const wide = liveNow ? viewRecall('rt_live_wide') === '1' : after && viewAfter;
            const colours = (liveNow || after) && $('liveColours').checked;
            $('liveTools').hidden = !(liveNow || after);
            $('liveWide').checked = wide;
            grid.classList.toggle('wide', wide);
            $('liveColourBox').hidden = !colours;
            $('liveCeBox').hidden = !(job.settings.live_translate || (job.segments || []).some(s => s.en));
            $('liveWideNote').hidden = !(after && wide && job.settings.llm_on);
            if (colours) {
                box.dataset.cx = $('liveCx').value;
                box.dataset.ce = $('liveCe').value;
            } else {
                delete box.dataset.cx;
                delete box.dataset.ce;
            }
        }

        /* The view of the translation, or of the text a method tidies. A colour and a size of the
           letters, kept in this browser and used for every result; and the text over the whole
           width, the transcript card out of the way, which holds for the open page only. The row
           is there as soon as the card has text. */
        let trWide = false, trHas = false, trReady = false;
        function trView(has) {
            if (has !== undefined) trHas = has;
            const text = $('english');
            if (!trReady) {
                trReady = true;
                [['trColour', 'rt_tr_colour', 'c'], ['trSize', 'rt_tr_size', 's']].forEach(([id, key]) => {
                    const v = viewRecall(key);
                    if (v && Array.from($(id).options).some(o => o.value === v)) $(id).value = v;
                    $(id).addEventListener('change', () => { viewKeep(key, $(id).value); trView(); });
                });
                $('trWide').addEventListener('change', () => {
                    trWide = $('trWide').checked;
                    if (trWide) viewAfter = false;                  // one of the two cards is wide, not both
                    if (viewJob) liveView(viewJob, viewLive);
                    trView();
                });
            }
            const wide = trHas && trWide && !viewLive;
            $('trTools').hidden = !trHas;
            $('trWide').checked = wide;
            $('trWideNote').hidden = !wide;
            $('resultGrid').classList.toggle('wide-tr', wide);
            if ($('trColour').value) text.dataset.c = $('trColour').value; else delete text.dataset.c;
            if ($('trSize').value) text.dataset.s = $('trSize').value; else delete text.dataset.s;
        }

        /* The view of the summary, or of the whole text translated: a colour and a size of the
           letters, chosen apart from those of the translation and kept in this browser. The card
           already has the whole width of the page, so it has no wide view. */
        let sumReady = false;
        function sumView(has) {
            const text = $('summaryText');
            if (!sumReady) {
                sumReady = true;
                [['sumColour', 'rt_sum_colour'], ['sumSize', 'rt_sum_size']].forEach(([id, key]) => {
                    const v = viewRecall(key);
                    if (v && Array.from($(id).options).some(o => o.value === v)) $(id).value = v;
                    $(id).addEventListener('change', () => { viewKeep(key, $(id).value); sumView(!$('summaryText').hidden); });
                });
            }
            $('sumTools').hidden = !has;
            if ($('sumColour').value) text.dataset.c = $('sumColour').value; else delete text.dataset.c;
            if ($('sumSize').value) text.dataset.s = $('sumSize').value; else delete text.dataset.s;
        }

        function renderSegs(job) {
            const box = $('segs'), segs = job.segments || [];
            const live = !!job.steps.live, done = (job.steps.live || job.steps.whisper).state === 'done';
            // During a live session the list has its own scrolling area, sized to the window, and stays
            // at its end so that the newest line is in view. Scrolling up to read back pauses that;
            // scrolling back to the end, or the button, takes it up again.
            const liveNow = live && !done && (job.status === 'running' || job.status === 'queued');
            box.classList.toggle('live', liveNow);
            liveView(job, liveNow);
            $('followBtn').hidden = !liveNow;
            const atEnd = box.scrollHeight - box.scrollTop - box.clientHeight < 48;
            // While Whisper runs lines are only added; at the end the list is rebuilt once,
            // because the final list comes from the subtitle file and can differ slightly.
            if (done && box.dataset.final !== '1') { box.textContent = ''; shown = 0; box.dataset.final = '1'; }
            if (segs.length && shown === 0) box.textContent = '';
            for (; shown < segs.length; shown++) {
                const s = segs[shown];
                const row = el('div', 'seg');
                const t = el(gone(job) ? 'span' : 'button', 'seg-t' + (gone(job) ? ' plain' : ''), clock(s.t0));
                if (gone(job)) {
                    t.title = (job.archived || job.translate_of ? 'Time in the recording. ' : 'Time in the session. ') + whyGone(job);
                } else {
                    t.type = 'button';
                    t.title = 'Play from here';
                    t.addEventListener('click', () => { player.currentTime = s.t0; player.play(); });
                }
                row.appendChild(t);
                if (s.pause != null) {           // the session was continued here
                    row.classList.add('cont');
                    row.dataset.cont = 'Continued after a pause of ' + tookLong(s.pause);
                }
                const body = el('div', 'seg-b');
                const tx = el('div', 'seg-x', s.text);
                tx.dir = 'auto';                 // Arabic runs from right to left
                body.appendChild(tx);
                row.appendChild(body);
                box.appendChild(row);
            }
            // The English of a live translation arrives after its line: add it where it is missing.
            if (job.settings.live_translate || segs.some(s => s.en)) {
                const rows = box.children;
                for (let i = 0; i < segs.length && i < rows.length; i++) {
                    const body = rows[i].lastElementChild;
                    if (segs[i].en && body && body.children.length < 2) {
                        const en = el('div', 'seg-en', segs[i].en);
                        en.lang = job.settings.live_target || job.settings.target || 'en';
                        body.appendChild(en);
                    }
                }
            }
            if (liveNow) {
                if (atEnd) box.scrollTop = box.scrollHeight;
                $('followBtn').classList.toggle('paused', !atEnd);
            }
            if (live && !segs.length && job.status === 'running' && box.firstElementChild && box.firstElementChild.classList.contains('waiting'))
                box.firstElementChild.textContent = 'The text appears here a few seconds after it is spoken.';
            if (!segs.length && job.status === 'error') { box.textContent = ''; box.appendChild(el('div', 'waiting', 'No transcript was made.')); }
            if (!segs.length && job.status === 'recorded') { box.textContent = ''; box.appendChild(el('div', 'waiting', 'Not transcribed yet.')); }
            lastSegs = segs;
            if (segs.length) {
                // Words are counted where a script puts spaces between them. Chinese, Japanese, Thai and
                // the like do not, so for them the count of characters has to do.
                let chars = 0, words = 0, dense = 0;
                for (const s of segs) {
                    const t = s.text.trim();
                    chars += s.text.length;
                    if (t) words += t.split(/\s+/).length;
                    dense += (t.match(/[\u0E00-\u0EFF\u1000-\u109F\u1780-\u17FF\u2E80-\uA4CF\uF900-\uFAFF\uFF66-\uFF9F]/g) || []).length;
                }
                $('segCount').textContent = segs.length + ' lines · ' + (dense * 3 < chars ? words + ' words · ' : '') + chars + ' characters';
            }
        }

        const copyText = {
            copyTranscript: () => [...$('segs').querySelectorAll('.seg-x')].map(x => x.textContent.trim()).filter(Boolean).join('\n'),
            copyLlm: () => $('english').querySelector('.waiting') ? '' : $('english').innerText.trim(),   // not the line that says it is still to come
            copySummary: () => $('summaryText').innerText.trim(),
        };
        Object.keys(copyText).forEach(id => $(id).addEventListener('click', async () => {
            const btn = $(id), text = copyText[id]();
            const ok = !!text && await toClipboard(text + '\n');
            btn.textContent = ok ? 'Copied' : 'Not copied';
            clearTimeout(btn.timer);
            btn.timer = setTimeout(() => { btn.textContent = 'Copy'; }, 1600);
        }));
        function showCopy() {
            $('copyTranscript').hidden = !$('segs').querySelector('.seg-x');
            $('copyLlm').hidden = !copyText.copyLlm();
            $('copySummary').hidden = $('summaryText').hidden || !$('summaryText').innerText.trim();
        }

        // Search in the texts of this result. The rules are those of the search on the Results page
        // (core/search.py): every word is a whole word, "..." keeps words together, * stands for any
        // letters and ? for one; scripts written without spaces are found anywhere.
        const FIND_W = '\\p{L}\\p{N}\\p{M}_';
        const FIND_DENSE = '\\u0E00-\\u0EFF\\u1000-\\u109F\\u1780-\\u17FF\\u{2E80}-\\u{10FFFF}';   // scripts written without spaces
        const spaced = ch => {
            const c = ch.codePointAt(0);
            return !((c >= 0x0E00 && c <= 0x0EFF) || (c >= 0x1000 && c <= 0x109F) || (c >= 0x1780 && c <= 0x17FF) || c >= 0x2E80);
        };
        function findWord(word) {
            let chars = [...word.replace(/\*+/g, '*')];
            if (!chars.some(ch => ch !== '*' && ch !== '?')) return '';
            if (!chars.every(spaced)) chars = chars.filter(ch => ch !== '*');
            // a word ends where no letter of a script with spaces follows: Chinese beside it does not count
            const letter = '(?![' + FIND_DENSE + '])[' + FIND_W + ']';
            let stars = 0, out = '';
            for (const ch of chars) {
                if (ch === '*') out += ++stars <= 3 ? '(?:' + letter + '){0,40}' : '';
                else if (ch === '?') out += '(?:' + letter + ')';
                else out += ch.replace(/[\\^$.*+?()[\]{}|\/]/g, '\\$&');
            }
            const edge = ch => ch === '*' || ch === '?' || (/[\p{L}\p{N}]/u.test(ch) && spaced(ch));
            return (edge(chars[0]) ? '(?<!' + letter + ')' : '') + out + (edge(chars[chars.length - 1]) ? '(?!' + letter + ')' : '');
        }
        function findTerms(query) {
            const terms = [];
            query = query.normalize('NFC').slice(0, 200).replace(/[“”„]/g, '"');
            for (const m of query.matchAll(/"([^"]*)"|(\S+)/g)) {
                const words = (m[1] != null ? m[1].split(/\s+/) : [m[2].replace(/"/g, '')]).map(findWord).filter(Boolean);
                if (!words.length) continue;
                try { terms.push(new RegExp(words.join('[^\\p{L}\\p{N}_]{1,4}'), 'giu')); } catch (e) {}
                if (terms.length === 8) break;
            }
            return terms;
        }
        let findMarks = [], findCur = -1, findFirst = true;
        const findRoots = () => [$('segs'), $('english'), $('summaryText'), $('corrections')];
        function clearFind() {
            for (const root of findRoots()) {
                const marks = root.querySelectorAll('mark.spot');
                if (!marks.length) continue;
                marks.forEach(m => m.replaceWith(document.createTextNode(m.textContent)));
                root.normalize();
            }
        }
        function showFind(jump) {
            const n = findMarks.length;
            document.querySelectorAll('mark.spot.cur').forEach(m => m.classList.remove('cur'));
            if (n) {
                findMarks[findCur].classList.add('cur');
                if (jump) findMarks[findCur].scrollIntoView({ block: 'center' });
            }
            $('findCount').textContent = n ? (findCur + 1) + ' of ' + n : ($('findInput').value.trim() ? 'Not found' : '');
            $('findPrev').disabled = $('findNext').disabled = n < 2;
        }
        // Marks every place where a word of the search stands. The lines of the transcript are read as
        // one text, so that words kept together are also found across the end of a line.
        function applyFind(jump, fresh) {
            const terms = findTerms($('findInput').value);
            const before = fresh ? 0 : findCur;
            clearFind();
            findMarks = [];
            const groups = [[...$('segs').querySelectorAll('.seg-x')], [...$('segs').querySelectorAll('.seg-en')],
                            [$('english')], [$('summaryText')], [$('corrections')]];
            for (const group of terms.length ? groups : []) {
                const els = group.filter(e => e.textContent && !e.children.length && !e.closest('[hidden]'));
                const starts = [];
                let text = '';
                for (const e of els) { starts.push(text.length); text += e.textContent + '\n'; }
                let places = [];
                for (const rx of terms) for (const m of text.matchAll(rx)) if (m[0].length) places.push([m.index, m.index + m[0].length]);
                places.sort((a, b) => a[0] - b[0] || b[1] - a[1]);
                let end = -1;
                places = places.filter(p => p[0] >= end && ((end = p[1]), true));   // places that overlap count once
                const seen = new Set();
                let k = 0;
                els.forEach((e, i) => {
                    const t = e.textContent, a0 = starts[i], a1 = a0 + t.length;
                    while (k < places.length && places[k][1] <= a0) k++;
                    const frag = document.createDocumentFragment();
                    let at = 0;
                    for (let j = k; j < places.length && places[j][0] < a1; j++) {
                        const from = Math.max(places[j][0], a0) - a0, to = Math.min(places[j][1], a1) - a0;
                        if (to <= from) continue;
                        if (from > at) frag.append(t.slice(at, from));
                        const mark = el('mark', 'spot', t.slice(from, to));
                        frag.append(mark);
                        if (!seen.has(j)) { seen.add(j); findMarks.push(mark); }
                        at = to;
                    }
                    if (at) { if (at < t.length) frag.append(t.slice(at)); e.replaceChildren(frag); }
                });
            }
            findCur = findMarks.length ? Math.min(Math.max(before, 0), findMarks.length - 1) : -1;
            showFind(jump);
        }
        function stepFind(by) {
            if (!findMarks.length) return;
            findCur = (findCur + by + findMarks.length) % findMarks.length;
            showFind(true);
        }
        let findTimer = null;
        $('findInput').addEventListener('input', () => { clearTimeout(findTimer); findTimer = setTimeout(() => applyFind(true, true), 200); });
        $('findInput').addEventListener('keydown', e => {
            if (e.key === 'Enter') { e.preventDefault(); clearTimeout(findTimer); if (findMarks.length) stepFind(e.shiftKey ? -1 : 1); else applyFind(true, true); }
            else if (e.key === 'Escape' && $('findInput').value) { e.preventDefault(); $('findInput').value = ''; applyFind(false, true); }
        });
        $('findPrev').addEventListener('click', () => stepFind(-1));
        $('findNext').addEventListener('click', () => stepFind(1));
        // After the texts were written anew: show the field once there is text, and mark the places again.
        function refreshFind() {
            const hasText = !!$('segs').querySelector('.seg-x');
            $('findBar').hidden = !hasText;
            $('playerCard').hidden = player.hidden && !hasText;
            if (!hasText) return;
            if ($('findInput').value.trim() || findMarks.length) applyFind(findFirst, findFirst);
            findFirst = false;
        }

        // A long text scrolls inside its card; the button shows it in full instead, and the choice is kept.
        let fullText = false;
        try { fullText = localStorage.getItem('rt_full_text') === '1'; } catch (e) {}
        function fitText() {
            const grid = $('resultGrid'), btn = $('tallBtn');
            grid.classList.toggle('full', fullText);
            const cut = [$('segs'), $('english')].some(b => b && b.scrollHeight > b.clientHeight + 4);
            btn.hidden = $('segs').classList.contains('live') || !(fullText || cut);
            btn.textContent = fullText ? 'Scroll inside the card' : 'Show in full';
        }
        $('tallBtn').addEventListener('click', () => {
            fullText = !fullText;
            try { localStorage.setItem('rt_full_text', fullText ? '1' : '0'); } catch (e) {}
            fitText();
        });
        window.addEventListener('resize', fitText);

        // A summary of the finished job, made when the button is pressed and never by itself.
        let summarySet = false;
        const recallLen = () => { try { return localStorage.getItem('rt_summary_length'); } catch (e) { return null; } };
        const rememberLen = v => { try { localStorage.setItem('rt_summary_length', v); } catch (e) {} };
        // Asking for a summary, or stopping one, is sent without loading the page anew, so that the
        // page stays where it is: at the summary card. If the server refuses, the form is sent the
        // plain way and the server's message is shown.
        for (const id of ['summaryForm', 'summaryStopForm']) {
            $(id).addEventListener('submit', async e => {
                e.preventDefault();
                const form = e.currentTarget;
                let ok = false;
                try { ok = (await fetch(form.action, { method: 'POST', body: new FormData(form) })).ok; } catch (err) {}
                if (!ok) { form.submit(); return; }
                clearTimeout(timer);
                load();
            });
        }
        function renderSummary(job) {
            const has = job.status === 'done' && (job.segments || []).length > 0;
            $('summaryCard').hidden = !has;
            if (!has) return;
            const llmDone = job.steps.llm && job.steps.llm.state === 'done' && Object.keys(job.llm_sections || {}).length > 0;
            const fromWhat = llmDone ? (job.settings.llm_title ? 'the tidied text' : 'the translation') : 'the transcript';
            $('summaryFrom').textContent = fromWhat;
            $('summaryFrom2').textContent = fromWhat;
            $('translateAllSecond').hidden = !(llmDone && !job.settings.llm_title);
            const sum = job.summary, state = job.summary_state || '';
            const busy = state === 'queued' || state === 'running';
            // The language the text is in: that of the translation, or the one spoken.
            const spoken = job.settings.language === 'auto' ? ((job.detected || {}).code || '') : job.settings.language;
            const textLang = llmDone ? job.settings.target : spoken;
            const whole = () => $('summaryLength').value === 'full';
            // "Translate all" into the language the text is in already makes no sense: take another.
            const otherLanguage = () => {
                if (!whole() || $('summaryLanguage').value !== textLang) return;
                const o = [...$('summaryLanguage').options].find(o => o.value !== textLang);
                if (o) $('summaryLanguage').value = o.value;
            };
            const chosen1 = () => {
                $('summaryBtn').textContent = whole() ? 'Translate all' : (job.summary && job.summary.length !== 'full' ? 'Make another' : 'Make a summary');
                $('summaryHint').hidden = whole();
                $('translateAllHint').hidden = !whole();
            };
            if (!summarySet) {
                // The language of the translation, or the one spoken if the page can be written in it.
                const wanted = sum ? sum.language : textLang;
                if ([...$('summaryLanguage').options].some(o => o.value === wanted)) $('summaryLanguage').value = wanted;
                const len = sum ? sum.length : recallLen();
                if (len && [...$('summaryLength').options].some(o => o.value === len)) $('summaryLength').value = len;
                otherLanguage();
                $('summaryLength').addEventListener('change', () => { rememberLen($('summaryLength').value); otherLanguage(); chosen1(); });
                summarySet = true;
            }
            $('summaryBtn').disabled = busy; $('summaryLength').disabled = busy; $('summaryLanguage').disabled = busy;
            chosen1();
            // What the card holds or is making: a summary, or the whole text in another language.
            const asked = job.summary_request || {};
            const isWhole = busy ? asked.length === 'full' : !!(sum && sum.length === 'full');
            const wholeName = busy ? (([...$('summaryLanguage').options].find(o => o.value === asked.language) || {}).textContent || '').replace(/^in /, '')
                                   : (sum ? sum.language_name : '');
            $('summaryTitle').textContent = isWhole ? (wholeName + ' translation, in full').trim() : 'Summary';
            $('summaryStopForm').hidden = !busy;
            $('summaryStopBtn').disabled = !!job.stopping;
            const note = $('summaryNote'), box = $('summaryText');
            note.textContent = state === 'queued' ? 'Waiting for its turn…'
                : state === 'running' ? (job.stopping ? 'Stopping…' : (job.summary_note || 'Working') + '…')
                : state === 'stopped' ? 'Stopped.'
                : state === 'error' ? (asked.length === 'full' ? 'No translation: ' : 'No summary: ') + (job.summary_error || 'it failed.') : '';
            // While it is written the text comes as the model sends it; its bold marks are not shown.
            const text = busy ? (job.summary_text || '').replace(/\*\*/g, '') : (sum ? sum.text : '');
            box.hidden = !text;
            box.textContent = text;
            box.style.opacity = busy && sum && !job.summary_text ? '.5' : '1';
            if (busy && !job.summary_text && sum) { box.hidden = false; box.textContent = sum.text; }
            sumView(!box.hidden);
            const names = {};
            [...$('summaryLength').options].forEach(o => { names[o.value] = o.textContent; });
            $('summaryInfo').textContent = !(sum && !busy) ? ''
                : sum.length === 'full'
                ? 'from the ' + (sum.from === 'tidied' ? 'tidied text' : sum.from) +
                  (sum.words ? ' · ' + sum.words + ' words' + (sum.source_words ? ', the text has ' + sum.source_words : '') : '') + ' · ' + tookLong(sum.seconds)
                : (names[sum.length] || sum.length) + ' · ' + sum.language_name + ' · from the ' + (sum.from === 'tidied' ? 'tidied text' : sum.from) +
                  (sum.words ? ' · ' + sum.words + ' words' : '') + ' · ' + tookLong(sum.seconds);
            // A long summary is not asked longer than half of its text: say so when that made it shorter.
            const chosen = { detailed: 700, extensive: 1500 }[sum && sum.length];
            const cut = sum && !busy && chosen && sum.asked_words && sum.asked_words < chosen;
            if (cut) note.textContent = 'The text is short for this length: the summary was asked in about ' + sum.asked_words + ' words, half of the text.';
            else if (sum && !busy && sum.sections && !note.textContent) note.textContent = 'Written in ' + sum.parts + ' sections, in the order of the text.';
            else if (sum && !busy && sum.length === 'full' && !note.textContent)
                note.textContent = sum.note || (sum.parts > 1 ? 'Translated in ' + sum.parts + ' parts.' : '');
        }

        function renderLlm(job) {
            const on = job.settings.llm_on;
            $('englishCard').hidden = !on;
            $('resultGrid').classList.toggle('two', on);
            if (!on) return;
            $('llmModelName').textContent = job.settings.llm_model;
            const sec = job.llm_sections || {};
            // the main part of the answer: the translation, or for a method that tidies, its last heading
            const heads = job.settings.llm_headings || [];
            const transKey = Object.keys(sec).find(k => / translation$/.test(k)) || (heads.length && sec[heads[heads.length - 1]] ? heads[heads.length - 1] : null);
            const eng = transKey ? sec[transKey] : null;
            const text = eng || job.llm_text;
            if (text) $('english').textContent = text;
            else if (job.llm_later && job.status === 'done') {      // kept for later: say so where the text will be
                $('english').textContent = '';
                $('english').appendChild(el('div', 'waiting', job.settings.llm_title ? 'Not tidied yet.' : 'Not translated yet.'));
            }
            trView(!!text);
            // When the answer is complete: how long it is.
            const whole = (job.steps.llm || {}).state === 'done' ? (text || '').trim() : '';
            $('llmCount').textContent = whole ? whole.split(/\s+/).length + ' words · ' + whole.length + ' characters' : '';
            const cor = sec['Corrections'];
            $('correctionsCard').hidden = !cor;
            if (cor) $('corrections').textContent = cor;
            const terms = job.llm_terms || [], guessed = job.llm_terms_dropped || [], said = job.llm_terms_answer || '';
            $('termsCard').hidden = !terms.length && !guessed.length && !said;
            if (!terms.length && !guessed.length && said) $('terms').textContent =
                'The first reading gave no line in the form asked for, so the parts had no list. The model answered:\n\n' + said;
            else if (terms.length || guessed.length) $('terms').textContent = terms.join('\n') +
                (guessed.length ? (terms.length ? '\n\n' : '') + 'Left out, because the model marked ' + (guessed.length === 1 ? 'it as a guess' : 'them as guesses') +
                    '. The parts were not told ' + (guessed.length === 1 ? 'it' : 'them') + ':\n' + guessed.join('\n') : '');
        }

        /* The programme on the frequency of a recording that runs, from the station list: what is on
           the air there and until when, and what comes next. It is asked for once a minute, and
           anew when the frequency or the station of the result changes. */
        const span = minutes => minutes < 60 ? minutes + ' min'
            : Math.floor(minutes / 60) + ' h' + (minutes % 60 ? ' ' + (minutes % 60) + ' min' : '');
        let prog = null, progKey = '', progAsked = 0;
        function drawProgramme(left) {
            const box = $('recSked');
            // nothing is shown for a frequency the list does not know, such as one of an amateur band
            if (!prog || !prog.ready || prog.khz == null || !(prog.now.length + prog.next.length)) { box.hidden = true; return; }
            box.hidden = false;
            box.textContent = '';
            const gone = Math.floor((Date.now() - prog.at) / 60000);         // minutes since the answer
            const line = (label, text) => { const d = el('div'); d.appendChild(el('strong', null, label)); d.appendChild(document.createTextNode(' ' + text)); box.appendChild(d); };
            const what = r => r.station + (r.language ? ', ' + r.language : '') + (r.to ? ' → ' + r.to : '');
            const on = prog.now.filter(r => r.ends_in == null || r.ends_in - gone > 0);
            if (on.length) {
                const r = on[0];
                let text = what(r) + ', ' + (r.ends_in == null ? 'all day.' : r.time + ' UTC: it ends in ' + span(r.ends_in - gone) + '.');
                if (r.ends_in != null && left != null) {
                    const apart = Math.round(left / 60) - (r.ends_in - gone);
                    text += apart === 0 ? ' This ' + noun + ' is set to end with it.'
                        : ' This ' + noun + ' is set to end ' + span(Math.abs(apart)) + (apart < 0 ? ' before that.' : ' after that.');
                }
                line(r.state === 'maybe' ? 'Perhaps on ' + prog.frequency + ' kHz now:' : 'On ' + prog.frequency + ' kHz now:', text);
                if (on.length > 1) line('Also on the air there:', on.slice(1, 5).map(x => x.station).join(', ') + (on.length > 5 ? ' and others.' : '.'));
            } else line('On ' + prog.frequency + ' kHz now:', 'nothing, by the station list.');
            prog.next.forEach((r, i) => {
                const wait = r.starts_in - gone;
                if (wait > 0) line(i ? 'Then:' : 'Next:', r.time + ' UTC ' + what(r) + ', in ' + span(wait) + '.');
            });
            box.appendChild(el('div', 'dim', 'From the station list (' + prog.source + '), which says what is planned.'));
        }
        let noun = 'recording';
        function programme(job, left) {
            const box = $('recSked');
            const f = job.frequency_khz ? String(job.frequency_khz) : '', key = f + '|' + (job.station || '');
            if (!f) { prog = null; progKey = ''; box.hidden = true; return; }
            if (key !== progKey || Date.now() - progAsked > 60000) {
                progKey = key; progAsked = Date.now();
                fetch(box.dataset.url + '?f=' + encodeURIComponent(f) + '&station=' + encodeURIComponent(job.station || ''))
                    .then(r => r.json()).then(d => { if (key === progKey) { prog = d; prog.at = Date.now(); drawProgramme(left); } })
                    .catch(() => {});
            }
            drawProgramme(left);
        }

        let laterBusy = false;
        $('laterBox').addEventListener('change', async () => {
            const box = $('laterBox'), body = new FormData();
            body.append('on', box.checked ? '1' : '0');
            laterBusy = true;
            let ok = false;
            try { ok = (await fetch(box.dataset.url, { method: 'POST', body })).ok; } catch (err) {}
            if (!ok) box.checked = !box.checked;        // the recording has ended meanwhile, or the server did not answer
            laterBusy = false;
            clearTimeout(timer);
            load();
        });

        // The language of the translation that follows, changed while the recording or session runs.
        let targetBusy = false;
        if ($('targetSel')) $('targetSel').addEventListener('change', async () => {
            const sel = $('targetSel'), body = new FormData();
            body.append('target', sel.value);
            targetBusy = true;
            try { await fetch(sel.dataset.url, { method: 'POST', body }); } catch (err) {}
            targetBusy = false;         // refused or not, the page shows what the job says
            clearTimeout(timer);
            load();
        });

        $('continueForm').addEventListener('submit', e => {
            const ask = $('continueForm').dataset.confirm;
            if (ask && !confirm(ask)) e.preventDefault();
        });

        function renderRecording(job) {
            const live = !!(job.source && job.source.live);
            const on = job.status === 'recording' || (live && job.status === 'running' && job.step === 'live' && !!job.capture);
            $('recCard').hidden = !on;
            // Kept for later: a recording that was not transcribed, or a live session whose text was
            // not translated. One button does it with the method the job was started with.
            const untranslated = job.status === 'done' && !!job.llm_later && !job.archived;
            $('laterCard').hidden = !(job.status === 'recorded' || untranslated);
            if (job.status === 'recorded') {
                const t = job.settings.llm_title ? ', and the text is tidied' : ', and the translation into ' + (job.settings.target_name || 'English') + ' follows';
                $('laterGo').textContent = 'Transcribe now';
                $('laterHint').textContent = 'This recording has not been transcribed. Transcribe now does it with the method it was recorded with, ' +
                    job.profile_name + (job.settings.llm_on ? t : '') + '. Run again, at the top of the page, offers another method and makes a result of its own.';
            } else if (untranslated) {
                const tidy = !!job.settings.llm_title, again = $('translateAgain').textContent.trim() || (tidy ? 'Tidy again' : 'Translate again');
                $('laterGo').textContent = tidy ? 'Tidy now' : 'Translate now';
                $('laterHint').textContent = 'The text of this session has not been ' + (tidy ? 'tidied' : 'translated as a whole') + '. ' +
                    (tidy ? 'Tidy now' : 'Translate now') + ' does it with the settings of the session' +
                    (tidy ? '' : ', into ' + (job.settings.target_name || 'English')) + '. ' + again +
                    ', at the top of the page, offers another model or language and makes a result of its own.';
            }
            $('runAgain').hidden = on || gone(job);              // nothing to run again without a recording
            // A transcript can be given to the language model again, also when the audio is gone.
            $('translateAgain').hidden = on || !job.can_translate || job.summary_state === 'queued' || job.summary_state === 'running';
            $('translateAgain').textContent = job.again_label || 'Translate again';
            $('deleteForm').hidden = on;
            if (job.archived) $('deleteForm').dataset.archived = '1';
            // A finished result can be archived: its audio is deleted, its texts stay.
            const finished = job.status === 'done' || job.status === 'error';
            const summarising = job.summary_state === 'queued' || job.summary_state === 'running';
            $('archiveForm').hidden = on || !finished || summarising || !!job.archived;
            archiveBytes = job.audio_bytes || 0;
            // A live session of text only that has ended can listen on, in this same result. What
            // was made of its text so far goes with that: the button asks first.
            const going = !!job.continue_s;      // asked; the translation is being stopped first
            $('continueForm').hidden = !(job.can_continue || going);
            $('continueBtn').disabled = going;
            $('continueBtn').textContent = going ? 'Continuing…' : 'Continue listening';
            if (job.can_continue) {
                const tidy = !!job.settings.llm_title, made = tidy ? 'tidied text' : 'translation';
                const has = job.steps.llm && job.steps.llm.state === 'done', sum = !!(job.summary || job.summary_text);
                const then = job.settings.llm_on ? ' The whole text is ' + (tidy ? 'tidied' : 'translated') + ' when the listening has ended.' : '';
                $('continueForm').dataset.confirm =
                    job.status === 'queued' || job.status === 'running'
                        ? 'The ' + made + ' of this session is being made. It is stopped, and listening goes on in this result.' + then
                    : has || sum
                        ? 'Listening goes on in this result. The ' + (has ? made : '') + (has && sum ? ' and the ' : '') + (sum ? 'summary' : '') +
                          ' made of the text so far ' + (has && sum ? 'are' : 'is') + ' removed.' + then
                    : '';
            }
            // A job that waits or runs can be stopped; a recording or a live session has its own button.
            const busy = !on && (job.status === 'queued' || job.status === 'running') && job.step !== 'live';
            $('stopForm').hidden = !busy;
            if (busy) {
                $('stopJobBtn').disabled = !!job.stopping;
                $('stopJobBtn').textContent = job.stopping ? 'Stopping…'
                    : job.step === 'llm' ? (job.settings.llm_title ? 'Stop the tidying' : 'Stop the translation') : 'Stop';
                $('stopJobBtn').title = job.step === 'llm' ? 'The transcript is kept.' : 'The job ends without a transcript; the recording is kept.';
            }
            // The clock also stands in the heading of the page, which stays in view when the page is
            // moved down to the newest line of a live session.
            const running = on ? job.capture || null : null;
            $('headTime').hidden = !running;
            if (running) $('headTime').textContent = clock(running.seconds) + ' of ' + clock(running.limit_s) +
                ' · ' + clock(Math.max(0, running.limit_s - running.seconds)) + ' left';
            if (!on) return;
            const cap = job.capture || null, src = job.source;
            $('recDevice').textContent = src.label + ', ' + CHANNEL_NAMES[src.channel];
            $('recClock').textContent = cap ? clock(cap.seconds) + ' of ' + clock(cap.limit_s) : '';
            $('recVerb').textContent = live ? 'Listening to' : 'Recording from';
            // Kept for later, a choice that can be changed while it runs: a recording is not
            // transcribed when it ends, a live session is not translated as a whole.
            const tidies = !!job.settings.llm_title, canLater = !live || !!job.settings.llm_on;
            $('laterLbl').hidden = !canLater;
            $('laterText').textContent = live ? (tidies ? 'Tidy later' : 'Translate later') : 'Transcribe later';
            $('laterLbl').title = live
                ? 'End the session with its transcript and do not ' + (tidies ? 'tidy' : 'translate') + ' the whole text yet. It is done when you ask for it on this page. Can be changed for as long as the session runs.'
                : 'Keep the recording when it ends and do not transcribe it yet. It is transcribed when you ask for it on the page of the result. Can be changed for as long as the recording runs.';
            if (!laterBusy) $('laterBox').checked = !!job.later;
            if ($('targetLbl')) {
                const s = job.settings, lines = s.live_translate ? s.live_target_name || s.target_name : '';
                $('targetLbl').hidden = !s.llm_on;
                if (!targetBusy) $('targetSel').value = s.target;
                $('targetLbl').title = 'The language of the translation that is made ' +
                    (live ? 'of the whole text after the session' : 'when the recording has been transcribed') +
                    '. Can be changed for as long as the ' + (live ? 'session' : 'recording') + ' runs.' +
                    (lines ? ' The lines translated during the session stay in ' + lines + '.' : '');
            }
            const ticked = canLater && $('laterBox').checked, later = !live && ticked;
            $('stopBtn').textContent = live ? 'Stop listening' : later ? 'Stop and keep' : 'Stop and transcribe';
            // (the lines translated during a session keep the language it was started with)
            const linesIn = live && job.settings.live_translate && job.settings.live_target && job.settings.live_target !== job.settings.target
                ? ' The lines translated meanwhile stay in ' + job.settings.live_target_name + '.' : '';
            const after = !job.settings.llm_on ? ''
                : (ticked ? (tidies ? 'The text is tidied when you ask for it on this page.' : 'The translation of the whole text is made when you ask for it on this page.')
                : (tidies ? 'The text is tidied when it ends.' : 'The translation into ' + (job.settings.target_name || 'English') + ' is made when it ends.')) + linesIn;
            // While it runs, time can be added up to the longest recording allowed (max_record_min),
            // and taken away as long as more than that is left.
            const limit = cap && cap.limit_s ? cap.limit_s : src.limit_s, longest = Number($('extendBox').dataset.longest);
            const left = limit - (cap ? cap.seconds : 0);
            noun = live ? 'session' : 'recording';
            programme(job, cap ? left : null);
            for (const btn of $('extendBox').querySelectorAll('button')) {
                const m = Number(btn.dataset.minutes), n = Math.abs(m), unit = n === 1 ? ' minute' : ' minutes';
                if (m > 0) {
                    btn.disabled = limit >= longest;
                    btn.title = btn.disabled ? 'The longest recording allowed is ' + Math.round(longest / 60) + ' minutes (max_record_min in config.ini).'
                        : 'Let it go on ' + n + unit + ' longer';
                } else {
                    btn.disabled = left < n * 60 + 10;
                    btn.title = btn.disabled ? 'Less than ' + n + unit + ' left. The stop button ends it now.' : 'Let it end ' + n + unit + ' sooner';
                }
            }
            $('recHint').textContent = 'It ends by itself at ' + clock(limit) + '. ' + (live
                ? (job.live_parts && job.live_parts.length ? 'The session listens on: the new lines follow those it had. ' : '') +
                  (job.no_audio ? 'Text only: the audio is not recorded. ' + after : (after || 'The recording and the text are kept.'))
                : later ? 'The recording is kept when it ends, and transcribed when you ask for it on this page.' : 'The transcription starts when it ends.');
            if ($('discardBtn')) $('discardBtn').textContent = job.no_audio ? 'Discard the session' : 'Discard the recording';
            // (a session that was continued is not thrown away: its earlier lines are part of it)
            if ($('discardForm')) $('discardForm').hidden = !!(job.live_parts && job.live_parts.length);
            // A live session that detects its language can be told to detect it anew.
            $('redetectForm').hidden = !(live && job.settings.language === 'auto' && job.steps.live && job.steps.live.listening);
            if (!recMeter) recMeter = makeMeter($('recMeter'));
            recMeter(cap, src.channel);
        }

        let gpuDrawn = false;
        async function renderGpu(job) {
            const g = job.gpu;
            const done = job.status === 'done' || job.status === 'error';
            $('gpuCard').hidden = !(g && done);
            if (!g || !done || gpuDrawn) return;
            gpuDrawn = true;
            const tiles = $('gpuTiles');
            tiles.textContent = '';
            if (!g.samples) {
                tile(tiles, 'Graphics card', g.lost ? '\u26a0 lost' : 'no samples', g.lost ? 'It did not answer during this job.' : '');
                return;
            }
            const f = (v, u, d) => (v == null ? '\u2014' : (d ? v.toFixed(d) : Math.round(v)) + '\u202f' + u);
            tile(tiles, 'Highest temperature', f(g.temp_max, '\u00b0C'), g.temp_min != null ? 'lowest ' + f(g.temp_min, '\u00b0C') : '');
            tile(tiles, 'Highest power', f(g.power_max, 'W', 1), g.power_mean != null ? 'mean ' + f(g.power_mean, 'W', 1) : '');
            tile(tiles, 'Most memory in use', g.mem_max != null ? memText(g.mem_max) : '\u2014');
            tile(tiles, 'Fan, highest', f(g.fan_max, '%'), g.fan_max === 0 ? 'stood still' : '');
            if (g.lost) tile(tiles, 'Card', '\u26a0 lost', 'It stopped answering during this job.');
            try {
                const pts = (await (await fetch('/api/job/' + job.id + '/gpu', { cache: 'no-store' })).json()).points || [];
                if (pts.length > 1) drawTimeCharts($('gpuChart'), { points: pts, t0: pts[0].t, t1: pts[pts.length - 1].t, series: GPU_SERIES, height: 110 });
            } catch (e) {}
        }

        function renderRest(job) {
            const chip = $('jobChip');
            const names = { done: 'Done', running: 'Running', queued: 'Waiting for its turn', error: 'Failed', recording: 'Recording', recorded: 'Recorded' };
            chip.className = 'chip ' + job.status;
            chip.textContent = job.status === 'running' && job.step === 'live' ? 'Live' : names[job.status] || job.status;
            if (job.stopped) { chip.className = 'chip stopped'; chip.textContent = 'Stopped'; }      // stopped by the user: not a failure
            // A finished job of which a summary is being made is at work again.
            const allOfIt = (job.summary_request || {}).length === 'full';
            if (job.summary_state === 'running') { chip.className = 'chip running'; chip.textContent = allOfIt ? 'Translating all' : 'Summarising'; }
            else if (job.summary_state === 'queued') { chip.className = 'chip queued'; chip.textContent = (allOfIt ? 'Translation' : 'Summary') + ' waiting for its turn'; }

            const msg = $('messages');
            msg.textContent = '';
            if (job.stopped) {
                const b = el('div', 'box note'); b.appendChild(el('strong', null, 'Stopped'));
                b.appendChild(document.createTextNode(job.translate_of ? 'You stopped this job before the translation began.'
                    : 'You stopped this job before the transcript was ready. ' + (gone(job) ? '' : 'Run again starts it anew.')));
                msg.appendChild(b);
            } else if (job.error) { const b = el('div', 'box err'); b.appendChild(el('strong', null, 'The job stopped')); b.appendChild(document.createTextNode(job.error)); msg.appendChild(b); }
            if (job.warning) { const b = el('div', 'box warn'); b.appendChild(el('strong', null, job.settings.llm_title ? 'The text was not tidied' : 'No translation')); b.appendChild(document.createTextNode(job.warning)); msg.appendChild(b); }
            const recd = job.recorded;
            if (job.llm_language) { const b = el('div', 'box warn'); b.appendChild(el('strong', null, 'The translation is in another language')); b.appendChild(document.createTextNode(job.llm_language)); msg.appendChild(b); }
            if (job.llm_cut) { const b = el('div', 'box warn'); b.appendChild(el('strong', null, 'The translation is incomplete')); b.appendChild(document.createTextNode(job.llm_cut)); msg.appendChild(b); }
            const lv = job.steps.live;
            const gaps = job.live_gaps || [];
            const gapText = gaps.map(g => clock(g.t0) + '\u2013' + clock(g.t1)).join(', ');
            const warn = (title, text) => { const b = el('div', 'box warn'); b.appendChild(el('strong', null, title)); b.appendChild(document.createTextNode(text)); msg.appendChild(b); };
            if (job.no_gpu) warn('No graphics card', job.no_gpu);
            // The language, when Whisper was left to detect it.
            const det = job.detected;
            if (job.settings.language === 'auto' && det) {
                $('transcriptTitle').textContent = det.name + ' transcript';
                $('segs').lang = det.code;
                const prob = det.p != null ? (det.samples ? 'average ' : '') + 'probability ' + det.p.toFixed(2) : 'no probability given';
                const others = (det.samples || []).filter(x => x.code && x.code !== det.code)
                    .map(x => x.name + ' at ' + clock(x.at) + (x.p != null ? ' (' + x.p.toFixed(2) + ')' : ''));
                const silent = (det.samples || []).filter(x => !x.code).length;
                const how = det.samples
                    ? 'Whisper was asked at ' + det.samples.length + ' places spread over the recording: ' + det.agree + ' of the ' + det.of +
                      ' with speech in them say ' + det.name + (others.length ? '; the others say ' + others.join(', ') : '') + '.' +
                      (silent ? ' ' + silent + (silent === 1 ? ' place had' : ' places had') + ' no speech.' : '')
                    : job.steps.live
                    ? (det.settled ? 'It was settled when ' + det.pieces + ' pieces of the session were detected as the same language; from then on Whisper was told the language.' +
                        (job.steps.live.listening ? ' If the lines make no sense, or the station has changed its language, use Detect the language again.' : '')
                        : (job.status === 'done' || job.status === 'error')
                            ? 'The session ended before two pieces agreed on a language: every piece was detected on its own, so single lines can be in another language.'
                            : 'It is not settled yet: every piece is detected on its own, so single lines can be in another language.')
                    : 'Whisper chose it from the first 30 seconds of speech.';
                const split = det.samples && det.agree * 2 <= det.of;     // no majority among the places
                if ((det.p != null && det.p < 0.5) || split) {
                    warn('Whisper was not sure of the language', 'It detected ' + det.name + ' (' + prob + '). ' + how +
                        ' If the transcript makes no sense, the language may be another one, or one Whisper does not know. ' +
                        (gone(job) ? '' : 'Run again lets you choose the language under Settings of the method.'));
                } else {
                    const b = el('div', 'box note');
                    b.appendChild(el('strong', null, 'Language detected: ' + det.name));
                    b.appendChild(document.createTextNode(prob.charAt(0).toUpperCase() + prob.slice(1) + '. ' + how));
                    msg.appendChild(b);
                }
            }
            if (job.same_language && det) {
                const b = el('div', 'box note');
                b.appendChild(el('strong', null, 'No translation'));
                b.appendChild(document.createTextNode('The speech is in ' + det.name + ', the language the translation was asked in.'));
                msg.appendChild(b);
            }
            if (lv && lv.no_gpu) warn('No graphics card', 'Whisper found no graphics card and runs on the processor alone. The text will fall far behind the audio. Check the card with nvidia-smi on the machine.');
            if (lv && lv.gpu_gone_at != null) {
                warn('The graphics card dropped out at ' + clock(lv.gpu_gone_at), lv.gpu_gone +
                    (job.no_audio ? ' The session ended there, because no audio was being recorded. Check the card with nvidia-smi on the machine.'
                        : ' From there on the session was only recorded' + (gapText ? ' (no text for ' + gapText + ')' : '') +
                          (job.archived ? '.' : '. Check the card with nvidia-smi on the machine; when it is back, Run again transcribes the whole recording.')) +
                    (lv.last_crash ? '\nWhisper\u2019s last words: ' + lv.last_crash : ''));
            } else if (lv && lv.restarts) {
                warn('Whisper stopped during the session and was started again' + (lv.restarts > 1 ? ' (' + lv.restarts + ' times)' : ''),
                    (gaps.length ? 'No text for: ' + gapText + (gone(job) ? '. ' + whyGone(job) : '. Run again transcribes the whole recording.')
                                 : 'The piece in work was transcribed again; every piece has its text.') +
                    (lv.last_crash ? '\nIts last words: ' + lv.last_crash : ''));
            } else if (gaps.length) {
                warn('Some of the audio got no text', 'Whisper could not process: ' + gapText + (gone(job) ? '. ' + whyGone(job) : '. Run again transcribes the whole recording.'));
            }
            if (lv && lv.tr_note) { const b = el('div', 'box warn'); b.appendChild(el('strong', null, 'Live translation')); b.appendChild(document.createTextNode(lv.tr_note)); msg.appendChild(b); }
            if (recd && recd.cut_short) { const b = el('div', 'box warn'); b.appendChild(el('strong', null, 'The recording ended early, after ' + clock(recd.seconds))); b.appendChild(document.createTextNode(recd.cut_short)); msg.appendChild(b); }
            if (recd && recd.clipped_s >= 0.5) { const b = el('div', 'box warn'); b.appendChild(el('strong', null, 'The recording was too loud')); b.appendChild(document.createTextNode('Its peaks were cut off (clipped) during about ' + recd.clipped_s + ' s. Whisper copes with a little of this; for the next recording turn the source down.')); msg.appendChild(b); }

            if (job.translate_of) {
                const from = job.translate_of, b = el('div', 'box note');
                b.appendChild(el('strong', null, job.settings.llm_title ? 'Tidied again' : 'Translated again'));
                b.appendChild(document.createTextNode('The transcript was taken as it is from '));
                if (from.there) { const a = el('a', null, 'the result of ' + (from.created_text || 'an earlier day')); a.href = '/job/' + from.id; b.appendChild(a); }
                else b.appendChild(document.createTextNode('the result of ' + (from.created_text || 'an earlier day') + ', which has been deleted since'));
                b.appendChild(document.createTextNode('. Only the work of the language model was done here. The audio ' +
                    (from.there ? 'stays with that result: the lines cannot be played on this page.' : 'is not here: the lines cannot be played.')));
                msg.appendChild(b);
            }
            if (job.no_audio && (job.status === 'done' || job.status === 'error')) {
                const b = el('div', 'box note');
                b.appendChild(el('strong', null, 'Text only'));
                b.appendChild(document.createTextNode('The audio of this session was not recorded. The lines cannot be played, and there is no Run again.'));
                msg.appendChild(b);
            }
            if (job.archived) {
                const a = job.archived, b = el('div', 'box note');
                b.appendChild(el('strong', null, 'Archived'));
                b.appendChild(document.createTextNode((a.freed ? 'The audio of this result (' + sizeText(a.freed) + ') was deleted' : 'This result was moved to the Archive') +
                    (a.at_text ? ' on ' + a.at_text : '') + (a.freed ? ' to save disk space' : '') +
                    '. Its texts are kept, and a summary can still be made. The lines cannot be played, and there is no Run again.'));
                msg.appendChild(b);
            }
            if (job.audio_seconds && !gone(job) && !audioSet) {
                player.src = '/job/' + job.id + '/audio';
                player.hidden = false;
                audioSet = true;
            }
            const rem = job.removed || [];
            $('removedCard').hidden = !rem.length;
            if (rem.length) $('removed').textContent = rem.map(s => clock(s.t0) + '  ' + s.text).join('\n');

            const dl = $('downloads');
            dl.textContent = '';
            const add = (kind, label) => { const a = el('a', 'quick-btn', label); a.href = '/job/' + job.id + '/download/' + kind; dl.appendChild(a); };
            if ((job.steps.live || job.steps.whisper).state === 'done') { add('transcript', 'Transcript .txt'); add('srt', 'Subtitles .srt'); }
            if (job.llm_script) add('script', 'Transcript in ' + job.llm_script.name + ' .txt');
            if (job.llm_terms_file) add('terms', 'First reading .txt');
            const tname = job.settings.target_name || 'English';
            if (job.steps.llm.state === 'done') add('llm', (job.settings.llm_title ? 'Tidied text' : tname) + ' .txt');
            if (job.summary) add('summary', job.summary.length === 'full' ? job.summary.language_name + ' in full .txt' : 'Summary .txt');
            if (job.steps.live && job.steps.live.state === 'done' && (job.segments || []).some(s => s.en)) add('live_en', 'Live ' + (job.settings.live_target_name || tname) + ' .txt');
            if (job.steps.lines && (job.status === 'done' || job.status === 'error') && (job.segments || []).some(s => s.en)) add('live_en', 'Lines in ' + tname + ' .txt');

            const s = job.settings, rows = [
                ['Method', job.profile_name],
                [job.no_audio ? 'Session' : 'Recording', job.title + (job.audio_seconds ? ' (' + clock(job.audio_seconds) + ')' : '')],
            ];
            if (job.live_parts && job.live_parts.length) rows.push(['Continued', job.live_parts.map(p => 'at ' + clock(p.t0) +
                (p.pause_s != null ? ' after a pause of ' + tookLong(p.pause_s) : '')).join('; ') +
                '. The times of the lines are those of the listening, without the pauses.']);
            if (job.source) rows.push(['Source', 'Sound device ' + job.source.label + ' (' + job.source.device + '), ' +
                CHANNEL_NAMES[job.source.channel] + ', ' + (job.source.rate / 1000) + ' kHz' +
                (job.source.input ? ', input ' + job.source.input : '') + (job.source.gain != null ? ', gain ' + job.source.gain : '') +
                (recd && recd.peak_db ? '. Highest peak ' + recd.peak_db.map(dbText).join(' / ') +
                    (recd.clipped_s ? ', cut off during ' + recd.clipped_s + ' s' : ', never cut off') : '')]);
            if (job.steps.live) rows.push(['Way of transcribing', 'Live: the audio is sent to Whisper in pieces, cut at pauses and at the latest after ' +
                job.source.piece_max_s + ' s' + (job.steps.live.pieces ? ' (' + job.steps.live.pieces + ' pieces)' : '') +
                (job.no_audio ? '. Text only: the audio was not recorded.' : job.archived ? '.' : '. Run again transcribes the whole recording at once, which is more accurate.')]);
            if (job.steps.lines) rows.push(['Translation of the lines', s.lines_model + ', without thinking, ' + (job.steps.lines.total || 0) +
                ' lines in requests of a few lines each' + (job.steps.lines.state === 'done' || job.steps.lines.state === 'error'
                    ? ' (' + (job.steps.lines.lines || 0) + ' lines translated)' : '')]);
            if (job.steps.live && s.live_translate) rows.push(['Live translation', (s.live_target_name ? 'Into ' + s.live_target_name + ', ' : '') + s.live_llm_model + ', without thinking, beside Whisper on the graphics card' +
                (job.steps.live.tr_done ? ' (' + job.steps.live.tr_done + ' lines' + (job.steps.live.tr_last_s ? ', the last request took ' + job.steps.live.tr_last_s + ' s' : '') + ')' : '')]);
            if (job.translate_of) rows.push(['Transcript', 'Taken from the result of ' + (job.translate_of.created_text || 'an earlier day') +
                '. The audio, the Whisper model, the speech detection and the words to expect below are those that made it there.']);
            rows.push(
                ['Context', job.context_given || 'none given'],
                ['Audio', s.audio_filter ? '16 kHz mono, filter ' + s.audio_filter : '16 kHz mono, plain conversion'],
                ['Whisper model', s.whisper_model + ', language ' + (s.language !== 'auto' ? s.language :
                    job.detected ? 'detected: ' + job.detected.name + ' (' + job.detected.code + ')' + (job.detected.p != null ? ', probability ' + job.detected.p.toFixed(2) : '') : 'detected by Whisper') +
                    ', look-back ' + s.max_context + ' tokens'],
                ['Speech detection', s.vad_model + ', threshold ' + Number(s.vad_threshold).toFixed(2) + ', segments of at most ' + s.vad_max_speech_s + ' s'],
                ['Words to expect', s.prompt || 'none'],
                ['Language model', s.llm_on ? s.llm_model + (s.llm_thinking ? ', thinking allowed' + (s.llm_think_tokens ? ' (at most ' + s.llm_think_tokens + ' tokens per part)' : '') : ', without thinking') +
                    (job.llm_parts > 1 ? ', transcript given in ' + job.llm_parts + ' parts' + cutsText(job) +
                        (s.llm_carry ? ', kept in step by a first reading' + ((job.llm_terms || []).length ? ' (' + job.llm_terms.length + ' names and terms)' : '') : ', each translated on its own') : '') +
                    (job.llm_script ? '. It was given the transcript in ' + job.llm_script.name + ', converted from the Latin letters by rule' : '') +
                    (job.llm_note ? '. ' + job.llm_note : '') + (job.llm_terms_note ? (job.llm_note ? ' ' : '. ') + job.llm_terms_note : '') +
                        (job.llm_language_note ? ' ' + job.llm_language_note : '') : 'not used'],
            );
            const tm = job.timing || {};
            if (tm.work != null && (job.status === 'done' || job.status === 'error')) {
                const st = job.steps, parts = [];
                [['audio', 'preparing the audio'], ['whisper', 'transcribing'], ['llm', job.settings.llm_title ? 'tidying' : 'translating']].forEach(([k, name]) => {
                    if (st[k] && st[k].state === 'done' && st[k].seconds != null) parts.push(name + ' ' + tookLong(st[k].seconds));
                });
                rows.push(['Time taken', tookLong(tm.work) + ' of work' + (parts.length ? ' (' + parts.join(', ') + ')' : '') +
                    (tm.record != null ? '; ' + (st.live ? 'listening ' : 'recording ') + tookLong(tm.record) : '') +
                    (tm.wait != null && tm.wait >= 5 ? '; waited ' + tookLong(tm.wait) + ' for its turn' : '') +
                    (tm.whole != null && (tm.record != null || (tm.wait != null && tm.wait >= 5)) ? '; ' + tookLong(tm.whole) + ' from start to end' : '')]);
            }
            if (job.archived) rows.push(['Archived', (job.archived.at_text || '') +
                (job.archived.freed ? ': ' + sizeText(job.archived.freed) + ' of audio deleted' + (job.archived.input_file ? ' (' + job.archived.input_file + ' and the copy made for Whisper)' : '')
                                    : ': there was no audio')]);
            const tb = $('details');
            tb.textContent = '';
            rows.forEach(r => { const tr = el('tr'); tr.appendChild(el('td', null, r[0])); tr.appendChild(el('td', null, r[1])); tb.appendChild(tr); });
            if (job.command) { $('command').textContent = job.command; $('command').hidden = false; $('cmdHint').hidden = false; }
        }

        player.addEventListener('timeupdate', () => {
            const t = player.currentTime, rows = $('segs').children;
            for (let i = 0; i < lastSegs.length && i < rows.length; i++)
                rows[i].classList.toggle('now', !player.paused && t >= lastSegs[i].t0 && t < lastSegs[i].t1);
        });

        async function load() {
            try {
                const r = await fetch('/api/job/' + jobId, { cache: 'no-store' });
                if (!r.ok) throw new Error(r.status);
                const job = await r.json();
                renderSteps(job); renderTotal(job); renderRecording(job); renderSegs(job); renderLlm(job); renderSummary(job); renderRest(job); renderGpu(job); fitText(); showCopy(); refreshFind();
                if (job.status === 'recording' || (job.status === 'running' && job.step === 'live')) timer = setTimeout(load, 400);
                else if (job.status === 'queued' || job.status === 'running') timer = setTimeout(load, 1000);
                else if (job.summary_state === 'queued' || job.summary_state === 'running') timer = setTimeout(load, 700);
            } catch (e) {
                timer = setTimeout(load, 3000);
            }
        }
        load();
    }

    /* ── Time charts: line charts stacked over one time axis, with one hairline and one readout ──
       One chart for each measure, because they have different units; never two scales in one chart. */
    const SVGNS = 'http://www.w3.org/2000/svg';
    function sv(tag, attrs, text) {
        const e = document.createElementNS(SVGNS, tag);
        for (const k in attrs) e.setAttribute(k, attrs[k]);
        if (text != null) e.textContent = text;
        return e;
    }
    function niceStep(span, about) {
        const raw = span / about, p = Math.pow(10, Math.floor(Math.log10(raw))), m = raw / p;
        return (m <= 1 ? 1 : m <= 2 ? 2 : m <= 5 ? 5 : 10) * p;
    }
    const hhmm = (t, sec) => { const d = new Date(t * 1000); const z = n => String(n).padStart(2, '0');
        return z(d.getHours()) + ':' + z(d.getMinutes()) + (sec ? ':' + z(d.getSeconds()) : ''); };
    const fmtVal = (v, unit) => (Math.abs(v) >= 100 || Number.isInteger(v) ? Math.round(v) : v.toFixed(1)) + '\u202f' + unit;

    /* opt: { points: [{t, <key>: number|null, state}], t0, t1, series: [{key, title, unit, zero, minSpan}],
              bands: [{t0, t1, label}], height } */
    function drawTimeCharts(box, opt) {
        box.textContent = '';
        box.className = 'tcharts';
        const W = Math.max(320, box.clientWidth || 800), L = 42, R = 14, H = opt.height || 150;
        const t0 = opt.t0, t1 = Math.max(opt.t1, opt.t0 + 1);
        const X = t => L + (t - t0) / (t1 - t0) * (W - L - R);
        const pts = opt.points.filter(p => p.t >= t0 && p.t <= t1);
        const withData = pts.filter(p => opt.series.some(s => p[s.key] != null));
        const charts = [];

        // ticks of the time axis: a round step that gives at most eight labels
        const steps = [5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600, 7200, 10800, 21600];
        const tStep = steps.find(x => (t1 - t0) / x <= 8) || 43200;
        const ticks = [];
        const d0 = new Date(t0 * 1000), mid = new Date(d0.getFullYear(), d0.getMonth(), d0.getDate()).getTime() / 1000;
        for (let t = mid + Math.ceil((t0 - mid) / tStep) * tStep; t <= t1; t += tStep) ticks.push(t);

        opt.series.forEach((ser, si) => {
            const last = si === opt.series.length - 1, T = 10, B = last ? 22 : 8, h = H + (last ? 14 : 0);
            const vals = withData.map(p => p[ser.key]).filter(v => v != null);
            const head = el('div', 'tchart-title');
            head.appendChild(el('span', null, ser.title + ', ' + ser.unit));
            box.appendChild(head);
            const svg = sv('svg', { viewBox: '0 0 ' + W + ' ' + h, width: '100%', height: h, role: 'img',
                                   'aria-label': ser.title + ' over time. The values are in the table below and in the CSV file.' });
            box.appendChild(svg);
            if (!vals.length) {
                svg.appendChild(sv('text', { x: W / 2, y: h / 2, 'text-anchor': 'middle', class: 'tc-none' }, 'No samples in this time.'));
                charts.push({ svg, ser, Y: null });
                return;
            }
            let lo = ser.zero ? 0 : Math.min.apply(null, vals), hi = Math.max.apply(null, vals);
            if (hi - lo < (ser.minSpan || 1)) { const add = ((ser.minSpan || 1) - (hi - lo)) / 2; hi += add; if (!ser.zero) lo -= add; else hi += add; }
            const yStep = niceStep(hi - lo, 4);
            lo = ser.zero ? 0 : Math.floor(lo / yStep) * yStep;
            hi = Math.ceil(hi / yStep + 0.15) * yStep;
            const Y = v => T + (hi - v) / (hi - lo) * (h - T - B);
            // jobs, as bands behind everything
            (opt.bands || []).forEach(b => {
                const x0 = Math.max(L, X(b.t0)), x1 = Math.min(W - R, X(b.t1));
                if (x1 > x0) svg.appendChild(sv('rect', { x: x0, y: T, width: Math.max(1, x1 - x0), height: h - T - B, class: 'tc-band' }));
            });
            // grid and value labels
            for (let v = lo; v <= hi + 1e-9; v += yStep) {
                svg.appendChild(sv('line', { x1: L, x2: W - R, y1: Y(v), y2: Y(v), class: 'tc-grid' }));
                svg.appendChild(sv('text', { x: L - 6, y: Y(v) + 3.5, 'text-anchor': 'end', class: 'tc-tick' }, String(Math.round(v * 10) / 10)));
            }
            if (last) ticks.forEach(t => {
                svg.appendChild(sv('line', { x1: X(t), x2: X(t), y1: h - B, y2: h - B + 4, class: 'tc-grid' }));
                svg.appendChild(sv('text', { x: X(t), y: h - 5, 'text-anchor': 'middle', class: 'tc-tick' }, hhmm(t, tStep < 60)));
            });
            // the line, broken where there is no value
            let d = '', pen = false, run = 0;
            const singles = [];
            pts.forEach((p, i) => {
                const v = p[ser.key];
                if (v == null) { if (run === 1) singles.push(pts[i - 1]); pen = false; run = 0; return; }
                d += (pen ? 'L' : 'M') + X(p.t).toFixed(1) + ' ' + Y(v).toFixed(1);
                pen = true; run++;
            });
            if (run === 1 && pts.length) singles.push(pts[pts.length - 1]);
            svg.appendChild(sv('path', { d, class: 'tc-line' }));
            singles.forEach(p => { if (p[ser.key] != null) svg.appendChild(sv('circle', { cx: X(p.t), cy: Y(p[ser.key]), r: 2, class: 'tc-dot' })); });
            // the moments at which the card stopped answering
            pts.filter(p => p.state === 'lost').forEach(p => {
                svg.appendChild(sv('line', { x1: X(p.t), x2: X(p.t), y1: T, y2: h - B, class: 'tc-lost' }));
                if (si === 0) svg.appendChild(sv('text', { x: Math.min(W - R - 4, X(p.t) + 5), y: T + 9, class: 'tc-label' }, '\u26a0 card lost ' + hhmm(p.t)));
            });
            // one direct label: the highest value
            const top = withData.reduce((a, p) => (p[ser.key] != null && (!a || p[ser.key] > a[ser.key]) ? p : a), null);
            if (top) {
                svg.appendChild(sv('circle', { cx: X(top.t), cy: Y(top[ser.key]), r: 4, class: 'tc-mark' }));
                const lx = X(top.t) > W - R - 70 ? X(top.t) - 8 : X(top.t) + 8;
                svg.appendChild(sv('text', { x: lx, y: Math.max(T + 9, Y(top[ser.key]) - 7), 'text-anchor': X(top.t) > W - R - 70 ? 'end' : 'start', class: 'tc-label' },
                    'highest ' + fmtVal(top[ser.key], ser.unit)));
            }
            const hair = sv('line', { x1: 0, x2: 0, y1: T, y2: h - B, class: 'tc-hair', visibility: 'hidden' });
            const dot = sv('circle', { r: 4, class: 'tc-mark', visibility: 'hidden' });
            svg.appendChild(hair); svg.appendChild(dot);
            charts.push({ svg, ser, Y, hair, dot });
        });

        // one readout for all charts; the pointer only has to be near a moment, not on a line
        const tip = el('div', 'tc-tip');
        tip.hidden = true;
        box.appendChild(tip);
        let at = -1;
        function show(i) {
            if (!withData.length) return;
            at = Math.max(0, Math.min(withData.length - 1, i));
            const p = withData[at];
            charts.forEach(c => {
                if (!c.Y) return;
                c.hair.setAttribute('x1', X(p.t)); c.hair.setAttribute('x2', X(p.t)); c.hair.setAttribute('visibility', 'visible');
                if (p[c.ser.key] != null) { c.dot.setAttribute('cx', X(p.t)); c.dot.setAttribute('cy', c.Y(p[c.ser.key])); c.dot.setAttribute('visibility', 'visible'); }
                else c.dot.setAttribute('visibility', 'hidden');
            });
            tip.textContent = '';
            tip.appendChild(el('div', 'tc-tip-time', hhmm(p.t, true)));
            opt.series.forEach(sr => {
                const row = el('div', 'tc-tip-row');
                row.appendChild(el('i', 'tc-key'));
                row.appendChild(el('strong', null, p[sr.key] != null ? fmtVal(p[sr.key], sr.unit) : '\u2014'));
                row.appendChild(el('span', null, sr.title.toLowerCase()));
                tip.appendChild(row);
            });
            const band = (opt.bands || []).find(b => p.t >= b.t0 && p.t <= b.t1);
            if (band) tip.appendChild(el('div', 'tc-tip-job', 'During: ' + band.label));
            tip.hidden = false;
            const bw = box.clientWidth, x = X(p.t) / W * bw;
            tip.style.left = (x > bw - 190 ? x - tip.offsetWidth - 12 : x + 12) + 'px';
        }
        function hide() { at = -1; tip.hidden = true; charts.forEach(c => { if (c.Y) { c.hair.setAttribute('visibility', 'hidden'); c.dot.setAttribute('visibility', 'hidden'); } }); }
        function nearest(clientX) {
            const r = box.getBoundingClientRect(), t = t0 + ((clientX - r.left) / r.width * W - L) / (W - L - R) * (t1 - t0);
            let lo = 0, hi = withData.length - 1;
            while (hi - lo > 1) { const m = (lo + hi) >> 1; if (withData[m].t < t) lo = m; else hi = m; }
            return withData.length && Math.abs(withData[hi].t - t) < Math.abs(withData[lo].t - t) ? hi : lo;
        }
        box.onpointermove = e => show(nearest(e.clientX));
        box.onpointerleave = hide;
        box.tabIndex = 0;
        box.setAttribute('aria-label', 'Charts. Left and right arrow keys step through the samples.');
        box.onkeydown = e => {
            if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') { e.preventDefault(); show((at < 0 ? withData.length - 1 : at) + (e.key === 'ArrowLeft' ? -1 : 1)); }
            if (e.key === 'Escape') hide();
        };
        box.onblur = hide;
    }
    const GPU_SERIES = [
        { key: 'temp', title: 'Temperature', unit: '\u00b0C', zero: false, minSpan: 10 },
        { key: 'power', title: 'Power', unit: 'W', zero: true, minSpan: 10 },
    ];
    const memText = mib => (mib < 1000 ? Math.round(mib) + '\u202fMB' : (mib / 1024).toFixed(1) + '\u202fGB');
    function tile(box, label, value, sub) {
        const t = el('div', 'tile');
        t.appendChild(el('div', 'tile-lbl', label));
        t.appendChild(el('div', 'tile-val', value));
        if (sub) t.appendChild(el('div', 'tile-sub', sub));
        box.appendChild(t);
    }

    /* ── The Graphics card page ── */
    function initGpu() {
        let hours = 1, data = null, timer = null;
        const fmt = (v, unit, digits) => (v == null ? '\u2014' : (digits ? v.toFixed(digits) : Math.round(v)) + '\u202f' + unit);
        function render() {
            if (!data) return;
            const now = data.now, msg = $('gpuMessage'), tiles = $('gpuNow');
            if (now.name) $('gpuName').textContent = now.name + '. Temperature and power, recorded every ' + now.interval + ' s as long as Kuulotin runs';
            msg.textContent = '';
            if (now.state === 'lost') {
                const b = el('div', 'box err');
                b.appendChild(el('strong', null, 'The graphics card does not answer'));
                b.appendChild(document.createTextNode((now.last_seen ? 'Last seen at ' + hhmm(now.last_seen, true) + '. ' : '') +
                    (now.said ? 'nvidia-smi says: ' + now.said + '\n' : '') +
                    'Jobs would run on the processor alone, many times slower. A restart of the machine brings the card back; if not, switch the machine off and on.'));
                msg.appendChild(b);
            } else if (now.state === 'none') {
                const b = el('div', 'box warn');
                b.appendChild(el('strong', null, 'No graphics card is being watched'));
                b.appendChild(document.createTextNode('nvidia-smi was not found or reports no card.' + (now.said ? ' It says: ' + now.said : '')));
                msg.appendChild(b);
            }
            tiles.textContent = '';
            const ok = now.state === 'ok';
            tile(tiles, 'Temperature now', ok ? fmt(now.temp, '\u00b0C') : '\u2014');
            tile(tiles, 'Power now', ok ? fmt(now.power, 'W', 1) : '\u2014', ok && now.power_limit ? 'of ' + Math.round(now.power_limit) + ' W' : '');
            tile(tiles, 'Fan', ok ? fmt(now.fan, '%') : '\u2014', ok && now.fan === 0 ? 'stands still' : '');
            tile(tiles, 'Memory in use', ok && now.mem != null ? memText(now.mem) : '\u2014', ok && now.mem_total ? 'of ' + (now.mem_total / 1024).toFixed(0) + ' GB' : '');
            const seen = data.points.filter(p => p.temp != null);
            const hi = seen.reduce((a, p) => (!a || p.temp > a.temp ? p : a), null);
            tile(tiles, 'Highest temperature in this time', hi ? fmt(hi.temp, '\u00b0C') : '\u2014', hi ? 'at ' + hhmm(hi.t) : '');
            drawTimeCharts($('gpuCharts'), { points: data.points, t0: data.t0, t1: data.t1, series: GPU_SERIES,
                bands: data.jobs.map(j => ({ t0: j.t0, t1: j.t1, label: j.title + (j.live ? ' (live)' : '') })) });
            $('gpuNote').textContent = (data.step > now.interval ? 'Each point is the highest value within ' + (data.step >= 60 ? Math.round(data.step / 60) + ' min' : data.step + ' s') + '. ' : '') +
                'Shaded: a job was running. Where the line breaks, Kuulotin was not running or the card did not answer.';
            const tb = $('gpuJobs').tBodies[0];
            tb.textContent = '';
            data.jobs.slice().reverse().forEach(j => {
                const tr = el('tr'), name = el('td', 'name'), a = el('a', null, j.title);
                a.href = '/job/' + j.id; name.appendChild(a); tr.appendChild(name);
                tr.appendChild(el('td', null, j.method + (j.live ? ', live' : '')));
                tr.appendChild(el('td', null, hhmm(j.t0)));
                tr.appendChild(el('td', 'num', j.running ? 'running' : clock(j.t1 - j.t0)));
                tr.appendChild(el('td', 'num', j.temp_max != null ? fmt(j.temp_max, '\u00b0C') : '\u2014'));
                tr.appendChild(el('td', 'num', j.power_max != null ? fmt(j.power_max, 'W', 1) + (j.lost ? ' \u26a0 card lost' : '') : (j.lost ? '\u26a0 card lost' : '\u2014')));
                tb.appendChild(tr);
            });
            $('gpuJobs').hidden = !data.jobs.length;
            $('gpuNoJobs').hidden = !!data.jobs.length;
        }
        async function load() {
            clearTimeout(timer);
            $('gpuCharts').style.opacity = data ? '.6' : '1';          // the frame stays while new data comes
            try { data = await (await fetch('/api/gpu?hours=' + hours, { cache: 'no-store' })).json(); } catch (e) {}
            $('gpuCharts').style.opacity = '1';
            render();
            timer = setTimeout(load, 10000);
        }
        document.querySelectorAll('.filter-row .seg').forEach(b => b.addEventListener('click', () => {
            hours = Number(b.dataset.hours);
            document.querySelectorAll('.filter-row .seg').forEach(x => x.classList.toggle('on', x === b));
            $('gpuDownload').href = '/api/gpu.csv?hours=' + hours;
            load();
        }));
        let rz = null;
        window.addEventListener('resize', () => { clearTimeout(rz); rz = setTimeout(render, 150); });
        load();
    }

    /* Delete buttons of the Results list ask before they act. */
    function initDeleteButtons() {
        document.querySelectorAll('form.confirm-delete').forEach(f => f.addEventListener('submit', e => {
            if (!confirm(f.dataset.confirm)) e.preventDefault();
        }));
    }

    /* The tick boxes of the lists: several results are archived at once on the Results page, and
       several archived results deleted at once on the Archive page. */
    function initPick() {
        const form = $('pickForm');
        if (!form) return;
        const boxes = Array.from(document.querySelectorAll('input[form=pickForm][name=id]'));
        const all = $('pickAll'), count = $('pickCount'), go = $('pickGo'), none = $('pickNone');
        const idle = count.textContent, deleting = form.dataset.does === 'delete';
        const named = n => (n === 1 ? '1 ' : n + ' ') + (deleting ? 'archived ' : '') + (n === 1 ? 'result' : 'results');
        let last = null;                                   // the box ticked last, for Shift
        const chosen = () => boxes.filter(b => b.checked);
        const update = () => {
            const picked = chosen(), n = picked.length;
            const bytes = picked.reduce((sum, b) => sum + (Number(b.dataset.bytes) || 0), 0);
            boxes.forEach(b => b.closest('tr').classList.toggle('picked', b.checked));
            count.textContent = !n ? idle : named(n) + ' ticked' + (bytes ? ', ' + sizeText(bytes) + ' of audio' : '');
            form.classList.toggle('some', n > 0);
            go.disabled = none.disabled = !n;
            all.checked = n > 0 && n === boxes.length;
            all.indeterminate = n > 0 && n < boxes.length;
            all.disabled = !boxes.length;
        };
        boxes.forEach(b => b.addEventListener('click', e => {
            if (e.shiftKey && last && last !== b) {        // Shift: every box from the last one to this
                const i = boxes.indexOf(last), j = boxes.indexOf(b);
                boxes.slice(Math.min(i, j), Math.max(i, j) + 1).forEach(x => { x.checked = b.checked; });
            }
            last = b;
            update();
        }));
        all.addEventListener('change', () => { boxes.forEach(b => { b.checked = all.checked; }); update(); });
        none.addEventListener('click', () => { boxes.forEach(b => { b.checked = false; }); update(); });
        form.addEventListener('submit', e => {
            const picked = chosen(), n = picked.length;
            const bytes = picked.reduce((sum, b) => sum + (Number(b.dataset.bytes) || 0), 0);
            const what = named(n);
            const text = deleting
                ? 'Delete ' + what + ' with ' + (n === 1 ? 'its' : 'their') + ' texts from the server? This cannot be undone.'
                : bytes
                ? 'Archive ' + what + '? ' + (n === 1 ? 'Its' : 'Their') + ' audio (' + sizeText(bytes) +
                  ') is deleted from the server and cannot be brought back. The transcripts, the translations and the summaries are kept.'
                : 'Move ' + what + ' to the Archive? ' + (n === 1 ? 'It has' : 'They have') + ' no audio to delete; the texts are kept.';
            if (!n || !confirm(text)) e.preventDefault();
        });
        window.addEventListener('pageshow', update);       // a browser may bring ticks back with the page
        update();
    }

    document.addEventListener('DOMContentLoaded', () => {
        initTheme();
        initDeleteButtons();
        initPick();
        initInfo();
        pollStatus();
        setInterval(pollStatus, 3000);
    });
    return { initStartForm, initJob, initGpu, initStatus };
})();
