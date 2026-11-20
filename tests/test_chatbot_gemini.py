import io
import json
from urllib.error import HTTPError
from app.utils import chatbot


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def read(self, limit=-1):
        data = json.dumps(self.payload).encode('utf-8')
        return data[:limit]


def test_faq_fallback_without_api_key():
    reply, mode = chatbot.generate_reply('Bagaimana cara menambahkan skill?')
    assert mode == 'faq'
    assert 'Keahlian' in reply


def test_gemini_request_and_response(monkeypatch):
    captured = {}

    def fake_urlopen(request, timeout):
        captured['url'] = request.full_url
        captured['headers'] = {k.lower(): v for k, v in request.header_items()}
        captured['timeout'] = timeout
        captured['payload'] = json.loads(request.data.decode('utf-8'))
        return FakeResponse({
            'candidates': [{
                'content': {'parts': [{'text': 'Buat CV yang menonjolkan keahlian relevan.'}]}
            }]
        })

    monkeypatch.setattr(chatbot, 'urlopen', fake_urlopen)
    profile = {
        'pendidikan': 'D3',
        'kecamatan': 'Lamongan',
        'keahlian': [{'nama_skill': 'Python', 'kategori': 'Teknis', 'tingkat': 'Menengah'}],
        'pengalaman': [{'posisi': 'Programmer', 'tahun_mulai': 2023, 'tahun_selesai': 2024}],
        'nik': 'MUST_NOT_BE_SENT',
        'email': 'private@example.com',
    }

    reply, mode = chatbot.generate_reply(
        'Bagaimana memperbaiki CV saya?', profile=profile,
        api_key='test-api-key', model='gemini-3.5-flash-lite'
    )

    assert mode == 'ai'
    assert 'Buat CV' in reply
    assert captured['url'].endswith('/models/gemini-3.5-flash-lite:generateContent')
    assert captured['headers']['x-goog-api-key'] == 'test-api-key'
    assert captured['timeout'] == 30
    body = captured['payload']
    assert body['contents'][0]['parts'][0]['text'] == 'Bagaimana memperbaiki CV saya?'
    system_text = body['system_instruction']['parts'][0]['text']
    assert 'Python' in system_text
    assert 'MUST_NOT_BE_SENT' not in system_text
    assert 'private@example.com' not in system_text


def test_empty_gemini_candidate_falls_back(monkeypatch):
    monkeypatch.setattr(chatbot, 'urlopen', lambda *args, **kwargs: FakeResponse({'candidates': []}))
    reply, mode = chatbot.generate_reply(
        'Bagaimana mencari lowongan?', api_key='test-api-key', model='gemini-3.5-flash-lite'
    )
    assert mode == 'faq'
    assert 'Lowongan' in reply


def test_gemini_detailed_reports_missing_api_key():
    reply, mode, warning = chatbot.generate_reply_detailed('hai')
    assert mode == 'faq'
    assert 'Gemini belum diaktifkan' in warning
    assert reply


def test_gemini_sends_previous_turns(monkeypatch):
    captured = {}

    def fake_urlopen(request, timeout):
        captured['payload'] = json.loads(request.data.decode('utf-8'))
        return FakeResponse({
            'candidates': [{'content': {'parts': [{'text': 'Baik, saya bantu.'}]}}]
        })

    monkeypatch.setattr(chatbot, 'urlopen', fake_urlopen)
    reply, mode, warning = chatbot.generate_reply_detailed(
        'Bagaimana memasukkan itu ke CV?',
        api_key='test-api-key',
        model='gemini-3.5-flash-lite',
        history=[
            {'role': 'user', 'content': 'Saya bisa Python.'},
            {'role': 'model', 'content': 'Skill Python bisa ditampilkan di CV.'},
        ],
    )
    assert mode == 'ai'
    assert warning is None
    assert reply == 'Baik, saya bantu.'
    contents = captured['payload']['contents']
    assert contents[0]['role'] == 'user'
    assert contents[0]['parts'][0]['text'] == 'Saya bisa Python.'
    assert contents[1]['role'] == 'model'
    assert contents[2]['parts'][0]['text'] == 'Bagaimana memasukkan itu ke CV?'


def test_gemini_quota_error_has_actionable_warning(monkeypatch):
    error_body = json.dumps({'error': {'message': 'Resource exhausted'}}).encode('utf-8')

    def fake_urlopen(*args, **kwargs):
        raise HTTPError(
            'https://generativelanguage.googleapis.com/test',
            429, 'Too Many Requests', {}, io.BytesIO(error_body)
        )

    monkeypatch.setattr(chatbot, 'urlopen', fake_urlopen)
    reply, mode, warning = chatbot.generate_reply_detailed(
        'tes', api_key='test-api-key', model='gemini-3.5-flash-lite'
    )
    assert mode == 'faq'
    assert reply
    assert 'Kuota' in warning
    assert 'Resource exhausted' in warning
