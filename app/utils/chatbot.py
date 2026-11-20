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


def generate_reply(message, profile=None, api_key=None, model=None):
    """Panggil Gemini API bila key tersedia; jika gagal, gunakan FAQ lokal."""
    if not (api_key and model):
        return _faq_reply(message), 'faq'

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
    payload = {
        'system_instruction': {'parts': [{'text': system_instruction}]},
        'contents': [{'role': 'user', 'parts': [{'text': message}]}],
        'generationConfig': {
            'temperature': 0.4,
            'maxOutputTokens': 600,
        },
    }
    endpoint = f'{GEMINI_API_BASE}/{quote(str(model), safe="-")}:generateContent'
    request = Request(
        endpoint,
        data=json.dumps(payload, ensure_ascii=False).encode('utf-8'),
        headers={
            'x-goog-api-key': api_key,
            'Content-Type': 'application/json',
            'Accept': 'application/json',
        },
        method='POST',
    )
    try:
        with urlopen(request, timeout=30) as response:
            result = json.loads(response.read(1024 * 1024).decode('utf-8'))
        answer = _extract_gemini_text(result)
        if answer:
            return answer[:6000], 'ai'
        LOGGER.warning('Gemini API returned no text candidate.')
    except HTTPError as exc:
        # Jangan catat API key, isi pesan, atau seluruh URL/request ke log.
        LOGGER.warning('Gemini API returned HTTP status %s.', exc.code)
    except (URLError, TimeoutError, ValueError, KeyError, IndexError, TypeError) as exc:
        LOGGER.warning('Gemini API request failed: %s', type(exc).__name__)

    return ('Layanan Gemini sedang tidak dapat dihubungi atau kuota gratis sedang mencapai batas. '
            + _faq_reply(message), 'faq')
