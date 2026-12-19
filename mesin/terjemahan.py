# -*- coding: utf-8 -*-
"""Mesin terjemahan TANPA LLM — rute bank kata v2 (frasa/kamus).

Kaskade keyakinan per token:
  1. label jenis (04/label-<lang>.json): nama/toponim/merek -> JANGAN diterjemahkan
  2. POS konteks (tagger) -> pilih padanan yang GOLONGAN POS Indonesia-nya cocok:
     a. kandidat (03/mesin) yang POS Indonesia-nya cocok dengan POS sumber
     b. Arti sah bank (07-terverifikasi) bila tak ada konflik POS
     c. kandidat peringkat 1
     d. arti bank apa adanya (jaring pengaman)
  3. Aturan tata bahasa: negator + nomina -> "bukan"; negator + lainnya -> "tidak"
  4. Reorder S-O-V / V-S-O -> S-V-O Indonesia (sederhana, berbasis POS)
  5. Tak ada -> romanisasi (mesin TIDAK boleh mengarang)

Bench: python alat/uji_terjemahan.py (5 sumber ja/zh/ko/ru/en -> id, Tatoeba
ber-ID; set pasca-pangkas bahasa 14 -> 6).
"""
import io, os, re, json, html, unicodedata, pickle
import urllib.request, urllib.parse

# Basis data kamus: repo [dua tingkat naik dari file ini] — atau override env
# FRASA_DATA saat dipasang sbg modul [lihat mesin/__init__.py].
_DATA = os.environ.get("KATAID_DATA") or os.environ.get("FRASA_DATA") or os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))

KAMUS = os.path.join(_DATA, "kamus")
def norm(w):
    # [lemah4] nkey: buang zero-width [U+200B/200C/200D/FEFF] yang bikin kunci
    # bank tak cocok dgn teks korpus Burma/Khmer/Lao/Tetum
    w = w.replace("\u200b", "").replace("\u200c", "").replace("\u200d", "").replace("\ufeff", "")
    return unicodedata.normalize("NFC", w).strip().lower()

KODE_FILE = {"id": "indonesian", "ja": "japanese", "zh": "chinese", "en": "english",
             "ru": "russian", "ko": "korean"}
JANGAN_TERJEMAH = {"nama", "toponim", "merek"}
SOV = {"ja", "ko"}            # sumber subjek-objek-verba -> Indonesia S-V-O
VSO = set()                 # sumber verba-subjek-objek [tak ada di 6 bahasa]
PREP_ID = {"ke": "to", "di": "in", "dari": "from", "pada": "on", "dengan": "with",
           "untuk": "for", "tanpa": "without", "antara": "between", "kepada": "to",
           "tentang": "about", "seperti": "like", "sebagai": "as", "oleh": "by"}
PRONOMINA_ID_EN = {"saya": "I", "aku": "I", "kamu": "you", "anda": "you", "kau": "you",
                   "engkau": "you", "dia": "they", "ia": "they", "beliau": "they",
                   "kita": "we", "kami": "we", "kalian": "you", "mereka": "they"}
POSTPOSISI = {"ja", "ko"}    # keterangan DI DEPAN partikel kasus
# POLA KALIMAT MILIK BAHASA TARGET (hukum 2026-12-12): output wajib memakai
# pola bahasa target-nya sendiri — id/en/ru = S-P-O-Pel-K; ja/ko = S-K-O-P;
# zh = S-K-P-O. Pel dipakai bila ada (urutan sama dgn O kedua).
POLA_TARGET = {
    "id": ("S", "P", "O", "Pel", "K"), "en": ("S", "P", "O", "Pel", "K"),
    "ru": ("S", "P", "O", "Pel", "K"),
    "ja": ("S", "K", "O", "Pel", "P"), "ko": ("S", "K", "O", "Pel", "P"),
    "zh": ("S", "K", "P", "O", "Pel"),
}
NEG = {"ja": {"ない", "ぬ"}, "zh": {"不", "没"}, "ko": {"안", "못"}}
BUANG_STRUKTURAL = {"ja", "zh", "ko"}   # partikel/klasifikasi tata bahasa
# [BUG4] morfem aspek/negasi ja [助動詞] & ko [EP] -> token kata bantu/negasi
# SEBELUM kena BUANG_STRUKTURAL [kunci bigram Tatoeba: sudah/tidak + verba]
_ASP_MORFEM = {
    "ja": (("ない", "tidak"), ("ぬ", "tidak"), ("たい", "ingin"), ("た", "sudah")),
    "ko": (("않", "tidak"), ("못", "tidak"), ("겠", "akan"),
           ("았", "sudah"), ("었", "sudah")),
}
# partikel kasus yang BERMakna -> preposisi Indonesia (kelas tutup kurasi;
# yang benar2 kosong makna tetap dibuang). kasus '東京で' = 'di Tokyo'.
PARTIKEL_BUANG_MY = {"သည်", "မှာ", "ပါ", "တဲ့", "ကို", "၏"}
PARTIKEL_DEPAN = {
    "ja": {"で": "di", "に": "di", "へ": "ke", "から": "dari", "まで": "sampai",
           "と": "dengan", "より": "dari"},
    "ko": {"에서": "di", "에게": "kepada", "한테": "kepada", "에": "di", "로": "ke",
           "으로": "ke", "부터": "dari", "까지": "sampai"},
    "zh": {"在": "di", "从": "dari", "向": "ke", "到": "ke", "跟": "dengan"},
}
PRONOMINA_ID = {                 # kelas tutup -> padanan Indonesia baku
    "th": {"ผม": "saya", "ฉัน": "saya", "กู": "aku", "หนู": "saya", "ดิฉัน": "saya",
           "เธอ": "kamu", "คุณ": "kamu", "พี่": "kakak", "น้อง": "adik",
           "เขา": "dia", "เรา": "kita"},
    "ja": {"私": "saya", "わたし": "saya", "僕": "saya", "俺": "aku",
           "あなた": "kamu", "君": "kamu", "彼": "dia", "彼女": "dia",
           "我々": "kita", "みんな": "semua orang"},
    "zh": {"我": "saya", "你": "kamu", "您": "Anda", "他": "dia", "她": "dia",
           "它": "dia", "我们": "kita", "你们": "kalian", "他们": "mereka",
           "大家": "semua orang"},
    "ko": {"나": "saya", "저": "saya", "너": "kamu", "당신": "kamu",
           "그": "dia", "그녀": "dia", "우리": "kita", "저희": "kita",
           "여러분": "semua orang"},
    "vi": {"tôi": "saya", "bạn": "kamu", "anh ấy": "dia", "cô ấy": "dia",
           "chúng tôi": "kami", "chúng ta": "kita", "nó": "itu"},
}
# Kurasi sense kata lirik paling umum (pengetahuan bahasa, bukan dari baris uji) —
# menang atas kandidat/kurasi bila keduanya sense-nya salah utk konteks lirik.
PRONOMINA_EN = {"saya": "I", "aku": "I", "kamu": "you", "Anda": "you", "dia": "they",
                "kita": "we", "kalian": "you", "mereka": "they", "semua orang": "everyone",
                "kakak": "older sibling", "adik": "younger sibling"}

KATA_BAKU = {
    "ja": {"事": "hal", "こと": "hal", "独り": "sendiri", "熱": "hangat",
           "心": "hati", "気持ち": "perasaan", "涙": "air mata", "夢": "mimpi",
           "愛": "cinta", "時": "saat", "今日": "hari ini", "明日": "besok",
           "人": "orang", "瞳": "mata", "空": "langit", "花": "bunga",
           "好き": "suka", "生まれ": "lahir", "ピザ": "roti-pizza", "人生": "kehidupan",
           "世界": "dunia", "光": "cahaya", "歌": "lagu", "声": "suara",
           "言葉": "kata", "夜": "malam", "朝": "pagi", "風": "angin",
           # kurasi konsensus 4 versi (Google/DeepL/MS/LU) + temuan Escort 2026-12-11
           "傷跡": "bekas luka", "泣き声": "tangisan", "笑顔": "senyuman",
           "合図": "isyarat", "恐れる": "takut", "見失う": "kehilangan",
           "崩れる": "runtuh", "伝える": "menyampaikan", "優しさ": "kelembutan",
           "ボタン": "kancing", "蓋": "penutup", "押しつぶす": "menghancurkan",
           "始め": "awal", "傷つく": "terluka", "強さ": "kekuatan", "痛み": "rasa sakit",
           "音": "suara", "度": "sekali", "寂しい": "sepi", "さみしい": "sepi",
           # kurasi chunk reorder 2026-12-16: verba inti polos
           "私": "saya", "わたし": "saya", "僕": "saya",
           "読み": "membaca", "読みます": "membaca", "読む": "membaca",
           "読": "membaca", "行く": "pergi", "来る": "datang", "来た": "datang",
           "眩しい": "menyilaukan", "エキストラ": "figuran", "エスコート": "eskort",
           "本当": "benar", "ぎこちない": "kaku", "押す": "dorong", "暗い": "gelap",
           "拭う": "mengelap", "必ず": "pasti", "掛け違える": "salah pasang"},
    "th": {"หัวใจ": "hati", "ความรัก": "cinta", "น้ำตา": "air mata",
           "ชีวิต": "kehidupan", "โลก": "dunia", "แสง": "cahaya", "เพลง": "lagu",
           "เสียง": "suara", "คำ": "kata", "คืน": "malam", "เช้า": "pagi", "ลม": "angin",
                  # [audit-2C] inti fungsional: kunci arti pendek wajar utk menangkis
                  # arti kotor kamus-luar ['kh payudara' dll]; kurasi menang atas bank
                  "คน": "orang", "ที่": "yang", "ว่า": "bahwa", "ให้": "beri", "มาก": "sangat",
                  "ดี": "baik", "จะ": "akan", "แล้ว": "sudah", "ผม": "saya", "ดิฉัน": "saya",
                  "ฉัน": "saya", "คุณ": "kamu", "เขา": "dia", "เรา": "kita", "พวกเขา": "mereka",
                  "นี้": "ini", "นั้น": "itu", "อะไร": "apa", "ใคร": "siapa", "ที่ไหน": "di mana",
                  "เมื่อไหร่": "kapan", "ทำไม": "mengapa", "อย่างไร": "bagaimana", "เท่าไหร่": "berapa",
                  "ไม่": "tidak", "ไม่ใช่": "bukan", "อยู่": "ada", "มี": "punya", "กับ": "dengan",
                  "ของ": "punya", "ใน": "dalam", "บน": "atas", "แต่": "tapi", "และ": "dan",
                  "หรือ": "atau", "เพราะ": "karena", "ถ้า": "jika", "เมื่อ": "ketika", "จน": "sampai",
                  "ใหญ่": "besar", "เล็ก": "kecil", "ใหม่": "baru", "เก่า": "lama", "ร้อน": "panas",
                  "เย็น": "dingin", "กิน": "makan", "ดื่ม": "minum", "นอน": "tidur", "ไป": "pergi",
                  "มา": "datang", "ทำ": "buat", "พูด": "bicara", "อ่าน": "baca", "เขียน": "tulis",
                  "ดู": "lihat", "ฟัง": "dengar", "รู้": "tahu", "อยาก": "ingin", "ชอบ": "suka",
                  "รัก": "cinta", "วัน": "hari", "เดือน": "bulan", "ปี": "tahun", "ตอนนี้": "sekarang",
                  "เมื่อวาน": "kemarin", "พรุ่งนี้": "besok", "น้ำ": "air", "ข้าว": "nasi",
                  "บ้าน": "rumah", "ชื่อ": "nama", "เงิน": "uang", "หนึ่ง": "satu", "สอง": "dua",
                  "สาม": "tiga"},
    "zh": {"愛": "cinta", "爱": "cinta", "喜欢": "suka", "喜歡": "suka",
           "会": "bisa", "會": "bisa", "很": "sangat", "做": "melakukan",
           "没": "tidak", "沒": "tidak", "生活": "kehidupan", "世界": "dunia",
           "光": "cahaya", "歌": "lagu", "声音": "suara", "話": "kata",
           "夜": "malam", "风": "angin", "風": "angin", "梦": "mimpi", "夢": "mimpi",
           "了": "sudah", "着": "sedang", "过": "pernah",
           "的": "yang", "在": "di", "这": "ini", "這": "ini",
           "是": "adalah", "对": "betul", "對": "betul"},
    "ru": {"меня": "saya", "моя": "saya", "мой": "saya", "я": "saya",
           "его": "dia", "её": "dia", "их": "mereka", "наш": "kita",
           "есть": "adalah", "был": "pernah", "быть": "menjadi", "может": "bisa",
           "хочу": "ingin", "надо": "harus", "говорите": "berkata", "скажи": "katakan",
           "жизнь": "kehidupan", "мир": "dunia", "свет": "cahaya", "песня": "lagu",
           "голос": "suara", "слово": "kata", "ночь": "malam", "мечта": "mimpi",
           "любовь": "cinta", "смысла": "makna", "минут": "menit", "десять": "sepuluh"},
    "tl": {"mo": "(partikel)", "si": "(partikel)", "akong": "aku", "kong": "aku",
           "mong": "kamu", "nasa": "di", "anong": "apa", "magbakasyon": "berlibur",
           "nagsasalita": "berbicara", "mahal": "cinta", "buhay": "kehidupan",
           "mundo": "dunia", "liwanag": "cahaya", "awit": "lagu", "tinig": "suara",
           "salita": "kata", "gabi": "malam", "panaginip": "mimpi"},
    "vi": {"ấy": "itu", "đấy": "itu", "chúng": "mereka", "vẫn": "masih",
           "cuối": "akhir", "nữa": "lagi", "mặc": "memakai", "chiếc": "(ukuran)",
           "ngạc nhiên": "kaget", "cuộc sống": "kehidupan", "thế giới": "dunia",
           "ánh sáng": "cahaya", "bài hát": "lagu", "giọng": "suara", "từ": "kata",
           "đêm": "malam", "giấc mơ": "mimpi", "tình yêu": "cinta"},
    "my": {"ပန်းသီး": "apel", "မြင်": "melihat", "စားပွဲ": "meja",
           "ကျွန်တော်": "saya", "မိတ်ဆွေ": "teman", "သူငယ်ချင်း": "teman",
           "စျေး": "pasar", "စာအုပ်": "buku", "ဝယ်": "membeli",
           "ဖတ်": "membaca", "သွား": "pergi", "စား": "makan",
           "မနေ့က": "kemarin", "မနက်ဖြန်": "besok", "ဒီနေ့": "hari ini"},
    "ms": {"hidup": "kehidupan", "terjemahkan": "terjemahkan",
           "dikatakannya": "katanya", "tarikh": "tanggal"},   # catatan: padanan identik (dunia->dunia dst) sengaja TIDAK dicatat (no-op)
    "ko": {"무슨": "apa", "매년": "setiap tahun", "방금": "baru saja",
           "반드시": "pasti", "분명히": "jelas", "인도네시아": "Indonesia",
           "사랑": "cinta", "인생": "kehidupan", "세상": "dunia", "빛": "cahaya",
           "노래": "lagu", "목소리": "suara", "말": "kata", "밤": "malam",
           "꿈": "mimpi"},
}
ISTILAH_EN = {"paper": "kertas", "papers": "kertas", "news": "berita","superhero": "pahlawan super", "girlfriend": "pacar", "boyfriend": "pacar",
              "breakfast": "sarapan", "room": "kamar", "house": "rumah",
              "school": "sekolah", "water": "air", "friend": "teman"}
MILIK_EN = {"my": "saya", "your": "kamu", "his": "dia", "her": "dia",
            "our": "kita", "their": "mereka",
            "me": "saya", "him": "dia", "us": "kita", "them": "mereka",
            "i": "saya", "you": "kamu", "we": "kita", "they": "mereka"}
VERBA_TUTUP_ID_EN = {"ingin": "want", "mau": "want", "bisa": "can", "akan": "will",
                     "perlu": "need", "suka": "like", "harus": "must", "boleh": "may"}
KONJUNGSI_EN = {"however": "namun", "therefore": "oleh karena itu",
                "besides": "selain itu", "otherwise": "kalau tidak",
                "although": "meskipun", "because": "karena", "unless": "kecuali",
                "until": "sampai", "while": "sementara", "since": "sejak",
                "and": "dan", "but": "tetapi", "or": "atau", "so": "jadi"}
KOLOKASI_ID = {("rumah", "sakit"), ("terima", "kasih"), ("kereta", "api"),
               ("dokter", "gigi"), ("mata", "hari"), ("mata", "air"),
               ("air", "mata"), ("jam", "tangan"), ("kopi", "susu"),
               ("teh", "manis"), ("pusat", "kota"), ("ibu", "kota"),
               ("selamat", "pagi"), ("selamat", "malam"), ("selamat", "sore"),
               ("selamat", "tinggal"), ("hari", "ini"), ("malam", "ini"),
               ("air", "jeruk"), ("roti", "bakar"), ("nasi", "goreng")}
KETERANGAN_EN = {"very": "sangat", "really": "sangat", "too": "terlalu",
                 "also": "juga", "just": "hanya", "only": "hanya",
                 "always": "selalu", "often": "sering",
                 "sometimes": "kadang-kadang", "here": "di sini", "there": "di sana"}
# [never -> negasi, ditangani blok negasi]
VERBA_TUTUP_EN = {"want": "mau", "like": "suka", "need": "perlu", "be": "jadi",
                  "can": "bisa", "will": "akan", "would": "akan", "makan": "makan",
                  "swim": "berenang", "run": "lari", "sing": "menyanyi",
                  "dance": "menari", "walk": "jalan", "write": "menulis",
                  "work": "bekerja", "play": "bermain", "cry": "menangis",
                  "smile": "tersenyum", "fly": "terbang", "sleep": "tidur"}
PRONOMINA = {                            # fakta linguistik: penstabil POS konteks
    "th": {"ผม", "ฉัน", "เธอ", "เขา", "เรา", "คุณ", "กู", "หนู", "ดิฉัน", "พี่", "น้อง"},
    "ja": {"私", "わたし", "僕", "俺", "あなた", "君", "彼", "彼女", "我々", "みんな"},
    "zh": {"我", "你", "您", "他", "她", "它", "我们", "你们", "他们", "大家"},
    "ko": {"나", "저", "너", "당신", "그", "그녀", "우리", "저희", "여러분"},
    "vi": {"tôi", "bạn", "anh", "cô", "chúng", "nó", "mình", "ta"},
}
# Frasa tutup-kelas + kolokasi umum (kurasi tata bahasa generik 2026-12-11 —
# kata tanya, negasi majemuk, kopula; BUKAN disalin dari baris uji).
# Dipakai pencocokan terpanjang-dulu sebelum translasi per kata.
FRASA = {
    # sumber=id -> istilah tetap utk target en (hukum pola target; tabel per-pair
    # penuh menyusul bersama matriks 14x14)
    "en": {},
    "id": {("luar", "angkasa"): "outer space", ("luar", "negeri"): "abroad",
           ("air", "mata"): "tears", ("tangan", "kanan"): "right hand"},
    "th": {("อยู่", "ที่ไหน"): "di mana", ("ไม่", "รู้"): "tidak tahu",
           ("ไม่", "ได้"): "tidak", ("ไม่", "มี"): "tidak ada",
           ("ไม่", "ใช่"): "bukan", ("หมายความ", "ว่า"): "maksudnya",
           ("หมายความว่า",): "maksudnya", ("เป็น", "อะไร"): "kena apa",
           ("เพราะ", "อะไร"): "kenapa", ("ยัง", "ไง"): "bagaimana",
           ("ที่ไหน",): "di mana", ("ทำไม",): "mengapa", ("อะไร",): "apa",
           ("อย่างไร",): "bagaimana", ("เมื่อไหร่",): "kapan", ("ใคร",): "siapa",
           ("ไหน",): "mana", ("เท่าไหร่",): "berapa", ("ที่นี่",): "di sini",
           ("ที่นั่น",): "di sana", ("แบบนั้น",): "begitu", ("แบบนี้",): "begini",
           ("แบบ", "นั้น"): "begitu", ("แบบ", "นี้"): "begini",
           ("เมื่อกี้",): "barusan", ("เมื่อกี้นี้",): "barusan", ("เพิ่ง",): "baru",
           ("หน่อย",): "", ("อีก",): "lagi", ("อีกครั้ง",): "lagi",
           ("ตั้งแต่",): "sejak", ("ในที่สุด",): "akhirnya", ("ตอนนี้",): "sekarang"},
    "ja": {("心", "を", "掴ん"): "menggenggam hati", ("もう", "一", "度"): "sekali lagi", ("みたい", "に"): "seperti",
           ("みたいに",): "seperti", ("じゃない",): "bukan", ("ではない",): "bukan",
           ("ている",): "sedang", ("じゃないか",): "bukan",
           ("どこ",): "di mana", ("なに",): "apa", ("何",): "apa",
           ("どうして",): "mengapa", ("なぜ",): "mengapa", ("いつ",): "kapan",
           ("だれ",): "siapa", ("誰",): "siapa", ("どう",): "bagaimana"},
    "ru": {("меня", "зовут"): "nama saya", ("не",): "tidak", ("нет",): "tidak"},
    "zh": {("了",): "sudah", ("的",): "yang", ("着",): "sedang",
           ("过",): "pernah", ("在",): "di",
           ("哪里",): "di mana", ("哪儿",): "di mana", ("什么",): "apa",
           ("为什么",): "mengapa", ("怎么",): "bagaimana", ("什么时候",): "kapan",
           ("谁",): "siapa", ("多少",): "berapa", ("不是",): "bukan",
           ("这里",): "di sini", ("那里",): "di sana"},
    "ko": {("배", "가", "부르", "어요"): "kenyang",
           ("배", "가", "불러", "요"): "kenyang",
           ("배", "가", "부릅", "니다"): "kenyang",
           ("배", "가", "불러"): "kenyang",
           ("저는", "잘못", "하", "어요"): "saya tidak bisa",
           ("나는", "잘못", "하", "어요"): "saya tidak bisa",
           ("나", "잘못", "하", "어요"): "saya tidak bisa",
           ("저", "잘못", "하", "어요"): "saya tidak bisa",
           ("그는", "잘못", "하", "어요"): "dia tidak bisa",
           ("저는", "잘", "못", "해요"): "saya tidak bisa",
           ("잘못", "하", "어요"): "tidak bisa",
           ("잘", "못", "하", "어요"): "tidak bisa",
           ("잘", "못해요"): "tidak bisa", ("잘못", "해요"): "tidak bisa",
           ("잘못", "하", "다"): "tidak bisa",
           ("어디",): "di mana", ("무엇",): "apa", ("뭐",): "apa",
           ("왜",): "mengapa", ("어떻게",): "bagaimana", ("언제",): "kapan",
           ("누구",): "siapa", ("아니다",): "bukan", ("여기",): "di sini",
           ("거기",): "di sana"},
}
_GLOS = {}
def _glos(kode):
    """{kata: gloss_en} dari mesin — glosa 'to X' = penanda VERBA (bukti Wiktionary)."""
    if kode in _GLOS:
        return _GLOS[kode]
    h = {}
    nama = KODE_FILE.get(kode, kode)
    cepat = _pkl("bank-%s.pkl" % nama, _daftar_sumber_bank(nama))
    if cepat is not None and "glos" in cepat:
        _GLOS[kode] = cepat["glos"]
        return _GLOS[kode]
    d = os.path.join(KAMUS, "03-arti-dan-bukti", "mesin")
    if os.path.isdir(d):
        for f in sorted(os.listdir(d)):
            if f.startswith("padanan-kandidat-%s-" % nama) and f.endswith(".jsonl"):
                for ln in io.open(os.path.join(d, f), encoding="utf-8", errors="ignore"):
                    try:
                        r = json.loads(ln)
                    except Exception:
                        continue
                    g = r.get("gloss_en") or ""
                    if g:
                        h[norm(r.get("kata", ""))] = g
    _GLOS[kode] = h
    return h


_CACHE = {}


def _kunci(kode, w):
    w = norm(w)
    if kode in ("ru", "en", "id", "ms", "tl", "vi", "tet"):
        # tanda Mn = metadata pelafalan/stres [harakat ar · aksen stres ru] —
        # bukan bagian kata; TH/KM/LO/MY/JA/ZH/KO TIDAK [tandanya fonem]
        w = "".join(c for c in w if not unicodedata.category(c).startswith("M"))
    return w


_URUT_POS = ["kata ganti", "kata kerja", "kata sifat", "kata benda", "kata keterangan",
             "kata bilangan", "kata depan", "kata sambung", "kata bantu", "partikel",
             "imbuhan", "kata bunyi", "frasa", "lainnya"]


_PARTIKEL_KO = ["에서는", "에게서", "으로는", "이라는", "라는", "에서", "에게", "한테",
                "으로", "로서", "마다", "부터", "까지", "처럼", "보다", "이나",
                "은", "는", "이", "가", "을", "를", "에", "의", "와", "과",
                "랑", "이랑", "도", "만", "로"]
_AKHIRAN_KO = ["습니다", "입니다", "합니다", "됩니다", "였습니다", "아요", "어요",
               "해요", "예요", "이에요", "였다", "았다", "었다", "한다", "된다",
               "였다", "인다", "한다", "다", "ㄴ다", "는다"]


_KIWI = None
_KO_POS = {"NP": "kata ganti", "NNG": "kata benda", "NNP": "kata benda",
           "NNB": "kata benda", "NR": "kata bilangan", "VV": "kata kerja",
           "VA": "kata sifat", "MM": "kata penunjuk", "MAG": "kata keterangan",
           "MAJ": "kata keterangan", "IC": "kata seru", "XR": "kata dasar",
           "VX": "kata bantu", "SW": "lainnya", "SL": "lainnya",
           # partikel/kopula/akhiran = penanda struktural -> 'partikel' (dibuang)
           "JKS": "partikel", "JKC": "partikel", "JKG": "partikel", "JKO": "partikel",
           "JKB": "partikel", "JKV": "partikel", "JKQ": "partikel", "JX": "partikel",
           "JC": "partikel", "EP": "partikel", "EF": "partikel", "EC": "partikel",
           "ETN": "partikel", "ETM": "partikel", "VCP": "partikel", "VCN": "partikel",
           "XPN": "imbuhan", "XSN": "imbuhan", "XSV": "imbuhan", "XSA": "imbuhan"}


def _ko_baca(baris):
    """Ko via Kiwi (analyzer morfologi): (toks, gol, lemma) — None bila tak ada."""
    global _KIWI
    if _KIWI is None:
        try:
            from kiwipiepy import Kiwi
            _KIWI = Kiwi()
        except Exception:
            _KIWI = False
    if not _KIWI:
        return None
    try:
        ts = [t for t in _KIWI.tokenize(baris) if t.form.strip()]
        toks = [t.form for t in ts]
        gol = [_KO_POS.get((t.tag or "").split("/")[0].split("+")[0]) for t in ts]
        lem = [norm(t.lemma or t.form) for t in ts]
        return toks, gol, lem
    except Exception:
        return None


_TAGGER_JA = None
_JA_POS = {"名詞": "kata benda", "代名詞": "kata ganti",
           "動詞": "kata kerja", "形容詞": "kata sifat", "形状詞": "kata sifat",
           "副詞": "kata keterangan", "助詞": "partikel", "助動詞": "partikel",
           "接尾辞": "partikel", "接頭辞": "partikel", "記号": "partikel",
           "補助記号": "partikel", "空白": "partikel", "接続詞": "kata sambung",
           "感動詞": "kata seru", "連体詞": "kata penunjuk"}


def _hiragana(s):
    return "".join(chr(ord(c) - 0x60) if 0x30A1 <= ord(c) <= 0x30F6 else c for c in (s or ""))


def _ja_baca(baris):
    """Jepang via fugashi: (toks, gol, lemma, kana-hiragana) — selaras per token.
    kanaBase = bacaan bentuk dasar (ナレル -> なれる) = kunci lookup lemma yang
    selama ini hilang (kasus 慣れても -> 'nare')."""
    global _TAGGER_JA
    if _TAGGER_JA is None:
        try:
            from fugashi import Tagger
            _TAGGER_JA = Tagger()
        except Exception:
            _TAGGER_JA = False
    if not _TAGGER_JA:
        return None
    try:
        ws = [w for w in _TAGGER_JA(baris) if w.surface.strip()]
        toks, gols, lem, kana = [], [], [], []
        for w in ws:
            s = w.surface
            g = _JA_POS.get(w.feature.pos1)
            lm = (w.feature.lemma or "").split("-")[0] or s
            kn = _hiragana(w.feature.kanaBase or w.feature.kana)
            # [negasi ja 2026-12-19] negasi menempel [買わない/止まらない/
            # 分からない] dilepas jadi [lemma, ない] — meniru pecahan alami
            # 食べ|ない yang SUDAH benar ['tidak makan']; tanpa ini 'tidak'
            # hilang [recall bench ja turun]. Gerbang: gol verba + lemma verba
            # berbeda dari permukaan [kata sifat ない/つまらない tak tersentuh].
            if (g == "kata kerja" and s.endswith("ない") and len(s) >= 3
                    and lm != s and lm.endswith(("う", "る"))):
                toks.append(lm); gols.append(g); lem.append(lm); kana.append(kn)
                toks.append("ない"); gols.append(_JA_POS.get("助動詞"))
                lem.append("無い"); kana.append("ない")
            else:
                toks.append(s); gols.append(g); lem.append(lm); kana.append(kn)
        return toks, gols, lem, kana
    except Exception:
        return None


_MORPH_RU = None
_RU_POS = {"NOUN": "kata benda", "NPRO": "kata ganti", "VERB": "kata kerja",
           "INFN": "kata kerja", "GRND": "kata kerja", "PRTF": "kata sifat",
           "PRTS": "kata sifat", "ADJF": "kata sifat", "ADJS": "kata sifat",
           "COMP": "kata sifat", "ADVB": "kata keterangan", "NUM": "kata bilangan",
           "CONJ": "kata sambung", "PRCL": "partikel", "INTJ": "kata seru",
           "PREP": "kata depan", "PRED": "kata keterangan"}


def _ru_baca(baris):
    """Rusia via pymorphy3: (toks, gol, lemma) — lemma = bentuk dasar
    (песнях -> песня) = kunci lookup yang selama ini hilang (imbuhan kasus)."""
    global _MORPH_RU
    if _MORPH_RU is None:
        try:
            import pymorphy3
            _MORPH_RU = pymorphy3.MorphAnalyzer()
        except Exception:
            _MORPH_RU = False
    if not _MORPH_RU:
        return None
    try:
        # stres U+0300-036F = metadata pelafalan [dua rezim Mn] — buang di
        # pintu masuk: \w regex TIDAK mengikat tanda stres, 'вы́пить' terpecah
        # jadi 'вы'+'пить' -> 'kalian' [bug P1 tahap 3]
        baris = "".join(c for c in baris if not (0x300 <= ord(c) <= 0x36F))
        toks = [x for x in re.findall(r"[\w\u0400-\u04FF'-]+|[^\w\s]", baris) if x.strip()]
        gols, lemmas = [], []
        for t in toks:
            bersih = t.strip("'\"-")
            if not bersih or not any("\u0400" <= c <= "\u04FF" for c in bersih):
                gols.append(None); lemmas.append(None)
                continue
            pr = _MORPH_RU.parse(bersih)[0]
            gols.append(_RU_POS.get(pr.tag.POS))
            lemmas.append(pr.normal_form)
        return toks, gols, lemmas
    except Exception:
        return None


IRREG_EN = {"ate": "eat", "eaten": "eat", "went": "go", "gone": "go", "was": "be",
            "were": "be", "been": "be", "did": "do", "done": "do", "had": "have",
            "got": "get", "gotten": "get", "made": "make", "took": "take",
            "taken": "take", "came": "come", "saw": "see", "seen": "see",
            "knew": "know", "known": "know", "gave": "give", "given": "give",
            "found": "find", "thought": "think", "told": "tell", "became": "become",
            "left": "leave", "felt": "feel", "brought": "bring", "began": "begin",
            "begun": "begin", "kept": "keep", "held": "hold", "wrote": "write",
            "written": "write", "heard": "hear", "ran": "run", "spoke": "speak",
            "spoken": "speak", "drove": "drive", "driven": "drive", "chose": "choose",
            "chosen": "choose", "paid": "pay", "sent": "send", "spent": "spend",
            "built": "build", "sold": "sell", "won": "win", "lost": "lose",
            "sat": "sit", "stood": "stand", "understood": "understand",
            "caught": "catch", "bought": "buy", "taught": "teach", "slept": "sleep",
            "woke": "wake", "worn": "wear", "met": "meet", "flew": "fly",
            "flown": "fly", "swam": "swim", "swum": "swim", "sang": "sing",
            "sung": "sing", "drank": "drink", "drunk": "drink"}


def _lemma_en(w):
    """Kandidat bentuk dasar EN [infleksi -s/-ed/-ing/-ly] utk lookup bank —
    'eats'->eat, 'studied'->study, 'running'->run, 'beautifully'->beautiful."""
    w = w.lower()
    if w in IRREG_EN:
        return [IRREG_EN[w]]
    out = []
    if w.endswith("ies") and len(w) > 4:
        out.append(w[:-3] + "y")            # studies -> study
    if w.endswith("es") and len(w) > 3:
        out += [w[:-2], w[:-1]]             # boxes->box, watches->watch(e)
    if w.endswith("s") and len(w) > 3 and not w.endswith("ss"):
        out.append(w[:-1])                  # cats -> cat
    if w.endswith("ied") and len(w) > 4:
        out.append(w[:-3] + "y")            # studied -> study
    if w.endswith("ed"):
        out += [w[:-2], w[:-1]]             # walked->walk, moved->move
        if len(w) > 4 and w[-3] == w[-4]:
            out.append(w[:-3])              # stopped -> stop
    if w.endswith("ing"):
        out += [w[:-3], w[:-3] + "e"]       # walking->walk, making->make
        if len(w) > 5 and w[-4] == w[-5]:
            out.append(w[:-4])              # running -> run
    if w.endswith("ly") and len(w) > 4:
        out.append(w[:-2])                  # beautifully -> beautiful
    return out


def _varian_ko(k):
    """Kupas partikel & akhiran Korea -> kandidat lemma utk lookup bank."""
    hasil = [k]
    for p in _PARTIKEL_KO:
        if k.endswith(p) and len(k) > len(p) + 1:
            hasil.append(k[:-len(p)])
            break
    for a in sorted(_AKHIRAN_KO, key=len, reverse=True):
        if k.endswith(a) and len(k) > len(a) + 1:
            hasil.append(k[:-len(a)])
            break
    if len(hasil) > 1:
        for a in sorted(_AKHIRAN_KO, key=len, reverse=True):
            if hasil[-1].endswith(a) and len(hasil[-1]) > len(a) + 1:
                hasil.append(hasil[-1][:-len(a)])
                break
    dilihat, unik = set(), []
    for v in hasil:
        if v not in dilihat:
            dilihat.add(v); unik.append(v)
    return unik[:4]


def _gol_urut(gset):
    """Deterministik: pilih golongan dengan prioritas tetap (bukan iterasi set)."""
    if not gset:
        return None
    return min(gset, key=lambda g: _URUT_POS.index(g) if g in _URUT_POS else 99)


def _siapkan_data(kode=None):
    """Pastikan root data ada [FRASA_DATA -> repo -> cache+fetch]. Aman dipanggil
    berulang; hanya menggeser _DATA/KAMUS bila data lokal tak ditemukan."""
    global _DATA, KAMUS
    if os.path.isdir(os.path.join(_DATA, "kamus")):
        return _DATA
    try:
        try:
            try:
                from .fetch_data import siapkan_data as _siap
            except ImportError:
                from fetch_data import siapkan_data as _siap
        except ImportError:
            from fetch_data import siapkan_data as _siap
        root = _siap(kode)
        if root and os.path.isdir(os.path.join(root, "kamus")):
            _DATA = root
            KAMUS = os.path.join(_DATA, "kamus")
    except Exception:
        pass
    return _DATA


# ===================== BACA-CEPAT: bundle pickle mesin/cepat/ =================
# Artefak build [perawatan/kompilasi_cepat.py]. Bila bundle ADA & SEGAR [mtime
# sumber <= mtime bundle, ukuran cocok, tak ada sumber baru] pembacaan memakai
# pickle; bila absen/basi -> jalur lama sumber kanonik 100% [perilaku identik].
# FRASA_CEPAT=0 mematikan preferensi bundle [compiler & uji keidentikan].
_CEPAT_OK = (os.environ.get("KATAID_CEPAT") or os.environ.get("FRASA_CEPAT", "1")) != "0"
_PKL_MEM = {}                        # nama bundle -> ((path, mtime), isi)
_KOSAKATA_PKL = None                 # ((path, mtime), isi) kosakata.pkl


def _rel(p):
    return os.path.relpath(p, _DATA).replace("\\", "/")


def _pkl(nama_bundle, sumber_set=None):
    """Isi bundle mesin/cepat/<nama_bundle> bila ADA & SEGAR; None = jalur lama.

    Segar = tiap sumber tercatat ADA, ukuran cocok, dan mtime sumber <= mtime
    bundle. sumber_set [opsional] = relpath sumber yang wajib PERSIS sama
    dengan yang tercatat [deteksi file sumber baru/hilang]."""
    if not _CEPAT_OK:
        return None
    p = os.path.join(_DATA, "mesin", "cepat", nama_bundle)
    try:
        mb = os.path.getmtime(p)
        kunci = (p, mb)
        if _PKL_MEM.get(nama_bundle, (None, None))[0] != kunci:
            with open(p, "rb") as f:
                _PKL_MEM[nama_bundle] = (kunci, pickle.load(f))
        d = _PKL_MEM[nama_bundle][1]
        sumber = d.get("sumber") or {}
        if sumber_set is not None and set(sumber) != set(sumber_set):
            return None
        for rel, st in sumber.items():
            s = os.stat(os.path.join(_DATA, rel))
            if s.st_size != st.get("size") or s.st_mtime > mb:
                return None
        return d.get("isi")
    except Exception:
        return None


def _daftar_sumber_bank(nama):
    """Relpath sumber yang DIBACA _baca_sumber_bank() + _glos() utk satu bahasa
    [07-terverifikasi md + 03/mesin jsonl] — utk deteksi basi & sumber baru."""
    try:
        out = []
        d07 = os.path.join(KAMUS, "07-terverifikasi")
        for f in sorted(os.listdir(d07)):
            if re.fullmatch(re.escape(nama) + r"-\d+\.md", f):
                out.append(_rel(os.path.join(d07, f)))
        d = os.path.join(KAMUS, "03-arti-dan-bukti", "mesin")
        if os.path.isdir(d):
            for f in sorted(os.listdir(d)):
                if (f.startswith("padanan-kandidat-%s-" % nama)
                        or f.startswith("kandidat-online-%s-" % nama)) and f.endswith(".jsonl"):
                    out.append(_rel(os.path.join(d, f)))
        return out
    except Exception:
        return ["<sumber-tak-terbaca>"]          # -> bundle dianggap basi


def _cepat_kosakata(kode, nama):
    """Set _kunci dari kosakata.pkl bila segar utk bahasa ini; None = jalur teks."""
    global _KOSAKATA_PKL
    if not _CEPAT_OK:
        return None
    p = os.path.join(_DATA, "mesin", "cepat", "kosakata.pkl")
    try:
        mb = os.path.getmtime(p)
        if _KOSAKATA_PKL is None or _KOSAKATA_PKL[0] != (p, mb):
            with open(p, "rb") as f:
                _KOSAKATA_PKL = ((p, mb), pickle.load(f))
        d = _KOSAKATA_PKL[1]
        rel = "kamus/06-kelancaran/kosakata-01-%s.txt" % nama
        st = (d.get("sumber") or {}).get(rel)
        if not st:
            return None
        s = os.stat(os.path.join(_DATA, rel))
        if s.st_size != st.get("size") or s.st_mtime > mb:
            return None
        return (d.get("isi") or {}).get(kode)
    except Exception:
        return None


def _cepat_ngram(nama):
    """Objek ngram dari ngram.pkl bila segar; None = jalur json."""
    isi = _pkl("ngram.pkl")
    return None if isi is None else isi.get(nama)


def _baca_sumber_bank(kode, nama):
    """(bank, kandidat, pilihan) dari sumber KANONIK: 07-terverifikasi/*.md +
    03-arti-dan-bukti/mesin jsonl. Kode baca VERBATIM milik muat() & _glos() —
    dipakai loader saat bundle absen/basi, dan oleh perawatan/kompilasi_cepat.py
    [FRASA_CEPAT=0] sehingga isi bundle identik dengan jalur lama."""

    bank = {}
    rom_alias = {}                      # jalur 2: aksara -> romanisasi -> id
    for f in sorted(os.listdir(os.path.join(KAMUS, "07-terverifikasi"))):
        if re.fullmatch(re.escape(nama) + r"-\d+\.md", f):
            for ln in io.open(os.path.join(KAMUS, "07-terverifikasi", f), encoding="utf-8").read().splitlines():
                m = re.match(r"^\| \d+ \| ([^|]+?) \| ([^|]*?) \| ([^|]*?) \| (\d+) \|$", ln)
                if m:
                    isi = (m.group(2).strip(), m.group(3).strip(), int(m.group(4)))
                    bank[_kunci(kode, m.group(1))] = isi
                    # jalur 2: alias rom dari MESIN TERKINI dulu (bacaan benar),
                    # kolom rom lama = cadangan (bisa berisi bacaan usang)
                    for rom in (romanisasi_baris(m.group(1).strip(), kode), m.group(2).strip()):
                        if rom and rom != "\u2014" and rom != m.group(1).strip():
                            rom_alias.setdefault(_kunci(kode, rom), isi)
    for rk, isi in rom_alias.items():   # alias rom hanya bila kunci masih kosong
        bank.setdefault(rk, isi)         # (kata asli menang — jalur 1 didahulukan)
    kandidat = {}
    pilihan = {}
    d = os.path.join(KAMUS, "03-arti-dan-bukti", "mesin")
    if os.path.isdir(d):
        for f in sorted(os.listdir(d)):
            if (f.startswith("padanan-kandidat-%s-" % nama) or f.startswith("kandidat-online-%s-" % nama)) and f.endswith(".jsonl"):
                for ln in io.open(os.path.join(d, f), encoding="utf-8").read().splitlines():
                    try:
                        r = json.loads(ln)
                    except Exception:
                        continue
                    if r.get("kandidat"):
                        kandidat[_kunci(kode, r["kata"])] = r["kandidat"]
                    if r.get("terpilih"):
                        pilihan[_kunci(kode, r["kata"])] = r["terpilih"]
    return bank, kandidat, pilihan


_POS_PKL = None                   # ((path, mtime), isi) pos.pkl


def _daftar_sumber_pos(nama):
    """Relpath sumber 04 yang DIBACA _baca_sumber_pos() utk satu bahasa
    [label-<bhs>.json + 04-tata-bahasa/mesin pos-*.jsonl] — utk deteksi basi
    & sumber baru [bundle pos.pkl]."""
    try:
        out = []
        p = os.path.join(KAMUS, "04-tata-bahasa", "label-%s.json" % nama)
        if os.path.isfile(p):
            out.append(_rel(p))
        pd = os.path.join(KAMUS, "04-tata-bahasa", "mesin")
        for f in sorted(os.listdir(pd)):
            if f.endswith(".jsonl") and (f.startswith("pos-%s-" % nama)
                                         or f.startswith("pos-indonesian-")):
                out.append(_rel(os.path.join(pd, f)))
        return out
    except Exception:
        return ["<sumber-tak-terbaca>"]          # -> bundle dianggap basi


def _baca_sumber_pos(kode, nama):
    """(label, pos, pos_id) dari sumber KANONIK 04-tata-bahasa. Kode baca
    VERBATIM milik muat() — dipakai loader saat bundle absen/basi, dan oleh
    perawatan/kompilasi_cepat.py [FRASA_CEPAT=0] sehingga isi bundle identik
    dengan jalur lama."""
    label = {}
    p = os.path.join(KAMUS, "04-tata-bahasa", "label-%s.json" % nama)
    if os.path.isfile(p):
        d = json.load(io.open(p, encoding="utf-8"))
        for jenis, kata2 in d.items():
            if isinstance(kata2, list):
                for w in kata2:
                    label[_kunci(kode, w)] = jenis
    pos = {}
    pd = os.path.join(KAMUS, "04-tata-bahasa", "mesin")
    pos_id = {}
    for f in sorted(os.listdir(pd)):
        if not f.endswith(".jsonl"):
            continue
        target = pos if f.startswith("pos-%s-" % nama) else (pos_id if f.startswith("pos-indonesian-") else None)
        if target is None:
            continue
        for ln in io.open(os.path.join(pd, f), encoding="utf-8").read().splitlines():
            try:
                r = json.loads(ln)
            except Exception:
                continue
            if r.get("golongan"):
                target[_kunci(kode, r["kata"])] = set(r["golongan"])
    return label, pos, pos_id


def _cepat_pos(kode, nama):
    """(label, pos, pos_id) dari pos.pkl bila ADA & SEGAR utk bahasa ini;
    None = jalur sumber kanonik 04. Sumber baru utk bahasa ini -> basi."""
    global _POS_PKL
    if not _CEPAT_OK:
        return None
    p = os.path.join(_DATA, "mesin", "cepat", "pos.pkl")
    try:
        mb = os.path.getmtime(p)
        if _POS_PKL is None or _POS_PKL[0] != (p, mb):
            with open(p, "rb") as f:
                _POS_PKL = ((p, mb), pickle.load(f))
        d = _POS_PKL[1]
        rel = _daftar_sumber_pos(nama)
        sumber = d.get("sumber") or {}
        if not rel or set(rel) - set(sumber):
            return None
        for r in rel:
            st = sumber.get(r)
            if not st:
                return None
            s = os.stat(os.path.join(_DATA, r))
            if s.st_size != st.get("size") or s.st_mtime > mb:
                return None
        return (d.get("isi") or {}).get(kode)
    except Exception:
        return None


def muat(kode):
    """(bank, label, kandidat, pos, pos_id) utk satu bahasa; di-cache."""
    if kode in _CACHE:
        return _CACHE[kode]
    _siapkan_data(kode)
    nama = KODE_FILE.get(kode, kode)
    cepat = _pkl("bank-%s.pkl" % nama, _daftar_sumber_bank(nama))
    if cepat is not None:
        bank, kandidat, pilihan = cepat["bank"], cepat["kandidat"], cepat["pilihan"]
    else:
        bank, kandidat, pilihan = _baca_sumber_bank(kode, nama)
    pos_cep = _cepat_pos(kode, nama)      # bundle pos.pkl bila ADA & SEGAR
    if pos_cep is not None:
        label, pos, pos_id = pos_cep
    else:
        label, pos, pos_id = _baca_sumber_pos(kode, nama)
    _CACHE[kode] = (bank, label, kandidat, pilihan, pos, pos_id)
    return _CACHE[kode]


_LM_ID = {}
_GAYA_AKTIF = None        # register aktif utk pemanggilan berjalan [baku|santai|gaul]


def _lm(gaya=None):
    """Model kelancaran ID — dibangun oleh laboratorium/bangun_lm*.py.

    Register ('baku' | 'santai' | 'gaul') memilih ngram yang tepat:
    mode santai/gaul memakai ngram-indonesian-santai.json (korpus
    percakapan & medsos), dan jatuh dengan aman ke LM baku bila file
    santai belum dibangun. Default tetap 'baku' [gerbang uji lama]."""
    mode = (gaya or _GAYA_AKTIF or os.environ.get("KATAID_GAYA") or os.environ.get("FRASA_GAYA") or "baku").strip().lower()
    kunci = "santai" if mode in ("santai", "gaul") else "baku"
    if kunci in _LM_ID:
        return _LM_ID[kunci] or None
    nama = "ngram-indonesian-santai.json" if kunci == "santai" else "ngram-indonesian.json"
    try:
        isi = _cepat_ngram(nama)                # bundle ngram.pkl bila ADA & SEGAR
        if isi is None:
            isi = json.load(io.open(os.path.join(KAMUS, "06-kelancaran", nama), encoding="utf-8"))
        _LM_ID[kunci] = isi
    except Exception:
        if kunci == "santai":          # fallback aman ke LM baku
            return _lm("baku")
        _LM_ID[kunci] = False
    return _LM_ID[kunci] or None


_KOSAKATA_IDX = {}


def _kosakata_indeks(kode):
    """Indeks kosakata cepat [kamus/06-kelancaran/kosakata-01-<bhs>.txt ->
    set kata, lookup O(1)] — jawaban cek OOV di jalur lookup tanpa melintasi
    97 file 01 yang lambat. Lazy + cache per bahasa [satu file flat per
    bahasa, baris 'kata<TAB>urut']. File hilang / gagal dibaca -> None =
    perilaku lookup lama utuh [fallback aman]."""
    if kode in _KOSAKATA_IDX:
        return _KOSAKATA_IDX[kode]
    hasil = None
    try:
        nama = KODE_FILE.get(kode, kode)
        p = os.path.join(KAMUS, "06-kelancaran", "kosakata-01-%s.txt" % nama)
        s = _cepat_kosakata(kode, nama)
        if s is not None:
            hasil = s
        elif os.path.isfile(p):
            s = set()
            for ln in io.open(p, encoding="utf-8", errors="ignore"):
                w = ln.split("\t", 1)[0].strip()
                if w:
                    s.add(_kunci(kode, w))
            hasil = s
    except Exception:
        hasil = None
    _KOSAKATA_IDX[kode] = hasil
    return hasil


def skor_kelancaran(kata):
    """skor log-prob trigram->bigram->unigram backoff — makin natural makin tinggi."""
    m = _lm()
    if not m or not kata:
        return 0.0
    uni, bi = m["unigram"], m["bigram"]
    tri = m.get("trigram") or {}
    N = sum(uni.values()) or 1
    ws = ["<s>"] + [x.lower() for x in kata] + ["</s>"]
    skor = 0.0
    for i in range(len(ws) - 1):
        a, b = ws[i], ws[i + 1]
        k2 = "%s %s" % (a, b)
        k3 = "%s %s" % (ws[i - 1], k2) if i > 0 else None
        if k3 and k3 in tri:
            n2 = bi.get("%s %s" % (ws[i - 1], a), 10)
            skor += __import__("math").log2((tri[k3] + 0.1) / (n2 + 1))
        elif k2 in bi:
            c = bi[k2]; n_a = uni.get(a, 10)
            skor += __import__("math").log2((c + 0.1) / (n_a + 1))
        else:
            skor += __import__("math").log2((uni.get(b, 0) + 0.1) / (N + 1)) - 4
    return skor


_CACHE_ONLINE = None


def _en2id():
    """peta EN->ID terbalik dari padanan-en-indonesian (data kita sendiri)."""
    kand, pilih, _ = _muat_en("id")
    balik = {}
    for kata, en in (pilih.items() if pilih else []):
        balik.setdefault(en, kata)
    return balik


def _cari_online(kode, kunci_kata):
    """Kaskade resolver online -> padanan Indonesia; cache permanen."""
    global _CACHE_ONLINE
    _daring = os.environ.get("TERJEMAH_ONLINE", "0") == "1"
    # cache = DATA OFFLINE (hasil belajar) — tetap dipakai walau jaringan mati
    jalur = os.path.join(KAMUS, "03-arti-dan-bukti", "mesin", "online-cache.json")
    if _CACHE_ONLINE is None:
        try:
            _CACHE_ONLINE = json.load(io.open(jalur, encoding="utf-8"))
        except Exception:
            _CACHE_ONLINE = {}
    kunci = "%s:%s" % (kode, kunci_kata)
    if kunci in _CACHE_ONLINE:
        return _CACHE_ONLINE[kunci] or None
    hasil = None
    kata = urllib.parse.quote(kunci_kata)
    # 1) Wiktionary {{t|id|...}}
    try:
        if not _daring:
            raise RuntimeError("offline")
        url = ("https://en.wiktionary.org/w/api.php?action=parse&page="
               + kata + "&prop=wikitext&format=json&redirects=1")
        with urllib.request.urlopen(url, timeout=6) as r:
            w = json.load(r).get("parse", {}).get("wikitext", {}).get("*", "")
        for m in re.finditer(r"\{\{t\+?\|id\|([^}|]+)", w):
            hasil = m.group(1).strip()
            break
    except Exception:
        pass
    # 2) definisi EN -> kata tertaut -> peta EN->ID
    if not hasil:
        try:
            url = "https://en.wiktionary.org/api/rest_v1/page/definition/" + kata
            with urllib.request.urlopen(url, timeout=6) as r:
                d = json.load(r)
            taut = []
            for seksi in d.values():
                for entri in seksi:
                    for dfn in entri.get("definitions", []):
                        taut += re.findall(r'title="([^"]+)"', dfn.get("definition", ""))
            balik = _en2id()
            for e in taut[:12]:
                if e.lower() in balik:
                    hasil = balik[e.lower()]
                    break
        except Exception:
            pass
    # 3) MyMemory MT (fallback terakhir)
    if not hasil:
        try:
            url = ("https://api.mymemory.translated.net/get?q=" + kata
                   + "&langpair=%s|id" % kode)
            with urllib.request.urlopen(url, timeout=6) as r:
                tr = json.load(r).get("responseData", {}).get("translatedText", "")
            if tr and len(tr.split()) <= 3 and tr.isascii():
                hasil = tr.lower()
        except Exception:
            pass
    if hasil:
        _CACHE_ONLINE[kunci] = hasil
    try:
        io.open(jalur, "w", encoding="utf-8").write(json.dumps(_CACHE_ONLINE, ensure_ascii=False))
    except Exception:
        pass
    return hasil


_FREK_IND = None
_CACHE_STAT = {}
def _STAT(kode):
    """Pilihan kata: IBM Model 1 (EM, t(r|s) bersih) didahulukan, statistik
    ko-occurrence jadi pelengkap — keduanya belajar dari paralel manusia
    (ID uji dikecualikan)."""
    if kode in _CACHE_STAT:
        return _CACHE_STAT[kode]
    h = {}
    dasar = os.path.join(_DATA, "laboratorium", "mesin")   # [frasa]/laboratorium/mesin
    for nama in ("pilihan-statistik-%s.jsonl" % kode, "ibm1-%s.jsonl" % kode):
        try:
            for ln in io.open(os.path.join(dasar, nama), encoding="utf-8"):
                r = json.loads(ln)
                k = norm(r["kata"])
                if k not in h:
                    h[k] = []
                for p in r["pilihan"]:
                    if p not in h[k]:
                        h[k].append(p)
        except Exception:
            pass
    _CACHE_STAT[kode] = h
    return h


_CACHE_FBEL = {}
def _sumber_tanpa_verba(kode, key):
    """True bila SEMUA token frasa sumber punya POS diketahui dan tak satu pun
    verba [arti bank juga dicek sbg cadangan POS]. POS tak dikenal = RAGU ->
    False [jangan dihukum]. Dipakai saring kebocoran predikat di bawah."""
    bank, label, kand, pil, pos, pos_id = muat(kode)
    for x in key.split():
        k = _kunci(kode, x)
        g = _gol_urut(pos.get(k))
        # POS kosong ATAU 'lainnya' [kelas ambigu, dominan di zh] = RAGU
        if g is None or g in ("kata kerja", "lainnya"):
            return False
        ar = bank.get(k, ("", ""))[1]
        ar = _bersih_kandidat(ar).split(",")[0].strip().lower() if ar else ""
        if ar in VERBA_ID:
            return False
    return True


def _FRASA_BELAJAR(kode):
    """Tabel frasa 2-4 kata hasil alignment paralel — unit parafraz manusia
    (mendapat ramai -> punya banyak). Kunci = kunci token mesin (sudah selaras
    batas tokenisasi). File bershad frasa-<kode>-N.jsonl [wiring 2026-12-13:
    loader lama mencari frasa-<kode>.jsonl sehingga tabel TIDAK PERNAH termuat].
    Nilai = daftar padanan utk dipilih frekuensi; saring artefak alignment
    [satu padanan melayani banyak frasa berbeda = sampah]."""
    if kode in _CACHE_FBEL:
        return _CACHE_FBEL[kode]
    h = {}
    dasar = os.path.join(_DATA,
                         "laboratorium", "mesin")
    # [tabel03] frasa padanan multi-kata lapisan 03 — dibangun
    # bangun_frasa_03.py dari korpus-paralel anti-bocor; kunci lama di
    # laboratorium menang [setdefault] supaya tambahan murni MENAMBAH.
    mentah = {}
    for dasar in (dasar, os.path.join(KAMUS, "03-arti-dan-bukti", "mesin")):
        try:
            for f in sorted(os.listdir(dasar)):
                # DUA keluarga: bershad [bangun_tabel_frasa] + polos [bangun_ibm1]
                # — bug 2026-12-14: loader hanya mencari bentuk -N sehingga output
                # ibm1 [frasa-<kode>.jsonl] pernah tak terbaca.
                if (re.fullmatch(r"frasa-%s-\d+\.jsonl" % re.escape(kode), f)
                        or re.fullmatch(r"frasa-%s\.jsonl" % re.escape(kode), f)
                        # [distilasi-opus 2026-12-19] tabel frasa-guru hasil
                        # distilasi OPUS-MT [CC-BY-4.0] — skema {"frasa",
                        # "padanan", "skor"} dgn padanan string tunggal.
                        or re.fullmatch(r"frasa-%s-guru\.jsonl" % re.escape(kode), f)):
                    for ln in io.open(os.path.join(dasar, f), encoding="utf-8"):
                        r = json.loads(ln)
                        k = r["frasa"]
                        v = r.get("padanan") or []
                        if isinstance(v, str):          # skema frasa-guru
                            v = [v]
                        if k and v:
                            mentah.setdefault(k, v)
        except Exception:
            pass
    # saring artefak: padanan[0] yang menjadi jawaban >2 kunci berbeda = bukti
    # alignment sampah [mis. 'mantan majikan' utk 3 frasa Melayu tak berhubungan]
    hitung = {}
    for k, v in mentah.items():
        hitung[v[0]] = hitung.get(v[0], 0) + 1
    NEG = re.compile(r"\b(tidak|bukan|jangan|tak|belum)\b")
    PRON = {"saya", "aku", "kamu", "kau", "dia", "ia", "kita", "kami",
            "mereka", "engkau", "anda", "tidak", "bukan", "jangan"}
    for k, v in mentah.items():
        p0 = str(v[0])
        w = p0.lower().split()
        if hitung[v[0]] > 2:
            continue
        # kelas teracuni 1: klaster kata ganti/negasi ['saya aku', 'saya tidak']
        if len(w) >= 2 and w[0] in PRON and w[1] in PRON:
            continue
        # kelas teracuni 2: polaritas berlawanan — padanan bernegasi sumber TIDAK
        # [sisa kalimat negatif Tatoeba: 'buku yang dibaca' -> 'aku tidak punya']
        if NEG.search(p0) and not re.search(r"(ない|なか|ず|нет|не\b|tidak|bukan|"
                                            r"ไม่|ไม|不|没|안)", k):
            continue
        # kelas teracuni 3: BOCORAN PREDIKAT — padanan punya kata kerja Indonesia
        # padahal frasa SUMBER terbukti tanpa verba [POS bank + arti bank].
        # Frasa '私 は 本' -> 'saya suka membaca' adalah artefak alignment: verba
        # padanan datang dari LUAR rentang frasa [klausa sumber penuh dipotong
        # jadi fragmen]. Dipakai greedy, fragmen menelan S+O lalu verba asli
        # menyusul -> 'saya suka membaca baca' utk 私は本を読む [P2 tahap5].
        # Token berPOS tak dikenal = RAGU -> jangan dihukum [ POS ja/zh sering
        # kosong utk kata jarang ]; hanya bukti POSLENGKAP tanpa verba yg menolak.
        if any(x in VERBA_ID for x in w) and _sumber_tanpa_verba(kode, k):
            continue
        h[k] = v
    _CACHE_FBEL[kode] = h
    return h


_POS_ID_CACHE = None


def _pos_id_indonesia():
    """{kata_indonesia: {gol}} dari 04-tata-bahasa/mesin [cached].
    [2026-12-18] koreksi drift indeks muat(): peta gol Indonesia ada di [4],
    bukan [5] — [5] selalu kosong sehingga SEMUA gol jatuh ke default
    'kata keterangan' [merusak P1 & hukum 8 pola reorder]."""
    global _POS_ID_CACHE
    if _POS_ID_CACHE is None:
        try:
            _POS_ID_CACHE = muat("id")[4] or {}
        except Exception:
            _POS_ID_CACHE = {}
    return _POS_ID_CACHE


def _gol_frasa(padanan):
    """Gol slot frasa dari kata depan padanan Indonesia — awalan preposisi =
    K-akhir; himpunan tertutup verba/kata ganti [hukum 8 pola: P di tengah,
    S di depan]; default 'kata keterangan' [kebanyakan frasa tergali bersifat
    adverbial/temporal]."""
    w = (padanan or "").split()
    if not w:
        return "kata keterangan"
    awal = w[0].lower()
    if awal in ("di", "ke", "dari", "pada", "untuk", "dengan", "dalam", "antara",
                "sejak", "sampai", "tanpa", "seperti", "bagai", "akan"):
        return "kata keterangan"
    if awal in ("aku", "saya", "kamu", "kau", "dia", "ia", "kita", "kami",
                "mereka", "engkau", "beliau", "anda"):
        return "kata ganti"
    # [BUG3] gol VERBA dari leksikon POS Indonesia — bukan daftar 35 kata
    # manual yg salah label [predikat tak dikenal dilempar ke belakang].
    _g_awal = _pos_id_indonesia().get(norm(awal), set())
    # [2026-12-18] homograf benda+kerja ['makan'] = verba saat jadi predikat —
    # verba MENANG bila ada di gol; tolak hanya bila gol murni non-verba.
    if "kata kerja" in _g_awal:
        return "kata kerja"
    return "kata keterangan"


_FREK_LISAN = None      # tabel frekuensi register lisan [dimuat lazy]


def _muat_frek():
    """Muat frek-ind [tulisan] + frek-lisan [Tatoeba/dialog] — sekali pakai."""
    global _FREK_IND, _FREK_LISAN
    if _FREK_IND is None:
        try:
            _FREK_IND = json.load(io.open(os.path.join(
                _DATA,
                "laboratorium", "mesin", "frek-ind.json"), encoding="utf-8"))
        except Exception:
            _FREK_IND = {}
    if _FREK_LISAN is None:
        try:
            _FREK_LISAN = json.load(io.open(os.path.join(
                _DATA,
                "laboratorium", "mesin", "frek-lisan.json"), encoding="utf-8"))
        except Exception:
            _FREK_LISAN = {}


def _skor_kata(w):
    """Skor kewajaran kata Indonesia: frek_lisan^2.0 * frek_tulisan^0.3 —
    register LISAN dominan [kunci bench Tatoeba = bahasa lisan; frek-ind =
    bahasa tulis, terbukti salah-pilih: ngomong->bicara, banget->sangat].
    Kata tak ada di frek-lisan -> fallback frek-ind [tulisan].
    KATAID_FREK_LISAN=0 -> OFF: murni frek-ind [perilaku lama]."""
    _muat_frek()
    w = w.lower()
    ft = (_FREK_IND or {}).get(w, 0)
    if os.environ.get("KATAID_FREK_LISAN", "1") == "0":
        return ft
    fl = (_FREK_LISAN or {}).get(w, 0)
    if not fl:
        return ft
    return (fl ** 2.0) * (max(ft, 1) ** 0.3)


def _paling_lazim(kand):
    """Di antara kandidat sepadan, pilih yang paling lazim dipakai bahasa Indonesia
    — sinonim pilihan manusia cenderung kata umum; register lisan menang
    [skor gabungan frek-lisan^2.0 * frek-ind^0.3]."""
    _muat_frek()
    return max(kand, key=lambda c: _skor_kata(c)) if kand else None


def _rank_kand(kand, prev):
    """Pilih kandidat paling lancar setelah kata sebelumnya (trigram > bigram ID)."""
    if not kand:
        return None
    if not prev or len(kand) == 1:
        return kand[0]
    m = _lm()
    if not m:
        return _paling_lazim(kand)
    bi = m["bigram"]
    tri = m.get("trigram") or {}
    prev2 = _KONTEKS[-2].lower() if len(_KONTEKS) >= 2 else ""
    def s(c):
        c = c.lower()
        if prev2:
            t = tri.get("%s %s %s" % (prev2, prev.lower(), c), 0)
            if t:
                return (1, t, _skor_kata(c))
        return (0, bi.get("%s %s" % (prev.lower(), c), 0), _skor_kata(c))
    terbaik = max(kand, key=s)
    # [hukum 2026-12-19] bias kata umum: bukti LM sama -> frek-lisan menang
    return terbaik if s(terbaik)[1] > 0 else _paling_lazim(kand)


_CACHE_EN = {}
_KONTEKS = []          # kata terakhir yang sudah diterjemahkan (utk bigram)

# === WSD kolokasi-pmi [laboratorium/mesin/kolokasi-pmi-<kode>.jsonl] =========
# HANYA jalur multi-kandidat; exact-match / arti bank / gloss tak tersentuh.
# Loader lazy + try/except: file hilang atau kosong -> perilaku lama utuh.
_PMI_MIN = 5.0        # [tuning WSD 2026-12-18] ambang PMI (skala log) utk WSD [7.0 -> 3.2]
_WIN = [[], -1]         # (tokens sumber, indeks) -> jendela +/-2 utk WSD
_KOLOK = {}


def _kolok(kode):
    """{kata: [(pilihan, skor PMI), ...]} dari kolokasi-pmi-<kode>.jsonl.
    File tak ada / gagal dibaca = {} = fallback ke perilaku lookup lama."""
    if kode in _KOLOK:
        return _KOLOK[kode]
    t = {}
    try:
        for root in (_DATA, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))):
            f = os.path.join(root, "laboratorium", "mesin", "kolokasi-pmi-%s.jsonl" % kode)
            if os.path.isfile(f):
                for ln in io.open(f, encoding="utf-8").read().splitlines():
                    try:
                        r = json.loads(ln)
                    except Exception:
                        continue
                    pas, sk = r.get("pilihan") or [], r.get("skor") or []
                    if r.get("kata") and pas:
                        t.setdefault(_kunci(kode, r["kata"]), []).extend(
                            zip(pas, sk + [0.0] * len(pas)))
                break
    except Exception:
        t = {}
    _KOLOK[kode] = t
    return t


def _akar_id(w):
    """Kupas awalan/akhiran ID kasar: 'menelepon' ~ 'telepon', 'berlari' ~ 'lari'."""
    w = norm(w.lower())
    for pre in ("memper", "diper", "peny", "meny", "peng", "meng", "pem", "mem",
                "pen", "men", "per", "ber", "ter", "di", "ke", "se", "me", "pe"):
        if w.startswith(pre) and len(w) - len(pre) >= 4:
            w = w[len(pre):]
            break
    for suf in ("nya", "lah", "kah", "kan", "an", "i"):
        if w.endswith(suf) and len(w) - len(suf) >= 4:
            w = w[:-len(suf)]
            break
    return w


def _cocok_id(a, b):
    """Cocok kandidat WSD: EXACT / STEM saja [tuning 2026-12-16].
    Substring dibuang — terlalu longgar, bikin flip WSD meleset."""
    a, b = norm(a.lower()), norm(b.lower())
    if not a or not b:
        return False
    if a == b:
        return True
    return _akar_id(a) == _akar_id(b)
_CACHE_KL = {}
def _kamus_luar(kode):
    """Kamus-luar [kamus/03-arti-dan-bukti/mesin/kamus-luar-<bhs>.jsonl] —
    kunci multi-kata ber-spasi ['\u0e01 \u0e01\u0e32'] + glosa. Sumber cadangan lookup frasa-unit;
    glosa kamus-luar = definisi Inggris mentah, jadi hanya padanan ber-kata
    Indonesia asli [frek-ind >= 1, kaidah bangun_frasa_03] yang boleh lolos —
    sisanya tak boleh bocor ke keluaran id."""
    if kode in _CACHE_KL:
        return _CACHE_KL[kode]
    h = {}
    nama = KODE_FILE.get(kode, kode)
    d = os.path.join(KAMUS, "03-arti-dan-bukti", "mesin")
    try:
        for f in sorted(os.listdir(d)):
            if f.startswith("kamus-luar-%s-" % nama) and f.endswith(".jsonl"):
                for ln in io.open(os.path.join(d, f), encoding="utf-8").read().splitlines():
                    try:
                        r = json.loads(ln)
                    except Exception:
                        continue
                    k = _kunci(kode, r.get("kata") or "")
                    v = r.get("pilihan") or []
                    if k and v and k not in h:
                        h[k] = [str(x) for x in v]
    except Exception:
        pass
    _CACHE_KL[kode] = h
    return h


def _kata_indonesia(teks):
    """True bila minimal satu kata Indonesia asli [frek-ind] — saring glosa
    Inggris kamus-luar [padanan wajib kata Indonesia asli]."""
    global _FREK_IND
    if _FREK_IND is None:
        _paling_lazim(["x"])                     # pemicu muat frek-ind
    if not _FREK_IND:
        return True
    return any(x in _FREK_IND for x in str(teks).lower().split())


def _token_arti(kode, t):
    """Arti per-kata dr bank 07 [bentuk penuh -> lemmatisasi OOV]."""
    bank = muat(kode)[0]
    kk = _kunci(kode, t)
    isi = bank.get(kk)
    if isi and isi[1] and isi[1] != "\u2014":
        return _bersih_kandidat(isi[1]) or ""
    try:
        try:
            from .lemmatizer import lemmatize_token
        except ImportError:
            from lemmatizer import lemmatize_token
        ada = lambda c: bank.get(_kunci(kode, c), ("", ""))[1] not in ("", "\u2014")
        dl = lemmatize_token(t, kode, ada)
        ar = bank.get(_kunci(kode, dl.get("lemma") or ""), ("", ""))[1]
        if ar and ar != "\u2014":
            return _bersih_kandidat(ar) or ""
    except Exception:
        return ""
    return ""


def _unit_didukung(kode, toks, i, L, opsi_unit):
    """[2026-12-20] Unit frasa multi-token SAH bila padanannya masih MEMUAT
    arti token TERAKHIR cakupan. '너는 사과를' -> 'kamu suka' membuang objek
    'apel' [tertelan tanpa jejak] -> tolak, jatuh ke jalur per kata.
    Token tanpa arti sendiri [partikel/bantu] -> lolos [vacuous]."""
    if L < 2:
        return True
    t = toks[i + L - 1]
    if not t or not re.search(r"\w", str(t)):
        return True
    ar = _token_arti(kode, t)
    if not ar:
        return True
    p = " ".join(str(x) for x in opsi_unit if x).lower()
    if not p:
        return False
    for a in ar.split(","):
        a = a.strip().lower()
        if not a or a == "\u2014":
            continue
        if re.search(r"(?<!\w)" + re.escape(a) + r"(?!\w)", p):
            return True
    return False


def _cari_unit(kode, toks, i):
    """LOOKUP FRASA-UNIT [gelombang L]: gabungan 2-4 token BERURUTAN dicari
    dulu SEBELUM jalur per kata — bentuk segmen ['\u0e42\u0e17\u0e23'+'\u0e2b\u0e32' -> '\u0e42\u0e17\u0e23\u0e2b\u0e32']
    maupun bentuk ber-spasi [kunci multi-kata kamus-luar / frasa belajar].
    Sumber: bank 07 + _FRASA_BELAJAR + kamus-luar [urut itu, tuning 2026-12-17]. Nilai = daftar
    kandidat unik utk _rank_kand di pemanggil; None = jatuh ke lookup kata."""
    n = len(toks)
    bank = muat(kode)[0]
    kl = _kamus_luar(kode)
    bel = _FRASA_BELAJAR(kode)
    for L in (4, 3, 2):
        if i + L > n:
            continue
        potong = toks[i:i + L]
        kunci2 = list(dict.fromkeys([_kunci(kode, "".join(potong)),
                                     " ".join(_kunci(kode, x) for x in potong)]))
        for sumber in (0, 1, 2):       # bank 07 > frasa belajar > kamus-luar
            alts = []                          # (kandidat, dari_kamus_luar)
            for kk in kunci2:
                if sumber == 0:
                    isi = bank.get(kk)
                    if isi:
                        for c in str(isi[1]).split(","):
                            c = _bersih_kandidat(c)
                            if c and c != "\u2014":
                                alts.append((c, False))
                elif sumber == 1:
                    for c in (bel.get(kk) or []):
                        alts.append((str(c), False))
                else:
                    for c in (kl.get(kk) or []):
                        alts.append((_bersih_kandidat(c), True))
            unik = []
            for a, dari_kl in alts:
                if not a or a in unik:
                    continue
                if any(c.isalpha() and not c.isascii() for c in a):
                    continue                # fragmen non-Latin bocor -> buang
                if dari_kl and not _kata_indonesia(a):
                    continue                # glosa Inggris kamus-luar -> buang
                unik.append(a)
            if unik:
                return (L, unik)
    return None


def _wsd(kode, kunci_kata, kand):
    """WSD kolokasi-pmi, HANYA bila kata punya >1 kandidat: ada tetangga dalam
    jendela +/-2 token yang cocok dengan kunci kolokasi ['kata'+'tetangga'] ->
    pilih 'pilihan' ber-PMI tertinggi yang cocok dengan kandidat. None =
    perilaku lama (_rank_kand) utuh."""
    if (os.environ.get("KATAID_WSD") or os.environ.get("FRASA_WSD")) == "0":   # DEFAULT ON [tuning 2026-12-18]; env '0' mematikan
        return None
    if len(kand) <= 1:
        return None
    toks, i = _WIN
    if not toks or not (0 <= i < len(toks)):
        return None
    t = _kolok(kode)
    if not t:
        return None
    tetangga = [_kunci(kode, toks[j]) for j in range(max(0, i - 2),
                min(len(toks), i + 3)) if j != i]
    if not tetangga:
        return None
    baris = list(t.get(_kunci(kode, kunci_kata), ()))     # kunci 'kata'
    for n in tetangga:                                    # kunci 'tetangga'
        baris.extend(t.get(n, ()))
    if not baris:
        return None
    terbaik, skor = None, None
    for pil, pmi in baris:                                # PMI tertinggi menang
        if pmi < _PMI_MIN: continue   # ambang PMI [tuning 2026-12-16]
        for c in kand:
            if not _cocok_id(c, pil):
                continue
            # skor PMI dulu; seri -> padanan lebih spesifik (lebih panjang)
            if skor is None or (pmi, len(c)) > (skor, len(terbaik)):
                terbaik, skor = c, pmi
    return terbaik



def _muat_en(kode):
    """(kandidat_en, terpilih_en, id2en) — padanan EN dari 03/mesin/padanan-en-*."""
    if kode in _CACHE_EN:
        return _CACHE_EN[kode]
    nama = KODE_FILE.get(kode, kode)
    kand, pilih = {}, {}
    d = os.path.join(KAMUS, "03-arti-dan-bukti", "mesin")
    for f in sorted(os.listdir(d)):
        if f.startswith("padanan-en-%s-" % nama) and f.endswith(".jsonl"):
            for ln in io.open(os.path.join(d, f), encoding="utf-8").read().splitlines():
                try:
                    r = json.loads(ln)
                except Exception:
                    continue
                if r.get("kandidat_en"):
                    kand[_kunci(kode, r["kata"])] = r["kandidat_en"]
                if r.get("terpilih_en"):
                    pilih[_kunci(kode, r["kata"])] = r["terpilih_en"]
    id2en = {}
    if kode != "id":
        for f in sorted(os.listdir(d)):
            if f.startswith("padanan-en-indonesian-") and f.endswith(".jsonl"):
                for ln in io.open(os.path.join(d, f), encoding="utf-8").read().splitlines():
                    try:
                        r = json.loads(ln)
                    except Exception:
                        continue
                    if r.get("terpilih_en"):
                        id2en[norm(r["kata"])] = r["terpilih_en"]
    _CACHE_EN[kode] = (kand, pilih, id2en)
    return _CACHE_EN[kode]


def _pilih_en(kode, k, g):
    """Padanan EN: terpilih (gloss-sense) > kandidat-1 > None (romaji)."""
    kand, pilih, _ = _muat_en(kode)
    ter = pilih.get(k)
    if ter:
        return ter
    if k in kand:
        return _bersih_kandidat(kand[k][0])
    return None


_KAMUS_SEG = {}
def _segmen_kamus(kode, potongan):
    """Segmentasi greedy longest-match utk aksara tanpa spasi (km/my/lo) —
    basis: kata bank 07-terverifikasi + inventaris 05 bahasa itu; sisa = token karakter."""
    if kode not in _KAMUS_SEG:
        s = set()
        dasar = os.path.join(_DATA, "kamus")
        nama = KODE_FILE.get(kode, kode)
        d1 = os.path.join(dasar, "07-terverifikasi")
        for f in os.listdir(d1):
            if re.fullmatch(re.escape(nama) + r"-\d+\.md", f):
                for ln in io.open(os.path.join(d1, f), encoding="utf-8", errors="ignore"):
                    m = re.match(r"^\| \d+ \| ([^|]+) \|", ln)
                    if m:
                        s.add(norm(m.group(1)))
        d5 = os.path.join(dasar, "05-perluasan-frekuensi")
        p = os.path.join(d5, "inventaris-%s.txt" % nama)
        if os.path.isfile(p):
            for ln in io.open(p, encoding="utf-8", errors="ignore"):
                if ln.strip():
                    s.add(norm(ln.split("\t")[0]))
        # [lemah4] leksikon kata majemuk + headword kamus: padanan-kandidat,
        # kandidat-frasa-korpus, kamus-luar — supaya unit utuh ['မလည်' bukan
        # 'မလ'+'ည်', 'ស្រី' utuh dgn coeng, frasa majemuk km/lo tak terpecah]
        d3 = os.path.join(dasar, "03-arti-dan-bukti", "mesin")
        for pola in ("padanan-kandidat-%s-" % nama, "kandidat-frasa-korpus-%s-" % nama,
                     "kamus-luar-%s" % nama):
            try:
                for f in sorted(os.listdir(d3)):
                    if f.startswith(pola) and f.endswith(".jsonl"):
                        for ln in io.open(os.path.join(d3, f), encoding="utf-8", errors="ignore"):
                            try:
                                r = json.loads(ln)
                            except Exception:
                                continue
                            k = str(r.get("kata") or "").strip()
                            if not k:
                                # [lemah4] kata majemuk korpus: kolom 'frasa'
                                # [>=3 aksara: buang fragmen sampah spt 'lt']
                                fr = str(r.get("frasa") or "").strip()
                                if len(fr) >= 3:
                                    k = fr
                            if k:
                                s.add(norm(k))
            except Exception:
                pass
        _KAMUS_SEG[kode] = s
    kata = _KAMUS_SEG[kode]
    hasil = []
    i = 0
    while i < len(potongan):
        cocok = None
        for L in range(min(15, len(potongan) - i), 0, -1):
            if norm(potongan[i:i + L]) in kata:
                # tolak match yang menelan suku kata berikutnya ['သူရ'+'ေ' ≠
                # 'သူ'+'ရေ']: diikuti tanda kombinasi = bukan batas kata
                if i + L < len(potongan) and __import__("unicodedata").category(potongan[i + L]).startswith("M"):
                    continue
                cocok = L
                break
        if cocok:
            hasil.append(potongan[i:i + cocok])
            i += cocok
        else:
            # sisa = grapheme cluster utuh [huruf dasar + tanda kombinasi],
            # bukan karakter terpisah ['ໜັງສື' != 'on ັ ng s ෷']
            j = i + 1
            while j < len(potongan) and __import__("unicodedata").category(potongan[j]).startswith("M"):
                j += 1
            hasil.append(potongan[i:j])
            i = j
    return hasil


def _tokenisasi_mentah(kode, teks):
    if kode in ("km", "my", "lo"):          # aksara tanpa spasi: segmentasi kamus
        hasil = []
        for bagian in re.findall(r"[\w\u1780-\u17FF\u1000-\u109F\u0E80-\u0EFF]+|[^\w\s]",
                                 teks, flags=re.UNICODE):
            if re.fullmatch(r"[\w\u1780-\u17FF\u1000-\u109F\u0E80-\u0EFF]+", bagian):
                hasil += _segmen_kamus(kode, bagian)
            else:
                hasil.append(bagian)
        return hasil
    if kode == "th":
        try:
            from pythainlp import word_tokenize
            return [t for t in word_tokenize(teks, keep_whitespace=False) if t.strip()]
        except Exception:
            pass
    if kode == "ja":
        try:
            from fugashi import Tagger
            return [w.surface for w in Tagger()(teks) if w.surface.strip()]
        except Exception:
            pass
    if kode == "zh":
        try:
            import jieba
            return [t for t in jieba.cut(teks) if t.strip()]
        except Exception:
            pass
    if kode == "tet":
        # [lemah4] apostrophe bagian kata: 'di\'ak'/'ne\'e'/'labele' jangan
        # terpecah jadi 'Di'+'ak' -> glosa salah satu sisi hangus
        return [m.group(0) for m in re.finditer(r"[^\W\d_]+(?:['\u2019][^\W\d_]+)*", teks)]
    return [m.group(0) for m in re.finditer(r"(?:[\w]|[\u0300-\u036f\u064B-\u065F\u0900-\u0903\u093A-\u097F])+", teks)]


_LABEL_SET = {}
TANPA_KAPITAL_SEG = ("ja", "zh", "ko", "th", "km", "lo", "my")


def _label_set(kode):
    """Set kata bernama [nama/toponim/merek] dari 04 — bahan tameng segmentasi."""
    if kode not in _LABEL_SET:
        s = set()
        dasar = os.path.join(_DATA, "kamus")
        nama = KODE_FILE.get(kode, kode)
        p = os.path.join(dasar, "04-tata-bahasa", "label-%s.json" % nama)
        if os.path.isfile(p):
            try:
                d = json.load(io.open(p, encoding="utf-8"))
                for jenis, kata2 in d.items():
                    if jenis in JANGAN_TERJEMAH:
                        for w in kata2:
                            s.add(norm(w))
            except Exception:
                pass
        _LABEL_SET[kode] = s
    return _LABEL_SET[kode]


def tokenisasi(kode, teks):
    """Tokenizer + TAMENG LABEL: kata bernama dari label 04 utuh, jangan
    dipecah segmenter [kasus สมชาย -> 'som pria' terpecah jadi สม+ชาย].
    Aturan kapital sama dgn penjaga nama: aksara tanpa kapital selalu utuh;
    Latin/Kiril hanya bila berawalan kapital ['Tom' ya, 'park' tidak]."""
    lab = _label_set(kode)
    if not lab:
        return _tokenisasi_mentah(kode, teks)
    spans = []
    i = 0
    while i < len(teks):
        cocok = None
        for L in range(min(64, len(teks) - i), 0, -1):   # nama panjang utuh
            if norm(teks[i:i + L]) in lab:
                # tolak fragmen DI DALAM suku kata: 'นคร' di 'ในครัว' / 'ปท'
                # di 'ไปที่' [diikuti tanda kombinasi = bukan batas kata]
                if i + L < len(teks) and unicodedata.category(teks[i + L]) in ("Mn", "Mc", "Me"):
                    break
                if kode in TANPA_KAPITAL_SEG:
                    cocok = L          # aksara tanpa batas kata: rentang bebas
                elif teks[i:i + 1].isupper():
                    akhir = i + L      # Latin/Kiril: wajib di BATAS kata —
                    batas_ok = not (i > 0 and teks[i - 1].isalnum()) and \
                               not (akhir < len(teks) and teks[akhir].isalnum())
                    if batas_ok:       # ['Mere'ka jangan ditelan utuh]
                        cocok = L
                break
        if cocok:
            spans.append((i, i + cocok))
            i += cocok
        else:
            i += 1
    if not spans:
        return _tokenisasi_mentah(kode, teks)
    hasil = []
    posisi = 0
    for a, b in spans:
        if a > posisi:
            hasil += _tokenisasi_mentah(kode, teks[posisi:a])
        hasil.append(teks[a:b])
        posisi = b
    if posisi < len(teks):
        hasil += _tokenisasi_mentah(kode, teks[posisi:])
    hasil = [t for t in hasil if t.strip()]
    # GABUNG_TANDA: base + tanda kombinasi [U+0300-036F dll] tak boleh terpisah
    gab = []
    for t2 in hasil:
        if gab and t2 and all(unicodedata.category(c).startswith("M") for c in t2):
            gab[-1] += t2
        else:
            gab.append(t2)
    return [x for x in gab if x.strip()]


def _tag(kode, tokens):
    """Golongan POS per token dalam konteks; fallback = data POS per kata."""
    gol = [None] * len(tokens)
    try:
        if kode == "th":
            from pythainlp.tag import pos_tag
            t = dict(pos_tag(tokens))
            peta = {"NN": "kata benda", "VV": "kata kerja", "JJ": "kata sifat",
                    "RB": "kata keterangan", "PR": "kata ganti", "CD": "kata bilangan",
                    "PREP": "kata depan", "CONJ": "kata sambung", "PART": "partikel",
                    "NEG": "kata keterangan", "AUX": "kata bantu"}
            gol = [peta.get(t.get(x, "").upper()) for x in tokens]
        elif kode == "ja":
            from fugashi import Tagger
            hasil = list(Tagger()(" ".join(tokens)))
            if len(hasil) == len(tokens):
                peta = {"名詞": "kata benda", "動詞": "kata kerja", "形容詞": "kata sifat",
                        "副詞": "kata keterangan", "代名詞": "kata ganti", "助詞": "partikel",
                        "助動詞": "partikel", "接続詞": "kata sambung", "感動詞": "kata seru",
                        "接尾辞": "partikel", "接頭辞": "partikel", "記号": "partikel"}
                gol = [peta.get(f.feature[0] if f.feature else "") for f in hasil]
        elif kode == "zh":
            import jieba.posseg as pseg
            hasil = [(w, fl) for w, fl in pseg.cut(" ".join(tokens))]
            if len(hasil) == len(tokens):
                peta = {"n": "kata benda", "v": "kata kerja", "a": "kata sifat",
                        "d": "kata keterangan", "r": "kata ganti", "m": "kata bilangan",
                        "p": "kata depan", "c": "kata sambung", "u": "partikel"}
                gol = [peta.get(fl[:1]) for _, fl in hasil]
    except Exception:
        pass
    bank, label, kandidat, pilihan, pos, pos_id = muat(kode)
    return [g or _gol_urut(pos.get(_kunci(kode, x))) for g, x in zip(gol, tokens)]


def _bersih_kandidat(c):
    s = html.unescape(str(c))
    s = re.sub(r"[\x00-\x1f]", " ", s)
    s = re.sub(r"\s*\([^)]*\)", "", s.split(",")[0]).strip()
    # [audit-3.4] tolak kandidat berisi glosa sampah kamus-luar
    if re.search(r"&#|&|\.\.|[#@$~^*=<>{}\[\]\\|]", s):
        return ""
    # [audit-4.2] tolak glosa sampah: entitas numerik, elipsis, prefiks '- ',
    # glosa Inggris 'to ...', tanda tanya/seru/kutip [blokir '&#13;',
    # '- itu benar!', 'to translate']
    if re.search(r"&#\d+;|\.\.\.|^-\s|\bto\s+[a-z]{3,}\b|[?!\"']", s):
        return ""
    return s


def _pilih(kode, k, g):
    """Padanan terbaik — hierarki bukti: arti bank (kurasi) >= terpilih (gloss-sense)
    > kandidat POS-cocok > kandidat-1. Tagger POS bisa salah; jangan tinggalkan
    arti sah hanya karena satu tebakan POS bertentangan bila bukti gloss
    mendukung arti (kasus เด็ก: arti 'anak' nyaris diganti 'muda')."""
    # [audit-4.2] homograf ko 살/살다 [tinggal vs daging]: POS verba ->
    # 'tinggal'; diputuskan SEBELUM hierarki bukti memilih arti bank.
    if kode == "ko" and g == "kata kerja" and str(k).startswith("\uc0b4"):
        return "tinggal"
    bank, label, kandidat, pilihan, pos, pos_id = muat(kode)
    arti = bank.get(k, ("", ""))[1]
    arti = "" if arti == "\u2014" else _bersih_kandidat(arti)
    kand = [_bersih_kandidat(c) for c in kandidat.get(k, [])]
    ter = pilihan.get(k)
    g_id = pos_id.get(norm(arti), set()) if arti else set()
    konflik = bool(g and g_id and g not in g_id)
    if arti and (not konflik or ter == arti):
        return arti                              # arti sah menang (gloss setuju / tanpa konflik)
    if ter and ter != arti:
        return ter                               # bukti gloss menunjuk sense lain
    if g and kand:                               # kandidat POS-cocok -> paling lancar
        cocok = [c for c in kand if g in pos_id.get(norm(c), set())]
        if cocok:
            return _wsd(kode, k, cocok) or _rank_kand(cocok, _KONTEKS[-1] if _KONTEKS else "")
    if kand:
        return pilihan.get(k) or _wsd(kode, k, kand) or _rank_kand(kand, _KONTEKS[-1] if _KONTEKS else "")
    return arti or None


SETARA = {
    # Lematisasi eksplisit: bentuk ber-imbuhan -> kata dasar [lookup bank].
    # ms: gap lematisasi kasus bench 2026-12-16 ['dikatakannya' dst tak punya
    # entri padahal akarnya ada]. Pasangan tambahan utk bahasa lain = di sini.
    "ms": {"katakan": "kata", "dikatakannya": "kata", "terhincut": "hincut",
           "kepadanya": "kepada"},
}


def _setara(kode, k):
    """Kandidat bentuk dasar dari tabel SETARA [hanya bahasa yang punya pasangan]."""
    return [SETARA[kode][n] for n in (k.lower(), k) if n in SETARA.get(kode, {})]


def _akar_imbuhan(kode, k):
    """Kandidat akar kata dari imbuhan Melayu/Tagalog (meN-/peN-/ber-/ter-/di-/
    ke-/-kan/-i/-an; mag-/nag-/ma-/na-/-in). Morfologi terbukti utk ko & ru —
    token berimbuhan tak cocok kamus kecuali dikupas ke kata dasar.
    Semua prefiks yang cocok dicoba (me+mem+men...), lalu kombinasi sufiks —
    'memakan' -> me+makan ✓, 'menuliskan' -> men+ulis+tulis ✓."""
    if len(k) < 4:
        return []
    prefs = (("memper", "diper", "seper", "peny", "meny", "peng", "meng",
              "pem", "mem", "pen", "men", "per", "ber", "ter", "di", "ke", "se", "me", "pe")
             if kode == "ms" else
             ("ipinaka", "pinaka", "nakipag", "makipag", "ipinag", "ipag", "ika",
              "nag", "mag", "nak", "mak", "na", "ma", "pa", "i"))
    sufs = ("nya", "lah", "kah", "pun", "kan", "an", "i") if kode == "ms" else ("hin", "an", "in", "ng", "na")
    dasar = [k]
    for pref in prefs:                       # SEMUA prefiks yang cocok, tanpa break
        if k.startswith(pref) and len(k) - len(pref) >= 3:
            sisa = k[len(pref):]
            dasar.append(sisa)
            if pref in ("mem", "men", "pem", "pen", "meny", "peny", "meng", "peng"):
                for ch in "tdsjkgpb":        # konsonan awal yang terserap nasal
                    dasar.append(ch + sisa)
    for d in list(dasar):                    # kombinasi + sufiks
        for suf in sufs:
            if d.endswith(suf) and len(d) - len(suf) >= 3:
                dasar.append(d[:-len(suf)])
                break
    # akar terpanjang dulu: 'memakan' -> 'makan' (5) menang atas 'akan' (4)
    return sorted((d for d in dict.fromkeys(dasar) if d != k and len(d) >= 2),
                  key=lambda d: -len(d))



def _rapikan_tumpang_tindih(kata, titik=None):
    """[audit-4.3] buang unit tumpang-tindih dgn frasa: ekor frasa == unit
    kata tunggal [kolong meja + meja -> kolong meja], juga saat terpisah
    sampai 2 posisi. Posisi titik dipetakan ulang [kandidat alternatif jangan
    salah indeks -> IndexError di _nbest]."""
    tanda = [False] * len(kata)
    for idx, (g, w) in enumerate(kata):
        w = (w or "").strip()
        kata[idx] = (g, w)
        if not w:
            tanda[idx] = True
    ekor = {}
    for idx, (g, w) in enumerate(kata):
        b = w.split()
        if len(b) >= 2:
            ekor.setdefault(b[-1], []).append(idx)
    for idx, (g, w) in enumerate(kata):
        b = w.split()
        if len(b) == 1 and any(j2 != idx for j2 in ekor.get(b[0], ())):
            tanda[idx] = True
    for idx in range(1, len(kata)):
        if tanda[idx] or tanda[idx - 1]:
            continue
        b, pb = kata[idx][1].split(), kata[idx - 1][1].split()
        if len(pb) >= 2 and b == pb[-1:]:
            tanda[idx] = True
        elif len(b) >= 2 and len(pb) == 1 and b[-1] == pb[0]:
            tanda[idx - 1] = True
    out, peta = [], {}
    for idx, (g, w) in enumerate(kata):
        if tanda[idx]:
            continue
        peta[idx] = len(out)
        out.append((g, w))
    if titik is not None:
        titik[:] = [(peta[pos], o) for pos, o in titik if pos in peta]
    return out


def _demo_swap(kata):
    """Tukar demonstratif ke posisi pasca-nomina ['ini buku' -> 'buku ini']."""
    DEMO = {"ini", "itu", "tersebut", "ni"}   # + 'ni' lisan ['ni buku' -> 'buku ini']
    kata = [list(x) for x in kata]
    for _i in range(len(kata)):
        if norm(kata[_i][1]) not in DEMO:
            continue
        NON_FUNGSI = ("kata benda", "lain", "kata sifat", "kata kerja",
                      "kata keterangan", "kata bilangan")
        if _i > 0 and kata[_i - 1][0] in NON_FUNGSI:
            kata[_i][0] = "lain"          # penempel NP ['buku ini']
            continue
        if _i + 1 < len(kata) and kata[_i + 1][0] in NON_FUNGSI:
            kata[_i], kata[_i + 1] = kata[_i + 1], kata[_i]
            kata[_i][0] = "lain"          # hasil tukar -> penempel NP
    return kata


# ==== CHUNK REORDER ja/ko/my -> id [blueprint operator 2026-12-16] ========
# TAHAP A: segmentasi chunk per partikel [tabel partikel -> preposisi id] ·
# TAHAP B: dalam chunk — partikel akhir jadi preposisi depan; kepunyaan
# no/의/ရဲ့ & penjelas depan nomina dibalik ke D-M ['teman punya buku' ->
# 'buku teman'] · TAHAP C: antar-chunk — susun id baku K-Waktu + S-P-O-K per
# klausa [kata sambung から/けど/時 dll -> klausa diproses mandiri]; khusus
# my: apitan negasi မ...ဘူး -> 'tidak'+verba; penanda akhir တယ်/မယ်/ပြီ ->
# aspek [akan/sudah] — kaidah akhiran sama dgn _rapikan_my di bawah.
# HANYA sumber ja/ko/my [11 bahasa lain identik — tak tersentuh].
_PARTIKEL_CHUNK = {
    "ja": {"は": "S", "が": "S", "を": "O", "へ": "ke", "に": "ke",
           "で": "di", "から": "dari", "と": "dengan", "の": "M",
           "まで": "sampai", "より": "dari"},
    "ko": {"은": "S", "는": "S", "이": "S", "가": "S", "를": "O", "을": "O",
           "에": "ke", "에서": "di", "로": "dengan", "으로": "dengan",
           "와": "dengan", "과": "dengan", "의": "M"},
    "my": {"သည်": "S", "က": "S", "ကို": "O", "သို့": "ke", "မှာ": "di",
           "တွင်": "di", "မှ": "dari", "ဖြင့်": "dengan", "နဲ့": "dengan",
           "ရဲ့": "M", "၏": "M"},
}
_PARTIKEL_TEMPEL = {"ja": ("の",), "ko": ("의",), "my": ("ရဲ့", "၏")}
_KONJ_CHUNK = {
    "ja": {"けど", "けれど", "けれども", "しかし", "そして", "それで",
           "だから", "時", "とき"},
    "ko": {"하지만", "그런데", "그래서", "그리고", "때", "지만"},
    "my": {"ဒါကြောင့်", "ဒါပေမယ့်", "ပြီးတော့", "တဲ့အခါ", "ရင်"},
}
_KONJ_KATA = {"時": "ketika", "とき": "ketika", "때": "ketika",
              "けど": "tetapi", "けれど": "tetapi", "けれども": "tetapi",
              "しかし": "tetapi", "하지만": "tetapi", "그런데": "tetapi",
              "但是": "tetapi", "그래서": "jadi", "それで": "jadi",
              "그리고": "dan", "そして": "dan", "だから": "jadi",
              "ဒါပေမယ့်": "tetapi", "ဒါကြောင့်": "jadi", "ပြီးတော့": "lalu"}
_WAKTU_ID = re.compile(r"(kemarin|besok|tadi|nanti|sekarang|lusa|kelak|"
                       r"hari ini|pagi|siang|sore|malam)")
_WAKTU_SRC = {"어제", "오늘", "내일", "모레", "昨日", "今日", "明日", "今",
              "さっき", "朝", "昼", "夜", "今朝", "今夜", "昨天", "今天",
              "明天", "မနေ့က", "မနက်ဖြန်", "ဒီနေ့", "အခု", "မကြာခင်"}
_ASPEK_MY = (("မယ်", "akan"), ("ပြီ", "sudah"), ("တယ်", ""))
_AKHIRAN_MY = {"တ", "ယ", "ယ်", "မယ်", "တယ်", "ပြီ", "ဘူး", "ခဲ့", "တဲ့",
               "ပါ", "သည်", "ကြ", "ဦး", "တာ", "လို့", "ထား", "နေ"}
_CORE_MY = ("ဘူး", "တယ်", "မယ်", "ပြီ", "ရဲ့", "၏", "ခဲ့", "တဲ့", "ပါ", "သည်")


def _artiku(kode, w):
    """Arti terkurasi/bank utk kata sumber UTUH [jalur run-lookup my/chunk]."""
    w = (w or "").strip()
    if not w:
        return ""
    kb = KATA_BAKU.get(kode, {}).get(w)
    if not kb:                                  # cadangan: normalisasi NFC
        wn = unicodedata.normalize("NFC", w)
        kb = next((v for k2, v in KATA_BAKU.get(kode, {}).items()
                   if unicodedata.normalize("NFC", k2) == wn), None)
    if kb and not kb.startswith("("):
        return kb
    bank, _l, _k, _p, _po, _pi = muat(kode)
    ar = bank.get(_kunci(kode, w), ("", ""))[1] if bank else ""
    if ar and ar != "\u2014":
        return _bersih_kandidat(ar) or ar
    return ""


# [SOV ja 2026-12-19] nomina waktu Jepang tak ber-partikel [明日図書館で...]
# harus jadi K-Waktu di DEPAN [8 pola S-P-O-Pel-K], bukan objek/O-Pel.
_WAKTU_JA = {"今日", "昨日", "明日", "今", "毎朝", "毎日", "毎晩", "朝", "昼",
             "昼間", "夜", "夕方", "夕暮れ", "今朝", "今夜", "先週", "来週",
             "先日", "午後", "午前", "時", "ときに", "最後", "まず"}


def _chunk_reorder(slots, target, toks=None, gols=None, imperatif=False):
    # [audit-4.2] unit multi-kata [frasa belajar/FRASA] utuh: ganti sementara
    # dgn token penanda satu kata supaya _chunk_reorder_asli tak memotongnya
    # jadi kata pertama; nilai asli dipulihkan sesudah reorder.
    simpan = {}
    slots2 = []
    for x in slots:
        x = list(x)
        w = str(x[1])
        if len(w.split()) > 1:
            kk = "qfrasaunitq%d" % len(simpan)
            simpan[kk] = x[1]
            x[1] = kk
        slots2.append(x)
    out = _chunk_reorder_asli(slots2, target, toks, gols, imperatif=imperatif)
    out2 = []
    for y in out:
        y = list(y)
        y[1] = simpan.get(str(y[1]), y[1])
        out2.append(y)
    return out2


def _chunk_reorder_asli(slots, target, toks=None, gols=None, imperatif=False):
    """RULE-BASED CHUNK REORDERING utk sumber ja/ko/my -> slot id baku.
    slots = catatan [gol, kata, i_tok_awal, i_tok_akhir] (jejak tokenisasi);
    target = kode bahasa chunk (ja/ko/my). Keluaran = [gol, kata] siap
    assembly _reorder [K-Waktu di depan + S-P-O-K + klausa mandiri]."""
    if target not in _PARTIKEL_CHUNK or not slots:
        return [list(x[:2]) for x in slots]
    toks = list(toks or [])
    gols = list(gols or [])
    T = _PARTIKEL_CHUNK[target]
    tem = _PARTIKEL_TEMPEL[target]
    konj_set = _KONJ_CHUNK[target]
    n_tok = len(toks)
    # ---- TAHAP A: anotasi token: isi | (partikel jenis) | konj | afix -----
    anot = ["isi"] * n_tok
    for i in range(n_tok):
        t = (toks[i] or "").strip()
        g_tok = gols[i] if i < len(gols) else None
        g_prev = gols[i - 1] if 0 < i <= len(gols) else None
        prev_verba = g_prev in ("kata kerja", "kata sifat")
        jenis = T.get(t)
        if t == "が" and prev_verba:
            anot[i] = ("konj", _KONJ_KATA["けど"])   # が klausa vs が subjek
        elif jenis and not (prev_verba and jenis in ("S", "M")):
            anot[i] = ("partikel", jenis)            # partikel kasus utuh
        elif not prev_verba and any(t.endswith(x) and t != x for x in tem):
            anot[i] = ("isi_m", t)                   # kepunyaan menempel [친구의]
        elif t in konj_set:
            anot[i] = ("konj", _KONJ_KATA.get(t, t))
        elif prev_verba and jenis in ("S", "M"):
            anot[i] = "afix"                         # 늂/の adnominal pasca-verba
        elif target == "my" and (g_tok == "partikel" or t in _AKHIRAN_MY):
            anot[i] = "afix"      # akhiran my [ခဲ့/တ/ယ်/မယ်] nempel ke verba
        else:
            anot[i] = "isi"
    # petakan slot -> rentang token sumber
    slot_tok = {}
    for j, x in enumerate(slots):
        i0 = x[2] if len(x) >= 4 else -1
        if i0 >= 0:
            slot_tok.setdefault(i0, []).append(j)   # token AWAL saja
    # ---- susun chunk: isi+afix ditutup partikel/konj/akhir ---------------
    chunks = []
    kini = {"isi": [], "peran": None, "prep": "", "poss": False, "konj": None,
            "tok": []}

    def _tutup():
        nonlocal kini
        if kini["isi"] or kini["peran"] or kini["konj"] or kini["tok"]:
            chunks.append(kini)
        kini = {"isi": [], "peran": None, "prep": "", "poss": False,
                "konj": None, "tok": []}

    g_sebelum = None
    for i in range(n_tok):
        a = anot[i]
        js = slot_tok.get(i, [])
        g_tok = gols[i] if i < len(gols) else None
        if isinstance(a, tuple) and a[0] == "partikel":
            kini["tok"].append(i)
            if a[1] == "M":                      # kepunyaan: balik ke D-M
                if kini["isi"]:
                    kini["poss"] = True
                    _tutup()
                elif chunks:
                    chunks[-1]["poss"] = True
            else:
                kini["peran"] = a[1]
                kini["prep"] = a[1] if a[1] not in ("S", "O") else ""
                _tutup()                         # slot partikel ikut tergantikan
        elif isinstance(a, tuple) and a[0] == "konj":
            _tutup()
            chunks.append({"isi": js, "peran": None, "prep": "",
                           "poss": False, "konj": a[1], "tok": [i]})
        else:
            if (kini["isi"] and a != "afix" and
                    (g_tok in ("kata kerja", "kata ganti") or
                     g_sebelum in ("kata kerja", "kata ganti"))):
                _tutup()        # batas alami: predikat / pronomina berdiri sendiri
            kini["isi"] += js
            kini["tok"].append(i)
            if a != "afix":
                g_sebelum = g_tok or g_sebelum
            if isinstance(a, tuple) and a[0] == "isi_m":
                kini["poss"] = True              # kepunyaan menempel [친구의]
                _tutup()
    _tutup()
    # ---- TAHAP B: isi per chunk [run-lookup my · kurasi · balik D-M] -----
    for c in chunks:
        if c["konj"] is not None:
            c["hasil"] = [("kata sambung", c["konj"])]
            continue
        sumber = "".join(toks[i] for i in c["tok"]
                         if not (isinstance(anot[i], tuple)
                                 and anot[i][0] == "partikel")).strip()
        hasil = []
        batas = max(c["tok"]) + 1 if c["tok"] else -1
        silang = any(len(slots[j]) >= 4 and slots[j][3] > batas
                     for j in c["isi"])
        punya_isi_tok = any(gols[i] in ("kata kerja", "kata benda", "kata ganti",
                                        "kata sifat", "kata keterangan")
                            for i in c["tok"] if i < len(gols))
        # run-lookup: my selalu; non-my hanya chunk TANPA slot [frasa belajar
        # lintas-partikel menelan slotnya] atau slot lintas-partikel ber-kata
        # majemuk ['berangkat menuju ke sekolah'] — akhiran [ます/는다] jangan
        perlu = target == "my" or (punya_isi_tok and (
            not c["isi"] or (silang and any(" " in (slots[j][1] or "")
                                            for j in c["isi"]))))
        if perlu and sumber:
            # run utuh: satukan pecahan segmenter + deteksi မ...ဘူး / တယ်·မယ်·ပြီ
            neg = sumber.startswith("မ") and "ဘူး" in sumber
            aspek = ""
            for m, kata_a in _ASPEK_MY:
                if sumber.endswith(m):
                    aspek = kata_a
                    break
            if sumber.endswith("ဘူး") and not aspek:
                aspek = ""
            calon, s = [], sumber
            if neg:
                s2 = s[1:]
                if s2:
                    calon.append(s2)
                    s = s2
            for _ in range(4):
                s2 = s
                for m in _CORE_MY:
                    if s2.endswith(m) and len(s2) > len(m) + 1:
                        s2 = s2[:-len(m)]
                        break
                if s2 == s:
                    break
                calon.append(s2)
                s = s2
            arti = ""
            for w in [sumber] + calon:
                arti = _artiku(target, w)
                if arti:
                    break
            if arti:
                _g_isi = ([gols[i] for i in c["tok"] if i < len(gols)]
                          + [slots[j][0] for j in c["isi"]])
                gol = ("kata kerja" if (neg or aspek or "kata kerja" in _g_isi)
                       else "kata ganti" if "kata ganti" in _g_isi
                       else "kata sifat" if "kata sifat" in _g_isi
                       else "kata benda")
                if neg:
                    hasil.append(("negasi", "tidak"))
                if aspek:
                    hasil.append(("kata bantu", aspek))
                hasil.append((gol, arti))
        if not hasil:
            for j in c["isi"]:
                g, w = slots[j][0], slots[j][1]
                i0 = slots[j][2] if len(slots[j]) >= 4 else -1
                src = (toks[i0].strip() if 0 <= i0 < n_tok else "")
                kb = KATA_BAKU.get(target, {}).get(src)   # kurasi menang
                hasil.append((g, kb if kb and not kb.startswith("(") else w))
        if any(h[0] == "kata bantu" for h in hasil):
            # [BUG4] auxiliar [sudah/ingin/akan] DI DEPAN verba Indonesia
            hasil = ([h for h in hasil if h[0] == "kata bantu"] +
                     [h for h in hasil if h[0] != "kata bantu"])
        c["hasil"] = hasil
    # TAHAP B: gabung chunk kepunyaan ke chunk berikutnya lalu balik D-M
    # ['teman punya buku' -> 'buku teman']
    gabung = set()
    for n in range(len(chunks) - 1):
        if (chunks[n]["poss"] and n not in gabung
                and chunks[n]["konj"] is None and chunks[n + 1]["konj"] is None):
            chunks[n + 1]["hasil"] = chunks[n]["hasil"] + chunks[n + 1]["hasil"]
            chunks[n + 1]["balik"] = True
            gabung.add(n)
    for n, c in enumerate(chunks):
        if n in gabung:
            continue
        if c.get("balik") or any(h[0] in ("kata sifat", "kata ganti")
                                 for h in c["hasil"][:-1]):
            c["hasil"] = c["hasil"][::-1]
    # ---- TAHAP C: peran antar-chunk per klausa --------------------------
    segmen, cur = [], []
    for _n, c in enumerate(chunks):
        if _n in gabung:
            continue                            # sudah digabung ke pemilik D-M
        if c["konj"] is not None:
            segmen.append(cur)
            segmen.append([c])
            cur = []
        else:
            cur.append(c)
    segmen.append(cur)

    def _olah(seg):
        idx_p = next((n for n, c in enumerate(seg)
                      if any(h[0] in ("kata kerja", "kata bantu")
                             for h in c["hasil"])), None)
        ada_O = False
        ada_S = False
        for n, c in enumerate(seg):
            if not c["hasil"]:
                c["role"] = "K"                 # kosong: tak berperan
                continue
            peran = c["peran"]
            if any(h[0] in ("kata kerja", "kata bantu") for h in c["hasil"]) \
                    and peran not in ("S", "O"):
                c["role"] = "P"
            elif peran == "S":
                c["role"] = "S" if not ada_S else "Pel"
                ada_S = True
            elif peran == "O":
                c["role"] = "O" if not ada_O else "Pel"
                ada_O = True
            elif peran in ("ke", "di", "dari", "dengan", "sampai"):
                waktu = (any(_WAKTU_ID.search((h[1] or "").lower())
                             for h in c["hasil"]) or
                         any((toks[i] or "").strip() in (_WAKTU_SRC | _WAKTU_JA)
                             for i in c["tok"]))
                c["role"] = "Kw" if waktu else "K"
            elif (any(_WAKTU_ID.search((h[1] or "").lower())
                      for h in c["hasil"]) or
                  any((toks[i] or "").strip() in (_WAKTU_SRC | _WAKTU_JA)
                      for i in c["tok"])):
                c["role"] = "Kw"
            elif all(h[0] == "kata ganti" for h in c["hasil"]) and c["hasil"]:
                c["role"] = "S" if not ada_S else "Pel"
                ada_S = True
            elif idx_p is not None and n > idx_p:
                c["role"] = "K"
            else:
                c["role"] = "O" if not ada_O else "Pel"
                ada_O = True
        urut = {"Kw": [], "S": [], "P": [], "O": [], "Pel": [], "K": []}
        for c in seg:
            urut.setdefault(c["role"], []).append(c)
        out = []
        for nama in ("Kw", "S", "P", "O", "Pel", "K"):
            for c in urut.get(nama, []):
                if c["prep"]:
                    out.append(("kata depan baku", c["prep"]))
                for h in c["hasil"]:
                    out.append(["keterangan waktu", h[1]]
                               if nama == "Kw" else list(h))
        return out

    keluar = []
    for seg in segmen:
        if not seg:
            continue
        if len(seg) == 1 and seg[0]["konj"] is not None:
            keluar += [list(h) for h in seg[0]["hasil"]]
        else:
            keluar += _olah(seg)
    ada_subjek = any(c.get("role") == "S" for seg in segmen for c in seg)
    # subjek implisit ja/ko/my -> 'saya' utk kalimat baku berpredikat
    # [pro-drop ja 2026-12-19] JEPANG itu pro-drop: JANGAN sisip 'saya' bila
    # tak ada 私/僕/俺 eksplisit — subjek Jepang sering tak ada; biarkan
    # kosong [id juga pro-drop] atau pronomina eksplisit sudah tampil sendiri
    # sbg 'kata ganti' [彼/彼女/あなた -> dia/kamu dari konteks partikel].
    if (any(h[0] in ("kata kerja", "kata bantu") for h in keluar)
            and not ada_subjek and not imperatif   # [audit-3.4] perintah/seru
            and target != "ja"                     # [pro-drop ja] tanpa 'saya' paksa
            and not any(h[0] == "kata ganti" for h in keluar)):
        pos = next((n for n, h in enumerate(keluar)
                    if h[0] in ("kata kerja", "kata bantu")), None)
        if pos is not None:
            keluar.insert(pos, ["kata ganti", "saya"])
    for _n, _h in enumerate(keluar):            # id baku: 'saya', bukan 'aku'
        if _h[0] == "kata ganti" and (_h[1] or "").lower() in ("aku", "aku besar"):
            keluar[_n] = ["kata ganti", "saya"]
    return keluar


def _urut_aux(hsl):
    """[BUG4] rapikan token negasi/auxiliar jalur chunk ja/ko/my: label negasi
    dinormalkan, ditempatkan TEPAT sebelum predikat, auxiliar sesudah negasi
    dibuang ['tidak sudah makan' -> 'tidak makan'], duplikat dibuang."""
    negasi = {"tidak", "bukan", "belum", "jangan"}
    out = []
    for h in hsl:
        g, w = h[0], (h[1] or "").lower()
        if w in negasi:
            g = "negasi"
        if out and out[-1][0] == g and (out[-1][1] or "").lower() == w:
            continue
        out.append([g, h[1]])
    bersih = []
    for h in out:
        if h[0] == "kata bantu":
            run = []
            for x in reversed(bersih):
                if x[0] in ("kata kerja", "kata bantu", "negasi"):
                    run.append(x)
                else:
                    break
            if any(x[0] == "negasi" for x in run):
                continue              # negasi sudah menandai: aux dibuang
        bersih.append(h)
    out, i = bersih, 0
    while i < len(out):
        if out[i][0] in ("negasi", "kata bantu"):
            k = i
            while k > 0 and out[k - 1][0] in ("kata kerja", "kata bantu", "negasi"):
                k -= 1
            if k < i and any(x[0] == "kata kerja" for x in out[k:i]):
                out.insert(k, out.pop(i))   # geser ke depan rentetan verba
                i = k
        i += 1
    return out


def _reorder(kode, kata, target="id", apakah_tanya=False):
    """RAKIT ke pola baku Indonesia — HUKUM OUTPUT/INPUT (lihat
    02-kalimat/pola-kalimat-dunia.md): 8 pola S-P-O-Pel-K.
      S-P · S-P-O · S-P-Pel · S-P-K · S-P-O-Pel · S-P-O-K · S-P-Pel-K · S-P-O-Pel-K
    Pel = pelengkap (tak bisa jadi subjek pasif) · K = keterangan (SELALU akhir).
    Frasa nomina utuh tak terpecah ('kalung emas' tetap bersama).
    Sumber S-O-V (ja/ko) dirakit ulang; aturan tata bahasa di atas
    statistik korpus."""
    # BARRIER KLAUSA [chunk reorder ja/ko]: 'kata sambung' memisah
    # klausa — tiap klausa dirakit mandiri, penanda sambung di antaranya.
    if kode in ("ja", "ko") and any(x[0] == "kata sambung" for x in kata):
        segmen, tanda, cur = [], [], []
        for x in kata:
            if x[0] == "kata sambung":
                segmen.append(cur)
                tanda.append([list(x)])
                cur = []
            else:
                cur.append(list(x))
        segmen.append(cur)
        keluar = []
        for _n, _s in enumerate(segmen):
            if _s:
                keluar += _reorder(kode, _s, target, apakah_tanya=False)
            if _n < len(tanda):
                keluar += tanda[_n]
        return keluar
    # DEMONSTRATIF PASCA-NOMINA: 'buku ini', bukan 'ini buku' [penunjuk
    # Indonesia mengikuti nomina; Inggris/Jepang 'this book'/'この本' ->
    # 'buku ini'] — tukar dgn nomina di sebelahnya bila salah urutan.
    kata = [list(x) for x in kata]
    DEMO = {"ini", "itu", "tersebut", "ni"}   # + 'ni' lisan ['ni buku' -> 'buku ini']
    # [hukum target 2026-12-19] penunjuk MILIK TARGET [02-kalimat
    # pola-kalimat-dunia.md M-D]: id/en = PASCA-nomina ['buku ini'];
    # ru/ja/ko/zh = PRA-nomina ['Эта книга'/'この本'/'这本书'].
    DEMO_DEPAN = {"ja", "ko", "zh", "ru"}
    for _i in range(len(kata)):
        if norm(kata[_i][1]) not in DEMO:
            continue
        if target in DEMO_DEPAN:
            if _i > 0 and kata[_i - 1][0] in ("kata benda", "lain", "kata sifat"):
                kata[_i], kata[_i - 1] = kata[_i - 1], kata[_i]   # 'buku ini' -> 'ini buku'
                _j = _i - 1
            else:
                _j = _i
            if _j + 1 < len(kata) and kata[_j + 1][0] in ("kata benda", "lain", "kata sifat"):
                kata[_j] = ["lain", kata[_j][1]]   # penunjuk menyatu dgn nomina [M-D]
            continue
        if _i > 0 and kata[_i - 1][0] in ("kata benda", "lain", "kata sifat"):
            continue                      # sudah pasca-nomina [buku ini] ✓
        if _i + 1 < len(kata) and kata[_i + 1][0] in ("kata benda", "lain"):
            kata[_i], kata[_i + 1] = kata[_i + 1], kata[_i]   # 'ini buku' -> 'buku ini'

    tanya = {"di mana", "apa", "kapan", "siapa", "mengapa", "bagaimana",
             "kenapa", "berapa", "where", "what", "when", "who", "why", "how"}
    # 1) kelompokkan token jadi frasa berperan (NP = nomina + penjelasnya)
    frasa = []
    i = 0
    while i < len(kata):
        g, w = kata[i]
        if g in ("kata depan", "kata depan baku"):   # K: preposisi + keterangannya
            if (g == "kata depan" and kode in POSTPOSISI and frasa
                    and frasa[-1][0] == "NP"):
                # postposisi (ja で/に, ko 에서): keterangannya DI DEPAN partikel
                # 'tokyo di' -> blok [di, tokyo] (preposisi dahulu utk target id)
                frasa.append(("K", [kata[i]] + frasa.pop()[1]))
                i += 1
                continue
            blok = [kata[i]]
            i += 1
            while i < len(kata) and kata[i][0] in ("kata benda", "kata sifat", "lain", "lainnya", "kata bantu hitung", "kata keterangan"):
                blok.append(kata[i])
                i += 1
            frasa.append(("K", blok))
        elif g == "keterangan waktu":        # K-Waktu chunk reorder [depan]
            frasa.append(("Kw", [kata[i]]))
            i += 1
        elif g == "negasi":
            frasa.append(("N", [kata[i]]))
            i += 1
        elif g == "kata keterangan":
            if i + 1 < len(kata) and kata[i + 1][0] == "kata sifat":
                frasa.append(("NP", [kata[i], kata[i + 1]]))   # 'sangat indah' utuh
                i += 2
                continue
            frasa.append(("K", [kata[i]]))
            i += 1
        elif g in ("kata kerja", "kata bantu"):
            frasa.append(("P", [kata[i]]))
            i += 1
        elif g == "kata ganti":
            frasa.append(("NP", [kata[i]]))
            i += 1
        else:
            blok = [kata[i]]                      # NP utuh: benda + sifat penjelas
            i += 1
            while i < len(kata) and kata[i][0] in ("kata sifat", "kata benda", "lain", "lainnya"):
                blok.append(kata[i])
                i += 1
            frasa.append(("NP", blok))
    # 2) tetapkan peran: NP sebelum P pertama = S; sesudah P: ke-1 = O,
    #    ke-2 = Pel, sisanya Pel (urutan kemunculan dipertahankan)
    idx_p = next((j for j, (r, _) in enumerate(frasa) if r == "P"), len(frasa))
    n_np = 0
    peran = []
    for j, (r, blok) in enumerate(frasa):
        if r == "NP":
            n_np += 1
            if kode in SOV:
                # S-O-V: NP#1 = subjek; NP#2 = objek; NP#3+ = pelengkap
                r = ("S", "O", "Pel")[min(n_np - 1, 2)]
            elif kode in VSO:
                # P-S-O: NP#1 (sesudah P) = subjek; berikutnya objek/pelengkap
                r = ("S", "O", "Pel")[min(n_np - 1, 2)]
            elif j < idx_p:
                r = "S" if n_np == 1 else "S+"     # subjek majemuk tetap di depan P
            else:
                r = "O" if n_np == 2 else "Pel"
        peran.append((r, blok))
    # 3) rakit menurut HUKUM pola: S+ | P | O | Pel | K
    kelompok = {"S+": [], "S": [], "P": [], "O": [], "Pel": [], "K": [], "N": [], "Kw": []}
    for r, blok in peran:
        kelompok.setdefault(r, []).append(blok)
    # [hukum target 2026-12-19] partikel kasus akhir-nomina target
    # [02-kalimat pola-kalimat-dunia.md §3: ja は/が/を · ko 은/는 이/가 을/를]
    # — hanya utk target ja/ko; target id/en tak tersentuh [X->id tetap].
    PARTIKEL_KASUS = {"ja": {"S": "は", "O": "を"},
                      "ko": {"S": ("은", "는"), "O": ("을", "를")}}
    def _kasus(tgt, peran, w):
        p = PARTIKEL_KASUS.get(tgt, {}).get(peran)
        if not p:
            return ""
        if isinstance(p, tuple):   # ko: allomorf bunyi akhir [은/는 · 을/를]
            ak = (w or "")[-1:]
            vokal = bool(ak) and "가" <= ak <= "힣" and (ord(ak) - 0xAC00) % 28 == 0
            return p[1] if vokal else p[0]
        return p
    keluar = []
    for blok in kelompok.get("Kw", []):   # K-Waktu id baku SELALU di depan
        keluar.extend(blok)
    # rakit menurut POLA BAHASA TARGET (hukum: pola milik target)
    for k in POLA_TARGET.get(target, POLA_TARGET["id"]):
        if k == "S":
            _bs = kelompok["S"] + kelompok["S+"]   # subjek (+majemuk) dulu
            for blok in _bs:
                keluar.extend(blok)
            if _bs and keluar:
                keluar[-1] = [keluar[-1][0], keluar[-1][1] + _kasus(target, "S", keluar[-1][1])]
        elif k == "P":
            for blok in kelompok.get("N", []):   # negasi tepat sebelum predikat
                keluar.extend(blok)
            for blok in kelompok.get(k, []):
                keluar.extend(blok)
        else:
            _bl = kelompok.get(k, [])
            for blok in _bl:
                keluar.extend(blok)
            if k == "O" and _bl and keluar:
                keluar[-1] = [keluar[-1][0], keluar[-1][1] + _kasus(target, "O", keluar[-1][1])]
    kata = keluar
    # 4) fronting kata tanya — Indonesia mendahulukan kata tanya
    # [audit-2B] JANGAN tarik kata tanya dari anak klausa setelah konjungsi
    # bawahan [bahwa/karena/ketika/kalau/jika/yang ...]: 'saya tidak tahu dia
    # di mana' harus tetap, bukan jadi 'di mana saya bahwa dia tidak tahu'.
    _KONJ_BAWAH = {"bahwa", "karena", "ketika", "kalau", "jika", "yang",
                   "walaupun", "meskipun", "supaya", "agar", "setelah",
                   "sebelum", "sementara", "sejak", "daripada"}
    for j, x in enumerate(kata):
        if x[1].lower() in tanya and j > 0:
            if any((y[1] or "").lower() in _KONJ_BAWAH for y in kata[:j]):
                continue                   # kata tanya anak klausa: jangan
            kata.insert(0, kata.pop(j))
            break
    return (_rapikan_th(kata, apakah_tanya=apakah_tanya) if target == "th" else
            (_rapikan_en(kata) if target == "en" else (_rapikan_my(kata) if target == "my" else _rapikan_dunia(kata, target, apakah_tanya))))   # hukum target [en: MPT+to-be · my: K waktu-tempat + akhiran tal/mal]


VERBA_ID = {"minum", "makan", "pergi", "datang", "tidur", "bekerja", "belajar",
            "melihat", "mendengar", "berbicara", "memasak", "membeli", "membaca",
            "menulis", "berlari", "terbang", "bernyanyi", "menari", "mencintai",
            "tahu", "mau", "ingin", "bisa", "harus", "perlu"}
_ID_DATA = None
def _id_data():
    """{normalisasi, sinonim} utk bahasa Indonesia — sumber: 04-tata-bahasa/
    normalisasi-indonesian.json + sinonim-indonesian.json [boleh direvisi penutur]."""
    global _ID_DATA
    if _ID_DATA is not None:
        return _ID_DATA
    h = {"norm": {}, "buang": (), "sin": {}}
    dasar = os.path.join(KAMUS, "04-tata-bahasa")
    try:
        d = json.load(io.open(os.path.join(dasar, "normalisasi-indonesian.json"), encoding="utf-8"))
        for k in ("kata_ganti", "negasi", "kata_umum"):
            h["norm"].update(d.get(k, {}))
        h["buang"] = tuple(d.get("partikel_buang", ()))
    except Exception:
        pass
    try:
        d = json.load(io.open(os.path.join(dasar, "sinonim-indonesian.json"), encoding="utf-8"))
        h["sin"] = d.get("sinonim", {})
    except Exception:
        pass
    try:
        d = json.load(io.open(os.path.join(dasar, "frasa-umum.json"), encoding="utf-8"))
        for src, kunci_t in (("id_en", "id"), ("en_id", "en")):
            for fr, arti in d.get(src, {}).items():
                FRASA.setdefault(kunci_t, {})[tuple(_kunci("id", x) for x in fr.split())] = arti
    except Exception:
        pass
    _ID_DATA = h
    return h


_BALIK = {}
def _muat_balik(target):
    """BANK TERBALIK: {kata Indonesia -> kata target} dari arti bank target
    [didahulukan Frek kecil = lebih lazim] — sumber arah id->target."""
    if target in _BALIK:
        return _BALIK[target]
    bank, _l, _k, _p, _po, _pi = muat(target)
    h = {}
    for k, (rom, arti, frek) in sorted(bank.items(), key=lambda x: x[1][2]):
        if arti and arti != "—":
            for a in re.split(r"[/,]", arti):
                a = norm(a.strip())
                if a and a not in h:
                    h[a] = k
    _BALIK[target] = h
    return h


def _balik_kelas(target):
    """{kata Indonesia -> bentuk target} utk kelas tutup [pronomina dll]."""
    h = {}
    for k, d in PRONOMINA_ID.get(target, {}).items():
        if d not in h:
            h[d] = k
    return h


def _kelas_k_en(w):
    """Klasifikasi keterangan Inggris utk urutan MPT [hukum operator
    2026-12-15: Manner -> Place -> Time]. 0=Cara 1=Tempat 2=Waktu."""
    s = w.lower()
    if re.search(r"\b(yesterday|today|tonight|tomorrow|morning|evening|night|week|month|year|hour|\d+)\b", s):
        return 2
    if re.match(r"^(at|in|on|from|to|into|near|over|under|across)\b", s) or " shop" in s or " park" in s:
        return 1
    return 0


def _rapikan_en(slots):
    """Rakit ulang menurut hukum pola Inggris [operator 2026-12-15]:
    1) K majemuk -> urut MPT [Manner-Cara, Place-Tempat, Time-Waktu]
    2) Verb WAJIB: bila tak ada 'kata kerja', sisip to-be setelah subjek
       [I am · he/she/it is · else are] — 'Saya lapar' -> 'I am hungry'."""
    if not slots:
        return slots
    # 1) MPT: kumpulkan K [gol 'kata keterangan'] dan kelompokkan berurutan
    k_idx = [i for i, s in enumerate(slots) if s[0] == "kata keterangan"]
    if len(k_idx) > 1:
        k_items = sorted(((slots[i][1], _kelas_k_en(slots[i][1])) for i in k_idx),
                         key=lambda x: x[1])
        out, ki = [], 0
        for i, s in enumerate(slots):
            if i in k_idx:
                out.append(("kata keterangan", k_items[ki][0]))
                ki += 1
            else:
                out.append(s)
        slots = out
    # 2) to-be insertion
    if not any(s[0] == "kata kerja" for s in slots):
        subj = slots[0][1].lower() if slots else ""
        be = "is" if subj in ("he", "she", "it", "this", "that") else ("am" if subj == "i" else "are")
        # sisipkan setelah slot pertama [subjek]
        slots = [slots[0], ("kata kerja", be)] + slots[1:]
    return slots



def _rapikan_my(slots):
    """Hukum Burmese [operator 2026-12-15]: K = WAKTU lalu TEMPAT; predikat
    di AKHIR + akhiran wajib: '-tal' [pernyataan] / '-mal' [akan] bila ada
    penanda masa depan ['nanti'/'besok'/'akan' -> နောက်/မနက်ဖြန်/လာမယ့်]."""
    if not slots:
        return slots
    k_idx = [i for i, s in enumerate(slots) if s[0] == "kata keterangan"]
    if len(k_idx) > 1:
        def kelas_k(w):
            return 1 if re.search(r"[က-႟]*(မှာ|သို့|ကို)", w) else 0   # partikel tempat
        kk = sorted((slots[i][1], kelas_k(slots[i][1])) for i in k_idx)
        out, ki = [], 0
        for i, s in enumerate(slots):
            if i in k_idx:
                out.append(("kata keterangan", kk[ki][0]))
                ki += 1
            else:
                out.append(s)
        slots = out
    akhir = "မယ်" if any(re.search(r"(နောက်|မနက်ဖြန်|လာမယ့်)", s[1]) for s in slots) else "တယ်"
    out = []
    for i, s in enumerate(slots):
        if s[0] == "kata kerja" and not re.search(r"(တယ်|မယ်|ဘူး)$", s[1]):
            out.append((s[0], s[1] + akhir))
        else:
            out.append(s)
    return out



def _rapikan_th(slots, apakah_tanya=False):
    """Hukum Thailand [operator 2026-12-15, disederhanakan setelah uji]:
    penanda waktu 'จะ'/'กำลัง' sudah TEPAT berada sebelum verba [urutan
    alami sumber] — biarkan; 'แล้ว' [sudah] dipindah ke AKHIR; partikel
    tanya 'ไหม' di ujung utk pertanyaan ya/tidak."""
    if not slots:
        return slots
    out, lao = [], None
    for s in slots:
        if s[1].strip() == "แล้ว":   # gol-agnostik: แล้ว selalu ke akhir [hukum]
            lao = ("kata keterangan", "แล้ว")
        else:
            out.append(s)
    if lao:
        out.append(lao)
    if apakah_tanya:
        out.append(("partikel tanya", "ไหม"))
    return out



_TANYA_AKHIR = {"ja": "か", "vi": "không", "lo": "ບໍ່", "km": "ទេ",
                "zh": "吗", "tet": "", "tl": "", "ru": "", "ko": "", "id": "", "en": "", "ms": "", "th": "", "my": ""}
_SUDAH_AKHIR = {"tet": "ona", "km": "haey", "lo": "laeo"}
_MD_DEPAN = {"ru", "ja", "ko"}     # hukum M-D: penjelas SEBELUM nomina


def _rapikan_dunia(slots, target, apakah_tanya=False):
    """Matriks aturan lintas bahasa [hukum operator 2026-12-14]:
    partikel tanya di ujung · penanda 'sudah' ke akhir [tet/km/lo] ·
    hukum M-D [ru/ja/ko: sifat sebelum nomina] · negasi filipina ke depan."""
    if not slots:
        return slots
    # M-D: tukar (sifat, nomina) -> (nomina, sifat)? TIDAK — hukum M-D =
    # penjelas SEBELUM nomina, jadi (sifat, nomina) sudah benar utk ru/ja/ko;
    # sumber Indonesia 'rumah besar' = (nomina, sifat) -> TUKAR
    if target in _MD_DEPAN:
        out, i = [], 0
        while i < len(slots):
            if (slots[i][0] in ("kata benda", "lainnya") and i + 1 < len(slots)
                    and slots[i + 1][0] == "kata sifat"):
                out.append(slots[i + 1])
                out.append(slots[i])
                i += 2
            else:
                out.append(slots[i])
                i += 1
        slots = out
    # penanda 'sudah' ke akhir
    akhir = _SUDAH_AKHIR.get(target)
    if target == "tet":
        # hukum tet: penanda 'sudah' = 'ona' di akhir; kata sumber 'sudah'
        # yg tak terpetakan jangan dibiarkan menggantung di tengah
        slots = [(s[0], "ona") if s[1].strip() in ("sudah", "telah", "ona") else s
                 for s in slots]
    if akhir:
        out, tunda = [], None
        for s in slots:
            if s[1].strip() == akhir:
                tunda = (s[0], akhir)
            else:
                out.append(s)
        if tunda:
            out.append(tunda)
        slots = out
    # negasi filipina [hindi] ke depan
    if target == "tl":
        neg = [s for s in slots if s[0] == "negasi"]
        slots = neg + [s for s in slots if s[0] != "negasi"]
    # partikel tanya
    if apakah_tanya and _TANYA_AKHIR.get(target):
        slots = slots + [("partikel tanya", _TANYA_AKHIR[target])]
    return slots


def _dari_id(teks, target):
    """Terjemah Indonesia -> bahasa target [matriks 14x14]: kelas tutup +
    bank terbalik + frasa; peran S/P/O/K dari POS Indonesia lalu dirakit
    menurut POLA_TARGET[target]. Nama tak dikenal TETAP utuh."""
    balik = _muat_balik(target)
    kelas = _balik_kelas(target)
    _d = _id_data()
    toks = [w for w in re.findall(r"[^\W\d_]+", teks, flags=re.UNICODE)]
    toks = [_d["norm"].get(w.lower(), w) for w in toks if w.lower() not in _d["buang"]]
    bank, _l, _k, _p, pos_id, _pi = muat("id")
    kata = []
    pos_demo = []
    for w in toks:
        kw = norm(w)
        if kw in ("ini", "itu", "tersebut"):
            pos_demo.append(len(kata))   # jejak penunjuk sisi Indonesia
        # gol prioritas TETAP [hukum windows-script-authoring #5: next(iter(set))
        # nondeterministik — hash randomization mengacak pilihan gol!]
        _POS = pos_id.get(kw, ())
        gol = (next((x for x in ("kata kerja", "kata sifat", "kata benda",
                                "kata keterangan", "kata ganti", "kata depan",
                                "partikel", "negasi", "kata bilangan",
                                "kata seru", "lainnya") if x in _POS), None))
        if kw in VERBA_ID:
            gol = "kata kerja"
        if kw in kelas:
            kata.append(("kata ganti", kelas[kw]))
        elif kw in VERBA_TUTUP_ID_EN and target == "en":
            kata.append(("kata kerja", VERBA_TUTUP_ID_EN[kw]))
        elif kw in balik:
            kata.append((gol or "kata benda", balik[kw]))
        elif kw in ("tidak", "bukan", "belum", "jangan"):
            kata.append(("negasi", balik.get(kw, kw)))
        else:
            kata.append((gol or "lainnya", w))    # nama = utuh
    # [hukum target 2026-12-19] penunjuk id 'buku ini' -> PRA-nomina utk
    # ru/ja/ko/zh ['Эта книга'/'この本'/'这本书', pola-kalimat-dunia.md M-D];
    # gol 'lain' supaya menyatu dgn nomina dalam satu blok NP.
    if target in ("ja", "ko", "zh", "ru"):
        for _i in sorted(pos_demo, reverse=True):
            if _i > 0 and kata[_i - 1][0] in ("kata benda", "lain", "kata sifat", "lainnya"):
                kata[_i], kata[_i - 1] = kata[_i - 1], ("lain", kata[_i][1])
            elif _i + 1 < len(kata) and kata[_i + 1][0] in ("kata benda", "lain", "kata sifat", "lainnya"):
                kata[_i] = ("lain", kata[_i][1])
    # [hukum target 2026-12-19] negasi target dari tabel NEG ditegakkan jadi
    # gol 'negasi' [frasa 'tidak akan'->'ไม่' bisa tergolong keterangan] supaya
    # ditempatkan TEPAT sebelum predikat target.
    if target in NEG:
        kata = [(("negasi", w) if (w in NEG[target] and g != "negasi") else (g, w))
                for g, w in kata]
    hasil = _reorder("id", kata, target, apakah_tanya=teks.strip().endswith(("?", "？")))
    if target == "en":
        hasil = _rapikan_en(hasil)          # MPT + to-be [hukum 2026-12-15]
    # [hukum target] aksara berkelanjutan [zh/ja/th] disambung TANPA spasi
    keluar = ("".join if target in ("zh", "ja", "th") else " ".join)(
        x[1] for x in hasil if x[1])
    if target == "en":
        keluar = _poles_en(keluar)
    return keluar


# [komposit ja 2026-12-19] kandidat compound 2-gram [流れ星, 見慣れる,
# 抱き寄せて, ...] -> padanan Indonesia utuh. Dipasangkan lewat lookup frasa
# 2-gram di _gabung_bank/_gabung_berpasangan/_gabung_kata + menang sbg
# kurasi KATA_BAKU [arti benar konteks, bukan pecahan kamus per kata].
_KOMPOSIT_JA = {
    "流れ星": "bintang jatuh", "昼間": "siang hari", "昼": "siang",
    "追いかける": "mengejar", "追いかけて": "mengejar", "追いかけ": "mengejar",
    "追う": "mengejar",
    "見慣れる": "terbiasa melihat", "見慣れた": "terbiasa melihat",
    "見慣れて": "terbiasa melihat", "見慣れ": "terbiasa melihat",
    "抱き寄せる": "memeluk erat", "抱き寄せた": "memeluk erat",
    "抱き寄せて": "meraih erat", "抱き寄せ": "meraih erat",
    "駆け抜ける": "berlari menembus", "駆け抜けて": "berlari menembus",
    "駆け抜け": "berlari menembus", "思い出す": "mengingat", "思い出": "mengingat",
    "待ち合わせ": "berjanji", "待ち合わせる": "berjanji",
    "吹かれる": "tersapu", "吹かれ": "tersapu",
    "こぼれる": "jatuh", "こぼれ": "jatuh",
    "握って": "menggenggam", "握る": "menggenggam",
    "降る": "berjatuhan", "降り": "turun",
    "会える": "bertemu", "会えるように": "agar bisa bertemu",
    "何度でも": "berkali-kali", "速さ": "kecepatan",
    "夕食": "makan malam", "毎朝": "setiap pagi",
    "街角": "sudut jalan", "夕暮れ": "senja",
    # [konteks tanya] kata tanya jam/usia -> padanan utuh Indonesia
    "何歳": "berapa umur", "何時": "jam berapa",
}
KATA_BAKU.setdefault("ja", {}).update(_KOMPOSIT_JA)


def _gabung_bank(kode, toks, gols, lemmas):
    """Gabung token berdampingan bila CONCAT-nya ada di bank
    [Kiwi/morfologi memecah '건설하다' -> '건설'+'하다'] — array sejajar
    digabung bersama [gol/lemma = milik token pertama]."""
    if not bank_keys(kode):
        return toks, gols, lemmas
    out_t, out_g, out_l = [], [], []
    i = 0
    while i < len(toks):
        cocok = 1
        for n in (3, 2):                      # greedy: gabungan terpanjang dulu
            if i + n <= len(toks):
                gab = "".join(toks[i:i + n])
                if _kunci(kode, gab) in bank_keys(kode) or                           (kode == "ja" and gab in _KOMPOSIT_JA):
                    cocok = n
                    break
        if cocok > 1:
            out_t.append("".join(toks[i:i + cocok]))
            out_g.append(gols[i] if i < len(gols) else None)
            out_l.append(lemmas[i] if i < len(lemmas) else None)
            i += cocok
            continue
        out_t.append(toks[i])
        out_g.append(gols[i] if i < len(gols) else None)
        out_l.append(lemmas[i] if i < len(lemmas) else None)
        i += 1
    return out_t, out_g, out_l


_BANKKEYS = {}


def bank_keys(kode):
    """Set kunci bank utk uji gabungan [cache]."""
    if kode not in _BANKKEYS:
        b, _a, _c, _d, _e, _f = muat(kode)
        _BANKKEYS[kode] = set(b.keys()) if b else set()
    return _BANKKEYS[kode]


def _gabung_berpasangan(kode, toks, gols, lemmas, kana2):
    """Gabung token melebih-pecah SEJAJAR dgn gol/lemma/kana (menjaga indeks):
    fugashi memecah 図書館 -> 図書|館; gabungannya ada di kamus."""
    bank, _l, kand, pil, _p, _pi = muat(kode)
    kenal = lambda k: k in bank or k in kand or k in pil   # O(1), tanpa set-union [MemoryError fix 2026-12-15]
    T, G, L, K = [], [], [], []
    i = 0
    while i < len(toks):
        gab = None
        for Lg in (3, 2):
            if i + Lg <= len(toks):
                j = "".join(toks[i:i + Lg])
                if kenal(_kunci(kode, j)) or (kode == "ja" and j in _KOMPOSIT_JA):
                    gab = (Lg, j)
                    break
        if gab:
            Lg, j = gab
            T.append(j)
            G.append(gols[i] if i < len(gols) else None)
            L.append(lemmas[i] if i < len(lemmas) else None)
            K.append("".join(x for x in kana2[i:i + Lg] if x) or None)
            i += Lg
        else:
            T.append(toks[i])
            G.append(gols[i] if i < len(gols) else None)
            L.append(lemmas[i] if i < len(lemmas) else None)
            K.append(kana2[i] if i < len(kana2) else None)
            i += 1
    return T, G, L, K


def _gabung_kata(kode, toks):
    """Gabungkan token yang melebih-pecah bila gabungannya = kata kamus
    [fugashi memecah 図書館 -> 図書|館 padahal kamus punya 図書館]."""
    bank, _l, kand, pil, _p, _pi = muat(kode)
    kenal = lambda k: k in bank or k in kand or k in pil   # O(1), tanpa set-union [MemoryError fix 2026-12-15]
    out = []
    i = 0
    while i < len(toks):
        g = False
        for L in (3, 2):
            if i + L <= len(toks):
                gab = "".join(toks[i:i + L])
                if kenal(_kunci(kode, gab)) or (kode == "ja" and gab in _KOMPOSIT_JA):
                    out.append(gab)
                    i += L
                    g = True
                    break
        if not g:
            out.append(toks[i])
            i += 1
    return out


def _normalisasi_en(toks):
    """Input bahasa Inggris: bentuk kolokial -> baku + buang kelas tutup yang
    TIDAK ada padanannya di Indonesia [artikel a/an/the · kopula am/is/are —
    Indonesia zero-kopula] · 'to' infinitif setelah modal dibuang ·
    dummy 'it is dangerous' -> 'it' dibuang BERSAMA kopula [zero-subjek]."""
    hasil0 = []
    i0 = 0
    while i0 < len(toks):
        if toks[i0].lower() in ("it",) and i0 + 1 < len(toks) and                 toks[i0 + 1].lower() in ("is", "are", "was", "were", "'s"):
            i0 += 1              # buang dummy 'it'; kopula dibuang aturan biasa
            continue
        hasil0.append(toks[i0])
        i0 += 1
    toks = hasil0
    GABUNG = {"wanna": ["want", "to"], "gonna": ["going", "to"], "gotta": ["got", "to"],
              "lemme": ["let", "me"], "gimme": ["give", "me"], "kinda": ["kind", "of"],
              # negasi berkontraksi -> 'not' [nanti -> 'tidak']
              "dont": ["not"], "don't": ["not"], "doesnt": ["not"], "doesn't": ["not"],
              "didnt": ["not"], "didn't": ["not"], "cant": ["not", "can"], "can't": ["not", "can"],
              "wont": ["not", "will"], "won't": ["not", "will"],
              "isnt": ["not"], "isn't": ["not"], "arent": ["not"], "aren't": ["not"],
              "wasnt": ["not"], "werent": ["not"], "shouldnt": ["not", "should"],
              "wouldnt": ["not", "would"], "couldnt": ["not", "could"],
              "havent": ["not", "have"], "hasnt": ["not", "has"], "neednt": ["not", "need"]}
    BUANG = {"a", "an", "the", "am", "is", "are", "was", "were"}
    MODAL = {"want", "going", "need", "like", "try", "got", "let", "can", "will"}
    MILIK = {"my", "your", "his", "her", "our", "their"}   # posesif: 'my X' -> 'X my'
    out = []
    for w in toks:                             # lapis 1: ekspansi kolokial
        out.extend(GABUNG.get(w.lower(), [w]))
    saring = []                                # lapis 2: buang kelas tutup tak berpadan
    for w in out:
        lw = w.lower()
        if lw in BUANG:
            continue
        if lw == "to" and saring and saring[-1].lower() in MODAL:
            continue
        saring.append(w)
    out = []
    i = 0
    while i < len(saring):                     # lapis 3: posesif pasca-nomina
        if saring[i].lower() in MILIK and i + 1 < len(saring):
            out.append(saring[i + 1])
            out.append(saring[i])
            i += 2
        else:
            out.append(saring[i])
            i += 1
    return out


def _poles_en(kalimat: str) -> str:
    """Pola OUTPUT bahasa Inggris (bagian hukum pola target): 'i' -> 'I',
    kapitalisasi awal kalimat, infinitif 'to' setelah want/need/like + verba."""
    kata = kalimat.split()
    for i, w in enumerate(kata):
        lw = w.strip(".,!?;:\"'()")
        if lw.lower() == "i":
            kata[i] = w.replace(lw, "I") if lw in w else "I"
    MODAL = {"want", "need", "like", "going"}
    VERBA = {"go", "come", "see", "take", "eat", "drink", "read", "work",
             "buy", "make", "give", "say", "know", "hear", "sleep", "live",
             "want", "like", "need", "get", "feel", "think", "love"}
    for i in range(len(kata) - 1):
        lw = kata[i].strip(".,!?;:\"'()").lower()
        berikut = kata[i + 1].strip(".,!?;:\"'()").lower()
        if lw in MODAL and berikut in VERBA:
            kata.insert(i + 1, "to")
            break
    # keseimbangan verba: subjek orang ketiga tunggal -> verba + 's'
    # ['he', 'want', 'to', 'sleep'] -> 'he wants to sleep'
    SUBJEK_DIA = {"he", "she", "it", "this", "that"}
    if len(kata) >= 2 and kata[0].lower() in SUBJEK_DIA:
        for i in range(1, min(3, len(kata))):
            w = kata[i].strip(".,!?;:\"'()")
            if w.lower() in VERBA and not w.endswith("s"):
                kata[i] = w + "s"
                break
    # negasi Inggris: sisipkan 'do/does' sebelum 'not' ['I not want' -> 'I do not want']
    if "not" in kata:
        i_not = kata.index("not")
        if i_not > 0 and kata[i_not - 1].lower() not in ("do", "does", "did", "will", "can", "would", "could", "should", "have", "has", "had"):
            kata.insert(i_not, "do")
    keluar = " ".join(kata)
    if keluar:
        keluar = keluar[0].upper() + keluar[1:]
    return keluar


def _skor_seq(c):
    """Skor sekuens kandidat [tuning dekoder 2026-12-17]:
    - normalisasi len^0.85 [anti bias kalimat pendek]
    - bonus kata +1.8/kata [cegah dekoder buang kata bantu demi rerata]
    - bonus frasa +2.5/unit multi-kata [unit frasa utuh lebih unggul]"""
    w = [x[1] for x in c if x[1]]
    if not w:
        return 0.0
    kata = [k for x in w for k in str(x).split()]
    n = max(len(kata), 1)
    bonus = 1.8 * n + 2.5 * sum(1 for x in w if len(str(x).split()) > 1)
    return _bobot_skor() * skor_kelancaran(kata) / (n ** 0.85) + bonus


def _bobot_skor():
    """[tuning A/B 2026-12-19] FRASA_BOBOT_SKOR [0.5|1.0|1.5] = bobot istilah
    kelancaran LM di _skor_seq [bonus frasa tetap]; 1.0 = perilaku lama."""
    try:
        v = float(os.environ.get("FRASA_BOBOT_SKOR") or 1.0)
    except ValueError:
        return 1.0
    return v if v > 0 else 1.0


def _penalti_sokong(c, titik, base):
    """PENALTI token rendah-bukti [hukum operator 2026-12-19]: varian yang
    MENAMBAH kata melebihi padanan slot asal = tanpa padanan sumber ->
    jangan ditambahkan. 2.2 per kata tambahan [di atas bonus +1.8/kata di
    _skor_seq supaya tambahan kata PASTI kalah dari varian berbukti]."""
    ekstra = 0
    for pos, _ in titik:
        awal = str(base[pos][1] or "")
        baru_ = str(c[pos][1] or "")
        ekstra += max(0, len(baru_.split()) - len(awal.split()))
    return 2.2 * ekstra


def _skor_sokong(c, titik, base):
    return _skor_seq(c) - _penalti_sokong(c, titik, base)


def _nbest(kata, titik, beam=24, atas=5):
    """Beam search: titik = [(pos, opsi_kata)] -> TOP-M sekuens paling lancar."""
    if not titik:
        return [kata]
    base = [list(x) for x in kata]
    kandidat = [base]
    for pos, opsi in titik:
        baru = []
        for b in kandidat:
            for o in opsi:
                c = [x[:] for x in b]
                c[pos][1] = o
                baru.append(c)
        baru.sort(key=lambda c: (_skor_sokong(c, titik, base),
                                 sum((_FREK_IND or {}).get(str(x[1]).lower(), 0)
                                     for x in c)),
                reverse=True)
        kandidat = baru[:beam]
    return [[tuple(x) for x in c] for c in kandidat[:atas]]


_KONKAT_FRASA = {}


def _konkat_frasa(kode, frasa, bel):
    """Peta TEKS TANPA SPASI -> padanan frasa [aksara tanpa batas kata].
    Kunci frasa disimpan per segmen ['这 本书'] sedangkan tokenizer bisa
    menggabung ['这本书'] — konkat menyamakan keduanya [idempoten, cache]."""
    if kode in _KONKAT_FRASA:
        return _KONKAT_FRASA[kode]
    peta = {}
    for sumber in (frasa or {}, bel or {}):
        for k, v in sumber.items():
            kunci = ("".join(k) if isinstance(k, (tuple, list))
                     else str(k).replace(" ", ""))
            if not kunci:
                continue
            daftar = list(v) if isinstance(v, (list, tuple)) else [v]
            kolam = peta.setdefault(kunci, [])
            for a in daftar:
                a = str(a)
                if a and a not in kolam:
                    kolam.append(a)
    _KONKAT_FRASA[kode] = peta
    return peta


def _opsi_frasa(kode, toks, target="id"):
    """Semua padanan frasa utk SEMUA rentang token (posisi, panjang) — bahan
    beam segmentasi tahap-2. Kunci & filter identik jalur longest-match
    [frasa tutup-kelas + _FRASA_BELAJAR], nilai = daftar padanan unik
    (urut frekuensi Indonesia, maks 4) utk kombinasi lintas frasa."""
    global _FREK_IND
    if _FREK_IND is None:
        _paling_lazim(["x"])                     # pemicu muat frek-ind
    frasa = FRASA.get(kode, {})
    bel = _FRASA_BELAJAR(kode)
    boleh = ((kode == "id" and target == "en") or (kode == "en" and target == "id")
             or kode not in ("id", "en"))
    n = len(toks)
    hasil = {}
    konkat = None
    for i in range(n):
        for L in range(1, n - i + 1):
            alts = []
            if boleh and frasa:
                kk = tuple(_kunci(kode, x) for x in toks[i:i + L])
                if kk in frasa:
                    v = frasa[kk]
                    alts += list(v) if isinstance(v, (list, tuple)) else [v]
            if bel:
                kk2 = " ".join(_kunci(kode, x) for x in toks[i:i + L])
                if bel.get(kk2):
                    alts += list(bel[kk2])
            if not alts:
                # [2026-12-20] padanan LINTAS-TOKEN: aksara tanpa spasi bisa
                # digabung tokenizer ['这本书'] padahal kunci frasa disimpan
                # per segmen ['这','本书'] -> cari juga pada TEKS TANPA SPASI
                # [konkat] supaya padanan sah tetap ada utk beam.
                teks_span = "".join(toks[i:i + L])
                if not teks_span.isascii():
                    if konkat is None:
                        konkat = _konkat_frasa(kode, frasa, bel)
                    alts = list(konkat.get(
                        "".join(_kunci(kode, x) for x in toks[i:i + L]), ()))
            unik = []
            for a in alts:
                a = str(a)
                if a not in unik:
                    unik.append(a)
            # kualitas padanan utk target Indonesia: buang artefak alignment yg
            # bocor huruf non-Latin ['是', 'домом', 'самое'] — beam jangan pernah
            # menawarkan fragmen tak-terjemahkan ke output Latin
            unik = [a for a in unik
                    if not any(c.isalpha() and not c.isascii() for c in a)]
            # [2026-12-20] padanan unit wajib MEMUAT arti token terakhir
            # cakupan — '너는 사과를' -> 'kamu suka' membuang objek 'apel'
            # [tertelan] -> buang opsi, jalur per kata menang.
            if unik and not _unit_didukung(kode, toks, i, L, unik):
                unik = []
            if unik:
                unik.sort(key=lambda c: -_FREK_IND.get(c.lower(), 0) if _FREK_IND else 0)
                # [2026-12-19] 1 alternatif per rentang: beam LM terlalu menyukai
                # varian bertele-tele ['aku benar benar berterima kasih'] —
                # padanan pertama (urutan data = lazim) cukup, beam tetap
                # memilih LINTAS rentang.
                hasil[(i, L)] = unik[:1]
    if hasil:
        # [2026-12-20] LONGEST-MATCH: per posisi hanya span TERPANJANG yg
        # punya opsi — rentang bertumpuk ['thank' / 'thank you' / 'thank you
        # very'] membuat beam menggabung padanan saling menimpa
        # ['terima kasih' + 'benar berterima'] utk 'thank you very much'.
        pan_max = {}
        for (i, L) in hasil:
            pan_max[i] = max(pan_max.get(i, 0), L)
        hasil = {(i, L): v for (i, L), v in hasil.items()
                 if L == pan_max[i]}
    return hasil


def _beam_frasa(kode, toks, kata, jejak, target="id", lebar=None, atas=5):
    """TAHAP-2 dekoder FRASA: beam segmentasi kalimat sumber ke unit frasa +
    pemilihan kombinasi padanan (tabel frasa 03 + belajar) dgn skor konteks LM
    Indonesia, lalu reorder akhir. [tuning 2026-12-17] kandidat dikembalikan
    sbg slot 4-kolom (gol, kata, i_tok_awal, i_tok_akhir) TANPA reorder;
    pemanggil meneruskan ke _susun [_chunk_reorder utk ja/ko SEKALI, tanpa
    double-reorder]. Pemilih akhir tetap max(_skor_seq) di pemanggil
    (baseline selalu ikut).
    Beam lebar kecil [4] supaya offline & cepat; deterministik murni
    [tanpa iterasi set — lihat windows-script-authoring #5]."""
    if lebar is None:                    # [tuning A/B 2026-12-19] FRASA_BEAM_LEBAR
        try:
            lebar = int(os.environ.get("FRASA_BEAM_LEBAR") or 4)
        except ValueError:
            lebar = 4
        lebar = lebar if lebar > 0 else 4
    if not toks or target != "id":
        return []
    opsi = _opsi_frasa(kode, toks, target)
    n = len(toks)
    mulai = {}
    for (i, L) in sorted(opsi, key=lambda k: (k[0], -k[1])):   # panjang besar dulu
        mulai.setdefault(i, []).append((L, opsi[(i, L)]))
    # unit dasar dari jejak loop utama = partisi token -> slot baseline
    unit = {}
    for idx, (i0, s0) in enumerate(jejak):
        i1 = jejak[idx + 1][0] if idx + 1 < len(jejak) else n
        s1 = jejak[idx + 1][1] if idx + 1 < len(jejak) else len(kata)
        unit[i0] = (i1 - i0, [tuple(x[:2]) + (i0, i1) for x in kata[s0:s1]])
    kolam = {}                               # posisi token -> [(skor, slot)]
    kolam[0] = [(0.0, tuple())]
    for pos in range(n):
        kandidat = sorted(kolam.get(pos, ()), key=lambda c: -c[0])[:lebar]
        if not kandidat:
            continue
        maju = []
        for _, slots in kandidat:
            daftar = []
            opsi_pos = mulai.get(pos, ())          # urut panjang besar dulu
            pan_frasa = opsi_pos[0][0] if opsi_pos else 0
            for L, alts in opsi_pos:
                for alt in alts:
                    daftar.append((L, [(_gol_frasa(alt), alt, pos, pos + L)]))
            if pos in unit:
                pan, sl = unit[pos]
                # baseline SELALU ikut [longest-match di _opsi_frasa sudah
                # membuang rentang bertumpuk; pemenang tetap max _skor_seq]
                daftar.append((pan, list(sl)))
            # token di dalam unit dasar multi-kata TANPA padanan frasa = jalan
            # buntu [dead end] — JANGAN pernah bocorkan teks sumber mentah ke
            # output Indonesia ['是', 'con']; kandidat baseline tetap tersedia
            for pan, sl in daftar:
                slots2 = slots + tuple(tuple(x) for x in sl)
                maju.append((pos + pan, _skor_seq(slots2), slots2))
        for tujuan, skor2, slots2 in maju:
            kolam.setdefault(tujuan, []).append((skor2, slots2))
    akhir = sorted(kolam.get(n, ()), key=lambda c: -c[0])[:atas]
    keluar = []
    for _, slots in akhir:
        r = [list(x) for x in slots]   # slot 4-kolom (gol, kata, tok_awal, tok_akhir)
        if r not in keluar:
            keluar.append(r)
    return keluar


_TUTUP_DIALIASKAN = False
def _alias_kelas_tutup():
    """Jalur 2 utk kelas tutup: tambah kunci ROMANISASI ke tabel pronomina/
    negasi/kata-baku sehingga input romaji/romanisasi tetap terlayani
    ('phom' -> saya, bukan jatuh ke arti 'rambut')."""
    global _TUTUP_DIALIASKAN
    if _TUTUP_DIALIASKAN:
        return
    _TUTUP_DIALIASKAN = True
    for tabel in (PRONOMINA_ID, NEG, KATA_BAKU, PRONOMINA):
        for k, d in list(tabel.items()):
            if isinstance(d, dict):
                for w, v in list(d.items()):
                    rom = romanisasi_baris(w, k)
                    if rom and rom != w:
                        d.setdefault(_kunci(k, rom), v)
            elif isinstance(d, (set, frozenset)):
                tambah = {_kunci(k, romanisasi_baris(w, k)) for w in d}
                d |= {x for x in tambah if x}



# ==== DETEKSI REGISTER SUMBER [mode auto] + LEKSIKON SINONIM LISAN ====
# Iyarat register per bahasa: ja [だ/かな/ぜ/ぞ vs です/ます], ko [반말 vs 요/니다],
# th [นะ/สิ/ว่ะ vs ครับ/ค่ะ], zh [嘛/呗/啦 vs 吗], vi [đi/nha/nhé vs dạ/ạ],
# ru [ты vs Вы], ms [lah/je vs saya/anda], tl [ba/eh vs po/kayo].
import json as _json_reg
_CUE_REGISTER = {
    "ja": {"mode": "sub",
        "santai": ["だよ", "だぜ", "だぞ", "だろ", "だっけ", "じゃん", "かな", "ってば", "てめえ", "お前", "俺", "あたし", "やべ", "っす", "ねえ", "ほら", "ちゃった", "だろう", "だもん"],
        "formal": ["です", "ます", "ました", "ません", "ございます", "ください", "いただき", "いたし", "申し", "ましょう", "いらっしゃ", "ませ"],
        "formal_kuat": ["です", "ます", "ございます"],
        "akhir_santai": "[てでただよねぞぜなっ]", "akhir_formal": "(です|ます|ました|ません|でしょう|ましょう)"},
    "ko": {"mode": "kata",
        "santai": ["야", "너", "걔", "오빠", "언니", "완전", "진짜", "뭐야", "뭐지", "거든", "잖아", "거야"],
        "formal": ["님", "께서", "선생님", "감사", "안녕"],
        "formal_kuat": ["습니다", "니다", "세요", "해요", "입니다"],
        "akhir_santai": "(해|야|지|어|거든|잖아|거야|데|네|하자|맞아)", "akhir_formal": "(요|니다|습니다|세요|까요|입니다|해요|하십시오)"},
    "th": {"mode": "sub",
        "santai": ["นะ", "สิ", "ว่ะ", "หรอ", "เหรอ", "แหละ", "แก", "กู", "มึง", "จัง", "อ่ะ", "เนี่ย", "หวะ"],
        "formal": ["ครับ", "ค่ะ", "คะ", "ผม", "ดิฉัน", "กรุณา", "กระผม", "ท่าน"],
        "formal_kuat": ["ครับ", "ค่ะ"],
        "akhir_santai": "(นะ|สิ|ว่ะ|ล่ะ|หรอ|เหรอ|แหละ)", "akhir_formal": "(ครับ|ค่ะ|คะ)"},
    "zh": {"mode": "sub",
        "santai": ["嘛", "呗", "啦", "咯", "呀", "嘿", "咱", "俺", "啥", "咋", "蛮", "挺"],
        "formal": ["您", "请", "吗"],
        "formal_kuat": ["您"],
        "akhir_santai": "(嘛|呗|啦|咯|呀|哦)", "akhir_formal": "(吗)"},
    "vi": {"mode": "kata",
        "santai": ["đi", "nha", "nhé", "tao", "mày", "tớ", "cậu", "nhỉ", "đấy"],
        "formal": ["dạ", "vâng", "kính", "thưa", "xin", "quý", "ạ", "ông", "bà"],
        "formal_kuat": ["dạ", "ạ"],
        "akhir_santai": "(đi|nha|nhé|đấy|nhỉ)", "akhir_formal": "(dạ|ạ|vâng)"},
    "ru": {"mode": "kata",
        "santai": ["ты", "тебя", "тебе", "твой", "твоя", "твои", "тобой", "короче", "ваще", "блин"],
        "formal": ["пожалуйста", "будьте", "господин", "госпожа", "уважаемый", "уважаемая"],
        "formal_kuat": [],
        "formal_kapital": ["Вы", "Вас", "Вам", "Ваш", "Ваша", "Ваше", "Ваши", "Пожалуйста", "Будьте", "Господин", "Госпожа", "Уважаемый", "Уважаемая"]},
    "ms": {"mode": "kata",
        "santai": ["lah", "je", "jer", "tak", "kau", "korang", "kan", "kot", "beb", "hape"],
        "formal": ["saya", "anda", "sila", "mohon", "tuan", "puan", "sebarang", "pihak"],
        "formal_kuat": ["sila", "mohon"]},
    "tl": {"mode": "kata",
        "santai": ["ba", "eh", "kasi", "raw", "ikaw", "mo", "tuloy"],
        "formal": ["po", "ho", "kayo", "ninyo"],
        "formal_kuat": ["po"]},
}

def _hitung_cue(teks, cue, mode, sensitif=False):
    if sensitif or cue[:1].isupper():
        pola = r"(?<![^\W\d_])" + re.escape(cue) + r"(?![^\W\d_])"
        return len(re.findall(pola, teks))
    if mode == "kata":
        pola = r"(?<![^\W\d_])" + re.escape(cue.lower()) + r"(?![^\W\d_])"
        return len(re.findall(pola, teks.lower()))
    return teks.lower().count(cue.lower())

def deteksi_register(kode, teks):
    """Deteksi register sumber -> 'santai' bila sumber santai, 'baku' bila formal.
    Dipakai mode auto: skor isyarat santai vs isyarat formal per bahasa."""
    t = (teks or "").strip()
    k = (kode or "").lower()
    cfg = _CUE_REGISTER.get(k)
    if not t or not cfg:
        return "baku"
    mode = cfg.get("mode", "kata")
    s = f = 0
    for c in cfg.get("santai", []):
        s += _hitung_cue(t, c, mode)
    for c in cfg.get("formal", []):
        f += _hitung_cue(t, c, mode)
    for c in cfg.get("formal_kuat", []):
        f += _hitung_cue(t, c, mode)          # penanda sopan kuat: bobot 2
    for c in cfg.get("formal_kapital", []):
        f += _hitung_cue(t, c, mode, sensitif=True)
    akhir = re.sub(r"[.!?。！？…\s]+$", "", t)
    if cfg.get("akhir_formal") and re.search(cfg["akhir_formal"] + "$", akhir):
        f += 2
    if cfg.get("akhir_santai") and re.search(cfg["akhir_santai"] + "$", akhir):
        s += 1
    mode_hasil = "santai" if (s > f and s >= 1) else "baku"
    _lg = os.environ.get("FRASA_REGISTER_LOG")
    if _lg:
        try:
            with open(_lg, "a", encoding="utf-8") as fh:
                fh.write("%s\t%s\n" % (k, mode_hasil))
        except Exception:
            pass
    return mode_hasil

_SINONIM_LISAN = None
def _muat_sinonim_lisan():
    global _SINONIM_LISAN
    if _SINONIM_LISAN is None:
        _data = os.environ.get("FRASA_DATA") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        _p = os.path.join(_data, "kamus", "04-tata-bahasa", "sinonim-lisan.json")
        try:
            with open(_p, encoding="utf-8") as fh:
                _SINONIM_LISAN = _json_reg.load(fh)
        except Exception:
            _SINONIM_LISAN = {"santai": {}, "konteks": {}}
    return _SINONIM_LISAN

def _terapkan_sinonim_lisan(slots, tanya=False):
    """Substitusi sinonim lisan eksplisit — HANYA utk mode santai hasil deteksi."""
    cfg = _muat_sinonim_lisan()
    peta = dict(cfg.get("santai", {}))
    if tanya:
        peta.update(cfg.get("konteks", {}).get("tanya", {}))
    if not peta:
        return slots
    hasil = [list(x) for x in slots]
    for item in hasil:
        teks = item[1] or ""
        if not teks:
            continue
        keluar = []
        for w in re.split(r"(\s+)", teks):
            lw = w.lower()
            if not w.strip():
                keluar.append(w)
            elif lw in peta:
                keluar.append(peta[lw])
            else:
                keluar.append(w)
        item[1] = "".join(keluar)
    return hasil
# ==== AKHIR DETEKSI REGISTER + LEKSIKON SINONIM LISAN ====

def terjemahkan(teks: str, kode: str, target: str = "id", gaya: str = None) -> str:
    if target not in ("id", "en") and kode != target:
        if kode == "id":
            return _dari_id(teks, target)          # id -> target langsung
        # pivot: A -> id -> target
        tengah = terjemahkan(teks, kode, "id")
        return _dari_id(tengah, target)
    """Satu teks -> terjemahan Indonesia (rute bank kata v2)."""
    # [GAYA] register aktif dipakai _lm() agar beam/reranking (_nbest,
    # _rank_kand, _skor_seq) memakai LM yang sama dengan register keluaran.
    global _GAYA_AKTIF
    _GAYA_AKTIF = (gaya or os.environ.get("KATAID_GAYA") or os.environ.get("FRASA_GAYA") or "baku").strip().lower()
    if _GAYA_AKTIF in ("auto", "deteksi"):
        _GAYA_AKTIF = "baku"   # LM tetap model baku; register ditangani lapisan keluaran
    _siapkan_data(kode)          # data lokal ATAU tarik malas ke cache
    _alias_kelas_tutup()
    _id_data()
    bank, label, kandidat, pilihan, pos, pos_id = muat(kode)
    teks = html.unescape(teks or "").replace("\r", " ")  # [audit-4.4] pintu masuk
    keluar = []
    for baris in teks.splitlines():
        # [audit-2A] PISAHKAN tanda baca akhir kalimat [.,!?。！？] sebelum
        # diterjemahkan — token tanda baca jadi kata kotor ['saya . orang
        # ibrani', '! diam dulu']; disimpan utk ditempel kembali di akhir
        # sekaligus menentukan apakah_tanya. CJK dinormalkan ke .!? utk id/en.
        _tanda_akhir = ""
        _bl = (baris or "").rstrip()
        while _bl and _bl[-1] in ".,!?。！？":
            _tanda_akhir = _bl[-1] + _tanda_akhir
            _bl = _bl[:-1].rstrip()
        baris = _bl
        if target in ("id", "en"):
            _tanda_akhir = (_tanda_akhir.replace("。", ".")
                            .replace("！", "!").replace("？", "?"))
        apakah_tanya = "?" in _tanda_akhir
        kana2 = [None]
        ko = _ko_baca(baris) if kode == "ko" else None
        ja = _ja_baca(baris) if kode == "ja" else None
        ru = _ru_baca(baris) if kode == "ru" else None
        if ko:
            toks, gols, lemmas = ko
            toks, gols, lemmas = _gabung_bank(kode, toks, gols, lemmas)
            toks, gols, lemmas, kana2 = _gabung_berpasangan(kode, toks, gols, lemmas, kana2)
        elif ja:
            toks, gols, lemmas, kana2 = ja
            toks, gols, lemmas = _gabung_bank(kode, toks, gols, lemmas)
            kana2 = [None] * len(toks)
            toks, gols, lemmas, kana2 = _gabung_berpasangan(kode, toks, gols, lemmas, kana2)
        elif ru:
            toks, gols, lemmas = ru
            toks, gols, lemmas = _gabung_bank(kode, toks, gols, lemmas)
            toks, gols, lemmas, kana2 = _gabung_berpasangan(kode, toks, gols, lemmas, kana2)
        else:
            toks = tokenisasi(kode, baris)
            if kode == "en":
                toks = _normalisasi_en(toks)
            if kode == "id":
                _d = _id_data()
                toks = [_d["norm"].get(w.lower(), w) for w in toks
                        if w.lower() not in _d["buang"]]
            if kode in ("ja", "zh", "ko"):
                toks = _gabung_kata(kode, toks)   # segmenter melebih-pecah
            gols = _tag(kode, toks) if toks else []
            lemmas = [None] * len(toks)
        kata = []
        titik = []
        _KONTEKS.clear()     # [BUG1] konteks di-reset PER BARIS [trigram butuh >=2 kata]
        jejak = []            # (posisi token awal, jumlah slot) per iterasi loop
        frasa = FRASA.get(kode, {})
        maks = max((len(kk) for kk in frasa), default=1)
        i = 0
        while i < len(toks):
            jejak.append((i, len(kata)))
            cocok = None
            if (kode == "id" and target == "en") or (kode == "en" and target == "id") or kode not in ("id", "en"):
                for L in range(min(maks, len(toks) - i), 0, -1):
                    kk = tuple(_kunci(kode, x) for x in toks[i:i + L])
                    if kk in frasa:
                        cocok = (L, frasa[kk])
                        break
            # [2026-12-20] LONGEST-MATCH LINTAS SUMBER: jalur frasa tutup-
            #kelas dulu BUKAN berarti terpanjang — 'thank you' [2, FRASA]
            # menaungi 'thank you very much' [4, frasa belajar] -> unit
            # bertumpuk ['terima kasih' + 'benar berterima']. Bandingkan L
            # ketiga sumber, ambil yang TERPANJANG per posisi.
            # Guard: unit panjang hanya MENAUNGI padanan frasa MULTI-TOKEN
            # ['thank you' 2 -> 'thank you very much' 4]; kata tunggal yang
            # sudah punya padanan tak boleh ditelan unit belajar
            # ['너는' 1 + '사과를' -> unit '너는 사과를'='kamu suka' = salah].
            boleh_naung = cocok is None or cocok[0] >= 2
            dari_unit = False              # True bila cocok dr jalur unit [bkn FRASA]
            u2 = _cari_unit(kode, toks, i)   # bank 07 > frasa belajar > kamus-luar
            if u2 and (cocok is None or (boleh_naung and u2[0] > cocok[0])):
                cocok, dari_unit = u2, True
                boleh_naung = cocok[0] >= 2
            bel = _FRASA_BELAJAR(kode)
            if bel:
                mb = max((len(k.split()) for k in bel), default=1)
                for L in range(min(mb, len(toks) - i), 0, -1):
                    kk2 = " ".join(_kunci(kode, x) for x in toks[i:i + L])
                    if kk2 in bel:
                        if cocok is None or (boleh_naung and L > cocok[0]):
                            cocok, dari_unit = (L, bel[kk2]), True
                        break
            if cocok and dari_unit and cocok[0] >= 2:
                _op_unit = cocok[1] if isinstance(cocok[1], (list, tuple)) else [cocok[1]]
                if not _unit_didukung(kode, toks, i, cocok[0], _op_unit):
                    cocok = None           # unit menelan token terakhir -> jalur kata
            if cocok:
                # TAHAP-2 dekoder: pilih varian padanan lewat KONTEKS LM
                # trigram [_rank_kand], dgn frekuensi sbg dasar [P1 FREK] —
                # varian yang mengalir setelah kata sebelumnya menang.
                _val = cocok[1]
                if isinstance(_val, (list, tuple)):
                    _op = list(_val)
                    _op.sort(key=lambda c: -_FREK_IND.get(c.lower(), 0) if _FREK_IND else 0)                         if _FREK_IND is not None else None
                    # crash-guard 2026-12-15: padanan SEBELUM bisa kosong ['' —
                    # frasa tutup-kelas th 'หน่อย'->''] sehingga .split()[-1]
                    # IndexError saat frasa belajar cocok tepat setelahnya.
                    _seb = kata[-1][1].split() if kata else []
                    _val = _rank_kand(_op, _seb[-1] if _seb else None)                         or _paling_lazim(_op) or _op[0]
                kata.append((_gol_frasa(_val), _val))
                _KONTEKS.append(_val)   # [BUG1] jejak konteks lintas frasa
                i += cocok[0]
                continue
            t = toks[i]
            # [audit-3.1] token murni tanda baca: JANGAN pernah dicari ke
            # kamus mana pun ['.' -> 'tn.' nyasar ke tengah 100 kalimat ru];
            # tanda baca akhir sudah ditangani tanda_akhir di atas loop.
            if not re.search(r"\w", t or ""):
                i += 1
                continue
            # [audit-3.2] ATURAN KHUSUS TAGALOG — dikumpulkan di satu tempat:
            # ang -> 'si' HANYA utk nama orang kapital [benda mati: dibuang],
            # ng penanda objek -> dibuang, ng antar-nomina -> 'dari' [D-M],
            # sa -> 'di/ke'.
            if kode == "tl":
                lw = (t or "").lower()
                nxt = toks[i + 1] if i + 1 < len(toks) else ""
                if lw in ("ang", "si"):
                    if nxt[:1].isupper() and nxt[:1].isalpha():
                        kata.append(("lain", "si"))   # penanda nama orang
                    i += 1
                    continue
                if lw in ("ng", "nang", "mga"):
                    # [audit-4.3] ng/nang/mga -> dibuang; frasa sudah bawa
                    # preposisinya sendiri ['ilalim ng mesa' -> 'kolong meja']
                    i += 1
                    continue
                if lw == "sa":
                    kata.append(("kata depan", "di"))
                    i += 1
                    continue
            k = _kunci(kode, t)
            dup = False                       # reduplikasi Melayu: gadis-gadis, sama-sama
            if kode in ("ms", "tl") and "-" in k:
                bagian = k.split("-")
                if len(bagian) == 2 and bagian[0] and bagian[0] == bagian[1]:
                    dup = True
                    k = bagian[0]
                    t = k
            lem = lemmas[i] if i < len(lemmas) else None
            kn = kana2[i] if i < len(kana2) else None
            # bentuk utuh dulu; lemma = cadangan [fallback], bukan pemimpin
            varian = ([kn] if kn else []) + [k] + ([lem] if lem else []) + \
                     (_varian_ko(k) if kode == "ko" else [])
            if kode in ("ms", "tl"):
                varian += [_kunci(kode, a) for a in _akar_imbuhan(kode, k)]
            varian += [_kunci(kode, a) for a in _setara(kode, k)]
            if kode == "en":                # lemmatisasi -s/-ed/-ing/-ly + tak beraturan
                varian += [_kunci("en", a) for a in _lemma_en(k)]
            varian = [v for v in dict.fromkeys(varian) if v]
            g = gols[i]
            if g != "kata ganti":
                ar = bank.get(k, ("", ""))[1] if bank else ""
                ar0 = re.sub(r"\s*\([^)]*\)", "", str(ar)).split(",")[0].strip().lower()
                if ar0 in VERBA_ID:
                    g = "kata kerja"      # ARTI = verba Indonesia [tier tertinggi]
                elif ar0 in ("saya", "aku", "kamu", "anda", "dia", "ia", "beliau",
                             "kita", "kami", "kalian", "mereka", "engkau", "kau"):
                    g = "kata ganti"      # arti = kata ganti Indonesia
                elif ar0 and g in (None, "", "lainnya", "lain", "kata benda"):
                    g = "kata benda"      # arti jelas non-verba -> nominal
                elif not ar0 and _glos(kode).get(k, "").startswith("to "):
                    g = "kata kerja"      # glosa 'to X' hanya sbg CADANGAN
                                         # [artinya belum ada di bank]
            prep = PARTIKEL_DEPAN.get(kode, {}).get(t) or PARTIKEL_DEPAN.get(kode, {}).get(k)
            if prep:                  # partikel kasus bermakna -> preposisi ID
                kata.append(("kata depan", prep))
                i += 1
                continue
            if kode == "my" and t in PARTIKEL_BUANG_MY:   # partikel akhir/kasus Burma
                i += 1
                continue
            if kode in BUANG_STRUKTURAL and g in ("partikel", "kata bantu hitung"):
                _asp = None
                for _m, _a in _ASP_MORFEM.get(kode, ()):
                    if _m in (t or "") + (k or ""):
                        _asp = ("negasi", _a) if _a == "tidak" else ("kata bantu", _a)
                        break
                if _asp and not (_asp[0] == "kata bantu" and kata
                                 and kata[-1][0] == "negasi"):
                    kata.append(_asp)      # [BUG4] simpan makna waktu/negasi
                i += 1
                continue            # penanda struktural (は/を/เล่ม/은/이): POS menang
                                    # atas label nama (이=Lee, 은=Eun — homograf marga)
            # kelas tutup (verba/istilah/posesif/negasi) DULUAN — nama tak boleh
            # membajak kata umum ('Swim' = nama belakang di sensus, tapi kata kerja
            # 'swim' harus tetap diterjemahkan)
            if kode == "id" and target == "en":
                v2 = VERBA_TUTUP_ID_EN.get(k.lower())
                if v2:
                    kata.append(("kata kerja", v2))
                    i += 1
                    continue
            if kode == "en":
                lw2 = k.lower()
                if lw2 in VERBA_TUTUP_EN:
                    kata.append(("kata kerja", VERBA_TUTUP_EN[lw2]))
                    i += 1
                    continue
                if lw2 in ISTILAH_EN:
                    kata.append(("kata benda", ISTILAH_EN[lw2]))
                    i += 1
                    continue
                if lw2 in KONJUNGSI_EN:
                    kata.append(("kata sambung", KONJUNGSI_EN[lw2]))
                    i += 1
                    continue
                if lw2 == "to":                 # infinitive 'to swim' -> drop; arah -> ke
                    nxt = toks[i + 1].lower() if i + 1 < len(toks) else ""
                    nk = _kunci("en", nxt)
                    arn = re.sub(r"\s*\([^)]*\)", "",
                                 str(bank.get(nk, ("", ""))[1])).split(",")[0].strip().lower() if bank else ""
                    if nxt and (nxt in VERBA_TUTUP_EN or arn in VERBA_ID or
                                any(a in VERBA_TUTUP_EN for a in _lemma_en(nxt))):
                        i += 1
                        continue
                    kata.append(("kata depan", "ke"))
                    i += 1
                    continue
                if lw2 == "it":                 # dummy 'it is dangerous' -> drop
                    nxt = toks[i + 1].lower() if i + 1 < len(toks) else ""
                    if nxt in ("is", "are", "was", "were"):
                        i += 1
                        continue
                if lw2 in KETERANGAN_EN:
                    kata.append(("kata keterangan", KETERANGAN_EN[lw2]))
                    i += 1
                    continue
                if lw2 in MILIK_EN:
                    kata.append(("kata ganti", MILIK_EN[lw2]))
                    i += 1
                    continue
            if kode == "id" and target == "en" and k.lower() in PRONOMINA_ID_EN:
                kata.append(("kata ganti", PRONOMINA_ID_EN[k.lower()]))
                i += 1
                continue
            if kode == "id" and k.lower() in PREP_ID:
                kata.append(("kata depan", PREP_ID[k.lower()] if target == "en" else k.lower()))
                i += 1
                continue
            if kode == "id" and k.lower() in ("tidak", "bukan", "belum", "jangan"):
                kata.append(("negasi", {"en": "not"}.get(target, k.lower()) if target == "en" else k.lower()))
                i += 1
                continue
            if kode == "en":
                lw2 = k.lower()
                if lw2 in ("not", "no", "never", "nothing"):
                    kata.append(("negasi", {"not": "tidak", "no": "tidak",
                                            "never": "tidak pernah",
                                            "nothing": "tidak ada"}[lw2]))
                    i += 1
                    continue
            # penjaga nama: aksara TANPA huruf besar [ja/zh/ko/th/km/lo/my] ->
            # lindungi apa adanya; aksara BERHURUF BESAR [Latin/Kiril] -> hanya
            # bila ditulis kapital ['Tom' ya, 'swim' tidak — nama belakang yg
            # berbentuk kata umum [Swim/White/Park] tidak boleh membajak)
            TANPA_KAPITAL = ("ja", "zh", "ko", "th", "km", "lo", "my")
            jenis = label.get(k) if (label.get(k) in JANGAN_TERJEMAH and
                                     (kode in TANPA_KAPITAL or t[:1].isupper())) else None
            if jenis:
                # homograf SAH [punya arti bank: เขา/이/은] -> lanjut lookup
                # biasa; TANPA arti bank = nama murni -> romanisasi, jangan
                # kandidat sampah (kasus สมชาย -> 'som pria')
                if any(bank.get(v, ("", ""))[1] not in ("", "\u2014") for v in varian):
                    pass                        # jatuh ke lookup biasa di bawah
                else:
                    kata.append(("lain", romanisasi_baris(kn or t, kode)))
                    i += 1
                    continue
            if kode == "id" and target == "en":
                v2 = VERBA_TUTUP_ID_EN.get(k.lower())
                if v2:
                    kata.append(("kata kerja", v2))
                    i += 1
                    continue
            if kode == "en":
                lw = k.lower()
                if lw in VERBA_TUTUP_EN:
                    kata.append(("kata kerja", VERBA_TUTUP_EN[lw]))
                    i += 1
                    continue
                if lw in ISTILAH_EN:
                    kata.append(("kata benda", ISTILAH_EN[lw]))
                    i += 1
                    continue
                if lw in MILIK_EN:
                    kata.append(("kata ganti", MILIK_EN[lw]))
                    i += 1
                    continue
                if lw in ("not", "no", "never", "nothing"):
                    kata.append(("negasi", {"not": "tidak", "no": "tidak",
                                            "never": "tidak pernah",
                                            "nothing": "tidak ada"}[lw]))
                    i += 1
                    continue
            pro = next((PRONOMINA_ID[kode][v] for v in varian
                        if v in PRONOMINA_ID.get(kode, {})), None)
            if pro and target == "en":
                pro = PRONOMINA_EN.get(pro, pro)
            if pro:                              # kelas tutup: padanan pronomina baku
                pasangan = {"saya": "aku", "aku": "saya", "kamu": "Anda", "kita": "kami"}
                if target == "id" and pro in pasangan:
                    titik.append((len(kata), [pro, pasangan[pro]]))
                kata.append(("kata ganti", pro))
                i += 1
                continue
            if any(v in PRONOMINA.get(kode, ()) for v in varian):
                g = "kata ganti"     # penstabil: pronomina selalu kata ganti di lirik
            baku = next((KATA_BAKU.get(kode, {}).get(v) for v in varian
                         if v in KATA_BAKU.get(kode, {})), None)
            if baku and target == "en" and not baku.startswith("("):
                baku = _muat_en(kode)[2].get(norm(baku), baku)
            if baku:
                if not baku.startswith("("):
                    kata.append((g or "lain", baku))
                i += 1
                continue
            if any(v in NEG.get(kode, ()) for v in varian):
                g_berikut = gols[i + 1] if i + 1 < len(gols) else None
                _neg = "not" if target == "en" else ("bukan" if g_berikut == "kata benda" else "tidak")
                if target == "id":
                    alt = ["tidak", "bukan"]
                    opsi_n = [_neg] + [x for x in alt if x != _neg]
                    titik.append((len(kata), opsi_n[:2]))
                kata.append(("negasi", _neg))   # [BUG4] label negasi -> N didepan predikat
                i += 1
                continue
            opsi = []
            _WIN[:] = [toks, i]   # jendela sumber utk WSD kolokasi-pmi
            bank_k, _, kand_k, pil_k, _, _ = muat(kode)
            punya_utuh = bool(bank_k.get(k, ("", ""))[1] not in ("", "\u2014")) \
                         or bool(bank_k.get(kn or "\x00", ("", ""))[1] not in ("", "\u2014"))
            for v in varian:         # lookup: bentuk penuh dulu, lalu hasil kupasan
                if punya_utuh and v not in (k, kn):
                    continue        # lemma turunan jangan bersaing [hierarki bentuk]
                q = _pilih_en(kode, v, g) if target == "en" else _pilih(kode, v, g)
                if q and q not in opsi:
                    opsi.append(q)
            for v in varian:         # alternatif: kandidat lain + arti (utk N-best)
                if punya_utuh and v not in (k, kn):
                    continue
                for c in kand_k.get(v, [])[:4]:
                    cc = _bersih_kandidat(c)
                    if cc and cc not in opsi:
                        opsi.append(cc)
                ar = bank_k.get(v, ("", ""))[1]
                if ar and ar != "\u2014":
                    ar = _bersih_kandidat(ar)
                    if ar and ar not in opsi:
                        opsi.append(ar)
            if not opsi:
                # LEMMATISER OOV [mesin/lemmatizer.py] — HANYA jalur OOV:
                # exact-match di atas tak tersentuh [nol regresi]. Kandidat
                # lemma harus COCOK di bank dulu [anti over-stemming]; gagal
                # -> jalur lama [online/romanisasi] apa adanya [fallback-safe].
                _lem_jadi = None
                try:
                    from .lemmatizer import lemmatize_token, gabung_arti
                except ImportError:
                    from lemmatizer import lemmatize_token, gabung_arti
                    _ada_bank = (lambda c: bank_k.get(_kunci(kode, c),
                                 ("", ""))[1] not in ("", "\u2014"))
                    # Cek OOV cepat [indeks kosakata 06, set O(1)] sbg
                    # PENDAHULU lemmatiser — pengganti lintas 97 file 01 yg
                    # lambat. Semua varian di luar indeks = OOV sejati
                    # [nama/typo] -> lewati lemmatiser [bank ⊆ 01: lemma
                    # ber-arti mustahil]; jalur online/romanisasi di bawah
                    # tetap tersentuh seperti biasa [hasil identik, hanya
                    # kecepatan yang berubah]. Indeks hilang = perilaku lama
                    # utuh [fallback aman].
                    _idx = _kosakata_indeks(kode)
                    _oov = (_idx is not None and
                            all(_kunci(kode, v) not in _idx for v in varian))
                    _dl = {} if _oov else lemmatize_token(t, kode, _ada_bank)
                    if _dl.get("lemma") and (_dl["lemma"] != k or
                                             _dl.get("prefix_id") or
                                             _dl.get("suffix_id")):
                        _ar = bank_k.get(_kunci(kode, _dl["lemma"]),
                                         ("", ""))[1]
                        if _ar and _ar != "\u2014":
                            _lem_jadi = gabung_arti(
                                _dl, _bersih_kandidat(_ar) or _ar)
                except Exception:
                    _lem_jadi = None
                if _lem_jadi:
                    opsi = [_lem_jadi]
                else:
                    rom_t = romanisasi_baris(t, kode)
                    daring = (_cari_online(kode, k) or _cari_online(kode, (lem or k)) or
                              (rom_t if rom_t != t else None) and _cari_online(kode, rom_t))
                    if daring:
                        opsi = [daring]
                    else:
                        opsi = [romanisasi_baris(kn or t, kode)]
            if target == "id":
                st = None
                for v in varian:
                    if v in _STAT(kode):
                        st = _STAT(kode)[v]
                        break
                if st:
                    # pilihan statistik = jawaban (bukan sekadar urut) — gerbang
                    # kelayakan: kata Indonesia lazim (frek-ind) agar sampah
                    # alignment (toiletnya) tak ikut; yang lolos dkk.
                    global _FREK_IND2
                    try:
                        _FREK_IND2
                    except NameError:
                        try:
                            _FREK_IND2 = json.load(io.open(os.path.join(
                                _DATA,
                                "laboratorium", "mesin", "frek-ind.json"), encoding="utf-8"))
                        except Exception:
                            _FREK_IND2 = {}
                    layak = [c for c in st[:3]
                             if len(c) >= 2 and _FREK_IND2.get(c.lower(), 0) >= 50]
                    if layak:
                        konfirm = [c for c in layak if c in opsi]
                        if konfirm:            # terkonfirmasi di kandidat -> urutkan
                            for c in reversed(konfirm):
                                opsi.remove(c)
                                opsi.insert(0, c)
                        elif not opsi:         # kosong -> ganti fallback transliterasi
                            opsi = layak[:1]
            if target == "id" and len(opsi) > 1:
                # kunci ganda: arti bank + statistik manusia SEPAKAT -> jangan
                # ditimpa N-best (kawan/teman). Tanpa statistik / berbeda ->
                # N-best tetap bebas berkompetisi (sumber kenaikan hi +13 poin).
                arti_bank = next((bank_k.get(v, ("", ""))[1] for v in varian
                                 if bank_k.get(v, ("", ""))[1] not in ("", "\u2014")), "")
                st_set = set()
                for v in varian:
                    st_set.update(_STAT(kode).get(v, []))
                terkunci = (bool(arti_bank and arti_bank in st_set) or
                            any(pil_k.get(v) for v in varian) or
                            (norm(toks[i + 1]) if i + 1 < len(toks) else "",
                             ) and ((k, norm(toks[i + 1]) if i + 1 < len(toks) else "") in KOLOKASI_ID) or
                            (i > 0 and (norm(toks[i - 1]), k) in KOLOKASI_ID))
                if not terkunci:
                    titik.append((len(kata), opsi[:4]))
            # id: kata ASLI = maknanya sendiri; kolom Arti utk variasi gaya saja
            _pilih_an = k if (kode == "id" and target == "id" and k) else \
                (_wsd(kode, k, opsi) or opsi[0])   # WSD tetap jalan walau punya_utuh
            # bila kata polisemi [>1 kandidat] [_wsd sendiri bila <=1 kandidat]
            kata.append((g or "lain", _pilih_an))
            # KOLOKASI ID [rumah sakit, terima kasih, ...] tak boleh diubah
            # sinonim variasi ['rumah sakit' jangan jadi 'kediaman sakit']
            _nx = norm(toks[i + 1]) if i + 1 < len(toks) else ""
            _pv = norm(toks[i - 1]) if i > 0 else ""
            if (k, _nx) in KOLOKASI_ID or (_pv, k) in KOLOKASI_ID:
                pass
            elif target == "id" and _id_data()["sin"].get(_pilih_an):
                alt = [_pilih_an] + _id_data()["sin"][_pilih_an][:2]   # varian gaya
                titik.append((len(kata) - 1, alt))
            if dup:                           # reduplikasi: keluar dua kali (gadis gadis)
                kata.append((g or "lain", _pilih_an))
            _KONTEKS.append(_pilih_an)   # [BUG1] akumulasi konteks utk trigram
            i += 1
        kata = _rapikan_tumpang_tindih(kata, titik)   # [audit-4.3] frasa+token
        _chunk = kode in ("ja", "ko", "my") and target == "id"
        if _chunk:                     # chunk reorder ja/ko/my [blueprint]
            _akhir_jejak = jejak + [(len(toks), len(kata))]
            _peta = [None] * len(kata)
            for _n in range(len(_akhir_jejak) - 1):
                (_i1, _s1), (_i2, _s2) = _akhir_jejak[_n], _akhir_jejak[_n + 1]
                for _s in range(_s1, min(_s2, len(_peta))):
                    _peta[_s] = (_i1, _i2)

        def _susun(sek):
            if not _chunk:
                return _reorder(kode, [list(x[:2]) for x in sek], target,
                                apakah_tanya=apakah_tanya)
            if sek and len(list(sek[0])) >= 4:
                # slot beam 4-kolom bawa rentang token sendiri -> _chunk_reorder
                # tepat sasaran [jangan pakai _peta baseline: indeksnya beda]
                _al = [[g, w, i0, i1] for g, w, i0, i1 in (list(x) for x in sek)]
            else:
                _al = [[g, w] + list(_peta[j] if j < len(_peta) and _peta[j] else (0, 0))
                       for j, (g, w) in enumerate(sek)]
            _hasil = _chunk_reorder(_al, kode, toks, gols,
                                    imperatif=(_tanda_akhir.endswith(("!", "?"))))
            _hasil = _urut_aux(_hasil)   # [BUG4] negasi/auxiliar didepan predikat
            # [BUG2] chunk SUDAH merakit S-P-O-K — susun ulang dgn kaidah id,
            # jangan aturan SOV kode asli dua kali; klausa ber-konjungsi
            # dipisah dulu supaya penanda sambung tetap di tempat.
            if any(x[0] == "kata sambung" for x in _hasil):
                _kel, _cur = [], []
                for _x in _hasil:
                    if _x[0] == "kata sambung":
                        if _cur:
                            _kel += _reorder("id", [list(y) for y in _cur], target,
                                             apakah_tanya=apakah_tanya)
                            _cur = []
                        _kel.append(list(_x))
                    else:
                        _cur.append(list(_x))
                if _cur:
                    _kel += _reorder("id", [list(y) for y in _cur], target)
                return _kel
            return _reorder("id", [list(x) for x in _hasil], target,
                            apakah_tanya=apakah_tanya)

        if target == "id":
            kandidat_kal = []
            if titik:
                for sek in _nbest(kata, titik, atas=5):
                    kandidat_kal.append(_susun(sek))
                    # urutan polos hanya berlomba utk bahasa berorde dekat Indonesia
                    # (S-P-O); utk S-O-V [ja/ko] & V-S-O, aturan tata bahasa MENANG
                    # atas statistik korpus — kasus 'saya air minum' vs 'saya minum
                    # air': bigram 'air minum' kuat tapi urutan Indonesia wajib S-V-O
                    if kode not in SOV and kode not in VSO:
                        kandidat_kal.append(_demo_swap(sek))
            else:
                kandidat_kal.append(_susun(kata))
            # TAHAP-2 dekoder FRASA: beam segmentasi sumber -> unit frasa +
            # kombinasi padanan (skor LM Indonesia) + reorder akhir — kandidat
            # beam bersaing dgn baseline di skor yang sama [_skor_seq]
            # [tuning 2026-12-17] beam ja/ko DIAKTIFKAN: slot beam 4-kolom
            # dilewatkan ke _susun -> _chunk_reorder SEKALI [tanpa double-
            # reorder]; my tetap non-beam [beam mentah kalah struktur].
            if not (_chunk and kode == "my"):
                for kand_frasa in _beam_frasa(kode, toks, kata, jejak, target):
                    _kf = _susun(kand_frasa)
                    if _kf not in kandidat_kal:
                        kandidat_kal.append(_kf)
            kata = max(kandidat_kal, key=_skor_seq)
        else:
            kata = _reorder(kode, kata, target)
        kata = _rapikan_tumpang_tindih(kata, titik)   # anti-repetisi: padanan tumpang tindih/berulang
        # [GAYA] lapisan gaya bahasa: kosakata santai + peluluhan verba +
        # penguat 'sangat->banget' + partikel pragmatik (ya/dong/sih/...)
        # dari partikel nada bahasa sumber. Hanya target id & register
        # santai/gaul — mode 'baku' lewat tanpa satu pun perubahan.
        _mode_gaya = (gaya or os.environ.get("KATAID_GAYA") or os.environ.get("FRASA_GAYA") or "baku").strip().lower()
        if target == "id" and _mode_gaya in ("auto", "deteksi"):
            _mode_gaya = deteksi_register(kode, teks)
        if target == "id" and _mode_gaya in ("santai", "gaul"):
            try:
                try:
                    from .gaya_santai import deteksi_partikel_akhir, terapkan_gaya
                except ImportError:
                    from gaya_santai import deteksi_partikel_akhir, terapkan_gaya
            except ImportError:
                try:
                    from gaya_santai import deteksi_partikel_akhir, terapkan_gaya
                except ImportError:          # impor lokal-sibling [terpasang sbg paket]
                    import importlib.util as _ilu
                    _sp = _ilu.spec_from_file_location(
                        "gaya_santai", os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                    "gaya_santai.py"))
                    _mod = _ilu.module_from_spec(_sp)
                    _sp.loader.exec_module(_mod)
                    deteksi_partikel_akhir, terapkan_gaya = _mod.deteksi_partikel_akhir, _mod.terapkan_gaya
            _part = deteksi_partikel_akhir(kode, toks)
            kata = terapkan_gaya(kata, gaya=_mode_gaya, partikel_akhir=_part)
            if _mode_gaya == "santai":
                kata = _terapkan_sinonim_lisan(kata, tanya=bool(re.search(r"\?[.!?。！？\s]*$", (teks or "").strip())))
        baris_keluar = " ".join(x[1] for x in kata if x[1])
        if target == "en":
            baris_keluar = _poles_en(baris_keluar)
        if _tanda_akhir and baris_keluar and \
                baris_keluar[-1] not in ".,!?。！？":
            baris_keluar += _tanda_akhir    # [audit-2A] tempel kembali
        # [REPHRASE] penghalus kalimat Indonesia — deterministik, murni
        # aturan + statistik [mesin/rephrase.py]. Default ON;
        # kill-switch KATAID_REPHRASE=0 -> output mentah apa adanya.
        if target == "id" and os.environ.get("KATAID_REPHRASE", "1") != "0":
            try:
                try:
                    from .rephrase import haluskan
                except ImportError:
                    from rephrase import haluskan
                baris_keluar = haluskan(
                    baris_keluar,
                    tanya=("?" in (_tanda_akhir or "")) or bool(
                        re.search(r"\?[.!?。！？\s]*$", (teks or "").strip())))
            except Exception:
                pass    # penghalus gagal -> baris mentah tetap lolos
        keluar.append(baris_keluar)
    return "\n".join(x for x in keluar if x)


def romanisasi_baris(teks: str, kode: str) -> str:
    try:
        try:
            try:
                from .romanisasi import _romanize_local
            except ImportError:
                from romanisasi import _romanize_local
        except ImportError:
            from romanisasi import _romanize_local
        if kode == "ja":
            # kanji Jepang JANGAN jatuh ke jalur pinyin [Han = rute zh di
            # _romanize_local] — ubah dulu ke pembacaan kana lalu romanisasi
            try:
                t2, _g2, _k2, hira = _ja_baca(teks)
                teks = " ".join(h for h in hira if h) or teks
            except Exception:
                pass
        hasil = _romanize_local(teks)
        if kode == "zh":
            # buang bentuk rangkap pinyin ['wo men women' -> 'wo men'] —
            # bentuk gabungan = varian dari token sebelumnya
            s = hasil.split()
            bersih = []
            for i, w in enumerate(s):
                awalan = "".join(s[max(0, i - 2):i])
                if w == awalan and len(w) >= 4:
                    continue
                bersih.append(w)
            hasil = " ".join(bersih)
        return hasil
    except Exception:
        return teks
