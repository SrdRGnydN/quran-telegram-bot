#!/usr/bin/env python3
# quran_telegram_bot.py
# Enhanced Quran Telegram Bot
import os
import json
import logging
from typing import Optional
import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

TOKEN = os.getenv("BOT_TOKEN") or "PUT_YOUR_TOKEN_HERE"
QURAN_JSON = "quran.json"
FAVORITES_JSON = "favorites.json"
PROGRESS_JSON = "progress.json"

bot = telebot.TeleBot(TOKEN, parse_mode="Markdown")

# Utility to ensure JSON files exist
def ensure_file(path, default):
    if not os.path.exists(path):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(default, f, ensure_ascii=False, indent=2)

ensure_file(FAVORITES_JSON, {})
ensure_file(PROGRESS_JSON, {})

# Load quran data (expects list of suras)
try:
    with open(QURAN_JSON, "r", encoding="utf-8") as f:
        quran = json.load(f)
except Exception as e:
    logger.error("quran.json yüklenemedi. Lütfen aynı klasörde quran.json bulundurun. Hata: %s", e)
    quran = []

# Helper lookups
sura_by_number = {s['number']: s for s in quran} if quran else {}

def get_sura(number: int) -> Optional[dict]:
    return sura_by_number.get(number)

def build_verse_text(sura: dict, ayet_no: int):
    verse = sura['verses'][ayet_no-1]
    # verse is expected to be dict: { 'ar': '...', 'tr': '...' }
    ar = verse.get('ar') if isinstance(verse, dict) else None
    tr = verse.get('tr') if isinstance(verse, dict) else (verse if isinstance(verse, str) else "")
    text = f"*{sura.get('name_tr','')}* — {sura.get('name','')}\n"
    text += f"Ayet {ayet_no}\n\n"
    if ar:
        text += f"🇸🇦 *Arapça:*\n`{ar}`\n\n"
    text += f"🇹🇷 *Meal:*\n{tr}"
    return text

def make_verse_keyboard(sura_no:int, ayet_no:int):
    kb = InlineKeyboardMarkup()
    prev_a = max(1, ayet_no-1)
    # prev button
    kb.add(InlineKeyboardButton("⬅️ Önceki", callback_data=f"nav:{sura_no}:{prev_a}"),
           InlineKeyboardButton("Sonraki ➡️", callback_data=f"nav:{sura_no}:{min(ayet_no+1, len(get_sura(sura_no)['verses']))}"))
    # favorite and audio row
    kb.add(InlineKeyboardButton("⭐ Favorilere Ekle", callback_data=f"fav:{sura_no}:{ayet_no}"),
           InlineKeyboardButton("🔊 Dinle", callback_data=f"audio:{sura_no}:{ayet_no}"))
    return kb

# Commands
@bot.message_handler(commands=['start','help'])
def cmd_start(m):
    txt = ("Selam! Kur'an botuna hoş geldin.\n"
           "Komutlar:\n"
           "/sure <numara> - Sûre açar (örn. /sure 1)\n"
           "/ayet <sura>/<ayet> - Örn: /ayet 2/255\n"
           "/favoriler - Favori ayetlerin\n"
           "/devam - Kaldığın yerden devam\n"
           "/list - Sûre listesini göster")
    bot.reply_to(m, txt)

@bot.message_handler(commands=['list'])
def cmd_list(m):
    if not quran:
        bot.reply_to(m, "quran.json bulunamadı veya yüklenemedi.")
        return
    lines = []
    for s in quran:
        lines.append(f"{s['number']}. {s.get('name_tr','')} ({s.get('name')})")
    # chunk if long
    CHUNK = 50
    for i in range(0, len(lines), CHUNK):
        bot.send_message(m.chat.id, "\n".join(lines[i:i+CHUNK]))

@bot.message_handler(commands=['sure'])
def cmd_sure(m):
    try:
        param = m.text.split(maxsplit=1)[1]
        num = int(param)
    except Exception:
        bot.reply_to(m, "Kullanım: /sure <numara>. Örn: /sure 1")
        return
    sura = get_sura(num)
    if not sura:
        bot.reply_to(m, "Sûre bulunamadı.")
        return
    # send first ayet with keyboard
    text = build_verse_text(sura, 1)
    kb = make_verse_keyboard(num, 1)
    bot.send_message(m.chat.id, text, reply_markup=kb)

@bot.message_handler(commands=['ayet'])
def cmd_ayet(m):
    try:
        param = m.text.split(maxsplit=1)[1]
        parts = param.replace(' ', '').split('/')
        sura_no = int(parts[0])
        ayet_no = int(parts[1])
    except Exception:
        bot.reply_to(m, "Kullanım: /ayet <sura>/<ayet>. Örn: /ayet 2/255")
        return
    sura = get_sura(sura_no)
    if not sura:
        bot.reply_to(m, "Sûre bulunamadı.")
        return
    if ayet_no < 1 or ayet_no > len(sura['verses']):
        bot.reply_to(m, f"Geçersiz ayet. Bu sûrede {len(sura['verses'])} ayet var.")
        return
    text = build_verse_text(sura, ayet_no)
    kb = make_verse_keyboard(sura_no, ayet_no)
    bot.send_message(m.chat.id, text, reply_markup=kb)
    # save progress
    uid = str(m.from_user.id)
    try:
        with open(PROGRESS_JSON, 'r', encoding='utf-8') as f:
            prog = json.load(f)
    except:
        prog = {}
    prog[uid] = {'sure': sura_no, 'ayet': ayet_no}
    with open(PROGRESS_JSON, 'w', encoding='utf-8') as f:
        json.dump(prog, f, ensure_ascii=False, indent=2)

@bot.message_handler(commands=['favoriler'])
def cmd_favoriler(m):
    uid = str(m.from_user.id)
    try:
        with open(FAVORITES_JSON, 'r', encoding='utf-8') as f:
            fav = json.load(f)
    except:
        fav = {}
    items = fav.get(uid, [])
    if not items:
        bot.reply_to(m, "Favorilerin boş.")
        return
    for it in items:
        sr = get_sura(it['sure'])
        if not sr: continue
        if it.get('ayet'):
            text = build_verse_text(sr, it['ayet'])
            bot.send_message(m.chat.id, text)
    # optionally allow clearing favorites (not implemented here)

@bot.message_handler(commands=['devam'])
def cmd_devam(m):
    uid = str(m.from_user.id)
    try:
        with open(PROGRESS_JSON, 'r', encoding='utf-8') as f:
            prog = json.load(f)
    except:
        prog = {}
    if uid not in prog:
        bot.reply_to(m, "Henüz bir okumaya başlamadın.")
        return
    s_no = prog[uid]['sure']
    a_no = prog[uid]['ayet']
    sura = get_sura(s_no)
    if not sura:
        bot.reply_to(m, "Kayıtlı sûre artık bulunamadı.")
        return
    text = build_verse_text(sura, a_no)
    kb = make_verse_keyboard(s_no, a_no)
    bot.send_message(m.chat.id, text, reply_markup=kb)

# Callback handler for inline buttons
@bot.callback_query_handler(func=lambda call: True)
def callback_handler(call):
    data = call.data
    if data.startswith('nav:'):
        _, s_no, a_no = data.split(':')
        s_no = int(s_no); a_no = int(a_no)
        sura = get_sura(s_no)
        if not sura:
            bot.answer_callback_query(call.id, 'Sûre bulunamadı.')
            return
        text = build_verse_text(sura, a_no)
        kb = make_verse_keyboard(s_no, a_no)
        try:
            bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=kb)
        except Exception:
            bot.send_message(call.message.chat.id, text, reply_markup=kb)
        # save progress
        uid = str(call.from_user.id)
        try:
            with open(PROGRESS_JSON, 'r', encoding='utf-8') as f:
                prog = json.load(f)
        except:
            prog = {}
        prog[uid] = {'sure': s_no, 'ayet': a_no}
        with open(PROGRESS_JSON, 'w', encoding='utf-8') as f:
            json.dump(prog, f, ensure_ascii=False, indent=2)
        bot.answer_callback_query(call.id, 'Ayet gösteriliyor.')
    elif data.startswith('fav:'):
        _, s_no, a_no = data.split(':')
        s_no = int(s_no); a_no = int(a_no)
        uid = str(call.from_user.id)
        # load favorites
        try:
            with open(FAVORITES_JSON, 'r', encoding='utf-8') as f:
                fav = json.load(f)
        except:
            fav = {}
        if uid not in fav:
            fav[uid] = []
        # avoid duplicates
        if not any((item['sure']==s_no and item.get('ayet')==a_no) for item in fav[uid]):
            # store minimal info
            sr = get_sura(s_no)
            verse = sr['verses'][a_no-1]
            fav[uid].append({'sure': s_no, 'ayet': a_no})
            with open(FAVORITES_JSON, 'w', encoding='utf-8') as f:
                json.dump(fav, f, ensure_ascii=False, indent=2)
            bot.answer_callback_query(call.id, 'Favorilere eklendi ✅')
        else:
            bot.answer_callback_query(call.id, 'Zaten favorilerde.')
    elif data.startswith('audio:'):
        # attempt to send audio from known CDN (requires correct numbering and available files)
        _, s_no, a_no = data.split(':')
        s_no = int(s_no); a_no = int(a_no)
        # Example audio url pattern (may vary) - user can change to preferred reciter CDN
        audio_url = f"https://cdn.islamic.network/quran/audio/128/ar.alafasy/{s_no:03d}{'-'+str(a_no) if False else ''}.mp3"
        # Note: Many CDNs index by sura only or by global ayet id; adjust as needed.
        try:
            bot.send_audio(call.message.chat.id, audio_url)
            bot.answer_callback_query(call.id, 'Ses gönderiliyor…')
        except Exception as e:
            bot.answer_callback_query(call.id, 'Ses oynatılamadı. Sunucuda ses bulunmayabilir.')
    else:
        bot.answer_callback_query(call.id, 'Bilinmeyen işlem.')

if __name__ == '__main__':
    logger.info('Bot başlatılıyor...')
    try:
        bot.infinity_polling(timeout=60, long_polling_timeout=60)
    except KeyboardInterrupt:
        logger.info('Durduruldu.')
