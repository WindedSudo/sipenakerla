from flask import Blueprint, current_app, jsonify, request
from flask_login import current_user

from app.services.chatbot import ChatbotError, jawab, lewat_batas_laju

chatbot_bp = Blueprint('chatbot', __name__)


def _galat(pesan, status):
    return jsonify({'jawaban': pesan, 'galat': True}), status


@chatbot_bp.route('/api/chatbot', methods=['POST'])
def chat():
    """Endpoint asisten AI. Terbuka untuk pengunjung (CSRF tetap diwajibkan lewat header X-CSRFToken)."""
    cfg = current_app.config
    login = current_user.is_authenticated

    kunci = f'u{current_user.id}' if login else f'ip{request.remote_addr}'
    batas = cfg['CHATBOT_RATE_LIMIT_USER'] if login else cfg['CHATBOT_RATE_LIMIT_ANON']
    if lewat_batas_laju(kunci, batas):
        return _galat('Terlalu banyak pesan. Tunggu sebentar lalu coba lagi.', 429)

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return _galat('Permintaan tidak valid.', 400)

    pesan = data.get('pesan')
    if not isinstance(pesan, str) or not pesan.strip():
        return _galat('Pesan tidak boleh kosong.', 400)
    pesan = pesan.strip()
    if len(pesan) > cfg['CHATBOT_MAX_INPUT_CHARS']:
        return _galat(f"Pesan terlalu panjang (maksimal {cfg['CHATBOT_MAX_INPUT_CHARS']} karakter).", 400)

    try:
        teks = jawab(pesan, data.get('riwayat'), current_user)
    except ChatbotError as e:
        return _galat(e.pesan, e.status)
    return jsonify({'jawaban': teks})
