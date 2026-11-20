"""Asisten AI customer service SI-PENAKERLA (Claude + tool use).

Alur: pesan pengguna -> model -> (opsional) model memanggil alat untuk membaca data -> jawaban.

Keamanan data:
- Identitas pengguna HANYA diambil dari sesi login (current_user), tidak pernah dari argumen alat
  atau dari isi chat, sehingga model tidak bisa diminta membaca data orang lain.
- Alat dibatasi per peran, dan dicek ulang di run_tool (bukan hanya disembunyikan dari daftar alat).
- Alat hanya membaca data; tidak ada alat yang mengubah data.
"""
import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict, deque

from flask import current_app

from app.models.lamaran import Lamaran
from app.models.lowongan import Lowongan
from app.models.pencari_kerja import PencariKerja
from app.models.perusahaan import Perusahaan
from app.services.chatbot_kb import bangun_system_prompt
from app.utils.referensi import PENDIDIKAN_VALID
from app.utils.waktu import today_wib

MAKS_PUTARAN_ALAT = 4      # batas bolak-balik model <-> alat dalam satu pertanyaan
MAKS_HASIL_LOWONGAN = 5
MAKS_HASIL_LAMARAN = 10


class ChatbotError(Exception):
    """Galat yang pesannya aman ditampilkan ke pengguna."""

    def __init__(self, pesan, status=503):
        super().__init__(pesan)
        self.pesan = pesan
        self.status = status


# --------------------------------------------------------------------------------------
# Pembatas laju (in-memory, per proses). Untuk produksi multi-worker pakai Redis/Flask-Limiter.
# --------------------------------------------------------------------------------------
_log_permintaan = defaultdict(deque)
_kunci = threading.Lock()


def lewat_batas_laju(kunci, maksimal, jendela=60.0, sekarang=None):
    """True jika `kunci` sudah melebihi `maksimal` permintaan dalam `jendela` detik."""
    sekarang = time.monotonic() if sekarang is None else sekarang
    with _kunci:
        log = _log_permintaan[kunci]
        while log and sekarang - log[0] > jendela:
            log.popleft()
        if len(log) >= maksimal:
            return True
        log.append(sekarang)
        return False


def reset_batas_laju():
    with _kunci:
        _log_permintaan.clear()


# --------------------------------------------------------------------------------------
# Definisi alat
# --------------------------------------------------------------------------------------
ALAT_CARI_LOWONGAN = {
    'name': 'cari_lowongan',
    'description': (
        'Cari lowongan yang SEDANG DIBUKA di SI-PENAKERLA (status aktif dan tenggat belum lewat). '
        'Semua filter bersifat opsional dan digabung dengan AND. Pakai untuk pertanyaan seperti '
        '"ada lowongan apa", "lowongan admin di Babat", atau "lowongan untuk lulusan SMA/SMK".'
    ),
    'input_schema': {
        'type': 'object',
        'properties': {
            'posisi': {'type': 'string', 'description': 'Kata kunci nama posisi, mis. "admin", "sopir".'},
            'lokasi': {'type': 'string', 'description': 'Kata kunci lokasi kerja, mis. "Babat".'},
            'pendidikan': {'type': 'string', 'enum': PENDIDIKAN_VALID,
                           'description': 'Jenjang pendidikan pelamar.'},
        },
        'required': [],
    },
}

ALAT_STATUS_LAMARAN = {
    'name': 'status_lamaran_saya',
    'description': (
        'Ambil daftar lamaran milik pengguna yang sedang login beserta statusnya, dan apakah profilnya '
        'sudah lengkap. Pakai untuk "bagaimana status lamaran saya" atau "kenapa saya tidak bisa melamar". '
        'Tidak memerlukan argumen; selalu hanya untuk pengguna yang sedang login.'
    ),
    'input_schema': {'type': 'object', 'properties': {}, 'required': []},
}

ALAT_STATUS_PERUSAHAAN = {
    'name': 'status_akun_perusahaan',
    'description': (
        'Ambil status verifikasi perusahaan milik pengguna yang sedang login dan jumlah lowongannya per '
        'status. Pakai untuk "kenapa tidak bisa menambah lowongan" atau "kenapa lowongan saya tidak tampil". '
        'Tidak memerlukan argumen.'
    ),
    'input_schema': {'type': 'object', 'properties': {}, 'required': []},
}


def alat_untuk(user):
    """Daftar alat yang boleh dipakai sesuai peran pengguna."""
    alat = [ALAT_CARI_LOWONGAN]
    if getattr(user, 'is_authenticated', False):
        if user.role == 'pencari_kerja':
            alat.append(ALAT_STATUS_LAMARAN)
        elif user.role == 'perusahaan':
            alat.append(ALAT_STATUS_PERUSAHAAN)
    return alat


# --------------------------------------------------------------------------------------
# Pelaksana alat
# --------------------------------------------------------------------------------------
def _rupiah(nilai):
    if nilai is None:
        return 'Tidak dicantumkan'
    return 'Rp ' + f'{int(nilai):,}'.replace(',', '.')


def _teks(nilai, maks=100):
    return nilai.strip()[:maks] if isinstance(nilai, str) else ''


def _cari_lowongan(argumen, user):
    pendidikan = argumen.get('pendidikan')
    if pendidikan not in PENDIDIKAN_VALID:
        pendidikan = None
    rows = Lowongan.search(
        posisi=_teks(argumen.get('posisi')) or None,
        lokasi=_teks(argumen.get('lokasi')) or None,
        pendidikan=pendidikan,
    )
    # Tautan detail hanya berguna (dan hanya bisa dibuka) oleh pencari kerja yang login.
    boleh_tautan = getattr(user, 'is_authenticated', False) and user.role == 'pencari_kerja'
    hasil = []
    for r in rows[:MAKS_HASIL_LOWONGAN]:
        item = {
            'posisi': r['posisi'],
            'perusahaan': r['nama_perusahaan'],
            'lokasi': r['lokasi'],
            'gaji': _rupiah(r.get('gaji')),
            'pendidikan': r['pendidikan'],
            'jumlah_kebutuhan': r['jumlah_kebutuhan'],
            'tenggat': r['deadline'].isoformat() if r.get('deadline') else None,
        }
        if boleh_tautan:
            item['tautan'] = f"/pencari/lowongan/{r['id']}"
        hasil.append(item)
    return {
        'total_ditemukan': len(rows),
        'jumlah_ditampilkan': len(hasil),
        'lowongan': hasil,
        'catatan': None if boleh_tautan else 'Pengguna perlu login sebagai Pencari Kerja untuk melamar.',
    }


def _status_lamaran(user):
    if not getattr(user, 'is_authenticated', False) or user.role != 'pencari_kerja':
        return {'galat': 'Alat ini hanya untuk pengguna Pencari Kerja yang sudah login.'}
    profil_lengkap = PencariKerja.is_profile_complete(user.id)
    pencari = PencariKerja.get_by_user_id(user.id)
    daftar = Lamaran.get_by_pencari(pencari['id']) if pencari else []
    return {
        'profil_lengkap': profil_lengkap,
        'total_lamaran': len(daftar),
        'lamaran': [
            {
                'posisi': l['posisi'],
                'perusahaan': l['nama_perusahaan'],
                'tanggal_lamaran': l['tanggal_lamaran'].isoformat() if l.get('tanggal_lamaran') else None,
                'status': l['status'],
            }
            for l in daftar[:MAKS_HASIL_LAMARAN]
        ],
    }


def _status_perusahaan(user):
    if not getattr(user, 'is_authenticated', False) or user.role != 'perusahaan':
        return {'galat': 'Alat ini hanya untuk pengguna Perusahaan yang sudah login.'}
    perusahaan = Perusahaan.get_by_user_id(user.id)
    if not perusahaan:
        return {'profil_perusahaan_ada': False}
    hari_ini = today_wib()
    per_status = {'draft': 0, 'aktif': 0, 'ditutup': 0}
    aktif_lewat_tenggat = 0
    for l in Lowongan.get_by_perusahaan(perusahaan['id']):
        per_status[l['status']] = per_status.get(l['status'], 0) + 1
        if l['status'] == 'aktif' and l['deadline'] and l['deadline'] < hari_ini:
            aktif_lewat_tenggat += 1
    return {
        'profil_perusahaan_ada': True,
        'status_verifikasi': perusahaan['status_verifikasi'],
        'jumlah_lowongan_per_status': per_status,
        'aktif_tapi_sudah_lewat_tenggat': aktif_lewat_tenggat,
    }


def run_tool(nama, argumen, user):
    """Jalankan alat. Selalu mengembalikan dict yang bisa di-JSON-kan; galat tidak dilempar ke model."""
    argumen = argumen if isinstance(argumen, dict) else {}
    try:
        if nama == 'cari_lowongan':
            return _cari_lowongan(argumen, user)
        if nama == 'status_lamaran_saya':
            return _status_lamaran(user)
        if nama == 'status_akun_perusahaan':
            return _status_perusahaan(user)
        return {'galat': f'Alat "{nama}" tidak dikenal.'}
    except Exception:
        current_app.logger.exception('Alat chatbot gagal: %s', nama)
        return {'galat': 'Data tidak dapat diambil saat ini.'}


# --------------------------------------------------------------------------------------
# Klien dan pemanggilan model
# --------------------------------------------------------------------------------------
def _dapatkan_klien():
    klien = current_app.extensions.get('chatbot_client')
    if klien is not None:
        return klien
    kunci = current_app.config.get('ANTHROPIC_API_KEY')
    if not kunci:
        raise ChatbotError('Asisten AI belum diaktifkan. Silakan hubungi admin.', 503)
    try:
        import anthropic
    except ImportError:
        current_app.logger.error('Paket "anthropic" belum terpasang (pip install -r requirements.txt).')
        raise ChatbotError('Asisten AI belum dikonfigurasi dengan benar. Silakan hubungi admin.', 503)
    klien = anthropic.Anthropic(api_key=kunci, timeout=30.0, max_retries=1)
    current_app.extensions['chatbot_client'] = klien
    return klien


def _gabung_pesan_beruntun(pesan):
    """Gabungkan pesan berperan sama yang bersebelahan agar urutan user/assistant bergantian."""
    hasil = []
    for p in pesan:
        if hasil and hasil[-1]['role'] == p['role']:
            hasil[-1]['content'] += '\n' + p['content']
        else:
            hasil.append(dict(p))
    return hasil


def siapkan_pesan(riwayat, pesan_baru, maks_riwayat):
    """Bersihkan riwayat dari klien (tidak tepercaya) lalu tambahkan pesan baru.

    Hanya peran user/assistant berisi teks yang diterima; panjang dibatasi; pesan pertama harus user.
    """
    bersih = []
    if isinstance(riwayat, list):
        for item in riwayat[-maks_riwayat:]:
            if not isinstance(item, dict):
                continue
            role, isi = item.get('role'), item.get('content')
            if role in ('user', 'assistant') and isinstance(isi, str) and isi.strip():
                bersih.append({'role': role, 'content': isi.strip()[:2000]})
    while bersih and bersih[0]['role'] != 'user':
        bersih.pop(0)
    bersih.append({'role': 'user', 'content': pesan_baru})
    return _gabung_pesan_beruntun(bersih)


def _jawab_anthropic(pesan, sistem, alat, user):
    cfg = current_app.config
    klien = _dapatkan_klien()

    def panggil():
        return klien.messages.create(
            model=cfg['CHATBOT_MODEL'],
            max_tokens=cfg['CHATBOT_MAX_TOKENS'],
            system=sistem,
            tools=alat,
            messages=pesan,
        )

    try:
        resp = panggil()
        putaran = 0
        while resp.stop_reason == 'tool_use' and putaran < MAKS_PUTARAN_ALAT:
            putaran += 1
            pesan.append({'role': 'assistant', 'content': resp.content})
            hasil_alat = []
            for blok in resp.content:
                if blok.type == 'tool_use':
                    hasil = run_tool(blok.name, blok.input, user)
                    hasil_alat.append({
                        'type': 'tool_result',
                        'tool_use_id': blok.id,
                        'content': json.dumps(hasil, ensure_ascii=False, default=str),
                    })
            pesan.append({'role': 'user', 'content': hasil_alat})
            resp = panggil()
    except ChatbotError:
        raise
    except Exception:
        current_app.logger.exception('Pemanggilan model chatbot gagal')
        raise ChatbotError(PESAN_TIDAK_TERHUBUNG, 502)

    teks = ''.join(b.text for b in resp.content if getattr(b, 'type', None) == 'text').strip()
    if not teks:
        raise ChatbotError(PESAN_KOSONG, 502)
    return teks


# --------------------------------------------------------------------------------------
# Gemini (Google AI Studio) lewat REST generateContent, tanpa paket tambahan
# --------------------------------------------------------------------------------------
GEMINI_URL = 'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent'
# Model Gemini "berpikir" dulu, dan token berpikir ikut dihitung ke batas keluaran, jadi batasnya dibuat longgar.
GEMINI_MAX_TOKENS = 2048

PESAN_TIDAK_TERHUBUNG = 'Maaf, asisten sedang tidak dapat dihubungi. Silakan coba lagi sebentar lagi.'
PESAN_KOSONG = 'Maaf, saya belum bisa menjawab itu. Coba tulis ulang pertanyaannya.'
PESAN_KUOTA = 'Asisten sedang ramai (kuota layanan AI sedang penuh). Silakan coba lagi beberapa saat lagi.'


def _http_post(url, headers, body, timeout=30):
    """POST JSON, kembalikan (status, data_json). Galat jaringan dilempar ke pemanggil."""
    req = urllib.request.Request(
        url, data=json.dumps(body).encode('utf-8'), method='POST',
        headers={**headers, 'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        try:
            data = json.loads(e.read().decode('utf-8'))
        except Exception:
            data = {}
        return e.code, data


def _deklarasi_gemini(alat):
    """Ubah definisi alat (format Anthropic) ke functionDeclarations Gemini."""
    hasil = []
    for a in alat:
        d = {'name': a['name'], 'description': a['description']}
        skema = a['input_schema']
        if skema.get('properties'):                      # Gemini menolak objek parameter kosong
            d['parameters'] = {'type': 'object', 'properties': skema['properties']}
            if skema.get('required'):
                d['parameters']['required'] = skema['required']
        hasil.append(d)
    return hasil


def _galat_gemini(status, data):
    pesan_google = ((data or {}).get('error') or {}).get('message', '')
    if status == 429:
        current_app.logger.warning('Kuota Gemini tercapai: %s', pesan_google)
        return ChatbotError(PESAN_KUOTA, 429)
    # 400/403/404 biasanya key salah, model tidak tersedia di paket gratis, atau project tidak eligible.
    current_app.logger.error('Gemini mengembalikan HTTP %s: %s', status, pesan_google)
    return ChatbotError(PESAN_TIDAK_TERHUBUNG, 502)


def _jawab_gemini(pesan, sistem, alat, user):
    cfg = current_app.config
    kunci = cfg.get('GEMINI_API_KEY')
    if not kunci:
        raise ChatbotError('Asisten AI belum diaktifkan. Silakan hubungi admin.', 503)
    url = GEMINI_URL.format(model=urllib.parse.quote(cfg['GEMINI_MODEL'], safe='.-_'))
    headers = {'x-goog-api-key': kunci}          # lewat header, bukan query string, agar tidak masuk log URL
    contents = [{'role': 'model' if m['role'] == 'assistant' else 'user', 'parts': [{'text': m['content']}]}
                for m in pesan]
    deklarasi = _deklarasi_gemini(alat)

    def panggil():
        body = {
            'systemInstruction': {'parts': [{'text': sistem}]},
            'contents': contents,
            'tools': [{'functionDeclarations': deklarasi}],
            'generationConfig': {'maxOutputTokens': max(cfg['CHATBOT_MAX_TOKENS'], GEMINI_MAX_TOKENS)},
        }
        status, data = _http_post(url, headers, body)
        if status != 200:
            raise _galat_gemini(status, data)
        return data

    def bagian_dari(data):
        kandidat = (data.get('candidates') or [None])[0]
        if not kandidat:                                  # mis. diblokir filter keamanan
            raise ChatbotError(PESAN_KOSONG, 502)
        return (kandidat.get('content') or {}).get('parts') or []

    try:
        bagian = bagian_dari(panggil())
        putaran = 0
        while putaran < MAKS_PUTARAN_ALAT:
            panggilan = [b['functionCall'] for b in bagian if 'functionCall' in b]
            if not panggilan:
                break
            putaran += 1
            # Bagian dari model dikembalikan APA ADANYA (termasuk thoughtSignature) -- wajib untuk Gemini 3.
            contents.append({'role': 'model', 'parts': bagian})
            respons = []
            for fc in panggilan:
                hasil = run_tool(fc.get('name'), fc.get('args'), user)
                hasil = json.loads(json.dumps(hasil, ensure_ascii=False, default=str))
                fr = {'name': fc.get('name'), 'response': {'result': hasil}}
                if fc.get('id'):
                    fr['id'] = fc['id']
                respons.append({'functionResponse': fr})
            contents.append({'role': 'user', 'parts': respons})
            bagian = bagian_dari(panggil())
    except ChatbotError:
        raise
    except Exception:
        current_app.logger.exception('Pemanggilan Gemini gagal')
        raise ChatbotError(PESAN_TIDAK_TERHUBUNG, 502)

    teks = ''.join(b.get('text', '') for b in bagian
                   if isinstance(b, dict) and not b.get('thought') and 'functionCall' not in b).strip()
    if not teks:
        raise ChatbotError(PESAN_KOSONG, 502)
    return teks


def jawab(pesan_baru, riwayat, user):
    """Hasilkan jawaban asisten sebagai teks. Melempar ChatbotError bila gagal."""
    cfg = current_app.config
    pesan = siapkan_pesan(riwayat, pesan_baru, cfg['CHATBOT_MAX_HISTORY'])
    sistem = bangun_system_prompt(user, today_wib())
    alat = alat_untuk(user)

    penyedia = (cfg.get('CHATBOT_PROVIDER') or 'gemini').strip().lower()
    if penyedia == 'gemini':
        return _jawab_gemini(pesan, sistem, alat, user)
    if penyedia == 'anthropic':
        return _jawab_anthropic(pesan, sistem, alat, user)
    current_app.logger.error('CHATBOT_PROVIDER tidak dikenal: %r (pilihan: gemini, anthropic)', penyedia)
    raise ChatbotError('Asisten AI belum dikonfigurasi dengan benar. Silakan hubungi admin.', 503)
