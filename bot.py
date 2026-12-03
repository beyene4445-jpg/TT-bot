import os
import json
import html
import random
import requests
import telebot
import time
from telebot.types import ReplyKeyboardRemove
from flask import Flask, request, jsonify, Response
from threading import Thread, Lock
from datetime import datetime

# ─── Optional Gemini ───
try:
    import google.generativeai as genai
    GEMINI_LIB_AVAILABLE = True
except Exception:
    genai = None
    GEMINI_LIB_AVAILABLE = False

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
if GEMINI_LIB_AVAILABLE and GEMINI_API_KEY:
    try:
        genai.configure(api_key=GEMINI_API_KEY)
    except Exception:
        GEMINI_LIB_AVAILABLE = False

# ══════════════════════════════════════════════════════════════
# 🔑 CONFIG (Dynamic Environment JSON)
# ══════════════════════════════════════════════════════════════
DEFAULT_CONFIG = {
    "admin_ids": ["6120164042"],
    "interview_date": "ቀን በቅርቡ ይገለጻል (TBA)",
    "about_us": {
        "telegram": "https://t.me/TNT_fellowship",
        "instagram": "https://instagram.com/tnt_fellowship",
        "leaders": [],
        "team_days": "Every Tuesday 11:30 - 1:30 PM",
        "objectives": "Teaching and Training Team Objectives."
    },
    "messages": {
        "welcome_verse": "\"የእግዚአብሔር ሰው ፍጹምና ለበጎ ሥራ ሁሉ የተዘጋጀ ይሆን ዘንድ፥ የእግዚአብሔር መንፈስ ያለበት መጽሐፍ ሁሉ ለትምህርትና ለተግሣጽ ልብንም ለማቅናት በጽድቅም ላለው ምክር ደግሞ ይጠቅማል።\"\n— 2ኛ ጢሞቴዎስ 3፥16-17",
        "pass_written_verse": "\"ለእግዚአብሔር የቀረበውን ሥራ ሁሉ በጥንቃቄ አድርግ\" — 2 ጢሞቴዎስ 2:15",
        "pass_oral_verse": "\"የምታደርጉትን ሁሉ ለእግዚአብሔር እንደምታደርጉ ከልብ አድርጉ\" — ቆላስይስ 3:23",
        "fail_verse": "\"እኔ ስለ እናንተ ያሰብሁትን ምክር አውቃለሁ... የሰላም ምክር እንጂ የክፉ ምክር አይደለም\" — ኤርምያስ 29:11"
    }
}

try:
    USER_CONFIG = json.loads(os.environ.get("BOT_CONFIG", "{}"))
except Exception:
    USER_CONFIG = {}

# 👇 የአድሚን መለያዎች ሁልጊዜ ጽሑፍ (String) መሆናቸውን እና ክፍተት እንደሌላቸው እዚህ ጋር እናረጋግጣለን
ADMIN_IDS_RAW = USER_CONFIG.get("admin_ids", DEFAULT_CONFIG["admin_ids"])
ADMIN_IDS = [str(aid).strip() for aid in ADMIN_IDS_RAW] 

INTERVIEW_DATE = USER_CONFIG.get("interview_date", DEFAULT_CONFIG["interview_date"])
ABOUT_US = USER_CONFIG.get("about_us", DEFAULT_CONFIG["about_us"])
MESSAGES = USER_CONFIG.get("messages", DEFAULT_CONFIG["messages"])

TNT_BOT_TOKEN = os.environ.get("TNT_BOT_TOKEN", "9103369358:AAHvI_rX3-z0CdHnwAgm9Dd8Xlc15OT4zaI")
TNT_SHEET_URL = os.environ.get("TNT_SHEET_URL", "")

CURRENT_ACADEMIC_YEAR = str(datetime.utcnow().year)
REGION_OPTIONS = ["Tigray", "Afar", "Amhara", "Oromia", "Somali", "Benishangul-Gumuz", "Gambela", "Harari", "Sidama", "South West Ethiopia Peoples'", "Central Ethiopia", "South Ethiopia", "Addis Ababa", "Dire Dawa"]
ALL_TEAMS = ["Teaching and Training Team", "Prayer Mobilizer Team", "Guidance & Counseling Team", "Evangelism Mobilizer Team", "Worship Team", "Love Sharing Mobilizer Team", "Art and Literature Team", "Fundraising Team", "Natanim (Hospitality) Team", "Choir Team", "Digital Media Team"]

# ══════════════════════════════════════════════════════════════
# 🏢 Runtime
# ══════════════════════════════════════════════════════════════
class TnTBot:
    def __init__(self):
        self.bot = telebot.TeleBot(TNT_BOT_TOKEN)
        try: self.bot.remove_webhook()
        except: pass
        self.admin_ids = ADMIN_IDS
        self.user_db = {}
        self.lock = Lock()
        self.devo_cache = {"date": None, "text": None}
        self.devo_lock = Lock()
        self.local_backup_file = "/tmp/tnt_users.json"

    def is_admin(self, chat_id):
        # ሁለቱም ወገኖች ጽሑፍ መሆናቸውን እና ክፍተት እንደሌላቸው እያረጋገጥን እናወዳድራለን
        return str(chat_id).strip() in self.admin_ids

    def notify_admins(self, text):
        def _send():
            for aid in self.admin_ids:
                try: self.bot.send_message(aid, text, parse_mode='HTML')
                except Exception as e: print(f"Admin notify error: {e}")
        Thread(target=_send, daemon=True).start()

    def _save_local_backup(self):
        try:
            with self.lock: snap = {str(k): v for k, v in self.user_db.items()}
            with open(self.local_backup_file, "w", encoding="utf-8") as f:
                json.dump(snap, f, ensure_ascii=False)
        except: pass

    def _load_local_backup(self):
        try:
            if not os.path.exists(self.local_backup_file): return {}
            with open(self.local_backup_file, "r", encoding="utf-8") as f: data = json.load(f)
            return {str(k): v for k, v in data.items()}
        except: return {}

    def sheet_post(self, payload, timeout=10):
        if not TNT_SHEET_URL: 
            print("[TNT Error] TNT_SHEET_URL is not set.")
            return None
        try:
            r = requests.post(TNT_SHEET_URL, json=payload, timeout=timeout, headers={"Content-Type": "application/json"})
            if r.status_code >= 400:
                print(f"[TNT Error] Sheet POST HTTP {r.status_code}: {r.text[:200]}")
                return None
            return r.json()
        except Exception as e:
            print(f"[TNT Error] Sheet POST exception: {e}")
            return None

    def sheet_get(self, params, timeout=10):
        if not TNT_SHEET_URL: return None
        try:
            r = requests.get(TNT_SHEET_URL, params=params, timeout=timeout)
            if r.status_code >= 400: return None
            return r.json()
        except: return None

    def load_from_sheet(self):
        data = self.sheet_get({"action": "get_all_users"})
        sheet_loaded = {}
        if data and data.get("ok"):
            for u in data.get("users", []):
                cid = str(u.get("chat_id", "")).strip()
                if not cid: continue
                sheet_loaded[cid] = {
                    "username": u.get("username", "") or "",
                    "name": u.get("name", "") or "",
                    "year": u.get("year", "") or "",
                    "dept": u.get("dept", "") or "",
                    "region": u.get("region", "") or "",
                    "city": u.get("city", "") or "",
                    "phone": u.get("phone", "") or "",
                    "church": u.get("church", "") or "",
                    "previous_service": u.get("previous_service", "") or "",
                    "done": bool(u.get("done", False)),
                    "first_seen": str(u.get("first_seen", "") or ""),
                    "last_seen": str(u.get("last_seen", "") or ""),
                    "bot_opens": int(u.get("bot_opens") or 0),
                    "mini_app_opens": int(u.get("mini_app_opens") or 0),
                    "activity_dates": u.get("activity_dates", []) or [],
                    "fallback_team": u.get("fallback_team", "") or "",
                    "exam_status": u.get("exam_status", "Pending") or "Pending",
                    "parents_names": u.get("parents_names", "") or "",
                    "gift_of_teaching": u.get("gift_of_teaching", "") or "",
                    "previously_taught": u.get("previously_taught", "") or "",
                    "prev_church_team": u.get("prev_church_team", "") or "",
                    "academic_year": u.get("academic_year", "") or "",
                }
        local_loaded = self._load_local_backup()
        merged = dict(local_loaded)
        merged.update(sheet_loaded)
        with self.lock: self.user_db = merged

    def track(self, chat_id, source="bot", username=None):
        if chat_id is None: return
        cid = str(chat_id)
        now_iso = datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%S")
        today = datetime.utcnow().strftime("%Y-%m-%d")
        with self.lock:
            if cid not in self.user_db:
                self.user_db[cid] = {
                    "username": "", "name": "", "year": "", "dept": "", "region": "", "city": "", "phone": "", "church": "", "previous_service": "",
                    "done": False, "first_seen": now_iso, "last_seen": now_iso, "bot_opens": 0, "mini_app_opens": 0, "activity_dates": [],
                    "fallback_team": "", "exam_status": "Pending", "parents_names": "", "gift_of_teaching": "", "previously_taught": "", "prev_church_team": "",
                    "academic_year": CURRENT_ACADEMIC_YEAR
                }
            u = self.user_db[cid]
            u["last_seen"] = now_iso
            if username and not u.get("username"): u["username"] = username
            if source == "bot": u["bot_opens"] = int(u.get("bot_opens") or 0) + 1
            elif source == "mini_app": u["mini_app_opens"] = int(u.get("mini_app_opens") or 0) + 1
            if today not in u.get("activity_dates", []): u.setdefault("activity_dates", []).append(today)
        self._save_local_backup()

    def get_devotion(self):
        today = datetime.utcnow().strftime("%Y-%m-%d")
        with self.devo_lock:
            if self.devo_cache["date"] == today and self.devo_cache["text"]: return self.devo_cache["text"]
        text = None
        if GEMINI_LIB_AVAILABLE:
            try:
                model = genai.GenerativeModel("gemini-1.5-flash")
                resp = model.generate_content("Give ONE short Bible verse with reference and a 1-sentence reflection. Under 30 words.")
                if resp and getattr(resp, "text", None): text = resp.text.strip()
            except: pass
        if not text:
            text = random.choice([
                "\"Whatever you do, work at it with all your heart.\" — Colossians 3:23",
                "\"Go and make disciples of all nations.\" — Matthew 28:19",
                "\"Be still, and know that I am God.\" — Psalm 46:10",
            ])
        with self.devo_lock:
            self.devo_cache["date"] = today
            self.devo_cache["text"] = text
        return text

tnt_bot = TnTBot()
app = Flask(__name__)

# ══════════════════════════════════════════════════════════════
# 🌐 HTML Builder (Modern UI)
# ══════════════════════════════════════════════════════════════
def _build_region_options():
    return "\n".join([f'<option value="{html.escape(r)}">{html.escape(r)}</option>' for r in REGION_OPTIONS])

def _build_fallback_options():
    return "\n".join([f'<option value="{html.escape(t)}">{html.escape(t)}</option>' for t in ALL_TEAMS if t != "Teaching and Training Team"])

def _build_leaders_html():
    return "".join([f'<p class="text-xs text-slate-300">• {html.escape(l["name"])}: <span class="font-mono text-emerald-400">{html.escape(l["phone"])}</span></p>' for l in ABOUT_US.get("leaders", [])])

def build_mini_app_html():
    region_html = _build_region_options()
    fallback_html = _build_fallback_options()
    leaders_html = _build_leaders_html()
    objectives_html = html.escape(ABOUT_US.get("objectives", ""))
    
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>T&T Hub</title>
<script src="https://telegram.org/js/telegram-web-app.js"></script>
<script src="https://cdn.tailwindcss.com"></script>
<style>
.hero-gradient{{background:linear-gradient(135deg,#059669 0%,#10b981 50%,#34d399 100%)}}
.card-hover{{transition:all .25s ease}}
.card-hover:active{{transform:scale(.96)}}
.dev-credit{{font-family:'Lucida Calligraphy','Segoe Script',cursive;color:#1E90FF;font-weight:bold}}
@keyframes slide-up{{from{{transform:translateY(20px);opacity:0}}to{{transform:translateY(0);opacity:1}}}}
.animate-slide-up{{animation:slide-up .35s ease-out}}
.spinner {{
  border: 3px solid rgba(255, 255, 255, 0.3);
  border-top-color: #fff;
  border-radius: 50%;
  width: 20px;
  height: 20px;
  animation: spin 0.8s linear infinite;
  display: inline-block;
  vertical-align: middle;
}}
@keyframes spin {{ to {{ transform: rotate(360deg); }} }}
</style>
</head>
<body class="bg-slate-900 text-slate-100 min-h-screen pb-20 font-sans selection:bg-emerald-500 selection:text-white">

<!-- SUCCESS OVERLAY -->
<div id="success-overlay" class="hidden fixed inset-0 z-[999] flex items-center justify-center bg-slate-900/80 backdrop-blur-sm">
<div class="bg-slate-800 border-2 border-emerald-500 rounded-3xl p-8 mx-6 max-w-sm text-center shadow-2xl">
<div class="w-20 h-20 rounded-full bg-emerald-500 flex items-center justify-center text-4xl mx-auto mb-4">✅</div>
<h3 class="text-lg font-bold text-emerald-400 mb-1">Submitted Successfully!</h3>
<p class="text-xs text-slate-400">Your data is received.</p>
</div>
</div>

<!-- HEADER -->
<div class="hero-gradient p-5 text-center sticky top-0 z-50 shadow-xl">
<div class="flex items-center justify-center space-x-2">
<span class="text-2xl">🎯</span>
<h1 class="text-lg font-extrabold text-white">Teaching & Training Team</h1>
</div>
<p class="text-[11px] text-emerald-100 mt-0.5 italic">"Growing in the Word, serving the Body."</p>
<p class="dev-credit text-xs mt-1">💻 Halaale Tech</p>
</div>

<div class="max-w-md mx-auto p-4 space-y-4">

<!-- MENU -->
<div id="view-menu" class="space-y-4">
<div class="hero-gradient rounded-2xl p-5 shadow-lg animate-slide-up">
<p class="text-xs text-emerald-100 mb-1">✨ Welcome</p>
<h2 class="text-base font-bold text-white mb-1">T&T Hub</h2>
<p class="text-[11px] text-emerald-100/90">Find all services in one place.</p>
</div>
<div class="grid grid-cols-2 gap-3">
<button onclick="switchView('register')" class="card-hover bg-slate-800 border border-slate-700 p-4 rounded-2xl text-center shadow-lg"><span class="text-3xl">📝</span><span class="text-xs font-bold text-emerald-300 block mt-2">Registration</span></button>
<button onclick="switchView('myinfo')" class="card-hover bg-slate-800 border border-slate-700 p-4 rounded-2xl text-center shadow-lg"><span class="text-3xl">👤</span><span class="text-xs font-bold text-emerald-300 block mt-2">My Info</span></button>
<button onclick="switchView('team')" class="card-hover bg-slate-800 border border-slate-700 p-4 rounded-2xl text-center shadow-lg"><span class="text-3xl">👥</span><span class="text-xs font-bold text-emerald-300 block mt-2">T&T Team</span></button>
<button onclick="switchView('team-reg')" class="card-hover bg-slate-800 border border-emerald-500 p-4 rounded-2xl text-center shadow-lg"><span class="text-3xl">✍️</span><span class="text-xs font-bold text-emerald-300 block mt-2">Apply TT</span></button>
<button onclick="switchView('about')" class="card-hover bg-slate-800 border border-slate-700 p-4 rounded-2xl text-center shadow-lg"><span class="text-3xl">ℹ️</span><span class="text-xs font-bold text-emerald-300 block mt-2">About Us</span></button>
<button onclick="switchView('bible')" class="card-hover bg-slate-800 border border-slate-700 p-4 rounded-2xl text-center shadow-lg"><span class="text-3xl">📖</span><span class="text-xs font-bold text-emerald-300 block mt-2">Devotion</span></button>
<button onclick="switchView('chat_hub')" class="card-hover bg-slate-800 border border-slate-700 p-4 rounded-2xl text-center shadow-lg col-span-2"><span class="text-3xl">💬</span><span class="text-xs font-bold text-emerald-300 block mt-2">Ask, Idea & Prayer</span></button>
</div>
</div>

<!-- REGISTER (General) -->
<div id="view-register" class="hidden bg-slate-800 rounded-2xl shadow-xl p-5 border border-slate-700 space-y-4 animate-slide-up">
<div class="flex items-center justify-between border-b border-slate-700 pb-3">
<h2 class="text-base font-bold text-emerald-400">📝 Member Registration</h2>
<button onclick="switchView('menu')" class="text-xs bg-slate-700 px-3 py-1.5 rounded-lg">← Back</button>
</div>
<form id="regForm" class="space-y-3">
<div><label class="block text-xs mb-1">Full Name</label><input type="text" id="reg_name" required class="w-full bg-slate-700 rounded-xl px-3 py-2 text-sm"></div>
<div><label class="block text-xs mb-1">Year of Study</label><select id="reg_year" class="w-full bg-slate-700 rounded-xl px-3 py-2 text-sm">
<option>Remedial</option><option>Freshman</option><option>1st Year</option><option>2nd Year</option><option>3rd Year</option><option>4th Year</option><option>GC</option>
</select></div>
<div><label class="block text-xs mb-1">Department</label><input type="text" id="reg_dept" required class="w-full bg-slate-700 rounded-xl px-3 py-2 text-sm"></div>
<div><label class="block text-xs mb-1">Region</label><select id="reg_region" required class="w-full bg-slate-700 rounded-xl px-3 py-2 text-sm"><option value="">Select Region</option>{region_html}</select></div>
<div><label class="block text-xs mb-1">City / Woreda</label><input type="text" id="reg_city" required class="w-full bg-slate-700 rounded-xl px-3 py-2 text-sm"></div>
<div><label class="block text-xs mb-1">Phone</label><input type="tel" id="reg_phone" required class="w-full bg-slate-700 rounded-xl px-3 py-2 text-sm"></div>
<div><label class="block text-xs mb-1">Church</label><input type="text" id="reg_church" required class="w-full bg-slate-700 rounded-xl px-3 py-2 text-sm"></div>
<div><label class="block text-xs mb-1">Previous Service</label><input type="text" id="reg_previous_service" placeholder="e.g. Worship team, Prayer team..." class="w-full bg-slate-700 rounded-xl px-3 py-2 text-sm"></div>
<button type="submit" id="regSubmitBtn" class="w-full bg-gradient-to-r from-emerald-600 to-teal-600 text-white font-bold py-3 rounded-xl text-sm flex justify-center items-center">✅ Complete Registration</button>
</form>
</div>

<!-- MY INFO -->
<div id="view-myinfo" class="hidden bg-slate-800 rounded-2xl shadow-xl p-5 border border-slate-700 space-y-4 animate-slide-up">
<div class="flex items-center justify-between border-b border-slate-700 pb-3">
<h2 class="text-base font-bold text-emerald-400">👤 My Info & Result</h2>
<button onclick="switchView('menu')" class="text-xs bg-slate-700 px-3 py-1.5 rounded-lg">← Back</button>
</div>
<div id="myinfo-content" class="text-sm space-y-2 text-slate-300"><p class="text-slate-400 text-center py-6">Loading...</p></div>
</div>

<!-- T&T TEAM -->
<div id="view-team" class="hidden space-y-4 animate-slide-up">
<div class="flex items-center justify-between bg-slate-800 p-3 rounded-xl border border-slate-700">
<h2 class="text-sm font-bold text-emerald-400">👥 T&T Team</h2>
<button onclick="switchView('menu')" class="text-xs bg-slate-700 px-3 py-1.5 rounded-lg">← Back</button>
</div>
<div class="bg-slate-800 border border-slate-700 p-4 rounded-xl space-y-2">
<h3 class="text-xs font-bold text-emerald-300">Objectives</h3>
<p class="text-[11px] text-slate-400 leading-relaxed whitespace-pre-line">{objectives_html}</p>
<p class="text-xs font-bold text-indigo-300 mt-3">🗓 Meeting day: {html.escape(ABOUT_US.get("team_days", ""))}</p>
</div>
</div>

<!-- ABOUT -->
<div id="view-about" class="hidden space-y-4 animate-slide-up">
<div class="flex items-center justify-between bg-slate-800 p-3 rounded-xl border border-slate-700">
<h2 class="text-sm font-bold text-emerald-400">ℹ️ About Us</h2>
<button onclick="switchView('menu')" class="text-xs bg-slate-700 px-3 py-1.5 rounded-lg">← Back</button>
</div>
<div class="bg-slate-800 border border-slate-700 p-4 rounded-xl space-y-3 text-sm text-slate-300">
<p class="font-bold text-emerald-300">Social Media</p>
<p class="text-xs">Telegram: <a href="{html.escape(ABOUT_US.get('telegram', ''))}" class="text-blue-400" target="_blank">@TNT_fellowship</a></p>
<p class="text-xs">Instagram: <a href="{html.escape(ABOUT_US.get('instagram', ''))}" class="text-blue-400" target="_blank">@tnt_fellowship</a></p>
<p class="font-bold text-emerald-300 mt-4">Leaders</p>
{leaders_html}
<p class="font-bold text-emerald-300 mt-4">Team Days</p>
<p class="text-xs">{html.escape(ABOUT_US.get("team_days", ""))}</p>
</div>
</div>

<!-- BIBLE -->
<div id="view-bible" class="hidden bg-slate-800 rounded-2xl p-5 border border-slate-700 space-y-4 animate-slide-up">
<div class="flex items-center justify-between border-b border-slate-700 pb-3">
<h2 class="text-base font-bold text-emerald-400">📖 Daily Devotion</h2>
<button onclick="switchView('menu')" class="text-xs bg-slate-700 px-3 py-1.5 rounded-lg">← Back</button>
</div>
<p id="devotionText" class="italic text-sm p-4 bg-slate-900/40 rounded-xl text-center">Loading...</p>
</div>

<!-- APPLY TT -->
<div id="view-team-reg" class="hidden bg-slate-800 rounded-2xl p-5 border border-slate-700 space-y-4 animate-slide-up">
<div class="flex items-center justify-between border-b border-slate-700 pb-3">
<h2 class="text-sm font-bold text-emerald-400">🎯 Apply TT</h2>
<button onclick="switchView('menu')" class="text-xs bg-slate-700 px-3 py-1.5 rounded-lg">← Back</button>
</div>
<div id="team-reg-form-wrap">
<div class="bg-amber-900/30 border-2 border-amber-500/60 rounded-xl p-4">
<p class="text-sm font-bold text-amber-300 mb-2">⚠️ Important Notice</p>
<p class="text-[11px] text-amber-200 leading-relaxed">
Applicants must pass <b>BOTH</b> the Written Exam and the Oral Interview to become a member. If you fail either, you will be assigned to your chosen fallback team.
</p>
</div>
<form id="teamRegForm" class="space-y-4 mt-4">

<!-- BASIC INFO GROUP -->
<div class="space-y-3 bg-slate-900/30 p-4 rounded-2xl border border-slate-700/50">
<div><label class="block text-xs mb-1">Full Name</label><input type="text" id="t_name" required class="w-full bg-slate-700 rounded-xl px-3 py-2 text-sm"></div>
<div><label class="block text-xs mb-1">Year of Study</label><select id="t_year" class="w-full bg-slate-700 rounded-xl px-3 py-2 text-sm">
<option>Remedial</option><option>Freshman</option><option>1st Year</option><option>2nd Year</option><option>3rd Year</option><option>4th Year</option><option>GC</option>
</select></div>
<div><label class="block text-xs mb-1">Department / Stream</label><input type="text" id="t_dept" required class="w-full bg-slate-700 rounded-xl px-3 py-2 text-sm"></div>
<div><label class="block text-xs mb-1">Region / Killil</label><select id="t_region" required class="w-full bg-slate-700 rounded-xl px-3 py-2 text-sm"><option value="">Select Region</option>{region_html}</select></div>
<div><label class="block text-xs mb-1">City / Town</label><input type="text" id="t_city" required class="w-full bg-slate-700 rounded-xl px-3 py-2 text-sm"></div>
<div><label class="block text-xs mb-1">Phone Number</label><input type="tel" id="t_phone" required class="w-full bg-slate-700 rounded-xl px-3 py-2 text-sm"></div>
<div><label class="block text-xs mb-1">Church</label><input type="text" id="t_church" required class="w-full bg-slate-700 rounded-xl px-3 py-2 text-sm"></div>
<div><label class="block text-xs mb-1">Previous Service</label><input type="text" id="t_previous_service" placeholder="e.g. Worship team, Prayer team..." class="w-full bg-slate-700 rounded-xl px-3 py-2 text-sm"></div>
</div>

<!-- T&T EXTRA INFO (Modern Box) -->
<div class="bg-slate-900/60 p-4 rounded-2xl border border-emerald-500/30 space-y-3 shadow-inner">
<p class="text-sm font-bold text-emerald-300 flex items-center"><span class="mr-2">🌟</span> T&T Extra Info</p>
<div><label class="block text-xs mb-1">Dad's and Mam's name in fellowship</label><input type="text" id="t_parents_names" class="w-full bg-slate-700 rounded-xl px-3 py-2 text-sm"></div>
<div><label class="block text-xs mb-1">Do you have a gift of teaching or preaching?</label><select id="t_gift_of_teaching" class="w-full bg-slate-700 rounded-xl px-3 py-2 text-sm"><option value="No">No</option><option value="Yes">Yes</option></select></div>
<div><label class="block text-xs mb-1">Have you previously taught or preached?</label><select id="t_previously_taught" class="w-full bg-slate-700 rounded-xl px-3 py-2 text-sm"><option value="No">No</option><option value="Yes">Yes</option></select></div>
<div><label class="block text-xs mb-1">Previous church serving team</label><input type="text" id="t_prev_church_team" placeholder="e.g. Choir, Ushering..." class="w-full bg-slate-700 rounded-xl px-3 py-2 text-sm"></div>
</div>

<!-- FALLBACK TEAM (Modern Box) -->
<div class="bg-amber-900/20 p-4 rounded-2xl border border-amber-500/30 space-y-3 shadow-inner">
<p class="text-sm font-bold text-amber-300 flex items-center"><span class="mr-2">🔄</span> Fallback Team</p>
<div><label class="block text-xs mb-1 text-amber-100/70">Choose your alternative team (1st choice):</label>
<select id="t_fallback_team" required class="w-full bg-slate-700 rounded-xl px-3 py-2 text-sm"><option value="">— Select —</option>{fallback_html}</select>
</div>
</div>

<button type="submit" id="teamSubmitBtn" class="w-full bg-indigo-600 hover:bg-indigo-500 text-white font-bold py-3 rounded-xl text-sm mt-2 flex justify-center items-center transition-colors">🚀 Apply for T&T</button>
</form>
</div>
<div id="team-reg-done" class="hidden bg-slate-900/50 p-5 rounded-xl border border-slate-700 text-center space-y-4">
<h3 class="text-lg font-bold text-emerald-400">✅ Application Received</h3>
<p class="text-sm text-slate-300">Please wait for leaders to contact you. Check your result in <b>My Info</b>.</p>
</div>
</div>

<!-- CHAT HUB -->
<div id="view-chat_hub" class="hidden bg-slate-800 rounded-2xl p-5 border border-slate-700 space-y-4 animate-slide-up">
<div class="flex items-center justify-between border-b border-slate-700 pb-3">
<h2 class="text-base font-bold text-emerald-400">💬 Ask, Idea & Prayer</h2>
<button onclick="switchView('menu')" class="text-xs bg-slate-700 px-3 py-1.5 rounded-lg">← Back</button>
</div>
<div class="space-y-3">
<button onclick="openChatForm('ask')" class="w-full bg-slate-700 p-4 rounded-xl text-left"><p class="text-sm font-bold text-blue-300">❓ Ask a Question</p></button>
<button onclick="openChatForm('idea')" class="w-full bg-slate-700 p-4 rounded-xl text-left"><p class="text-sm font-bold text-amber-300">💡 Give an Idea</p></button>
<button onclick="openChatForm('prayer')" class="w-full bg-slate-700 p-4 rounded-xl text-left"><p class="text-sm font-bold text-emerald-300">🙏 Prayer Request</p></button>
</div>
</div>

<!-- CHAT FORM -->
<div id="view-chat_form" class="hidden bg-slate-800 rounded-2xl p-5 border border-slate-700 space-y-4 animate-slide-up">
<div class="flex items-center justify-between border-b border-slate-700 pb-3">
<h2 id="chat-form-title" class="text-base font-bold text-indigo-400">💬 Send Message</h2>
<button onclick="switchView('chat_hub')" class="text-xs bg-slate-700 px-3 py-1.5 rounded-lg">← Back</button>
</div>
<form id="chatForm" class="space-y-4">
<input type="hidden" id="chat_type_hidden">
<div><label class="block text-xs mb-1">📱 Phone (Optional)</label><input type="tel" id="chat_phone" class="w-full bg-slate-700 rounded-xl px-3 py-2 text-sm"></div>
<div><label class="block text-xs mb-1">💬 Telegram Username (Optional)</label><input type="text" id="chat_telegram" class="w-full bg-slate-700 rounded-xl px-3 py-2 text-sm"></div>
<div><label class="block text-xs mb-1">Your Message</label><textarea id="chat_message" rows="4" required class="w-full bg-slate-700 rounded-xl px-3 py-2 text-sm"></textarea></div>
<button type="submit" id="chatSubmitBtn" class="w-full bg-indigo-600 text-white font-bold py-3 rounded-xl text-sm flex justify-center items-center">📤 Send</button>
</form>
</div>

</div>

<script>
const tg = window.Telegram?.WebApp;
if (tg) {{ tg.ready(); tg.expand(); }}
let userId = null, username = null;

function readTelegramUser() {{
    const tgUser = tg?.initDataUnsafe?.user;
    if (tgUser?.id) {{ userId = String(tgUser.id); username = tgUser.username || null; return true; }}
    return false;
}}
function getOrCreateLocalId() {{
    try {{
        let lid = localStorage.getItem('tnt_local_id');
        if (!lid) {{ lid = 'local_' + Date.now() + '_' + Math.random().toString(36).substring(2,11); localStorage.setItem('tnt_local_id', lid); }}
        return lid;
    }} catch (e) {{ return 'session_' + Date.now() + '_' + Math.random().toString(36).substring(2,11); }}
}}
readTelegramUser();
setTimeout(() => {{ if (!userId) userId = getOrCreateLocalId(); }}, 3000);

function cacheUser(u) {{ try {{ if (userId) localStorage.setItem('tnt_user_' + userId, JSON.stringify(u)); }} catch (e) {{}} }}
function readCachedUser() {{ try {{ const r = userId && localStorage.getItem('tnt_user_' + userId); return r ? JSON.parse(r) : null; }} catch (e) {{ return null; }} }}

const VIEWS = ['menu','register','myinfo','team','about','bible','team-reg','chat_hub','chat_form'];
function esc(s) {{ return String(s ?? '').replace(/[&<>"']/g, c => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[c])); }}
function switchView(v) {{
    VIEWS.forEach(x => {{ const el = document.getElementById('view-' + x); if (el) el.classList.add('hidden'); }});
    const target = document.getElementById('view-' + v);
    if (!target) return;
    target.classList.remove('hidden');
    window.scrollTo({{ top: 0, behavior: 'smooth' }});
    if (v === 'myinfo') loadMyInfo();
    else if (v === 'bible') loadDailyDevotion();
}}
async function postData(p) {{
    const res = await fetch('/api/submit', {{ method: 'POST', headers: {{ 'Content-Type': 'application/json' }}, body: JSON.stringify(p) }});
    if (!res.ok) throw new Error('Request failed ' + res.status);
    return res.json();
}}
function showSuccess(cb) {{
    const o = document.getElementById('success-overlay');
    o.classList.remove('hidden');
    setTimeout(() => {{ o.classList.add('hidden'); if (cb) cb(); }}, 2000);
}}

function toggleLoading(btnId, isLoading, originalText) {{
    const btn = document.getElementById(btnId);
    if (!btn) return;
    if (isLoading) {{
        btn.disabled = true;
        btn.innerHTML = `<div class="spinner mr-2"></div> ⏳ Processing...`;
        btn.classList.add('opacity-80', 'cursor-not-allowed');
    }} else {{
        btn.disabled = false;
        btn.innerHTML = originalText;
        btn.classList.remove('opacity-80', 'cursor-not-allowed');
    }}
}}

async function loadDailyDevotion() {{
    try {{
        const res = await fetch('/api/daily-devotion');
        const data = await res.json();
        document.getElementById('devotionText').innerText = '📖 ' + data.devotion;
    }} catch (e) {{ document.getElementById('devotionText').innerText = '📖 "Be still, and know that I am God." — Psalm 46:10'; }}
}}

async function loadMyInfo() {{
    const c = document.getElementById('myinfo-content');
    c.innerHTML = '<p class="text-slate-400 text-center py-4">Fetching...</p>';
    if (!userId) userId = getOrCreateLocalId();
    try {{
        const res = await fetch('/api/get_result?chat_id=' + encodeURIComponent(userId));
        const data = await res.json();
        const cached = readCachedUser() || {{}};
        let prof = '';
        if (data.status === 'success' || cached.name) {{
            const nm = data.name || cached.name || '';
            const ph = data.phone || cached.phone || '';
            const yr = cached.year || '';
            const dp = cached.dept || '';
            prof = `<div class="space-y-2 bg-slate-700/30 p-4 rounded-xl mb-2">
                <p><strong>👤 Name:</strong> ${{esc(nm)}}</p>
                ${{yr ? '<p><strong>🎓 Year:</strong> ' + esc(yr) + '</p>' : ''}}
                ${{dp ? '<p><strong>🏢 Dept:</strong> ' + esc(dp) + '</p>' : ''}}
                <p><strong>📱 Phone:</strong> ${{esc(ph)}}</p>
            </div>`;
        }}
        let resultHtml = '';
        if (data.status === 'not_found' && !cached.name) {{
            c.innerHTML = '<p class="text-amber-400 text-center">You haven\\'t registered yet.</p>';
            return;
        }}
        const st = data.exam_status || 'Pending';
        if (st === 'Passed') {{
            resultHtml = `<div class="text-center bg-emerald-900/30 p-4 rounded-xl border border-emerald-500/50">
                <p class="text-emerald-400 font-bold text-lg">🎉 You Passed!</p>
                <p class="text-xs text-slate-300 mt-2">You are now an official member of the T&T Team.</p>
            </div>`;
        }} else if (st === 'Written_Passed') {{
            resultHtml = `<div class="text-center bg-blue-900/30 p-4 rounded-xl border border-blue-500/50">
                <p class="text-blue-400 font-bold text-lg">📝 Written Exam Passed!</p>
                <p class="text-xs text-slate-300 mt-2">Oral Interview Date: <b>${{esc(data.interview_date || 'TBA')}}</b></p>
                <p class="text-xs text-slate-400 mt-1">Please prepare for your oral interview.</p>
            </div>`;
        }} else if (st === 'Failed') {{
            resultHtml = `<div class="text-center bg-red-900/30 p-4 rounded-xl border border-red-500/50">
                <p class="text-red-400 font-bold text-lg">❌ Exam Not Passed</p>
                <p class="text-xs text-slate-300 mt-2">Assigned to: <b>${{esc(data.fallback_team || '—')}}</b></p>
            </div>`;
        }} else if (data.status === 'success') {{
            resultHtml = `<p class="text-yellow-400 font-bold text-center bg-yellow-900/30 p-3 rounded-xl">⏳ Waiting for written exam results...</p>`;
        }} else {{
            resultHtml = '<p class="text-slate-400 text-center text-xs">Not applied for T&T yet.</p>';
        }}
        c.innerHTML = prof + resultHtml;
    }} catch (e) {{
        c.innerHTML = '<p class="text-red-400 text-center">Error loading.</p>';
    }}
}}

function openChatForm(kind) {{
    document.getElementById('chat_type_hidden').value = kind;
    document.getElementById('chat-form-title').innerText = kind === 'ask' ? '❓ Ask Question' : (kind === 'idea' ? '💡 Give Idea' : '🙏 Prayer Request');
    switchView('chat_form');
}}

document.getElementById('chatForm').addEventListener('submit', async (e) => {{
    e.preventDefault();
    if (!userId) userId = getOrCreateLocalId();
    
    toggleLoading('chatSubmitBtn', true, '📤 Send');
    
    try {{
        await postData({{
            type: 'chat_hub', chat_id: userId, username,
            chat_type: document.getElementById('chat_type_hidden').value,
            message: document.getElementById('chat_message').value,
            contact_phone: document.getElementById('chat_phone').value,
            contact_telegram: document.getElementById('chat_telegram').value
        }});
        showSuccess(() => switchView('menu'));
    }} catch (error) {{
        alert('Failed to send message. Please check your internet connection.');
    }} finally {{
        toggleLoading('chatSubmitBtn', false, '📤 Send');
    }}
}});

document.getElementById('regForm').addEventListener('submit', async (e) => {{
    e.preventDefault();
    if (!userId) userId = getOrCreateLocalId();
    const data = {{
        name: document.getElementById('reg_name').value,
        year: document.getElementById('reg_year').value,
        dept: document.getElementById('reg_dept').value,
        region: document.getElementById('reg_region').value,
        city: document.getElementById('reg_city').value,
        phone: document.getElementById('reg_phone').value,
        church: document.getElementById('reg_church').value,
        previous_service: document.getElementById('reg_previous_service').value
    }};
    
    toggleLoading('regSubmitBtn', true, '✅ Complete Registration');
    
    try {{
        await postData({{ type: 'registration', chat_id: userId, username, ...data }});
        cacheUser(data);
        showSuccess(() => switchView('menu'));
    }} catch (e) {{ 
        alert('Registration failed. Please try again.'); 
    }} finally {{
        toggleLoading('regSubmitBtn', false, '✅ Complete Registration');
    }}
}});

document.getElementById('teamRegForm').addEventListener('submit', async (e) => {{
    e.preventDefault();
    if (!userId) userId = getOrCreateLocalId();
    const payload = {{
        type: 'team_registration', chat_id: userId, username,
        team_key: 'team_3',
        name: document.getElementById('t_name').value,
        year: document.getElementById('t_year').value,
        dept: document.getElementById('t_dept').value,
        region: document.getElementById('t_region').value,
        city: document.getElementById('t_city').value,
        phone: document.getElementById('t_phone').value,
        church: document.getElementById('t_church').value,
        previous_service: document.getElementById('t_previous_service').value,
        parents_names: document.getElementById('t_parents_names').value,
        gift_of_teaching: document.getElementById('t_gift_of_teaching').value,
        previously_taught: document.getElementById('t_previously_taught').value,
        prev_church_team: document.getElementById('t_prev_church_team').value,
        fallback_team: document.getElementById('t_fallback_team').value
    }};
    
    toggleLoading('teamSubmitBtn', true, '🚀 Apply for T&T');
    
    try {{
        await postData(payload);
        cacheUser(payload);
        document.getElementById('team-reg-form-wrap').classList.add('hidden');
        document.getElementById('team-reg-done').classList.remove('hidden');
    }} catch (e) {{ 
        alert('Application failed. Please try again.'); 
    }} finally {{
        toggleLoading('teamSubmitBtn', false, '🚀 Apply for T&T');
    }}
}});

document.addEventListener('DOMContentLoaded', () => {{
    readTelegramUser();
    if (!userId) userId = getOrCreateLocalId();
    switchView('menu');
}});
</script>
</body>
</html>
"""

MINI_APP_HTML = build_mini_app_html()

# ══════════════════════════════════════════════════════════════
# 🌐 FLASK ROUTES
# ══════════════════════════════════════════════════════════════
@app.route('/')
def home():
    return Response(MINI_APP_HTML, mimetype='text/html; charset=utf-8')

@app.route('/api/daily-devotion', methods=['GET'])
def devotion():
    try:
        return jsonify({"date": datetime.utcnow().strftime("%Y-%m-%d"), "devotion": tnt_bot.get_devotion()})
    except Exception:
        return jsonify({"date": "", "devotion": "Be still, and know that I am God. — Psalm 46:10"})

@app.route('/api/get_result', methods=['GET'])
def get_result():
    cid = request.args.get('chat_id')
    if not cid: return jsonify({"status": "error", "message": "Missing ID"}), 400
    with tnt_bot.lock:
        user = tnt_bot.user_db.get(str(cid))
    if not user: return jsonify({"status": "not_found"})
    return jsonify({
        "status": "success",
        "name": user.get("name", ""),
        "phone": user.get("phone", ""),
        "year": user.get("year", ""),
        "dept": user.get("dept", ""),
        "exam_status": user.get("exam_status", "Pending"),
        "fallback_team": user.get("fallback_team", ""),
        "interview_date": INTERVIEW_DATE,
    })

@app.route('/api/submit', methods=['POST'])
def submit():
    d = request.get_json(silent=True) or {}
    sub_type = d.get('type')
    cid = str(d.get('chat_id', ''))
    username = d.get('username', 'web_user')
    if not cid: return jsonify({"status": "error", "message": "Missing ID"}), 400

    tnt_bot.track(cid, source="mini_app", username=username)
    now_year = CURRENT_ACADEMIC_YEAR

    if sub_type == 'registration':
        with tnt_bot.lock:
            ex = tnt_bot.user_db.get(cid, {})
            ex.update({
                "name": d.get('name', ''), "year": d.get('year', ''),
                "dept": d.get('dept', ''), "region": d.get('region', ''),
                "city": d.get('city', ''), "phone": d.get('phone', ''),
                "church": d.get('church', ''), "previous_service": d.get('previous_service', ''),
                "done": True, "academic_year": now_year
            })
            ex.setdefault("first_seen", datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%S"))
            ex["last_seen"] = datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%S")
            ex.setdefault("username", username)
            ex.setdefault("exam_status", "Pending")
            tnt_bot.user_db[cid] = ex
        tnt_bot.sheet_post({"action": "upsert_user", "chat_id": cid, **ex})

    elif sub_type in ('team_registration', 'register_exam_candidate'):
        with tnt_bot.lock:
            ex = tnt_bot.user_db.get(cid, {})
            ex.update({
                "name": d.get('name', ''), "year": d.get('year', ''),
                "dept": d.get('dept', ''), "region": d.get('region', ''),
                "city": d.get('city', ''), "phone": d.get('phone', ''),
                "church": d.get('church', ''), "previous_service": d.get('previous_service', ''),
                "parents_names": d.get('parents_names', ''),
                "gift_of_teaching": d.get('gift_of_teaching', ''),
                "previously_taught": d.get('previously_taught', ''),
                "prev_church_team": d.get('prev_church_team', ''),
                "fallback_team": d.get('fallback_team', ''),
                "exam_status": "Pending", "academic_year": now_year
            })
            ex.setdefault("first_seen", datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%S"))
            ex["last_seen"] = datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%S")
            ex.setdefault("username", username)
            tnt_bot.user_db[cid] = ex
        
        tnt_bot.sheet_post({
            "action": "register_candidate", "chat_id": cid,
            "academic_year": now_year,
            "team_key": "team_3", "team_name": "Teaching and Training Team",
            "name": d.get('name', ''), "year": d.get('year', ''),
            "dept": d.get('dept', ''), "region": d.get('region', ''),
            "city": d.get('city', ''), "phone": d.get('phone', ''),
            "church": d.get('church', ''), "previous_service": d.get('previous_service', ''),
            "parents_names": d.get('parents_names', ''),
            "gift_of_teaching": d.get('gift_of_teaching', ''),
            "previously_taught": d.get('previously_taught', ''),
            "prev_church_team": d.get('prev_church_team', ''),
            "fallback_team": d.get('fallback_team', ''),
            "status": "Pending",
        })
        
        def s(val): return html.escape(str(val or ''))
        
        tnt_bot.notify_admins(
            f"📋 <b>New T&amp;T Application</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"👤 <b>Name:</b> {s(d.get('name'))}\n"
            f"🆔 <b>ID:</b> <code>{cid}</code>\n"
            f"🎓 <b>Year:</b> {s(d.get('year'))}\n"
            f"🏢 <b>Dept:</b> {s(d.get('dept'))}\n"
            f"📱 <b>Phone:</b> <code>{s(d.get('phone'))}</code>\n"
            f"⛪ <b>Church:</b> {s(d.get('church'))}\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"🎁 <b>Gift:</b> {s(d.get('gift_of_teaching'))}\n"
            f"📖 <b>Taught:</b> {s(d.get('previously_taught'))}\n"
            f"👨‍👩‍👧 <b>Parents:</b> {s(d.get('parents_names')) or '—'}\n"
            f"🔄 <b>Fallback:</b> {s(d.get('fallback_team')) or '—'}"
        )

    elif sub_type == 'chat_hub':
        tnt_bot.sheet_post({
            "action": "chat_hub", 
            "chat_id": cid, 
            "username": username or '',
            "chat_type": d.get('chat_type', 'message'), 
            "message": d.get('message', ''),
            "contact_phone": d.get('contact_phone', ''),
            "contact_telegram": d.get('contact_telegram', ''),
        })
        
        safe_chat_type = html.escape(str(d.get('chat_type', 'Message')).upper())
        safe_msg = html.escape(str(d.get('message', '')))
        
        tnt_bot.notify_admins(
            f"💬 <b>{safe_chat_type}</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"🆔 <b>From:</b> <code>{cid}</code>\n"
            f"👤 <b>Username:</b> @{username or 'N/A'}\n"
            f"📱 <b>Phone:</b> {html.escape(str(d.get('contact_phone') or '—'))}\n"
            f"📧 <b>Telegram:</b> {html.escape(str(d.get('contact_telegram') or '—'))}\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"📝 <b>Message:</b>\n{safe_msg}"
        )

    return jsonify({"status": "success"})


# ══════════════════════════════════════════════════════════════
# 🤖 BOT HANDLERS & ADMIN COMMANDS
# ══════════════════════════════════════════════════════════════
bot = tnt_bot.bot

# ─── Helper for parsing IDs (Comma separated or "all") ───
def parse_target_ids(id_string, status_filter=None):
    targets = []
    id_string = id_string.strip().lower()
    
    if id_string == "all":
        with tnt_bot.lock:
            for cid, u in tnt_bot.user_db.items():
                if status_filter:
                    if u.get("exam_status") in status_filter:
                        targets.append(cid)
                else:
                    targets.append(cid)
    else:
        raw_ids = id_string.replace(',', ' ').split()
        targets = [str(i).strip() for i in raw_ids if i.strip().isdigit() or i.strip().startswith('local_')]
        
    return list(set(targets))

@bot.message_handler(commands=['start'])
def _start(message):
    try:
        tnt_bot.track(message.chat.id, source="bot", username=(message.from_user.username if message.from_user else None))
        welcome_text = (
            "🎯 <b>Welcome to Teaching & Training Team Official Bot!</b>\n\n"
            f"📖 <i>{MESSAGES.get('welcome_verse')}</i>\n\n"
            "• Check 'My Info' to see your application status.\n"
            "• 🗓 <b>Team Day:</b> Every Tuesday 11:30 - 1:30 .\n\n"
            "👇 Tap the <b>blue button at the bottom-left</b> of the chat to open the Mini App.\n\n"
        )
        bot.send_message(message.chat.id, welcome_text, parse_mode='HTML', reply_markup=ReplyKeyboardRemove())
    except Exception as e:
        bot.reply_to(message, f"⚠️ Error: {e}")

@bot.message_handler(commands=['myid'])
def _myid(message):
    bot.reply_to(message, f"🆔 <code>{message.chat.id}</code>", parse_mode='HTML')

# ─── Updated & Robust Admin Commands ───
@bot.message_handler(commands=['check_admin'])
def _check_admin(message):
    bot.reply_to(
        message, 
        f"🆔 <b>የእርስዎ መለያ:</b> <code>{message.chat.id}</code>\n"
        f"📋 <b>በሲስተሙ ያሉ አድሚኖች:</b> <code>{ADMIN_IDS}</code>\n"
        f"🔑 <b>አድሚን ነዎት?</b> {'✅ አዎ' if tnt_bot.is_admin(message.chat.id) else '❌ አይደለም'}", 
        parse_mode='HTML'
    )

@bot.message_handler(commands=['admin_help'])
def _admin_help(message):
    if not tnt_bot.is_admin(message.chat.id): 
        bot.reply_to(message, "⛔ Admin only.")
        return
    help_text = (
        "🛠 <b>Admin Commands Guide</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "📋 <b>View Pending:</b>\n"
        "<code>/pending</code> - የፈተና ውጤት የሚጠብቁ ሰዎችን ያሳያል።\n"
        "<code>/stats</code> - አጠቃላይ ስታቲስቲክስ ያሳያል።\n\n"
        "✅ <b>Update Results:</b>\n"
        "<code>/pass_written &lt;id/all&gt;</code> - የጽሑፍ ፈተና ማለፍ።\n"
        "<code>/pass_oral &lt;id/all&gt;</code> - የቃል ፈተና ማለፍ።\n"
        "<code>/fail &lt;id/all&gt;</code> - ውድቀት (ወደ Fallback ይሄዳል)።\n"
        "<i>*ID-ዎችን በኮማ (,) ለይተው ማስገባት ይችላሉ።</i>\n\n"
        "📢 <b>Announcements:</b>\n"
        "<code>/send_interview_info &lt;id/all&gt;</code> - የቃል ቃለ-መጠይቅ ቀን ማሳወቅ።\n"
        "<code>/we_have_meeting_today &lt;id/all&gt;</code> - ስብሰባ ማሳወቅ።\n"
        "<code>/adar_program_alen &lt;id/all&gt; &lt;message&gt;</code> - ስለ ፕሮግራም ማሳወቅ።\n\n"
        "🧪 <b>System:</b>\n"
        "<code>/sheet_test</code> - ሺት ግንኙነትን ለመፈተሽ።"
    )
    bot.send_message(message.chat.id, help_text, parse_mode='HTML')

@bot.message_handler(commands=['stats', 'count'])
def _stats(message):
    if not tnt_bot.is_admin(message.chat.id): 
        bot.reply_to(message, "⛔ Admin only.")
        return
    try:
        total_users = len(tnt_bot.user_db)
        pending = sum(1 for u in tnt_bot.user_db.values() if u.get("exam_status") == "Pending")
        written_passed = sum(1 for u in tnt_bot.user_db.values() if u.get("exam_status") == "Written_Passed")
        members = sum(1 for u in tnt_bot.user_db.values() if u.get("exam_status") == "Passed")
        failed = sum(1 for u in tnt_bot.user_db.values() if u.get("exam_status") == "Failed")
        applicants = sum(1 for u in tnt_bot.user_db.values() if u.get("fallback_team"))

        msg = (
            "📊 <b>Registration Statistics</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"👥 <b>Total Users in Bot:</b> {total_users}\n"
            f"📝 <b>Applied for T&T:</b> {applicants}\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"⏳ <b>Pending (Written Exam):</b> {pending}\n"
            f"🗣️ <b>Written Passed (Pending Oral):</b> {written_passed}\n"
            f"✅ <b>Official Members:</b> {members}\n"
            f"❌ <b>Failed (Fallback):</b> {failed}"
        )
        bot.send_message(message.chat.id, msg, parse_mode='HTML')
    except Exception as e:
        bot.reply_to(message, f"⚠️ Error: {e}")

@bot.message_handler(commands=['pending', 'peddling'])
def _pending(message):
    if not tnt_bot.is_admin(message.chat.id): 
        bot.reply_to(message, "⛔ Admin only.")
        return
    try:
        pend = [(c, u) for c, u in tnt_bot.user_db.items() if u.get("exam_status") in ["Pending", "Written_Passed"]]
        if not pend:
            bot.reply_to(message, "✅ No pending candidates.")
            return
        
        msg = f"📋 <b>Pending Candidates ({len(pend)}):</b>\n\n"
        for cid, u in pend:
            st = u.get("exam_status", "")
            icon = "📝" if st == "Pending" else "🗣️"
            name = html.escape(str(u.get('name') or '?'))
            msg += f"{icon} {name} ({st}) | 🆔 <code>{cid}</code>\n"
            
            if len(msg) > 4000:
                bot.send_message(message.chat.id, msg, parse_mode='HTML')
                time.sleep(0.1)
                msg = ""
                
        if msg:
            bot.send_message(message.chat.id, msg, parse_mode='HTML')
            
    except Exception as e:
        bot.reply_to(message, f"⚠️ Error: {e}")

@bot.message_handler(commands=['sheet_test'])
def _sheet_test(message):
    if not tnt_bot.is_admin(message.chat.id):
        bot.reply_to(message, "⛔ Admin only."); return
    
    if not TNT_SHEET_URL:
        bot.reply_to(message, "⚠️ <b>Error:</b> <code>TNT_SHEET_URL</code> በ Environment Variables ውስጥ አልተጻፈም!", parse_mode='HTML')
        return

    try:
        bot.reply_to(message, f"🧪 Testing Google Sheet...\nURL: <code>{TNT_SHEET_URL[:30]}...</code>", parse_mode='HTML')
        
        r_post = requests.post(TNT_SHEET_URL, json={"action": "ping"}, timeout=10)
        r_get = requests.get(TNT_SHEET_URL, params={"action": "get_all_users"}, timeout=10)
        
        post_status = "✅ OK" if r_post.status_code == 200 else f"❌ HTTP {r_post.status_code}"
        get_status = "✅ OK" if r_get.status_code == 200 else f"❌ HTTP {r_get.status_code}"
        
        msg = (
            f"📤 <b>POST (Ping):</b> {post_status}\n"
            f"📥 <b>GET (Users):</b> {get_status}\n\n"
            f"<b>Post Response:</b>\n<code>{r_post.text[:150]}</code>\n\n"
            f"<b>Get Response:</b>\n<code>{r_get.text[:150]}</code>"
        )
        bot.send_message(message.chat.id, msg, parse_mode='HTML')
        
    except Exception as e:
        bot.send_message(message.chat.id, f"⚠️ <b>Network Error:</b>\n<code>{html.escape(str(e))}</code>", parse_mode='HTML')

# ─── Bulk Update Commands ───
@bot.message_handler(commands=['pass_written'])
def _pass_written(message):
    if not tnt_bot.is_admin(message.chat.id): 
        bot.reply_to(message, "⛔ Admin only.")
        return
    try:
        parts = message.text.split(maxsplit=1)
        if len(parts) < 2:
            bot.reply_to(message, "Usage: /pass_written <id1,id2,... or all>")
            return
        
        targets = parse_target_ids(parts[1], status_filter=["Pending"])
        if not targets:
            bot.reply_to(message, "❌ No valid pending IDs found.")
            return

        bot.reply_to(message, f"⏳ Processing {len(targets)} candidate(s) for Written Pass...")
        
        def process():
            count = 0
            for cid in targets:
                with tnt_bot.lock:
                    if cid not in tnt_bot.user_db: continue
                    tnt_bot.user_db[cid]["exam_status"] = "Written_Passed"
                    name = tnt_bot.user_db[cid].get("name", "Candidate")
                
                tnt_bot.sheet_post({"action": "update_result", "chat_id": cid, "status": "Written_Passed"})
                
                try:
                    bot.send_message(cid,
                        f"🎉 <b>Congratulations {html.escape(str(name))}!</b>\n\n"
                        f"You <b>PASSED</b> the written exam!\n"
                        f"📅 Your Oral Interview Date is: <b>{INTERVIEW_DATE}</b>\n\n"
                        f"Please prepare for the oral interview. You will become an official member after passing it.\n\n"
                        f"<i>{MESSAGES.get('pass_written_verse')}</i>",
                        parse_mode='HTML')
                    count += 1
                    time.sleep(0.05)
                except Exception as e:
                    print(f"Failed to send to {cid}: {e}")
                    
            bot.send_message(message.chat.id, f"✅ Completed! Marked {count} candidate(s) as WRITTEN_PASSED and notified.")

        Thread(target=process, daemon=True).start()
    except Exception as e:
        bot.reply_to(message, f"⚠️ Error: {e}")

@bot.message_handler(commands=['pass_oral'])
def _pass_oral(message):
    if not tnt_bot.is_admin(message.chat.id): 
        bot.reply_to(message, "⛔ Admin only.")
        return
    try:
        parts = message.text.split(maxsplit=1)
        if len(parts) < 2:
            bot.reply_to(message, "Usage: /pass_oral <id1,id2,... or all>")
            return
        
        targets = parse_target_ids(parts[1], status_filter=["Written_Passed", "Pending"])
        if not targets:
            bot.reply_to(message, "❌ No valid IDs found.")
            return

        bot.reply_to(message, f"⏳ Processing {len(targets)} candidate(s) for Oral Pass...")
        
        def process():
            count = 0
            for cid in targets:
                with tnt_bot.lock:
                    if cid not in tnt_bot.user_db: continue
                    tnt_bot.user_db[cid]["exam_status"] = "Passed"
                    name = tnt_bot.user_db[cid].get("name", "Candidate")
                
                tnt_bot.sheet_post({"action": "update_result", "chat_id": cid, "status": "Passed"})
                
                try:
                    bot.send_message(cid,
                        f"🎉 <b>Congratulations {html.escape(str(name))}!</b>\n\n"
                        f"You <b>PASSED</b> the oral interview!\n"
                        f"Welcome to the Teaching & Training Team! You are now an official member.\n\n"
                        f"<i>{MESSAGES.get('pass_oral_verse')}</i>",
                        parse_mode='HTML')
                    count += 1
                    time.sleep(0.05)
                except Exception as e:
                    print(f"Failed to send to {cid}: {e}")
                    
            bot.send_message(message.chat.id, f"✅ Completed! Marked {count} candidate(s) as PASSED and notified.")

        Thread(target=process, daemon=True).start()
    except Exception as e:
        bot.reply_to(message, f"⚠️ Error: {e}")

@bot.message_handler(commands=['fail'])
def _fail(message):
    if not tnt_bot.is_admin(message.chat.id): 
        bot.reply_to(message, "⛔ Admin only.")
        return
    try:
        parts = message.text.split(maxsplit=1)
        if len(parts) < 2:
            bot.reply_to(message, "Usage: /fail <id1,id2,... or all>")
            return
        
        targets = parse_target_ids(parts[1], status_filter=["Pending", "Written_Passed"])
        if not targets:
            bot.reply_to(message, "❌ No valid IDs found.")
            return

        bot.reply_to(message, f"⏳ Processing {len(targets)} candidate(s) for Failure...")
        
        def process():
            count = 0
            for cid in targets:
                with tnt_bot.lock:
                    if cid not in tnt_bot.user_db: continue
                    tnt_bot.user_db[cid]["exam_status"] = "Failed"
                    name = tnt_bot.user_db[cid].get("name", "Candidate")
                    fb = tnt_bot.user_db[cid].get("fallback_team", "Assigned Team")
                
                tnt_bot.sheet_post({"action": "update_result", "chat_id": cid, "status": "Failed", "fallback_team": fb})
                
                try:
                    bot.send_message(cid,
                        f"❌ <b>Exam Not Passed</b>\n\n"
                        f"Dear {html.escape(str(name))}, you did not pass.\n"
                        f"🔄 You have been assigned to your 1st choice fallback team: <b>{html.escape(str(fb))}</b>\n\n"
                        f"<i>{MESSAGES.get('fail_verse')}</i>\n"
                        f"Don't be discouraged! God has a place for you.",
                        parse_mode='HTML')
                    count += 1
                    time.sleep(0.05)
                except Exception as e:
                    print(f"Failed to send to {cid}: {e}")
                    
            bot.send_message(message.chat.id, f"✅ Completed! Marked {count} candidate(s) as FAILED and notified.")

        Thread(target=process, daemon=True).start()
    except Exception as e:
        bot.reply_to(message, f"⚠️ Error: {e}")

# ─── Announcement Commands ───
@bot.message_handler(commands=['send_interview_info'])
def _send_interview_info(message):
    if not tnt_bot.is_admin(message.chat.id): 
        bot.reply_to(message, "⛔ Admin only.")
        return
    try:
        parts = message.text.split(maxsplit=1)
        if len(parts) < 2:
            bot.reply_to(message, "Usage: /send_interview_info <id1,id2,... or all>")
            return
        
        targets = parse_target_ids(parts[1], status_filter=["Written_Passed"])
        if not targets:
            bot.reply_to(message, "❌ No valid IDs found (must be Written_Passed).")
            return

        bot.reply_to(message, f"⏳ Sending Interview Info to {len(targets)} candidate(s)...")
        
        def process():
            count = 0
            for cid in targets:
                try:
                    bot.send_message(cid,
                        f"📢 <b>Oral Interview Announcement</b>\n"
                        f"━━━━━━━━━━━━━━━━━━━━\n"
                        f"Dear Candidate,\n\n"
                        f"Your Oral Interview is scheduled for:\n"
                        f"📅 <b>{INTERVIEW_DATE}</b>\n\n"
                        f"Please be prepared. We look forward to seeing you!\n\n"
                        f"<i>\"Whatever you do, work at it with all your heart.\" — Colossians 3:23</i>",
                        parse_mode='HTML')
                    count += 1
                    time.sleep(0.05)
                except Exception as e:
                    print(f"Failed to send to {cid}: {e}")
                    
            bot.send_message(message.chat.id, f"✅ Completed! Sent to {count} candidate(s).")

        Thread(target=process, daemon=True).start()
    except Exception as e:
        bot.reply_to(message, f"⚠️ Error: {e}")

@bot.message_handler(commands=['we_have_meeting_today'])
def _we_have_meeting_today(message):
    if not tnt_bot.is_admin(message.chat.id): 
        bot.reply_to(message, "⛔ Admin only.")
        return
    try:
        parts = message.text.split(maxsplit=1)
        if len(parts) < 2:
            bot.reply_to(message, "Usage: /we_have_meeting_today <id1,id2,... or all>")
            return
        
        targets = parse_target_ids(parts[1]) 
        if not targets:
            bot.reply_to(message, "❌ No valid IDs found.")
            return

        bot.reply_to(message, f"⏳ Sending Meeting Alert to {len(targets)} user(s)...")
        
        def process():
            count = 0
            for cid in targets:
                try:
                    bot.send_message(cid,
                        f"🚨 <b>MEETING TODAY!</b> 🚨\n"
                        f"━━━━━━━━━━━━━━━━━━━━\n"
                        f"Hello! We have a team meeting today.\n\n"
                        f"⏰ <b>Time:</b> 11:30 AM - 1:30 PM\n"
                        f"📍 <b>Location:</b> Usual spot\n\n"
                        f"Your presence is highly needed! See you there. 🙏",
                        parse_mode='HTML')
                    count += 1
                    time.sleep(0.05)
                except Exception as e:
                    print(f"Failed to send to {cid}: {e}")
                    
            bot.send_message(message.chat.id, f"✅ Completed! Sent meeting alert to {count} user(s).")

        Thread(target=process, daemon=True).start()
    except Exception as e:
        bot.reply_to(message, f"⚠️ Error: {e}")

@bot.message_handler(commands=['adar_program_alen'])
def _adar_program_alen(message):
    if not tnt_bot.is_admin(message.chat.id): 
        bot.reply_to(message, "⛔ Admin only.")
        return
    try:
        parts = message.text.split(maxsplit=2)
        if len(parts) < 3:
            bot.reply_to(message, "Usage: /adar_program_alen <id1,id2,... or all> <Your Message Here>"); 
            return
        
        targets = parse_target_ids(parts[1])
        custom_msg = parts[2]
        
        if not targets:
            bot.reply_to(message, "❌ No valid IDs found.")
            return

        bot.reply_to(message, f"⏳ Sending Program Announcement to {len(targets)} user(s)...")
        
        def process():
            count = 0
            for cid in targets:
                try:
                    bot.send_message(cid,
                        f"📢 <b>Program Announcement</b>\n"
                        f"━━━━━━━━━━━━━━━━━━━━\n"
                        f"{html.escape(custom_msg)}\n\n"
                        f"<i>\"Let us not give up meeting together...\" — Hebrews 10:25</i>",
                        parse_mode='HTML')
                    count += 1
                    time.sleep(0.05)
                except Exception as e:
                    print(f"Failed to send to {cid}: {e}")
                    
            bot.send_message(message.chat.id, f"✅ Completed! Sent program announcement to {count} user(s).")

        Thread(target=process, daemon=True).start()
    except Exception as e:
        bot.reply_to(message, f"⚠️ Error: {e}")


# ══════════════════════════════════════════════════════════════
# 🚀 ENTRY POINT
# ══════════════════════════════════════════════════════════════
def run_flask():
    port = int(os.environ.get("PORT", 7860))
    app.run(host='0.0.0.0', port=port, threaded=True, use_reloader=False)

if __name__ == "__main__":
    tnt_bot.load_from_sheet()
    Thread(target=run_flask, daemon=True).start()
    Thread(target=bot.infinity_polling, kwargs={"timeout": 30, "long_polling_timeout": 30}, daemon=True).start()
    while True:
        time.sleep(3600)
