# ══════════════════════════════════════════════════════════════
# 🎯 Teaching & Training Team Bot — Standalone Repository
# ══════════════════════════════════════════════════════════════
import os
import json
import html
import random
import queue
import requests
import telebot
import time
from telebot.types import ReplyKeyboardRemove
from flask import Flask, request, jsonify, Response
from threading import Thread, Lock
from datetime import datetime, timedelta

# ══════════════════════════════════════════════════════════════
# 🔑 CONFIG — T&T ONLY
# ══════════════════════════════════════════════════════════════
TNT_BOT_TOKEN = os.environ.get("TNT_BOT_TOKEN", "9103369358:AAHvI_rX3-z0CdHnwAgm9Dd8Xlc15OT4zaI")
TNT_ADMIN_IDS = ["6120164042"]  # T&T Admin IDs
TNT_SHEET_URL = os.environ.get("TNT_SHEET_URL", "")

# ─── Optional Gemini ───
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
# 🎯 T&T CONFIG
# ══════════════════════════════════════════════════════════════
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

ALL_TEAMS = [
    "Teaching and Training Team",
    "Prayer Mobilizer Team",
    "Guidance & Counseling Team",
    "Evangelism Mobilizer Team",
    "Worship Team",
    "Love Sharing Mobilizer Team",
    "Art and Literature Team",
    "Fundraising Team",
    "Natanim (Hospitality) Team",
    "Choir Team",
    "Digital Media Team",
]

# ══════════════════════════════════════════════════════════════
# 🏢 T&T Runtime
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

    def sheet_post(self, payload, timeout=15):
        if not TNT_SHEET_URL:
            print("[TNT][Sheet] Error: TNT_SHEET_URL is not set!")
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
                    "activity_dates": [],
                }
        local_loaded = self._load_local_backup()
        merged = dict(local_loaded)
        merged.update(sheet_loaded)
        with self.lock:
            self.user_db = merged
        print(f"[TNT] Loaded {len(self.user_db)} user(s)")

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
                }
            u = self.user_db[cid]
            u["last_seen"] = now_iso
            if username and not u.get("username"):
                u["username"] = username
            if source == "bot":
                u["bot_opens"] = int(u.get("bot_opens") or 0) + 1
            elif source == "mini_app":
                u["mini_app_opens"] = int(u.get("mini_app_opens") or 0) + 1
            if today not in u["activity_dates"]:
                u["activity_dates"].append(today)
        self._save_local_backup()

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
            ])
        with self.devo_lock:
            self.devo_cache["date"] = today
            self.devo_cache["text"] = text
        return text


tnt_bot = TnTBot()
app = Flask(__name__)

# ══════════════════════════════════════════════════════════════
# 🌐 HTML BUILDER (T&T Only)
# ══════════════════════════════════════════════════════════════
def _build_fallback_options():
    options = []
    for team in ALL_TEAMS:
        if team == "Teaching and Training Team":
            continue
        options.append(f'<option value="{html.escape(team)}">{html.escape(team)}</option>')
    return "\n".join(options)


def build_mini_app_html():
    fallback_html = _build_fallback_options()
    objectives_html = html.escape(TEACHING_TRAINING_OBJECTIVES)
    
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Teaching & Training Team Hub</title>
<script src="https://telegram.org/js/telegram-web-app.js"></script>
<script src="https://cdn.tailwindcss.com"></script>
<style>
.dev-credit{{font-family:'Lucida Calligraphy','Segoe Script',cursive;color:#1E90FF;font-weight:bold}}
.hero-gradient{{background:linear-gradient(135deg,#059669 0%,#10b981 50%,#34d399 100%)}}
.card-hover{{transition:all .25s ease}}
.card-hover:active{{transform:scale(.96)}}
@keyframes slide-up{{from{{transform:translateY(20px);opacity:0}}to{{transform:translateY(0);opacity:1}}}}
.animate-slide-up{{animation:slide-up .35s ease-out}}
</style>
</head>
<body class="bg-slate-900 text-slate-100 min-h-screen pb-20 font-sans">
<div id="success-overlay" class="hidden fixed inset-0 z-[999] flex items-center justify-center bg-slate-900/80 backdrop-blur-sm">
<div class="bg-slate-800 border-2 border-emerald-500 rounded-3xl p-8 mx-6 max-w-sm text-center shadow-2xl">
<div class="w-20 h-20 rounded-full bg-emerald-500 flex items-center justify-center text-4xl mx-auto mb-4">✅</div>
<h3 class="text-lg font-bold text-emerald-400 mb-1">Submitted!</h3>
<p class="text-xs text-slate-400">Received.</p>
</div>
</div>
<div class="hero-gradient p-5 text-center sticky top-0 z-50 shadow-xl">
<div class="flex items-center justify-center space-x-2">
<span class="text-2xl">🎯</span>
<h1 class="text-lg font-extrabold text-white">Teaching & Training Team</h1>
</div>
<p class="text-[11px] text-emerald-100 mt-0.5 italic">"Growing in the Word, serving the Body."</p>
<p class="dev-credit text-xs mt-1">💻 Halaale Tech</p>
</div>
<div class="max-w-md mx-auto p-4 space-y-4">
<div id="view-menu" class="space-y-4">
<div class="hero-gradient rounded-2xl p-5 shadow-lg animate-slide-up">
<p class="text-xs text-emerald-100 mb-1">✨ Welcome</p>
<h2 class="text-base font-bold text-white mb-1">T&T Team Hub</h2>
<p class="text-[11px] text-emerald-100/90">Find all services in one place.</p>
</div>
<div class="grid grid-cols-2 gap-3">
<button onclick="switchView('register')" class="card-hover bg-slate-800 border border-slate-700 p-4 rounded-2xl text-center shadow-lg"><span class="text-3xl">📝</span><span class="text-xs font-bold text-emerald-300 block mt-2">Registration</span></button>
<button onclick="switchView('myinfo')" class="card-hover bg-slate-800 border border-slate-700 p-4 rounded-2xl text-center shadow-lg"><span class="text-3xl">👤</span><span class="text-xs font-bold text-emerald-300 block mt-2">My Info</span></button>
<button onclick="switchView('team')" class="card-hover bg-slate-800 border border-slate-700 p-4 rounded-2xl text-center shadow-lg"><span class="text-3xl">👥</span><span class="text-xs font-bold text-emerald-300 block mt-2">T&T Team</span></button>
<button onclick="switchView('team-reg')" class="card-hover bg-slate-800 border border-emerald-500 p-4 rounded-2xl text-center shadow-lg"><span class="text-3xl">✍️</span><span class="text-xs font-bold text-emerald-300 block mt-2">Join T&T</span></button>
<button onclick="switchView('bible')" class="card-hover bg-slate-800 border border-slate-700 p-4 rounded-2xl text-center shadow-lg col-span-2"><span class="text-3xl">📖</span><span class="text-xs font-bold text-emerald-300 block mt-2">Daily Devotion</span></button>
</div>
</div>

<!-- REGISTRATION VIEW -->
<div id="view-register" class="hidden bg-slate-800 rounded-2xl shadow-xl p-5 border border-slate-700 space-y-4 animate-slide-up">
<div class="flex items-center justify-between border-b border-slate-700 pb-3">
<h2 class="text-base font-bold text-emerald-400">📝 Member Registration</h2>
<button onclick="switchView('menu')" class="text-xs bg-slate-700 hover:bg-slate-600 px-3 py-1.5 rounded-lg text-slate-300">← Back</button>
</div>
<form id="regForm" class="space-y-3">
<div><label class="block text-xs font-medium text-slate-300 mb-1">Full Name</label><input type="text" id="reg_name" required class="w-full bg-slate-700 border border-slate-600 rounded-xl px-3 py-2 text-sm"></div>
<div><label class="block text-xs font-medium text-slate-300 mb-1">Year of Study</label><select id="reg_year" class="w-full bg-slate-700 border border-slate-600 rounded-xl px-3 py-2 text-sm">
<option>Remedial</option><option>1st Year</option><option>2nd Year</option><option>3rd Year</option><option>4th Year</option><option>5th Year</option><option>6th Year</option><option>7th Year</option><option>Graduated</option>
</select></div>
<div><label class="block text-xs font-medium text-slate-300 mb-1">Department</label><input type="text" id="reg_dept" required class="w-full bg-slate-700 border border-slate-600 rounded-xl px-3 py-2 text-sm"></div>
<div><label class="block text-xs font-medium text-slate-300 mb-1">Phone</label><input type="tel" id="reg_phone" required class="w-full bg-slate-700 border border-slate-600 rounded-xl px-3 py-2 text-sm"></div>
<div><label class="block text-xs font-medium text-slate-300 mb-1">Church</label><input type="text" id="reg_church" required class="w-full bg-slate-700 border border-slate-600 rounded-xl px-3 py-2 text-sm"></div>
<button type="submit" class="w-full bg-gradient-to-r from-emerald-600 to-teal-600 text-white font-bold py-3 rounded-xl text-sm">✅ Complete Registration</button>
</form>
</div>

<!-- MY INFO VIEW -->
<div id="view-myinfo" class="hidden bg-slate-800 rounded-2xl shadow-xl p-5 border border-slate-700 space-y-4 animate-slide-up">
<div class="flex items-center justify-between border-b border-slate-700 pb-3">
<h2 class="text-base font-bold text-emerald-400">👤 My Information</h2>
<button onclick="switchView('menu')" class="text-xs bg-slate-700 hover:bg-slate-600 px-3 py-1.5 rounded-lg text-slate-300">← Back</button>
</div>
<div id="myinfo-content" class="text-sm space-y-2 text-slate-300"><p class="text-slate-400 text-center py-6">Loading...</p></div>
</div>

<!-- T&T TEAM VIEW -->
<div id="view-team" class="hidden space-y-4 animate-slide-up">
<div class="flex items-center justify-between bg-slate-800 p-3 rounded-xl border border-slate-700">
<h2 class="text-sm font-bold text-emerald-400">👥 T&T Team</h2>
<button onclick="switchView('menu')" class="text-xs bg-slate-700 hover:bg-slate-600 px-3 py-1.5 rounded-lg text-slate-300">← Back</button>
</div>
<div class="bg-slate-800 border border-slate-700 p-4 rounded-xl space-y-2">
<h3 class="text-xs font-bold text-emerald-300">3. Teaching and Training Team</h3>
<p class="text-[11px] text-slate-400 leading-relaxed whitespace-pre-line">{objectives_html}</p>
<p class="text-xs font-bold text-indigo-300 mt-3">Meeting day: Every Tuesday 11:00 - 1:30</p>
</div>
</div>

<!-- BIBLE VIEW -->
<div id="view-bible" class="hidden bg-slate-800 rounded-2xl shadow-xl p-5 border border-slate-700 space-y-4 animate-slide-up">
<div class="flex items-center justify-between border-b border-slate-700 pb-3">
<h2 class="text-base font-bold text-emerald-400">📖 Daily Devotion</h2>
<button onclick="switchView('menu')" class="text-xs bg-slate-700 hover:bg-slate-600 px-3 py-1.5 rounded-lg text-slate-300">← Back</button>
</div>
<p id="devotionText" class="italic text-sm text-slate-200 leading-relaxed p-4 bg-slate-900/40 rounded-xl">📖 Loading verse...</p>
</div>

<!-- T&T TEAM REGISTRATION FORM -->
<div id="view-team-reg" class="hidden bg-slate-800 rounded-2xl shadow-xl p-5 border border-slate-700 space-y-4 animate-slide-up">
<div class="flex items-center justify-between border-b border-slate-700 pb-3">
<h2 class="text-sm font-bold text-emerald-400">🎯 Join Teaching & Training Team</h2>
<button onclick="switchView('menu')" class="text-xs bg-slate-700 hover:bg-slate-600 px-3 py-1.5 rounded-lg text-slate-300">← Back</button>
</div>

<!-- ⚠️ INTERVIEW WARNING -->
<div class="bg-amber-900/30 border-2 border-amber-500/60 rounded-xl p-4">
<p class="text-sm font-bold text-amber-300 mb-2">⚠️ Important Notice</p>
<p class="text-[11px] text-amber-200 leading-relaxed">
Joining the Teaching & Training Team requires <b>Written and Oral Interviews</b>.
If you pass the interview, you will become a member of the T&T Team.
If you do not pass, you will be assigned to the team you select below.
</p>
</div>

<form id="teamRegForm" class="space-y-3">
<input type="hidden" id="selected_team_key" value="team_3">
<div><label class="block text-xs font-medium text-slate-300 mb-1">Full Name</label><input type="text" id="t_name" required class="w-full bg-slate-700 border border-slate-600 rounded-xl px-3 py-2 text-sm"></div>
<div><label class="block text-xs font-medium text-slate-300 mb-1">Year of Study</label><select id="t_year" class="w-full bg-slate-700 border border-slate-600 rounded-xl px-3 py-2 text-sm">
<option>Remedial</option><option>1st Year</option><option>2nd Year</option><option>3rd Year</option><option>4th Year</option><option>5th Year</option><option>6th Year</option><option>7th Year</option><option>Graduated</option>
</select></div>
<div><label class="block text-xs font-medium text-slate-300 mb-1">Department</label><input type="text" id="t_dept" required class="w-full bg-slate-700 border border-slate-600 rounded-xl px-3 py-2 text-sm"></div>
<div><label class="block text-xs font-medium text-slate-300 mb-1">Phone</label><input type="tel" id="t_phone" required class="w-full bg-slate-700 border border-slate-600 rounded-xl px-3 py-2 text-sm"></div>
<div><label class="block text-xs font-medium text-slate-300 mb-1">Church</label><input type="text" id="t_church" required class="w-full bg-slate-700 border border-slate-600 rounded-xl px-3 py-2 text-sm"></div>

<!-- T&T EXTRA FIELDS -->
<div class="border-t-2 border-emerald-500/30 pt-4 mt-2 space-y-3">
<p class="text-sm font-bold text-emerald-300">T&T Extra Info</p>
<div><label class="block text-xs font-medium text-slate-300 mb-1">Father's and Mother's names in fellowship</label><input type="text" id="t_parents_names" class="w-full bg-slate-700 border border-slate-600 rounded-xl px-3 py-2 text-sm"></div>
<div><label class="block text-xs font-medium text-slate-300 mb-1">Do you have a gift of teaching or preaching?</label><select id="t_gift_of_teaching" class="w-full bg-slate-700 border border-slate-600 rounded-xl px-3 py-2 text-sm">
<option value="No">No</option><option value="Yes">Yes</option>
</select></div>
<div><label class="block text-xs font-medium text-slate-300 mb-1">Have you previously taught or preached?</label><select id="t_previously_taught" class="w-full bg-slate-700 border border-slate-600 rounded-xl px-3 py-2 text-sm">
<option value="No">No</option><option value="Yes">Yes</option>
</select></div>
</div>

<!-- ⚠️ FALLBACK DROPDOWN -->
<div class="border-t-2 border-amber-500/30 pt-4 mt-2 space-y-3">
<p class="text-sm font-bold text-amber-300">🔄 Fallback Team (If you don't pass the interview)</p>
<div><label class="block text-xs font-medium text-slate-300 mb-1">Choose your alternative team:</label>
<select id="t_fallback_team" class="w-full bg-slate-700 border border-slate-600 rounded-xl px-3 py-2 text-sm">
<option value="">— Select a team —</option>
{fallback_html}
</select>
</div>
</div>

<button type="submit" class="w-full bg-gradient-to-r from-emerald-600 to-teal-600 text-white font-bold py-3 rounded-xl text-sm">✅ Submit T&T Application</button>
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
        let localId = localStorage.getItem('tnt_local_id');
        if (!localId) {{ localId = 'local_' + Date.now() + '_' + Math.random().toString(36).substring(2, 11); localStorage.setItem('tnt_local_id', localId); }}
        return localId;
    }} catch (e) {{ return 'session_' + Date.now() + '_' + Math.random().toString(36).substring(2, 11); }}
}}
readTelegramUser();
setTimeout(() => {{ if (!userId) userId = getOrCreateLocalId(); }}, 3000);
function cacheUser(u) {{ try {{ if (userId) localStorage.setItem('tnt_user_' + userId, JSON.stringify(u)); }} catch (e) {{}} }}
function readCachedUser() {{ try {{ const r = userId && localStorage.getItem('tnt_user_' + userId); return r ? JSON.parse(r) : null; }} catch (e) {{ return null; }} }}
const VIEWS = ['menu','register','myinfo','team','bible','team-reg'];
function esc(s) {{ return String(s ?? '').replace(/[&<>"']/g, c => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[c])); }}
function switchView(viewName) {{
    VIEWS.forEach(v => {{ const el = document.getElementById('view-' + v); if (el) el.classList.add('hidden'); }});
    const target = document.getElementById('view-' + viewName);
    if (!target) return;
    target.classList.remove('hidden');
    window.scrollTo({{ top: 0, behavior: 'smooth' }});
    if (viewName === 'myinfo') loadMyInfo();
    else if (viewName === 'bible') loadDailyDevotion();
}}
async function postData(payload) {{
    const res = await fetch('/api/submit', {{ method: 'POST', headers: {{ 'Content-Type': 'application/json' }}, body: JSON.stringify(payload) }});
    if (!res.ok) throw new Error('Request failed: ' + res.status);
    return res.json();
}}
async function loadDailyDevotion() {{
    try {{
        const res = await fetch('/api/daily-devotion');
        const data = await res.json();
        document.getElementById('devotionText').innerText = '📖 ' + data.devotion;
    }} catch (e) {{
        document.getElementById('devotionText').innerText = '📖 "Be still, and know that I am God." — Psalm 46:10';
    }}
}}
async function loadMyInfo() {{
    const container = document.getElementById('myinfo-content');
    container.innerHTML = '<p class="text-slate-400 text-center py-4">Loading...</p>';
    if (!userId) userId = getOrCreateLocalId();
    const user = readCachedUser();
    if (user) {{
        container.innerHTML = `<div class="space-y-2 bg-slate-700/30 p-4 rounded-xl border border-slate-700">
            <p><strong>👤 Name:</strong> ${{esc(user.name)}}</p>
            <p><strong>🎓 Year:</strong> ${{esc(user.year)}}</p>
            <p><strong>🏢 Department:</strong> ${{esc(user.dept)}}</p>
            <p><strong>📱 Phone:</strong> ${{esc(user.phone)}}</p>
        </div>`;
    }} else {{
        container.innerHTML = '<p class="text-amber-400 text-center">You have not registered yet.</p>';
    }}
}}
document.getElementById('regForm').addEventListener('submit', async (e) => {{
    e.preventDefault();
    if (!userId) userId = getOrCreateLocalId();
    const data = {{
        name: document.getElementById('reg_name').value,
        year: document.getElementById('reg_year').value,
        dept: document.getElementById('reg_dept').value,
        phone: document.getElementById('reg_phone').value,
        church: document.getElementById('reg_church').value,
    }};
    try {{
        await postData({{ type: 'registration', chat_id: userId, username, ...data }});
        cacheUser(data);
        document.getElementById('success-overlay').classList.remove('hidden');
        setTimeout(() => {{ document.getElementById('success-overlay').classList.add('hidden'); switchView('menu'); }}, 2200);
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
        fallback_team: document.getElementById('t_fallback_team').value,
    }};
    try {{
        await postData(payload);
        document.getElementById('success-overlay').classList.remove('hidden');
        setTimeout(() => {{ document.getElementById('success-overlay').classList.add('hidden'); switchView('menu'); }}, 2200);
    }} catch (e) {{ alert('Team registration failed.'); }}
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
# 🌐 FLASK ROUTES (T&T ONLY)
# ══════════════════════════════════════════════════════════════
@app.route('/')
def home():
    return Response(MINI_APP_HTML, mimetype='text/html; charset=utf-8')

@app.route('/api/daily-devotion', methods=['GET'])
def devotion():
    try:
        return jsonify({"date": datetime.utcnow().strftime("%Y-%m-%d"), "devotion": tnt_bot.get_devotion()})
    except Exception:
        return jsonify({"date": "", "devotion": "Be still, and know that I am God."})

@app.route('/api/submit', methods=['POST'])
def submit():
    d = request.get_json(silent=True) or {}
    sub_type = d.get('type')
    cid = str(d.get('chat_id', ''))
    username = d.get('username', 'web_user')
    if not cid:
        return jsonify({"status": "error", "message": "Missing ID"}), 400

    tnt_bot.track(cid, source="mini_app", username=username)

    if sub_type == 'registration':
        # Save user info to memory
        with tnt_bot.lock:
            ex = tnt_bot.user_db.get(cid, {})
            ex.update({
                "name": d.get('name', ''), "year": d.get('year', ''),
                "dept": d.get('dept', ''), "phone": d.get('phone', ''),
                "church": d.get('church', ''), "done": True,
            })
            ex.setdefault("first_seen", datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%S"))
            ex["last_seen"] = datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%S")
            ex.setdefault("username", username)
            tnt_bot.user_db[cid] = ex
        # Push to sheet
        tnt_bot.sheet_post({"action": "upsert_user", "chat_id": cid, **ex})

    elif sub_type == 'team_registration':
        # Save team registration
        payload = {
            "type": "team_registration", "chat_id": cid, "username": username,
            "team_key": d.get('team_key', 'team_3'),
            "team_name": "Teaching and Training Team",
            "name": d.get('name', ''),
            "year": d.get('year', ''),
            "dept": d.get('dept', ''),
            "phone": d.get('phone', ''),
            "church": d.get('church', ''),
            "parents_names": d.get('parents_names', ''),
            "gift_of_teaching": d.get('gift_of_teaching', ''),
            "previously_taught": d.get('previously_taught', ''),
            "fallback_team": d.get('fallback_team', ''),
        }
        tnt_bot.sheet_post(payload)
        tnt_bot.notify_admins(
            f"📋 <b>New T&amp;T Registration</b>\n\n"
            f"👤 {html.escape(d.get('name',''))}\n"
            f"🎓 {html.escape(d.get('year',''))}\n"
            f"🏢 {html.escape(d.get('dept',''))}\n"
            f"📱 <code>{html.escape(d.get('phone',''))}</code>\n"
            f"⛪ {html.escape(d.get('church',''))}\n\n"
            f"🎯 <b>T&amp;T Extra Info:</b>\n"
            f"👨‍👩‍👧 Parents: {html.escape(d.get('parents_names',''))}\n"
            f"🎁 Gift: <b>{html.escape(d.get('gift_of_teaching',''))}</b>\n"
            f"📖 Taught: <b>{html.escape(d.get('previously_taught',''))}</b>\n\n"
            f"🔄 <b>Fallback Team:</b> {html.escape(d.get('fallback_team','—'))}"
        )

    return jsonify({"status": "success"})


# ══════════════════════════════════════════════════════════════
# 🤖 BOT HANDLERS
# ══════════════════════════════════════════════════════════════
bot = tnt_bot.bot

@bot.message_handler(commands=['start'])
def _start(message):
    tnt_bot.track(message.chat.id, source="bot", username=(message.from_user.username if message.from_user else None))
    bot.send_message(message.chat.id,
        "🎯 <b>Welcome to Teaching & Training Team Official Bot!</b> 🎯\n\n"
        "👇 Tap the <b>blue button at the bottom-left</b> of the chat to open the Mini App:\n",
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

@bot.message_handler(commands=['tnt_list'])
def _tnt_list(message):
    if not tnt_bot.is_admin(message.chat.id):
        bot.reply_to(message, "⛔ Admin only."); return
    bot.reply_to(message, "🔄 Fetching T&T registrations...")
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
    print("🚀 STARTING T&T STANDALONE BOT")
    print("=" * 60)
    tnt_bot.load_from_sheet()
    Thread(target=run_flask, daemon=True).start()
    Thread(target=bot.infinity_polling, kwargs={"timeout": 30, "long_polling_timeout": 30}, daemon=True).start()
    print(f"✅ T&T Bot running. Users loaded: {len(tnt_bot.user_db)}")
    while True:
        time.sleep(3600)
