"""O'Z-O'ZINI RIVOJLANTIRISH va GEMINI AUDIO STT.

1. Gemini audio — o'zbek nutq uchun birinchi STT. O'lchandi (2026-12-05):
   Whisper "qimani bunna alipkin, buni GPT-gi ber varib..." berdi,
   gemini-3.8-flash "Chunki man buni olib, keyin buni GPT ga berivorib..."
   Himoyalar: fikrlash aralashgan javob rad etiladi; kam so'z bo'lsa Whisper
   bilan solishtiriladi; Gemini matni LLM tozalashdan o'tkazilmaydi.
2. O'rganuvchi lug'at — tozalash tuzatishlaridan o'rganadi, /tuzat bilan
   egasi o'rgatadi; haftalik hisobot va yangi modellarni kuzatish.

Tarmoq talab qilinmaydi — barcha API soxta.
"""
import asyncio
import os
import sys
import tempfile
import time

os.environ["BOT_TOKEN"] = "111111:FAKE_RIVOJ"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

import bot  # noqa: E402

ok = fail = 0


def check(name, cond, extra=""):
    global ok, fail
    if cond:
        ok += 1
        print("  PASS  " + name)
    else:
        fail += 1
        print("  FAIL  " + name + "  " + str(extra))


_tmp = tempfile.mkdtemp(prefix="rivoj_test_")
_ASL_DATA = bot.DATA_FILE
bot.DATA_FILE = os.path.join(_tmp, "user_data.json")


def toza_holat():
    bot._oz_rivoj_kesh["d"] = None
    try:
        os.remove(bot._oz_rivoj_fayli())
    except OSError:
        pass


class _R:
    def __init__(self, status, j=None, text=""):
        self.status_code = status
        self._j = j or {}
        self.text = text

    def json(self):
        return self._j


def _javob(matn, finish="stop"):
    return _R(200, {"choices": [{"message": {"content": matn}, "finish_reason": finish}]})


_asl_post = bot.requests.post
_GAPLAR = [
    "Chunki man buni olib, keyin buni GPT ga berivorib, zadachaga o'girib bersam, u tezroq qilib beradi.",
    "OneNote dan tortish qiyin bo'lganligi uchun shunday qilyapman.",
    "Endi jadvalni ochamiz va har bir ustunga sarlavha yozamiz.",
    "Birinchi qatorga ismlarni, ikkinchisiga sanalarni kiritamiz.",
    "Keyin formulani yozib, natijani pastga qarab cho'zib chiqamiz.",
    "Agar xato chiqsa, katakchani tanlab qaytadan tekshirib ko'ramiz.",
    "Shundan so'ng hisobotni saqlab, ustozga yuboramiz.",
    "Bugungi darsda yana ikkita yangi funksiya bilan tanishamiz.",
    "Ularning biri qidiruv, ikkinchisi esa saralash deb ataladi.",
    "Qidiruv funksiyasi kerakli qiymatni boshqa jadvaldan topib beradi.",
    "Saralash esa ma'lumotlarni alifbo yoki son bo'yicha tartiblaydi.",
    "Uyga vazifa sifatida o'z jadvalingizni tuzib kelasiz.",
]
UZUN = " ".join(_GAPLAR)

print("[1] GEMINI AUDIO — javobni tekshirish")
_audio = os.path.join(_tmp, "bolak.mp3")
with open(_audio, "wb") as f:
    f.write(b"\xff\xfb" * 4000)
_yuborildi = []
try:
    bot.requests.post = lambda url, headers=None, json=None, timeout=None, **k: (
        _yuborildi.append(json), _javob(UZUN))[1]
    t, e = bot._try_transcribe_gemini_audio(_audio, "gemini-3.8-flash", "http://g", {},
                                            chunk_offset_sec=180)
    check("yaxshi javob qabul qilindi", t and "berivorib" in t and e is None, (t, e))
    check("vaqt belgisi bo'lak boshidan qo'yildi", t and t.startswith("[03:00]"), t[:20] if t else t)
    check("reasoning_effort=low yuborildi (o'lchandi: to'liq fikrlash bo'sh javob berdi)",
          _yuborildi and _yuborildi[0].get("reasoning_effort") == "low")
    check("audio input_audio sifatida yuborildi",
          _yuborildi and _yuborildi[0]["messages"][0]["content"][1]["type"] == "input_audio")

    bot.requests.post = lambda *a, **k: _R(429, text='{"error":{"details":[{"retryDelay":"41s"}]}}')
    t, e = bot._try_transcribe_gemini_audio(_audio, "m", "http://g", {})
    check("429 -> RATE_LIMIT:41 (retryDelay tanadan)", t is None and e == "RATE_LIMIT:41", e)

    bot.requests.post = lambda *a, **k: _javob(UZUN[:300], finish="length")
    t, e = bot._try_transcribe_gemini_audio(_audio, "m", "http://g", {})
    check("kesilgan javob rad etildi", t is None and "kesildi" in (e or ""), e)

    meta = ("The user wants an exact word-for-word transcription of the Uzbek audio. "
            "Chunki man buni olib keyin " * 5)
    bot.requests.post = lambda *a, **k: _javob(meta)
    t, e = bot._try_transcribe_gemini_audio(_audio, "m", "http://g", {})
    check("fikrlash aralashgan javob rad etildi (o'lchangan holat)",
          t is None and "meta" in (e or ""), e)

    bot.requests.post = lambda *a, **k: _javob(
        "So we are going to open the program and then we press the button. " * 6)
    t, e = bot._try_transcribe_gemini_audio(_audio, "m", "http://g", {})
    check("inglizcha chiqsa rad etildi", t is None and e, e)

    bot.requests.post = lambda *a, **k: _R(503, text="overloaded")
    t, e = bot._try_transcribe_gemini_audio(_audio, "m", "http://g", {})
    check("503 -> xato (zanjir keyingisiga o'tadi)", t is None and "503" in (e or ""), e)
finally:
    bot.requests.post = _asl_post

print("[2] ZANJIR TARTIBI")
_asl_gm, _asl_yoq = bot._ensure_gemini_key, bot.GEMINI_STT_YOQ
try:
    bot._ensure_gemini_key = lambda: "gm-test"
    bot.GEMINI_STT_YOQ = True
    at = bot._stt_attempts()
    check("Gemini audio birinchi", at and at[0][1] == "gemini_audio", [a[0] for a in at])
    check("Gemini faqat o'zbek uchun", at and at[0][6] == {"uz"})
    bot.GEMINI_STT_YOQ = False
    check("GEMINI_STT=0 -> zanjirda yo'q",
          not any(a[1] == "gemini_audio" for a in bot._stt_attempts()))
finally:
    bot._ensure_gemini_key, bot.GEMINI_STT_YOQ = _asl_gm, _asl_yoq

print("[3] BO'LAK SIKLI — Gemini, kam so'z himoyasi, til filtri")
_asl = {k: getattr(bot, k) for k in ("split_audio_for_whisper", "_stt_attempts",
                                     "_try_transcribe_gemini_audio", "_try_transcribe")}
_chaq = []
WHISPER_UZUN = " ".join("%s bugun biz dasturni ochamiz, %d-qadamda tugmani bosamiz va %s natija chiqadi."
                        % (g.split()[0], i, ["birinchi", "ikkinchi", "uchinchi", "keyingi"][i % 4])
                        for i, g in enumerate(_GAPLAR * 3))
bot.STT_QUALITY_ROUNDS = 1          # sinovda turlar orasida kutmaymiz


def _sozla(gemini_matni, whisper_matni):
    _chaq.clear()
    bot.split_audio_for_whisper = lambda fp, sec: [_audio]
    bot._stt_attempts = lambda: [
        ("gemini-audio/x", "gemini_audio", "x", "http://g", {}, False, {"uz"}),
        ("groq/whisper-large-v3", "form", "whisper-large-v3", "http://w", {}, True, {"uz", "ru"})]

    def _g(*a, **k):
        _chaq.append("gemini")
        return gemini_matni, None

    def _w(chunk_path, model, source_lang, *a, **k):
        if source_lang == "auto":
            return whisper_matni, None      # til probe'i
        _chaq.append("whisper")
        return whisper_matni, None
    bot._try_transcribe_gemini_audio = _g
    bot._try_transcribe = _w


try:
    _sozla("[00:00] " + UZUN, WHISPER_UZUN)
    m = {}
    t = bot.transcribe_whisper(_audio, "uz", manba_out=m)
    check("Gemini javobi olindi", "berivorib" in t, t[:60])
    check("Whisper chaqirilmadi (Gemini yetarli)", _chaq == ["gemini"], _chaq)
    check("manba: 1/1 Gemini", m == {"gemini": 1, "jami": 1}, m)

    _sozla("[00:00] Chunki man buni olib.", WHISPER_UZUN)
    m = {}
    t = bot.transcribe_whisper(_audio, "uz", manba_out=m)
    check("Gemini kam so'z, Whisper 2x ko'p -> Whisper olindi",
          "dasturni ochamiz" in t and m.get("gemini") == 0, (t[:60], m))

    _sozla("[00:00] Chunki man buni olib, keyin GPT ga berivorib yuborsam.",
           "bugun dasturni ochamiz va tugmani bosamiz keyin")
    m = {}
    t = bot.transcribe_whisper(_audio, "uz", manba_out=m)
    check("Gemini kam so'z, Whisper ham kam -> Gemini qoldi (jim parcha)",
          "berivorib" in t and m.get("gemini") == 1, (t[:60], m))

    # Kalta audio (60 s): 64 so'z yetarli — "kam" deb Whisper chaqirilmasin.
    # Sinov ushlagan xato: oyna nominal 210 s dan hisoblanardi.
    _asl_dur = bot.get_duration
    try:
        bot.get_duration = lambda p: 60.0
        _sozla("[00:00] " + " ".join(UZUN.split()[:64]), WHISPER_UZUN)
        m = {}
        bot.transcribe_whisper(_audio, "uz", manba_out=m)
        check("kalta audio: oyna haqiqiy davomiylikdan, Whisper ortiqcha chaqirilmadi",
              _chaq == ["gemini"] and m.get("gemini") == 1, (_chaq, m))
    finally:
        bot.get_duration = _asl_dur

    _sozla("[00:00] " + UZUN, WHISPER_UZUN)
    t = bot.transcribe_whisper(_audio, "ru")
    check("ruscha audio -> Gemini CHAQIRILMAYDI (faqat o'zbekda o'lchangan)",
          "gemini" not in _chaq, _chaq)

    # JONLI SINOVDA TOPILGAN XATO (2026-12-05): uz so'ralgan, Whisper avto-
    # aniqlash o'zbek shevasini "ru" dedi -> til almashdi -> Gemini o'tkazildi
    # -> to'qilgan ruscha. Endi ishonch o'lchovi bilan solishtiriladi.
    RUSCHA = ("Я хочу сказать, что я очень рада, что я смогла сделать это. Мне очень "
              "нравится это, и я буду это делать каждый день вместе с вами.")
    _asl_olch = bot._til_ishonch_olchov
    try:
        def _sozla_ru(ru_olchov, uz_olchov):
            _sozla("[00:00] " + UZUN, WHISPER_UZUN)
            _w_asl = bot._try_transcribe

            def _w(chunk_path, model, source_lang, *a, **k):
                if source_lang == "auto":
                    return RUSCHA, None          # avto-aniqlash "ruscha" deydi
                return _w_asl(chunk_path, model, source_lang, *a, **k)
            bot._try_transcribe = _w
            bot._til_ishonch_olchov = lambda p, lang, *a, **k: (
                ru_olchov if lang == "ru" else uz_olchov)

        _sozla_ru((-1.05, 1.93, 300), (-0.80, 1.64, 340))      # jonli raqamlar
        t = bot.transcribe_whisper(_audio, "uz")
        check("avto 'ru' dedi, uz ishonchliroq -> o'zbek qoldi, Gemini o'qidi",
              "gemini" in _chaq and "berivorib" in t, (_chaq, t[:50]))

        _sozla_ru((-0.30, 1.50, 300), (-1.20, 2.20, 250))      # haqiqiy ruscha audio
        t = bot.transcribe_whisper(_audio, "uz")
        check("ruscha ANIQ ishonchliroq -> ru ga o'tildi, Gemini chaqirilmadi",
              "gemini" not in _chaq, _chaq)

        _sozla_ru(None, (-0.8, 1.6, 300))                      # o'lchab bo'lmadi
        t = bot.transcribe_whisper(_audio, "uz")
        check("ishonch o'lchanmasa so'ralgan o'zbek qoladi", "gemini" in _chaq, _chaq)
    finally:
        bot._til_ishonch_olchov = _asl_olch
finally:
    for k, v in _asl.items():
        setattr(bot, k, v)

print("[4] GEMINI MATNI LLM TOZALASHDAN O'TMAYDI")
_asl_tw, _asl_cl = bot.transcribe_whisper, bot._cleanup_uzbek_transcript
_asl_stt = bot._stt_attempts
_tozalandi = []
try:
    bot._stt_attempts = lambda: [("x",)]
    bot._cleanup_uzbek_transcript = lambda t: (_tozalandi.append(1), "TOZA " + t)[1]

    def _tw(fp, lang, cb=None, fr=None, manba_out=None):
        if manba_out is not None:
            manba_out.update(_tw.manba)
        return "Bugun darsimizda nahv qoidalarini ko'rib chiqamiz. " * 10
    bot.transcribe_whisper = _tw
    _tw.manba = {"gemini": 5, "jami": 5}
    _tozalandi.clear()
    bot.transcribe_unified("/x.mp3", language="uz")
    check("100% Gemini -> tozalash YO'Q", _tozalandi == [], _tozalandi)
    _tw.manba = {"gemini": 1, "jami": 5}
    _tozalandi.clear()
    bot.transcribe_unified("/x.mp3", language="uz")
    check("asosan Whisper -> tozalash bor", _tozalandi == [1], _tozalandi)
finally:
    bot.transcribe_whisper, bot._cleanup_uzbek_transcript = _asl_tw, _asl_cl
    bot._stt_attempts = _asl_stt

print("[5] O'RGANUVCHI LUG'AT")
toza_holat()
xom = "Bugun maruza boshlanadi va mawzu muhim"
toza = "Bugun ma'ruza boshlanadi va mavzu muhim"
for i in range(bot.LUGAT_ORGANISH_CHEGARA - 1):
    bot._lugat_organ(xom, toza)
check("chegaradan oldin lug'atga KIRMAYDI", "maruza" not in bot._oz_rivoj_yukla()["lugat"])
yangi = bot._lugat_organ(xom, toza)
lug = bot._oz_rivoj_yukla()["lugat"]
check("chegarada o'rgandi: maruza -> ma'ruza",
      lug.get("maruza", {}).get("togri") == "ma'ruza", lug)
check("mawzu -> mavzu ham o'rgandi", lug.get("mawzu", {}).get("togri") == "mavzu", lug)
check("o'rganilgan deb belgilangan", lug["maruza"]["manba"] == "o'rganilgan")
check("faylga saqlandi (deploy'da yo'qolmaydi)", os.path.exists(bot._oz_rivoj_fayli()))

# So'z ALMASHTIRISH (imlo emas) o'rganilmaydi
for _ in range(5):
    bot._lugat_organ("ustoz kitobni oldilar", "ustoz daftarni oldilar")
check("ma'no almashtirish o'rganilmaydi (kitobni -> daftarni)",
      "kitobni" not in bot._oz_rivoj_yukla()["lugat"])

# Ziddiyat: bir xil xato ikki xil tuzatilsa — o'rganilmaydi
toza_holat()
for _ in range(3):
    bot._lugat_organ("bu qadam muhim", "bu qadim muhim")
bot._lugat_organ("bu qadam muhim", "bu qadami muhim")
check("ziddiyatli juft lug'atdan olinadi", "qadam" not in bot._oz_rivoj_yukla()["lugat"])

print("[6] LUG'ATNI QO'LLASH")
toza_holat()
bot._oz_rivoj_yukla()["lugat"].update({
    "maruza": {"togri": "ma'ruza", "manba": "qo'lda"},
    "mawzu": {"togri": "mavzu", "manba": "o'rganilgan"}})
q = bot._lugat_qolla("Maruza boshlandi. Bugungi mawzu: MARUZA. Maruzalar emas.")
check("bosh harf saqlandi", q.startswith("Ma'ruza boshlandi"), q)
check("kichik harf", "Bugungi mavzu:" in q, q)
check("hammasi katta", "MA'RUZA." in q, q)
check("butun so'z bo'yicha (Maruzalar tegilmaydi)", "Maruzalar" in q, q)
ru = bot.yakuniy_tozalash("Сегодня мы обсудим maruza очень важную тему для всех нас сегодня.")
check("o'zbekcha bo'lmagan matnga qo'llanmaydi", "maruza" in ru, ru)
uz = bot.yakuniy_tozalash("Bugun maruza boshlanadi va hammamiz bilan birga o'rganamiz.")
check("o'zbek matnga yakuniy tozalashda qo'llanadi", "ma'ruza" in uz, uz)
# O'rganish egasining yozuvini ustidan yozmaydi
for _ in range(5):
    bot._lugat_organ("bugun maruza boshlanadi", "bugun maruze boshlanadi")
check("qo'lda yozilgan tuzatish avtomat tomonidan o'zgarmaydi",
      bot._oz_rivoj_yukla()["lugat"]["maruza"]["togri"] == "ma'ruza")

print("[7] /tuzat BUYRUG'I")
toza_holat()
_asl_admin = bot.is_admin


class _Msg:
    def __init__(self, t):
        self.text = t
        self.javoblar = []

    async def reply_text(self, t, **k):
        self.javoblar.append(t)


class _Upd:
    def __init__(self, t):
        self.message = _Msg(t)


def tuzat(t):
    u = _Upd(t)
    asyncio.run(bot.tuzat_cmd(u, None))
    return u.message.javoblar[-1]


try:
    bot.is_admin = lambda u: True
    j = tuzat("/tuzat mubtada => mubtado")
    check("o'rgatish qabul qilindi", "O'rgandim" in j, j)
    check("qo'lda manbasi bilan", bot._oz_rivoj_yukla()["lugat"]["mubtada"]["manba"] == "qo'lda")
    tuzat("/tuzat e'rob -> i'rob")
    check("'->' formati ham ishlaydi", "e'rob" in bot._oz_rivoj_yukla()["lugat"])
    j = tuzat("/tuzat")
    check("ro'yxat ko'rsatiladi", "mubtada" in j and "✍️" in j, j)
    j = tuzat("/tuzat o'chir mubtada")
    check("o'chirish ishlaydi", "mubtada" not in bot._oz_rivoj_yukla()["lugat"], j)
    j = tuzat("/tuzat noto'g'ri format")
    check("noto'g'ri formatda yo'riqnoma", "Format" in j, j)
    bot.is_admin = lambda u: False
    j = tuzat("/tuzat a => b")
    check("admin bo'lmasa rad etiladi", "admin" in j, j)
finally:
    bot.is_admin = _asl_admin

print("[8] STATISTIKA, HISOBOT, YANGI MODELLAR")
toza_holat()
bot._oz_rivoj_qayd_et("[00:00] Ustoz mubtada[?] haqida gapirdi. Sarf[?] ham.", "uz",
                      {"gemini": 4, "jami": 5})
st = bot._oz_rivoj_yukla()["stat"]
check("ish sanaldi", st["ish"] == 1 and st["savol"] == 2, st)
check("tushunilmagan so'z qayd etildi", st["savol_sozlar"].get("mubtada") == 1, st["savol_sozlar"])
h = bot._oz_rivoj_hisobot_matni(["gemini:gemini-9-flash"])
check("hisobotda Gemini ulushi", "4/5" in h, h)
check("hisobotda tushunilmagan so'z va /tuzat maslahati", "mubtada" in h and "/tuzat" in h, h)
check("hisobotda yangi model", "gemini-9-flash" in h and "ULAMAYDI" in h, h)

_asl_get = bot.requests.get
_asl_gq = bot._ensure_groq_key
_royxat = {"d": ["gemini-3.8-flash", "gemini-embedding-001"]}
try:
    bot._ensure_gemini_key = lambda: "gm"
    bot._ensure_groq_key = lambda: None
    bot.requests.get = lambda url, headers=None, timeout=None: _R(
        200, {"data": [{"id": "models/" + m} for m in _royxat["d"]]})
    check("birinchi tekshiruv hech narsani 'yangi' demaydi", bot._modellarni_tekshir() == [])
    _royxat["d"].append("gemini-9-flash")
    check("keyingi tekshiruv yangi modelni topadi",
          bot._modellarni_tekshir() == ["gemini:gemini-9-flash"])
    check("shovqin (embedding) ro'yxatga kirmaydi",
          not any("embedding" in m for m in bot._oz_rivoj_yukla()["modellar"]))
finally:
    bot.requests.get = _asl_get
    bot._ensure_gemini_key, bot._ensure_groq_key = _asl_gm, _asl_gq

_asl_send, _asl_adm = bot.telegram_send_message, bot._zaxira_adminlar
_asl_mt = bot._modellarni_tekshir
_yuborilgan = []
try:
    bot.telegram_send_message = lambda uid, t: (_yuborilgan.append((uid, t)), True)[1]
    bot._zaxira_adminlar = lambda: [7001]
    bot._modellarni_tekshir = lambda: []
    toza_holat()
    check("birinchi ishga tushish: hisobot YUBORILMAYDI, sanoq boshlanadi",
          bot.oz_rivoj_hisobot_yubor() is False and not _yuborilgan
          and bot._oz_rivoj_yukla()["hisobot_sana"] == bot.bugungi_kun())
    check("7 kun o'tmasa yuborilmaydi", bot.oz_rivoj_hisobot_yubor() is False)
    bot._oz_rivoj_yukla()["hisobot_sana"] = "2020-01-01"
    bot._oz_rivoj_yukla()["stat"]["ish"] = 9
    check("7 kun o'tgach yuboriladi", bot.oz_rivoj_hisobot_yubor() is True and _yuborilgan)
    check("haftalik sanoq yangilandi", bot._oz_rivoj_yukla()["stat"]["ish"] == 0)
finally:
    bot.telegram_send_message, bot._zaxira_adminlar = _asl_send, _asl_adm
    bot._modellarni_tekshir = _asl_mt

print("[9] ULANISH AUDITI")
_m = open(os.path.join(ROOT, "bot.py"), encoding="utf-8").read()
check("/tuzat va /rivoj ro'yxatdan o'tgan",
      'CommandHandler("tuzat", tuzat_cmd)' in _m and 'CommandHandler("rivoj", rivoj_cmd)' in _m)
check("main() hisobot oqimini ishga tushiradi", "oz_rivoj_oqimini_boshla()" in _m)
check("tozalash natijasidan o'rganadi", "_lugat_organ(text, cleaned)" in _m)
check("transcribe_unified statistikani yozadi", "_oz_rivoj_qayd_et(text, language, manba)" in _m)

bot.DATA_FILE = _ASL_DATA
bot._oz_rivoj_kesh["d"] = None
import shutil  # noqa: E402
shutil.rmtree(_tmp, ignore_errors=True)
print(f"\nJami: {ok} PASS, {fail} FAIL")
sys.exit(1 if fail else 0)
