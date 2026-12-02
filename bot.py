# ══════════════════════════════════════════════════════════════
# 🎯 Teaching & Training Team Bot — COLLABORATED PRODUCTION BUILD
# (Registration + Exam Result + Team Application + AI Devotion + Tracking)
# ══════════════════════════════════════════════════════════════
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

# ─── Optional Gemini (from 2nd) ───
try:
    import google.generativeai as genai
    GEMINI_LIB_AVAILABLE = True
except Exception:
    genai = None
    GEMINI_LIB_AVAILABLE = False

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_MODEL_NAME = os.environ.get("GEMINI_MODEL_NAME", "gemini-1.5-flash")
if GEMINI_LIB_AVAILABLE and GEMINI_API_KEY:
    try:
        genai.configure(api_key=GEMINI_API_KEY)
    except Exception:
        GEMINI_LIB_AVAILABLE = False

# ══════════════════════════════════════════════════════════════
# 🔑 CONFIG
# ══════════════════════════════════════════════════════════════
TNT_BOT_TOKEN = os.environ.get("TNT_BOT_TOKEN", "9103369358:AAHvI_rX3-z0CdHnwAgm9Dd8Xlc15OT4zaI")
TNT_ADMIN_IDS = ["6120164042"]
TNT_SHEET_URL = os.environ.get("TNT_SHEET_URL", "")
TNT_INTERVIEW_DATE = os.environ.get("TNT_INTERVIEW_DATE", "To be announced")

REGION_OPTIONS = [
    "Tigray", "Afar", "Amhara", "Oromia", "Somali",
    "Benishangul-Gumuz", "Gambela", "Harari", "Sidama",
    "South West Ethiopia Peoples'", "Central Ethiopia", "South Ethiopia",
    "Addis Ababa", "Dire Dawa"
]

ALL_TEAMS = [
    "Teaching and Training Team", "Prayer Mobilizer Team",
    "Guidance & Counseling Team", "Evangelism Mobilizer Team",
    "Worship Team", "Love Sharing Mobilizer Team",
    "Art and Literature Team", "Fundraising Team",
    "Natanim (Hospitality) Team", "Choir Team", "Digital Media Team"
]

# (from 2nd) — T&T objectives shown in Team page
TEACHING_TRAINING_OBJECTIVES = """
🎯 THE OBJECTIVES OF THE TEACHING & TRAINING TEAM

1. Developing Teachers — To develop the skills of internal members in word study, theological education, and expository teaching.
2. Laying the Foundation for Sound Teaching — To develop the ability to preach and deliver sound biblical doctrine within the church.
3. Serving as a Training Center for Ministry — To train preachers and teachers using fundamental biblical study methods.
4. Developing Life Testimony — To guide members to have a good testimony and maintain holiness.
5. To prepare and provide necessary education and training for students to grow in spiritual life.
6. It will prepare strategic and expressive written analysis.
7. It will prepare and lead necessary training twice a year, or more than twice if necessary.
8. The team will identify the desired biblical passages and prepare study questions.
9. To develop the skill of understanding the correct meaning and context of the Bible using Exegesis methods.
10. They will prepare the annual summary document and coordinate all members of the association.
"""

# ══════════════════════════════════════════════════════════════
# 🏢 Runtime
# ══════════════════════════════════════════════════════════════
class TnTBot:
    def __init__(self):
        self.bot = telebot.TeleBot(TNT_BOT_TOKEN)
        try:
            self.bot.remove_webhook()
        except Exception:
            pass
        self.admin_ids = TNT_ADMIN_IDS
        self.user_db = {}
        self.lock = Lock()
        self.devo_cache = {"date": None, "text": None}
        self.devo_lock = Lock()
        self.local_backup_file = "/tmp/tnt_users.json"

    def is_admin(self, chat_id):
        return str(chat_id) in self.admin_ids

    def notify_admins(self, text):
        for aid in self.admin_ids:
            try:
                self.bot.send_message(aid, text, parse_mode='HTML')
            except Exception as e:
                print(f"[TNT] Admin notify failed for {aid}: {e}")

    # ─── Local backup ───
    def _save_local_backup(self):
        try:
            with self.lock:
                snap = {str(k): v for k, v in self.user_db.items()}
            with open(self.local_backup_file, "w", encoding="utf-8") as f:
                json.dump(snap, f, ensure_ascii=False)
        except Exception as e:
            print(f"[TNT] LocalBackup Save error: {e}")

    def _load_local_backup(self):
        try:
            if not os.path.exists(self.local_backup_file):
                return {}
            with open(self.local_backup_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            return {str(k): v for k, v in data.items()}
        except Exception as e:
            print(f"[TNT] LocalBackup Load error: {e}")
            return {}

    # ─── Sheet IO (with 2nd's diagnostics) ───
    def sheet_post(self, payload, timeout=15):
        if not TNT_SHEET_URL:
            print("[TNT][Sheet] TNT_SHEET_URL not set")
            return None
        try:
            r = requests.post(TNT_SHEET_URL, json=payload, timeout=timeout,
                              headers={"Content-Type": "application/json"})
            if r.status_code >= 400:
                print(f"[TNT][Sheet] POST HTTP {r.status_code}: {r.text[:200]}")
                return None
            return r.json()
        except Exception as e:
            print(f"[TNT][Sheet] POST error: {e}")
            return None

    def sheet_get(self, params, timeout=15):
        if not TNT_SHEET_URL:
            return None
        try:
            r = requests.get(TNT_SHEET_URL, params=params, timeout=timeout)
            if r.status_code >= 400:
                print(f"[TNT][Sheet] GET HTTP {r.status_code}: {r.text[:200]}")
                return None
            return r.json()
        except Exception as e:
            print(f"[TNT][Sheet] GET error: {e}")
            return None

    # ─── Load (UNIFIED schema = superset of both) ───
    def load_from_sheet(self):
        print("[TNT] Loading users from Google Sheet...")
        data = self.sheet_get({"action": "get_all_users"})
        sheet_loaded = {}
        if data and data.get("ok"):
            for u in data.get("users", []):
                cid = str(u.get("chat_id", "")).strip()
                if not cid:
                    continue
                sheet_loaded[cid] = {
                    # from 2nd — full profile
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
                    # from 1st — exam system
                    "fallback_team": u.get("fallback_team", "") or "",
                    "exam_status": u.get("exam_status", "Pending") or "Pending",
                    "parents_names": u.get("parents_names", "") or "",
                    "gift_of_teaching": u.get("gift_of_teaching", "") or "",
                    "previously_taught": u.get("previously_taught", "") or "",
                }
        local_loaded = self._load_local_backup()
        merged = dict(local_loaded)
        merged.update(sheet_loaded)
        with self.lock:
            self.user_db = merged
        print(f"[TNT] Loaded {len(self.user_db)} user(s)")

    # ─── Tracking (from 2nd) ───
    def track(self, chat_id, source="bot", username=None):
        if chat_id is None:
            return
        cid = str(chat_id)
        now_iso = datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%S")
        today = datetime.utcnow().strftime("%Y-%m-%d")
        with self.lock:
            if cid not in self.user_db:
                self.user_db[cid] = {
                    "username": "", "name": "", "year": "", "dept": "",
                    "region": "", "city": "", "phone": "", "church": "",
                    "previous_service": "", "done": False,
                    "first_seen": now_iso, "last_seen": now_iso,
                    "bot_opens": 0, "mini_app_opens": 0, "activity_dates": [],
                    "fallback_team": "", "exam_status": "Pending",
                    "parents_names": "", "gift_of_teaching": "", "previously_taught": "",
                }
            u = self.user_db[cid]
            u["last_seen"] = now_iso
            if username and not u.get("username"):
                u["username"] = username
            if source == "bot":
                u["bot_opens"] = int(u.get("bot_opens") or 0) + 1
            elif source == "mini_app":
                u["mini_app_opens"] = int(u.get("mini_app_opens") or 0) + 1
            if today not in u.get("activity_dates", []):
                u.setdefault("activity_dates", []).append(today)
        self._save_local_backup()

    # ─── AI Devotion (from 2nd) ───
    def get_devotion(self):
        today = datetime.utcnow().strftime("%Y-%m-%d")
        with self.devo_lock:
            if self.devo_cache["date"] == today and self.devo_cache["text"]:
                return self.devo_cache["text"]
        text = None
        if GEMINI_LIB_AVAILABLE:
            try:
                model = genai.GenerativeModel(GEMINI_MODEL_NAME)
                resp = model.generate_content(
                    "Give ONE short Bible verse with reference and a 1-sentence reflection. Under 30 words."
                )
                if resp and getattr(resp, "text", None):
                    text = resp.text.strip()
            except Exception as e:
                print(f"[TNT][Gemini] {e}")
        if not text:
            text = random.choice([
                "\"Whatever you do, work at it with all your heart.\" — Colossians 3:23",
                "\"Go and make disciples of all nations.\" — Matthew 28:19",
                "\"Be still, and know that I am God.\" — Psalm 46:10",
                "\"Cast all your anxiety on him because he cares for you.\" — 1 Peter 5:7",
                "\"I can do all things through Christ who strengthens me.\" — Philippians 4:13",
            ])
        with self.devo_lock:
            self.devo_cache["date"] = today
            self.devo_cache["text"] = text
        return text


tnt_bot = TnTBot()
app = Flask(__name__)

# ══════════════════════════════════════════════════════════════
# 🌐 HTML BUILDER (UNIFIED)
# ══════════════════════════════════════════════════════════════
def _build_region_options():
    return "\n".join([f'<option value="{html.escape(r)}">{html.escape(r)}</option>' for r in REGION_OPTIONS])

def _build_fallback_options():
    return "\n".join([
        f'<option value="{html.escape(t)}">{html.escape(t)}</option>'
        for t in ALL_TEAMS if t != "Teaching and Training Team"
    ])

def build_mini_app_html():
    region_html = _build_region_options()
    fallback_html = _build_fallback_options()
    objectives_html = html.escape(TEACHING_TRAINING_OBJECTIVES)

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
</style>
</head>
<body class="bg-slate-900 text-slate-100 min-h-screen pb-20 font-sans">

<!-- SUCCESS OVERLAY (from 2nd) -->
<div id="success-overlay" class="hidden fixed inset-0 z-[999] flex items-center justify-center bg-slate-900/80 backdrop-blur-sm">
<div class="bg-slate-800 border-2 border-emerald-500 rounded-3xl p-8 mx-6 max-w-sm text-center shadow-2xl">
<div class="w-20 h-20 rounded-full bg-emerald-500 flex items-center justify-center text-4xl mx-auto mb-4">✅</div>
<h3 class="text-lg font-bold text-emerald-400 mb-1">Submitted!</h3>
<p class="text-xs text-slate-400">Received.</p>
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
<button onclick="switchView('team-reg')" class="card-hover bg-slate-800 border border-emerald-500 p-4 rounded-2xl text-center shadow-lg"><span class="text-3xl">✍️</span><span class="text-xs font-bold text-emerald-300 block mt-2">Join T&T</span></button>
<button onclick="switchView('about')" class="card-hover bg-slate-800 border border-slate-700 p-4 rounded-2xl text-center shadow-lg"><span class="text-3xl">ℹ️</span><span class="text-xs font-bold text-emerald-300 block mt-2">About Us</span></button>
<button onclick="switchView('bible')" class="card-hover bg-slate-800 border border-slate-700 p-4 rounded-2xl text-center shadow-lg"><span class="text-3xl">📖</span><span class="text-xs font-bold text-emerald-300 block mt-2">Devotion</span></button>
<button onclick="switchView('chat_hub')" class="card-hover bg-slate-800 border border-slate-700 p-4 rounded-2xl text-center shadow-lg col-span-2"><span class="text-3xl">💬</span><span class="text-xs font-bold text-emerald-300 block mt-2">Ask, Idea & Prayer</span></button>
</div>
</div>

<!-- REGISTER (UNIFIED: from 1st — has region/city) -->
<div id="view-register" class="hidden bg-slate-800 rounded-2xl shadow-xl p-5 border border-slate-700 space-y-4 animate-slide-up">
<div class="flex items-center justify-between border-b border-slate-700 pb-3">
<h2 class="text-base font-bold text-emerald-400">📝 Member Registration</h2>
<button onclick="switchView('menu')" class="text-xs bg-slate-700 px-3 py-1.5 rounded-lg">← Back</button>
</div>
<form id="regForm" class="space-y-3">
<div><label class="block text-xs mb-1">Full Name</label><input type="text" id="reg_name" required class="w-full bg-slate-700 rounded-xl px-3 py-2 text-sm"></div>
<div><label class="block text-xs mb-1">Year of Study</label><select id="reg_year" class="w-full bg-slate-700 rounded-xl px-3 py-2 text-sm"><option>Remedial</option><option>1st Year</option><option>2nd Year</option><option>3rd Year</option><option>4th Year</option><option>5th Year</option><option>6th Year</option><option>7th Year</option><option>Graduated</option></select></div>
<div><label class="block text-xs mb-1">Department</label><input type="text" id="reg_dept" required class="w-full bg-slate-700 rounded-xl px-3 py-2 text-sm"></div>
<div><label class="block text-xs mb-1">Region</label><select id="reg_region" required class="w-full bg-slate-700 rounded-xl px-3 py-2 text-sm"><option value="">Select Region</option>{region_html}</select></div>
<div><label class="block text-xs mb-1">City / Woreda</label><input type="text" id="reg_city" required class="w-full bg-slate-700 rounded-xl px-3 py-2 text-sm"></div>
<div><label class="block text-xs mb-1">Phone</label><input type="tel" id="reg_phone" required class="w-full bg-slate-700 rounded-xl px-3 py-2 text-sm"></div>
<div><label class="block text-xs mb-1">Church</label><input type="text" id="reg_church" required class="w-full bg-slate-700 rounded-xl px-3 py-2 text-sm"></div>
<button type="submit" class="w-full bg-gradient-to-r from-emerald-600 to-teal-600 text-white font-bold py-3 rounded-xl text-sm">✅ Complete Registration</button>
</form>
</div>

<!-- MY INFO (UNIFIED: profile + exam result) -->
<div id="view-myinfo" class="hidden bg-slate-800 rounded-2xl shadow-xl p-5 border border-slate-700 space-y-4 animate-slide-up">
<div class="flex items-center justify-between border-b border-slate-700 pb-3">
<h2 class="text-base font-bold text-emerald-400">👤 My Info & Result</h2>
<button onclick="switchView('menu')" class="text-xs bg-slate-700 px-3 py-1.5 rounded-lg">← Back</button>
</div>
<div id="myinfo-content" class="text-sm space-y-2 text-slate-300"><p class="text-slate-400 text-center py-6">Loading...</p></div>
</div>

<!-- T&T TEAM PAGE (from 2nd) -->
<div id="view-team" class="hidden space-y-4 animate-slide-up">
<div class="flex items-center justify-between bg-slate-800 p-3 rounded-xl border border-slate-700">
<h2 class="text-sm font-bold text-emerald-400">👥 T&T Team</h2>
<button onclick="switchView('menu')" class="text-xs bg-slate-700 px-3 py-1.5 rounded-lg">← Back</button>
</div>
<div class="bg-slate-800 border border-slate-700 p-4 rounded-xl space-y-2">
<h3 class="text-xs font-bold text-emerald-300">Teaching and Training Team</h3>
<p class="text-[11px] text-slate-400 leading-relaxed whitespace-pre-line">{objectives_html}</p>
<p class="text-xs font-bold text-indigo-300 mt-3">🗓 Meeting day: Every Tuesday 11:00 - 1:30</p>
</div>
</div>

<!-- ABOUT (from 1st) -->
<div id="view-about" class="hidden space-y-4 animate-slide-up">
<div class="flex items-center justify-between bg-slate-800 p-3 rounded-xl border border-slate-700">
<h2 class="text-sm font-bold text-emerald-400">ℹ️ About Us</h2>
<button onclick="switchView('menu')" class="text-xs bg-slate-700 px-3 py-1.5 rounded-lg">← Back</button>
</div>
<div class="bg-slate-800 border border-slate-700 p-4 rounded-xl space-y-3 text-sm text-slate-300">
<p class="font-bold text-emerald-300">Social Media</p>
<p class="text-xs">Telegram: <a href="https://t.me/TNT_fellowship" class="text-blue-400" target="_blank">@TNT_fellowship</a></p>
<p class="text-xs">Instagram: <a href="https://instagram.com/tnt_fellowship" class="text-blue-400" target="_blank">@tnt_fellowship</a></p>
<p class="font-bold text-emerald-300 mt-4">Leaders</p>
<p class="text-xs">1. Melkamu: <span class="font-mono">+251968720773</span></p>
<p class="text-xs">2. Temesgen: <span class="font-mono">+251985840710</span></p>
<p class="text-xs">3. Ephrem: <span class="font-mono">+251950102413</span></p>
<p class="font-bold text-emerald-300 mt-4">Team Days</p>
<p class="text-xs">Every Tuesday 11:30 - 1:30</p>
</div>
</div>

<!-- BIBLE (from 2nd — AI devotion) -->
<div id="view-bible" class="hidden bg-slate-800 rounded-2xl p-5 border border-slate-700 space-y-4 animate-slide-up">
<div class="flex items-center justify-between border-b border-slate-700 pb-3">
<h2 class="text-base font-bold text-emerald-400">📖 Daily Devotion</h2>
<button onclick="switchView('menu')" class="text-xs bg-slate-700 px-3 py-1.5 rounded-lg">← Back</button>
</div>
<p id="devotionText" class="italic text-sm p-4 bg-slate-900/40 rounded-xl text-center">Loading...</p>
</div>

<!-- JOIN T&T (UNIFIED: extended form from 2nd + exam notice from 1st) -->
<div id="view-team-reg" class="hidden bg-slate-800 rounded-2xl p-5 border border-slate-700 space-y-4 animate-slide-up">
<div class="flex items-center justify-between border-b border-slate-700 pb-3">
<h2 class="text-sm font-bold text-emerald-400">🎯 Join Teaching & Training Team</h2>
<button onclick="switchView('menu')" class="text-xs bg-slate-700 px-3 py-1.5 rounded-lg">← Back</button>
</div>
<div id="team-reg-form-wrap">
<div class="bg-amber-900/30 border-2 border-amber-500/60 rounded-xl p-4">
<p class="text-sm font-bold text-amber-300 mb-2">⚠️ Important Notice</p>
<p class="text-[11px] text-amber-200 leading-relaxed">
The exam will be given <b>in person (written and oral)</b>.
If you pass, you join T&T. If not, you'll be assigned to your chosen fallback team.
</p>
</div>
<form id="teamRegForm" class="space-y-3 mt-3">
<input type="hidden" id="selected_team_key" value="team_3">
<div><label class="block text-xs mb-1">Full Name</label><input type="text" id="t_name" required class="w-full bg-slate-700 rounded-xl px-3 py-2 text-sm"></div>
<div><label class="block text-xs mb-1">Year of Study</label><select id="t_year" class="w-full bg-slate-700 rounded-xl px-3 py-2 text-sm"><option>Remedial</option><option>1st Year</option><option>2nd Year</option><option>3rd Year</option><option>4th Year</option><option>5th Year</option><option>6th Year</option><option>7th Year</option><option>Graduated</option></select></div>
<div><label class="block text-xs mb-1">Department</label><input type="text" id="t_dept" required class="w-full bg-slate-700 rounded-xl px-3 py-2 text-sm"></div>
<div><label class="block text-xs mb-1">Phone</label><input type="tel" id="t_phone" required class="w-full bg-slate-700 rounded-xl px-3 py-2 text-sm"></div>
<div><label class="block text-xs mb-1">Church</label><input type="text" id="t_church" required class="w-full bg-slate-700 rounded-xl px-3 py-2 text-sm"></div>
<div class="border-t-2 border-emerald-500/30 pt-4 mt-2 space-y-3">
<p class="text-sm font-bold text-emerald-300">T&T Extra Info</p>
<div><label class="block text-xs mb-1">Parents' names in fellowship</label><input type="text" id="t_parents_names" class="w-full bg-slate-700 rounded-xl px-3 py-2 text-sm"></div>
<div><label class="block text-xs mb-1">Gift of teaching/preaching?</label><select id="t_gift_of_teaching" class="w-full bg-slate-700 rounded-xl px-3 py-2 text-sm"><option value="No">No</option><option value="Yes">Yes</option></select></div>
<div><label class="block text-xs mb-1">Previously taught/preached?</label><select id="t_previously_taught" class="w-full bg-slate-700 rounded-xl px-3 py-2 text-sm"><option value="No">No</option><option value="Yes">Yes</option></select></div>
</div>
<div class="border-t-2 border-amber-500/30 pt-4 mt-2 space-y-3">
<p class="text-sm font-bold text-amber-300">🔄 Fallback Team</p>
<select id="t_fallback_team" required class="w-full bg-slate-700 rounded-xl px-3 py-2 text-sm"><option value="">— Select —</option>{fallback_html}</select>
</div>
<button type="submit" class="w-full bg-indigo-600 text-white font-bold py-3 rounded-xl text-sm">Apply for T&T</button>
</form>
</div>
<div id="team-reg-done" class="hidden bg-slate-900/50 p-5 rounded-xl border border-slate-700 text-center space-y-4">
<h3 class="text-lg font-bold text-emerald-400">✅ Application Received</h3>
<p class="text-sm text-slate-300">Please wait for leaders to contact you. Check your result in <b>My Info</b>.</p>
</div>
</div>

<!-- CHAT HUB (from 1st) -->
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

<!-- CHAT FORM (from 1st) -->
<div id="view-chat_form" class="hidden bg-slate-800 rounded-2xl p-5 border border-slate-700 space-y-4 animate-slide-up">
<div class="flex items-center justify-between border-b border-slate-700 pb-3">
<h2 id="chat-form-title" class="text-base font-bold text-indigo-400">💬 Send Message</h2>
<button onclick="switchView('chat_hub')" class="text-xs bg-slate-700 px-3 py-1.5 rounded-lg">← Back</button>
</div>
<form id="chatForm" class="space-y-4">
<input type="hidden" id="chat_type_hidden">
<div><label class="block text-xs mb-1">📱 Phone</label><input type="tel" id="chat_phone" class="w-full bg-slate-700 rounded-xl px-3 py-2 text-sm"></div>
<div><label class="block text-xs mb-1">💬 Telegram</label><input type="text" id="chat_telegram" class="w-full bg-slate-700 rounded-xl px-3 py-2 text-sm"></div>
<div><label class="block text-xs mb-1">Your Message</label><textarea id="chat_message" rows="4" required class="w-full bg-slate-700 rounded-xl px-3 py-2 text-sm"></textarea></div>
<button type="submit" class="w-full bg-indigo-600 text-white font-bold py-3 rounded-xl text-sm">📤 Send</button>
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
            const dp = cached.dept || cached.dept || '';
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
                <p class="text-xs text-slate-300 mt-2">Interview Date: <b>${{esc(data.interview_date || 'TBA')}}</b></p>
            </div>`;
        }} else if (st === 'Failed') {{
            resultHtml = `<div class="text-center bg-red-900/30 p-4 rounded-xl border border-red-500/50">
                <p class="text-red-400 font-bold text-lg">❌ Exam Not Passed</p>
                <p class="text-xs text-slate-300 mt-2">Assigned to: <b>${{esc(data.fallback_team || '—')}}</b></p>
            </div>`;
        }} else if (data.status === 'success') {{
            resultHtml = `<p class="text-yellow-400 font-bold text-center bg-yellow-900/30 p-3 rounded-xl">⏳ Result Pending...</p>`;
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
    await postData({{
        type: 'chat_hub', chat_id: userId, username,
        chat_type: document.getElementById('chat_type_hidden').value,
        message: document.getElementById('chat_message').value,
        contact_phone: document.getElementById('chat_phone').value,
        contact_telegram: document.getElementById('chat_telegram').value
    }});
    showSuccess(() => switchView('menu'));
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
        church: document.getElementById('reg_church').value
    }};
    try {{
        await postData({{ type: 'registration', chat_id: userId, username, ...data }});
        cacheUser(data);
        showSuccess(() => switchView('menu'));
    }} catch (e) {{ alert('Registration failed.'); }}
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
        phone: document.getElementById('t_phone').value,
        church: document.getElementById('t_church').value,
        parents_names: document.getElementById('t_parents_names').value,
        gift_of_teaching: document.getElementById('t_gift_of_teaching').value,
        previously_taught: document.getElementById('t_previously_taught').value,
        fallback_team: document.getElementById('t_fallback_team').value
    }};
    try {{
        await postData(payload);
        cacheUser(payload);
        document.getElementById('team-reg-form-wrap').classList.add('hidden');
        document.getElementById('team-reg-done').classList.remove('hidden');
    }} catch (e) {{ alert('Failed.'); }}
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
    if not cid:
        return jsonify({"status": "error", "message": "Missing ID"}), 400
    with tnt_bot.lock:
        user = tnt_bot.user_db.get(str(cid))
    if not user:
        return jsonify({"status": "not_found"})
    return jsonify({
        "status": "success",
        "name": user.get("name", ""),
        "phone": user.get("phone", ""),
        "year": user.get("year", ""),
        "dept": user.get("dept", ""),
        "exam_status": user.get("exam_status", "Pending"),
        "fallback_team": user.get("fallback_team", ""),
        "interview_date": TNT_INTERVIEW_DATE,
    })

@app.route('/api/submit', methods=['POST'])
def submit():
    d = request.get_json(silent=True) or {}
    sub_type = d.get('type')
    cid = str(d.get('chat_id', ''))
    username = d.get('username', 'web_user')
    if not cid:
        return jsonify({"status": "error", "message": "Missing ID"}), 400

    tnt_bot.track(cid, source="mini_app", username=username)

    # ── 1) Member Registration (region/city preserved) ──
    if sub_type == 'registration':
        with tnt_bot.lock:
            ex = tnt_bot.user_db.get(cid, {})
            ex.update({
                "name": d.get('name', ''), "year": d.get('year', ''),
                "dept": d.get('dept', ''), "region": d.get('region', ''),
                "city": d.get('city', ''), "phone": d.get('phone', ''),
                "church": d.get('church', ''), "done": True,
            })
            ex.setdefault("first_seen", datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%S"))
            ex["last_seen"] = datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%S")
            ex.setdefault("username", username)
            ex.setdefault("exam_status", "Pending")
            tnt_bot.user_db[cid] = ex
        tnt_bot.sheet_post({"action": "upsert_user", "chat_id": cid, **ex})

    # ── 2) T&T Exam Candidate Registration (merged from BOTH) ──
    elif sub_type in ('team_registration', 'register_exam_candidate'):
        with tnt_bot.lock:
            ex = tnt_bot.user_db.get(cid, {})
            ex.update({
                "name": d.get('name', ''), "year": d.get('year', ''),
                "dept": d.get('dept', ''), "phone": d.get('phone', ''),
                "church": d.get('church', ''),
                "parents_names": d.get('parents_names', ''),
                "gift_of_teaching": d.get('gift_of_teaching', ''),
                "previously_taught": d.get('previously_taught', ''),
                "fallback_team": d.get('fallback_team', ''),
                "exam_status": "Pending",
            })
            ex.setdefault("first_seen", datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%S"))
            ex["last_seen"] = datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%S")
            ex.setdefault("username", username)
            tnt_bot.user_db[cid] = ex
        # Sheet — send BOTH keys so either backend works
        tnt_bot.sheet_post({
            "action": "register_candidate", "chat_id": cid,
            "team_key": "team_3", "team_name": "Teaching and Training Team",
            "name": d.get('name', ''), "year": d.get('year', ''),
            "dept": d.get('dept', ''), "phone": d.get('phone', ''),
            "church": d.get('church', ''),
            "parents_names": d.get('parents_names', ''),
            "gift_of_teaching": d.get('gift_of_teaching', ''),
            "previously_taught": d.get('previously_taught', ''),
            "fallback_team": d.get('fallback_team', ''),
            "status": "Pending",
        })
        tnt_bot.notify_admins(
            f"📋 <b>New T&amp;T Application</b>\n\n"
            f"👤 {html.escape(d.get('name',''))}\n"
            f"🎓 {html.escape(d.get('year',''))}\n"
            f"🏢 {html.escape(d.get('dept',''))}\n"
            f"📱 <code>{html.escape(d.get('phone',''))}</code>\n"
            f"⛪ {html.escape(d.get('church',''))}\n\n"
            f"🎁 Gift: <b>{html.escape(d.get('gift_of_teaching',''))}</b>\n"
            f"📖 Taught: <b>{html.escape(d.get('previously_taught',''))}</b>\n"
            f"🔄 Fallback: {html.escape(d.get('fallback_team','—'))}"
        )

    # ── 3) Chat Hub ──
    elif sub_type == 'chat_hub':
        tnt_bot.sheet_post({
            "type": "chat_hub", "chat_id": cid, "username": username,
            "chat_type": d.get('chat_type'), "message": d.get('message'),
            "contact_phone": d.get('contact_phone', ''),
            "contact_telegram": d.get('contact_telegram', ''),
        })
        tnt_bot.notify_admins(
            f"💬 <b>{html.escape(str(d.get('chat_type','')).upper())}</b>\n"
            f"From <code>{cid}</code>\n\n{html.escape(d.get('message',''))}"
        )

    return jsonify({"status": "success"})


# ══════════════════════════════════════════════════════════════
# 🤖 BOT HANDLERS
# ══════════════════════════════════════════════════════════════
bot = tnt_bot.bot

@bot.message_handler(commands=['start'])
def _start(message):
    tnt_bot.track(message.chat.id, source="bot",
                  username=(message.from_user.username if message.from_user else None))
    bot.send_message(message.chat.id,
        "🎯 <b>Welcome to Teaching & Training Team Official Bot!</b>\n\n"
        "👇 Tap the <b>blue button at the bottom-left</b> of the chat to open the Mini App:",
        parse_mode='HTML', reply_markup=ReplyKeyboardRemove())

@bot.message_handler(commands=['myid'])
def _myid(message):
    bot.reply_to(message,
        f"🆔 <code>{message.chat.id}</code>\n"
        f"👤 @{message.from_user.username or 'none'}\n"
        f"🔑 Admin: {'✅ Yes' if tnt_bot.is_admin(message.chat.id) else '❌ No'}",
        parse_mode='HTML')

@bot.message_handler(commands=['sheet_test'])
def _sheet_test(message):
    if not tnt_bot.is_admin(message.chat.id):
        bot.reply_to(message, "⛔ Admin only."); return
    bot.reply_to(message, "🧪 Testing Google Sheet...")
    test_resp = tnt_bot.sheet_post({"action": "ping"})
    get_resp = tnt_bot.sheet_get({"action": "get_all_users"})
    msg = f"📤 POST: {'✅ OK' if test_resp else '❌ Failed'}\n"
    msg += f"📥 GET:  {'✅ OK' if get_resp and get_resp.get('ok') else '❌ Failed'}\n"
    bot.send_message(message.chat.id, msg, parse_mode='HTML')

@bot.message_handler(commands=['pending'])
def _pending(message):
    if not tnt_bot.is_admin(message.chat.id): return
    pend = [(c, u) for c, u in tnt_bot.user_db.items() if u.get("exam_status") == "Pending"]
    if not pend:
        bot.reply_to(message, "✅ No pending candidates."); return
    msg = f"📋 <b>Pending Candidates ({len(pend)}):</b>\n\n"
    for cid, u in pend:
        msg += f"👤 {html.escape(u.get('name','?'))} | 🆔 <code>{cid}</code>\n"
    bot.send_message(message.chat.id, msg, parse_mode='HTML')

@bot.message_handler(commands=['pass'])
def _pass(message):
    if not tnt_bot.is_admin(message.chat.id): return
    parts = message.text.split()
    if len(parts) < 2:
        bot.reply_to(message, "Usage: /pass <chat_id>"); return
    cid = parts[1].strip()
    with tnt_bot.lock:
        if cid not in tnt_bot.user_db:
            bot.reply_to(message, "❌ User ID not found."); return
        tnt_bot.user_db[cid]["exam_status"] = "Passed"
        name = tnt_bot.user_db[cid].get("name", "Candidate")
    tnt_bot.sheet_post({"action": "update_result", "chat_id": cid, "status": "Passed"})
    try:
        bot.send_message(cid,
            f"🎉 <b>Congratulations {html.escape(name)}!</b>\n\n"
            f"You <b>PASSED</b> the T&T exam!\n"
            f"📅 Interview Date: <b>{TNT_INTERVIEW_DATE}</b>\n\n"
            f"<i>\"Whatever you do, work at it with all your heart.\" — Colossians 3:23</i>",
            parse_mode='HTML')
        bot.reply_to(message, f"✅ {name} marked PASSED and notified.")
    except Exception as e:
        bot.reply_to(message, f"✅ Marked, but notify failed: {e}")

@bot.message_handler(commands=['fail'])
def _fail(message):
    if not tnt_bot.is_admin(message.chat.id): return
    parts = message.text.split()
    if len(parts) < 2:
        bot.reply_to(message, "Usage: /fail <chat_id>"); return
    cid = parts[1].strip()
    with tnt_bot.lock:
        if cid not in tnt_bot.user_db:
            bot.reply_to(message, "❌ User ID not found."); return
        tnt_bot.user_db[cid]["exam_status"] = "Failed"
        name = tnt_bot.user_db[cid].get("name", "Candidate")
        fb = tnt_bot.user_db[cid].get("fallback_team", "Assigned Team")
    tnt_bot.sheet_post({"action": "update_result", "chat_id": cid, "status": "Failed", "fallback_team": fb})
    try:
        bot.send_message(cid,
            f"❌ <b>Exam Not Passed</b>\n\n"
            f"Dear {html.escape(name)}, you did not pass.\n"
            f"🔄 Assigned to: <b>{html.escape(fb)}</b>\n\n"
            f"<i>\"For I know the plans I have for you.\" — Jeremiah 29:11</i>\n"
            f"Don't be discouraged!",
            parse_mode='HTML')
        bot.reply_to(message, f"✅ {name} marked FAILED and notified.")
    except Exception as e:
        bot.reply_to(message, f"✅ Marked, but notify failed: {e}")

@bot.message_handler(commands=['tnt_list'])
def _tnt_list(message):
    if not tnt_bot.is_admin(message.chat.id): return
    bot.reply_to(message, "🔄 Fetching...")
    data = tnt_bot.sheet_get({"action": "get_team_registrations", "team_key": "team_3"})
    rows = (data or {}).get("registrations", [])
    if not rows:
        bot.send_message(message.chat.id, "📭 No registrations yet."); return
    lines = [f"🎯 <b>T&amp;T Registrations — {len(rows)}</b>\n"]
    for i, r in enumerate(rows, 1):
        lines.append(
            f"<b>{i}. {html.escape(str(r.get('name','?')))}</b>\n"
            f"   📱 <code>{html.escape(str(r.get('phone','') or '—'))}</code>\n"
            f"   🎁 Gift: <b>{html.escape(str(r.get('gift_of_teaching','') or '—'))}</b>\n"
            f"   🔄 Fallback: {html.escape(str(r.get('fallback_team','') or '—'))}\n"
        )
    for i in range(0, len(lines), 10):
        bot.send_message(message.chat.id, "\n".join(lines[i:i+10]), parse_mode='HTML')


# ══════════════════════════════════════════════════════════════
# 🚀 ENTRY POINT
# ══════════════════════════════════════════════════════════════
def run_flask():
    port = int(os.environ.get("PORT", 7860))
    app.run(host='0.0.0.0', port=port, threaded=True, use_reloader=False)


if __name__ == "__main__":
    print("=" * 60)
    print("🚀 STARTING T&T COLLABORATED BOT")
    print("=" * 60)
    tnt_bot.load_from_sheet()
    Thread(target=run_flask, daemon=True).start()
    Thread(target=bot.infinity_polling,
           kwargs={"timeout": 30, "long_polling_timeout": 30}, daemon=True).start()
    print(f"✅ Running. Users loaded: {len(tnt_bot.user_db)}")
    while True:
        time.sleep(3600)
