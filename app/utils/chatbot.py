"""Asisten karier SI-PENAKERLA dengan Gemini API dan fallback FAQ lokal."""
import json
import logging
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

LOGGER = logging.getLogger(__name__)
GEMINI_API_BASE = 'https://generativelanguage.googleapis.com/v1beta/models'


def _faq_reply(message):
    text = (message or '').lower()
    if any(word in text for word in ('lowongan', 'pekerjaan', 'kerja', 'loker', 'cari kerja')):
        return ('Untuk mencari pekerjaan, buka menu **Lowongan** lalu pilih urutan **Paling Cocok**. '
                'Periksa posisi, lokasi, pendidikan, dan tenggat sebelum melamar. '
                'Lowongan eksternal tersedia pada menu **Lowongan Eksternal** dan proses lamar dilakukan di situs sumber.')
    if any(word in text for word in ('portofolio', 'portfolio', 'proyek', 'project')):
        return ('Tambahkan karya yang relevan pada menu **Keahlian & Portofolio**. Sertakan judul, ringkasan hasil, '
                'tahun, dan tautan publik seperti GitHub atau Behance. Jangan memasukkan dokumen rahasia perusahaan.')
    if any(word in text for word in ('skill', 'keahlian', 'keterampilan', 'kemampuan')):
        return ('Kelola keahlian pada menu **Keahlian & Portofolio**. Tambahkan nama skill, kategori, tingkat penguasaan, '
                'dan lama pengalaman secara jujur. Skill ini dipakai sebagai salah satu dasar pencocokan lowongan.')
    if any(word in text for word in ('cv', 'resume', 'lamaran', 'profil')):
        return ('Lengkapi profil, keahlian, dan pengalaman kerja terlebih dahulu. Setelah itu buka **CV Builder** '
                'untuk melihat serta mencetak CV. Perkembangan status lamaran dapat dilihat pada menu **Lamaran Saya**.')
    if any(word in text for word in ('wawancara', 'interview')):
        return ('Persiapan wawancara: pelajari perusahaan dan posisi, siapkan contoh pengalaman dengan metode STAR '
                '(Situasi, Tugas, Aksi, Hasil), datang tepat waktu, dan siapkan pertanyaan tentang pekerjaan. '
                'Jangan mengarang pengalaman atau sertifikasi.')
    if any(word in text for word in ('cocok', 'matching', 'skor')):
        return ('Skor kecocokan pada SI-PENAKERLA merupakan estimasi berbasis data pendidikan, skill, lokasi, '
                'dan pengalaman yang tercantum di profil. Skor tinggi bukan jaminan diterima; baca persyaratan '
                'lowongan dan pastikan profil tetap akurat.')
    return ('Saya Asisten Karier SI-PENAKERLA. Saya dapat membantu menjelaskan pencarian lowongan, kecocokan pekerjaan, '
            'profil, CV, portofolio, skill, dan persiapan wawancara. Apa yang ingin kamu tanyakan?')


def _safe_profile_context(profile):
    """Ambil hanya ringkasan profil yang aman dan diperlukan untuk saran karier."""
    profile = profile or {}
    return {
        'pendidikan': profile.get('pendidikan'),
        'kecamatan': profile.get('kecamatan'),
        'keahlian': [
            {
                'nama_skill': item.get('nama_skill'),
                'kategori': item.get('kategori'),
                'tingkat': item.get('tingkat'),
                'pengalaman_tahun': float(item.get('pengalaman_tahun') or 0),
            }
            for item in profile.get('keahlian', [])[:30]
        ],
        'pengalaman': [
            {'posisi': item.get('posisi'), 'tahun_mulai': item.get('tahun_mulai'),
             'tahun_selesai': item.get('tahun_selesai')}
            for item in profile.get('pengalaman', [])[:10]
        ],
    }


def _extract_gemini_text(result):
    """Gabungkan teks dari candidate pertama pada respons Gemini generateContent."""
    candidates = result.get('candidates') or []
    if not candidates:
        return ''
    content = candidates[0].get('content') or {}
    parts = content.get('parts') or []
    return '\n'.join(
        part.get('text', '').strip()
        for part in parts
        if isinstance(part, dict) and part.get('text', '').strip()
    ).strip()


def _history_contents(history):
    """Validasi riwayat percakapan dan konversi ke format Gemini."""
    contents = []
    if not isinstance(history, list):
        return contents
    for item in history[-8:]:
        if not isinstance(item, dict):
            continue
        role = item.get('role')
        content = item.get('content')
        if role not in ('user', 'model') or not isinstance(content, str):
            continue
        content = content.strip()
        if content:
            contents.append({'role': role, 'parts': [{'text': content[:3000]}]})
    return contents


def _google_error_message(exc):
    """Baca ringkasan error Google tanpa mencatat API key atau request pengguna."""
    try:
        body = exc.read(64 * 1024).decode('utf-8', errors='replace')
        data = json.loads(body)
        message = data.get('error', {}).get('message')
        return message.strip()[:240] if isinstance(message, str) and message.strip() else ''
    except (ValueError, AttributeError, TypeError):
        return ''


def generate_reply_detailed(message, profile=None, api_key=None, model=None, history=None):
    """Return (reply, mode, warning) and expose actionable API diagnostics."""
    if not (api_key and str(api_key).strip() and model and str(model).strip()):
        return (
            _faq_reply(message),
            'faq',
            'Gemini belum diaktifkan. Tambahkan GEMINI_API_KEY pada file .env, lalu restart Flask. '
            'Saat ini jawaban menggunakan FAQ lokal.'
        )

    # Jangan kirim NIK, tanggal lahir, alamat lengkap, email, atau dokumen CV ke AI.
    safe_context = _safe_profile_context(profile)
    system_instruction = (
        'Kamu adalah Asisten Karier SI-PENAKERLA untuk pencari kerja di Kabupaten Lamongan. '
        'Jawab dalam Bahasa Indonesia dengan ringkas, ramah, dan praktis. Bantu pencarian kerja, '
        'penyesuaian CV, portofolio, skill, kecocokan lowongan, dan wawancara. Jangan menjamin '
        'penerimaan kerja, jangan mengarang informasi lowongan, dan sarankan verifikasi ke perusahaan. '
        'Jangan meminta NIK, kata sandi, OTP, atau data pribadi sensitif. Jika pertanyaan di luar karier, '
        'arahkan dengan sopan kembali ke topik layanan SI-PENAKERLA. Konteks profil non-identitas berikut '
        'boleh digunakan untuk mempersonalisasi saran: ' + json.dumps(safe_context, ensure_ascii=False)
    )
    contents = _history_contents(history)
    contents.append({'role': 'user', 'parts': [{'text': message}]})
    payload = {
        'system_instruction': {'parts': [{'text': system_instruction}]},
        'contents': contents,
        'generationConfig': {
            'maxOutputTokens': 700,
        },
    }
    endpoint = f'{GEMINI_API_BASE}/{quote(str(model).strip(), safe="-")}:generateContent'
    request = Request(
        endpoint,
        data=json.dumps(payload, ensure_ascii=False).encode('utf-8'),
        headers={
            'x-goog-api-key': str(api_key).strip(),
            'Content-Type': 'application/json',
            'Accept': 'application/json',
        },
        method='POST',
    )
    try:
        with urlopen(request, timeout=35) as response:
            result = json.loads(response.read(1024 * 1024).decode('utf-8'))
        answer = _extract_gemini_text(result)
        if answer:
            return answer[:6000], 'ai', None
        LOGGER.warning('Gemini API returned no text candidate.')
        return (
            _faq_reply(message), 'faq',
            'Gemini menerima permintaan tetapi tidak mengirim teks jawaban. Coba ubah pertanyaan atau periksa pengaturan keamanan/model di Google AI Studio.'
        )
    except HTTPError as exc:
        google_message = _google_error_message(exc)
        LOGGER.warning('Gemini API returned HTTP status %s.', exc.code)
        if exc.code in (401, 403):
            warning = 'API key Gemini ditolak. Periksa GEMINI_API_KEY dan pastikan key dibuat di Google AI Studio.'
        elif exc.code == 404:
            warning = f'Model Gemini "{model}" tidak ditemukan atau tidak tersedia untuk API key ini. Periksa GEMINI_MODEL.'
        elif exc.code == 429:
            warning = 'Kuota atau batas permintaan Gemini sedang tercapai. Tunggu kuota pulih atau periksa Rate limits di Google AI Studio.'
        elif exc.code >= 500:
            warning = 'Server Gemini sedang mengalami gangguan. Coba kembali beberapa saat lagi.'
        else:
            warning = f'Gemini menolak permintaan (HTTP {exc.code}). Periksa konfigurasi model dan format permintaan.'
        if google_message:
            warning += f' Detail Google: {google_message}'
        return _faq_reply(message), 'faq', warning
    except (URLError, TimeoutError) as exc:
        LOGGER.warning('Gemini network request failed: %s', type(exc).__name__)
        return (
            _faq_reply(message), 'faq',
            'Server SI-PENAKERLA tidak dapat terhubung ke Gemini. Periksa koneksi internet/server dan coba lagi.'
        )
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        LOGGER.warning('Gemini response parsing failed: %s', type(exc).__name__)
        return (
            _faq_reply(message), 'faq',
            'Respons dari Gemini tidak dapat dibaca. Periksa log Flask untuk detail teknis.'
        )
    except Exception as exc:
        LOGGER.exception('Unexpected Gemini integration error: %s', type(exc).__name__)
        return (
            _faq_reply(message), 'faq',
            'Terjadi kesalahan pada integrasi Gemini. Periksa terminal Flask untuk detail error.'
        )


def generate_reply(message, profile=None, api_key=None, model=None):
    """Compatibility helper for code that expects only (reply, mode)."""
    reply, mode, _warning = generate_reply_detailed(
        message, profile=profile, api_key=api_key, model=model
    )
    return reply, mode
