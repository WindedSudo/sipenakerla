/* Widget asisten AI SI-PENAKERLA.
 * Teks dari server selalu dirender lewat textContent / node DOM (bukan innerHTML), jadi aman dari XSS.
 * Riwayat disimpan di sessionStorage (per tab, per pengguna) agar percakapan tidak hilang saat pindah halaman. */
document.addEventListener('DOMContentLoaded', function () {
    var root = document.getElementById('chatbot');
    if (!root) return;

    var toggle = document.getElementById('chatbotToggle');
    var panel = document.getElementById('chatbotPanel');
    var closeBtn = document.getElementById('chatbotClose');
    var list = document.getElementById('chatbotMessages');
    var chips = document.getElementById('chatbotChips');
    var form = document.getElementById('chatbotForm');
    var input = document.getElementById('chatbotInput');
    var sendBtn = document.getElementById('chatbotSend');

    var endpoint = root.dataset.endpoint;
    var storageKey = 'penakerla_chat_v1_' + root.dataset.user;
    var MAX_STORED = 20;
    var GREETING = 'Halo! Saya asisten AI SI-PENAKERLA. Ada yang bisa saya bantu?';

    var state = { open: false, messages: [] };   // messages: [{role: 'user'|'assistant', content: string}]
    var busy = false;

    function save() {
        try { sessionStorage.setItem(storageKey, JSON.stringify(state)); } catch (e) { /* abaikan */ }
    }
    function load() {
        try {
            var raw = sessionStorage.getItem(storageKey);
            if (!raw) return;
            var parsed = JSON.parse(raw);
            if (parsed && Array.isArray(parsed.messages)) {
                state.open = !!parsed.open;
                state.messages = parsed.messages.filter(function (m) {
                    return m && (m.role === 'user' || m.role === 'assistant') && typeof m.content === 'string';
                }).slice(-MAX_STORED);
            }
        } catch (e) { /* abaikan */ }
    }

    // Jalur internal yang dijadikan tautan. Selain itu tetap teks biasa.
    var LINK_RE = /(\/(?:pencari|perusahaan)\/[A-Za-z0-9_\-\/]*[A-Za-z0-9_\-]|\/login\b|\/register\b|\/notifikasi\b)/g;

    function fillText(el, text) {
        var last = 0, m;
        LINK_RE.lastIndex = 0;
        while ((m = LINK_RE.exec(text)) !== null) {
            // Lewati jalur yang menempel pada kata/URL lain (mis. "https://situs.com/pencari/x").
            if (m.index > 0 && /[A-Za-z0-9_.:\/\-]/.test(text.charAt(m.index - 1))) continue;
            if (m.index > last) el.appendChild(document.createTextNode(text.slice(last, m.index)));
            var a = document.createElement('a');
            a.href = m[0];
            a.textContent = m[0];
            el.appendChild(a);
            last = m.index + m[0].length;
        }
        if (last < text.length) el.appendChild(document.createTextNode(text.slice(last)));
    }

    function scrollDown() { list.scrollTop = list.scrollHeight; }

    function bubble(role, text, isError) {
        var el = document.createElement('div');
        el.className = 'chatbot-msg ' + (role === 'user' ? 'user' : 'bot') + (isError ? ' error' : '');
        fillText(el, text);
        list.appendChild(el);
        scrollDown();
        return el;
    }

    function showTyping() {
        var el = document.createElement('div');
        el.className = 'chatbot-msg bot';
        el.setAttribute('aria-label', 'Asisten sedang mengetik');
        el.innerHTML = '<span class="chatbot-typing"><span></span><span></span><span></span></span>'; // konten statis
        list.appendChild(el);
        scrollDown();
        return el;
    }

    function render() {
        list.textContent = '';
        bubble('assistant', GREETING);
        state.messages.forEach(function (m) { bubble(m.role, m.content); });
        chips.hidden = state.messages.length > 0;
    }

    function setOpen(open) {
        state.open = open;
        panel.hidden = !open;
        toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
        toggle.setAttribute('aria-label', open ? 'Tutup asisten AI' : 'Buka asisten AI');
        if (open) { scrollDown(); input.focus(); }
        save();
    }

    function setBusy(value) {
        busy = value;
        input.disabled = value;
        sendBtn.disabled = value;
    }

    function send(text) {
        text = (text || '').trim();
        if (!text || busy) return;

        var riwayat = state.messages.slice(-10);   // riwayat SEBELUM pesan ini
        state.messages.push({ role: 'user', content: text });
        bubble('user', text);
        chips.hidden = true;
        input.value = '';
        setBusy(true);
        var typing = showTyping();

        function gagal(pesan) {
            typing.remove();
            state.messages.pop();                  // pesan gagal tidak ikut riwayat
            bubble('assistant', pesan, true);
            input.value = text;                    // kembalikan agar bisa dikirim ulang
            chips.hidden = state.messages.length > 0;
            save();
            setBusy(false);
            input.focus();
        }

        fetch(endpoint, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', 'X-CSRFToken': window.getCSRFToken() },
            body: JSON.stringify({ pesan: text, riwayat: riwayat })
        })
            .then(function (res) {
                return res.json().then(
                    function (data) { return { ok: res.ok, status: res.status, data: data }; },
                    function () { return { ok: false, status: res.status, data: null }; }   // bukan JSON (mis. halaman error CSRF)
                );
            })
            .then(function (r) {
                if (!r.ok || !r.data || typeof r.data.jawaban !== 'string') {
                    var pesan = (r.data && r.data.jawaban) ||
                        (r.status === 400 ? 'Sesi halaman sudah kedaluwarsa. Muat ulang halaman lalu coba lagi.'
                                          : 'Maaf, terjadi gangguan. Silakan coba lagi.');
                    return gagal(pesan);
                }
                typing.remove();
                state.messages.push({ role: 'assistant', content: r.data.jawaban });
                state.messages = state.messages.slice(-MAX_STORED);
                bubble('assistant', r.data.jawaban);
                save();
                setBusy(false);
                input.focus();
            })
            .catch(function () { gagal('Tidak dapat terhubung ke server. Periksa koneksi internet Anda.'); });
    }

    toggle.addEventListener('click', function () { setOpen(!state.open); });
    closeBtn.addEventListener('click', function () { setOpen(false); toggle.focus(); });
    document.addEventListener('keydown', function (e) {
        if (e.key === 'Escape' && state.open) { setOpen(false); toggle.focus(); }
    });
    form.addEventListener('submit', function (e) { e.preventDefault(); send(input.value); });
    chips.addEventListener('click', function (e) {
        var chip = e.target.closest('.chatbot-chip');
        if (chip) send(chip.textContent);
    });

    // Hapus percakapan tersimpan saat logout (komputer bersama).
    document.querySelectorAll('a[href*="/logout"]').forEach(function (a) {
        a.addEventListener('click', function () {
            try { sessionStorage.removeItem(storageKey); } catch (e) { /* abaikan */ }
        });
    });

    load();
    render();
    setOpen(state.open);
});
