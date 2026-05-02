import os, shutil, random, string, webbrowser, qrcode
from io import BytesIO
from kivy.config import Config

# --- MOBILE WINDOW CONFIG ---
Config.set('graphics', 'width', '360')
Config.set('graphics', 'height', '640')
Config.set('graphics', 'resizable', False)

from kivy.app import App
from kivy.uix.screenmanager import Screen, ScreenManager
from kivy.utils import platform
from kivy.metrics import dp
from kivy.core.window import Window
from kivy.graphics import Color, Rectangle, RoundedRectangle
from kivy.clock import Clock
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput
from kivy.uix.button import Button
from kivy.uix.spinner import Spinner
from kivy.uix.togglebutton import ToggleButton
from kivy.uix.popup import Popup
from kivy.uix.tabbedpanel import TabbedPanel, TabbedPanelItem
from kivy.uix.image import Image
from kivy.uix.widget import Widget
from kivy.core.image import Image as CoreImage

from database import Database
from email_utils import send_verification_email_safe, generate_verification_code

db = Database()

# --- THEME COLORS ---
BG = (0.95, 0.96, 0.99, 1)
PRIMARY = (0.1, 0.5, 0.8, 1)
PURPLE = (0.5, 0.3, 0.8, 1)
SUCCESS = (0.0, 0.65, 0.35, 1)
DANGER = (0.8, 0.2, 0.2, 1)
TEXT = (0.1, 0.1, 0.1, 1)
MUTED = (0.45, 0.45, 0.45, 1)

Window.clearcolor = BG

# --- KEYBOARD FIX FOR ANDROID ---
if platform == 'android':
    from jnius import autoclass
    from android import activity

    Window.softinput_mode = 'below_target'  # App moves UP when typing
else:
    autoclass = None


# --- MODERN UI HELPERS ---
def themed_input(hint, pwd=False):
    return TextInput(
        hint_text=hint, password=pwd, multiline=False,
        size_hint_y=None, height=dp(50), font_size='16sp',
        padding=[dp(12), dp(14), dp(12), dp(12)]
    )


def themed_button(text, color=PRIMARY, h=55):
    btn = Button(text=text, size_hint_y=None, height=dp(h), background_normal="", background_color=(0, 0, 0, 0),
                 color=(1, 1, 1, 1), bold=True, font_size='16sp')
    with btn.canvas.before:
        Color(*color)
        btn.rect = RoundedRectangle(pos=btn.pos, size=btn.size, radius=[dp(12), ])
    btn.bind(pos=lambda i, v: setattr(btn.rect, 'pos', i.pos), size=lambda i, v: setattr(btn.rect, 'size', i.size))
    return btn


def set_rounded_panel(widget, color=(1, 1, 1, 1), r=15):
    with widget.canvas.before:
        Color(*color)
        widget.bg_rect = RoundedRectangle(pos=widget.pos, size=widget.size, radius=[dp(r), ])
    widget.bind(pos=lambda i, v: setattr(widget.bg_rect, 'pos', i.pos),
                size=lambda i, v: setattr(widget.bg_rect, 'size', i.size))


def show_popup(title, message):
    c = BoxLayout(orientation='vertical', padding=20, spacing=15);
    set_rounded_panel(c)
    c.add_widget(Label(text=message, color=(0, 0, 0, 1), halign='center', markup=True, text_size=(dp(280), None),
                       font_size='16sp'))
    ok = themed_button("OK", PRIMARY, 50);
    ok.bind(on_press=lambda x: p.dismiss());
    c.add_widget(ok)
    p = Popup(title=title, content=c, size_hint=(0.85, 0.5));
    p.open()


# ==========================================
# 1. BASE CLASSES (Parent logic)
# ==========================================

class BaseForm(Screen):
    user_email = ""
    aadhar_path = ""

    def trigger_picker(self, _instance):
        if platform == 'android':
            try:
                Intent = autoclass('android.content.Intent')
                intent = Intent(Intent.ACTION_GET_CONTENT)
                intent.setType("*/*");
                intent.addCategory(Intent.CATEGORY_OPENABLE)
                activity.bind(on_activity_result=self.on_file_result)
                autoclass('org.kivy.android.PythonActivity').mActivity.startActivityForResult(intent, 1001)
            except Exception as e:
                show_popup("Error", str(e))
        else:
            from kivy.uix.filechooser import FileChooserIconView
            c = BoxLayout(orientation='vertical', padding=10);
            fc = FileChooserIconView(path=os.path.expanduser("~"), filters=['*.jpg', '*.pdf', '*.png'])
            btn = themed_button("SELECT FILE", SUCCESS);
            c.add_widget(fc);
            c.add_widget(btn)
            p = Popup(title="Choose File", content=c, size_hint=(0.9, 0.9));
            btn.bind(on_press=lambda x: [self.handle_pc_file(fc.selection), p.dismiss()]);
            p.open()

    def on_file_result(self, req, res, intent):
        if req != 1001 or not intent: return
        try:
            uri = intent.getData();
            dest_dir = os.path.join(App.get_running_app().user_data_dir, "uploads")
            if not os.path.exists(dest_dir): os.makedirs(dest_dir)
            path = os.path.join(dest_dir, f"id_{random.randint(100, 999)}.pdf")
            stream = autoclass('org.kivy.android.PythonActivity').mActivity.getContentResolver().openInputStream(uri)
            with open(path, 'wb') as f:
                buf = bytearray(1024 * 1024)
                while True:
                    read = stream.read(buf);
                    if read <= 0: break
                    f.write(buf[:read])
            stream.close();
            self.aadhar_path = path;
            self.doc_lbl.text = "✓ ID Loaded";
            self.doc_lbl.color = SUCCESS
        except:
            show_popup("Error", "Could not load file.")

    def handle_pc_file(self, sel):
        if sel:
            dest = os.path.join(os.getcwd(), "uploads")
            if not os.path.exists(dest): os.makedirs(dest)
            path = os.path.join(dest, os.path.basename(sel[0]));
            shutil.copy2(sel[0], path)
            self.aadhar_path = path;
            self.doc_lbl.text = "✓ ID Loaded";
            self.doc_lbl.color = SUCCESS


class BasePortal(Screen):
    user_email = ""

    def update_credits(self):
        u = db.query("SELECT credits FROM users WHERE email=?", (self.user_email,), True)
        if hasattr(self, 'c_lbl'):
            val = u['credits'] if u else 0
            self.c_lbl.text = f"{val}"

    def get_qr_tex(self, upi="dir.rams@ybl"):
        """Generates the QR texture for the popup."""
        url = f"upi://pay?pa={upi}&pn=TutorApp&am=100&cu=INR"
        qr = qrcode.make(url)
        buf = BytesIO()
        qr.save(buf, format='png')
        buf.seek(0)
        return CoreImage(buf, ext='png').texture

    def handle_req(self, t):
        u = db.query("SELECT credits FROM users WHERE email=?", (self.user_email,), True)
        if u and u['credits'] > 0:
            db.query("UPDATE users SET credits = credits - 1 WHERE email=?", (self.user_email,))
            db.query("INSERT INTO credit_usage_log (user_email, target_name) VALUES (?,?)",
                     (self.user_email, t['name']))
            show_popup("Success", f"[b]UNLOCKED[/b]\n\nName: {t['name'].upper()}\nPhone: {t.get('phone', 'N/A')}")
            self.update_credits()
        else:
            self.show_pay(t['name'])

    def show_pay(self, name):
        """THE FIX: Adds the QR image and the Purple SCAN button."""
        c = BoxLayout(orientation='vertical', padding=dp(20), spacing=dp(10))
        set_rounded_panel(c, (1, 1, 1, 1))  # Pure white background

        # 1. Text Instructions
        msg = f"[color=000000]Recharge for [b]{name.upper()}[/b]\n\nPay Rs.100 for 10 Credits\nUPI: [b]dir.rams@ybl[/b][/color]"
        c.add_widget(Label(text=msg, markup=True, halign='center', color=(0, 0, 0, 1)))

        # 2. QR CODE IMAGE
        try:
            qr_tex = self.get_qr_tex()
            c.add_widget(Image(texture=qr_tex, size_hint_y=None, height=dp(180)))
        except Exception as e:
            print(f"QR Generation Error: {e}")

        # 3. Transaction ID Input
        self.txn_id_in = themed_input("Enter Transaction ID")
        c.add_widget(self.txn_id_in)

        # 4. BUTTONS (Cancel, Scan QR, I Have Paid)
        btns = BoxLayout(size_hint_y=None, height=dp(50), spacing=10)
        can = themed_button("Cancel", DANGER)
        scan = themed_button("Scan QR", PURPLE)  # Purple button for Scanner
        paid = themed_button("I HAVE PAID", SUCCESS)

        btns.add_widget(can);
        btns.add_widget(scan);
        btns.add_widget(paid)
        c.add_widget(btns)

        # Use height=0.9 so the QR and Input don't get squashed
        p = Popup(title="Buy Credits", content=c, size_hint=(0.95, 0.9))

        # Bindings
        can.bind(on_press=p.dismiss)
        scan.bind(on_press=lambda x: [p.dismiss(), setattr(self.manager, 'current', 'qr_scanner')])
        paid.bind(on_press=lambda x: self.process_pay_req(p))

        p.open()

    def process_pay_req(self, popup):
        if not self.txn_id_in.text.strip():
            self.txn_id_in.hint_text = "TXN ID REQUIRED!"
            return
        db.query("INSERT INTO credit_purchases (user_email, amount, status) VALUES (?,100,?)",
                 (self.user_email, self.txn_id_in.text))
        popup.dismiss()
        show_popup("Sent", "Admin will approve soon")

# ==========================================
# 2. CHILD PORTALS
# ==========================================

class StudentPortal(BasePortal):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.l = BoxLayout(orientation='vertical', padding=10, spacing=10);
        set_rounded_panel(self.l, BG, 0)
        h_card = BoxLayout(size_hint_y=None, height=dp(70), padding=dp(10), spacing=dp(10));
        set_rounded_panel(h_card)
        self.name_lbl = Label(text="Welcome", color=TEXT, bold=True, font_size='14sp', halign='left');
        self.name_lbl.bind(size=lambda i, v: setattr(self.name_lbl, 'text_size', i.size))
        self.c_lbl = Label(text="0", color=(1, 1, 1, 1), bold=True, size_hint_x=None, width=dp(40))
        with self.c_lbl.canvas.before:
            Color(*SUCCESS);
            self.c_lbl.bg = RoundedRectangle(pos=self.c_lbl.pos, size=self.c_lbl.size, radius=[20, ])
        self.c_lbl.bind(pos=lambda i, v: setattr(self.c_lbl.bg, 'pos', i.pos),
                        size=lambda i, v: setattr(self.c_lbl.bg, 'size', i.size))
        h_card.add_widget(self.name_lbl);
        h_card.add_widget(Label(text="Credits:", color=MUTED, size_hint_x=None, width=50));
        h_card.add_widget(self.c_lbl)
        lo = themed_button("Out", DANGER, 35);
        lo.size_hint_x = None;
        lo.width = 60;
        lo.bind(on_press=lambda x: setattr(self.manager, 'current', 'login'));
        h_card.add_widget(lo);
        self.l.add_widget(h_card)
        btns = GridLayout(cols=2, size_hint_y=None, height=dp(55), spacing=5);
        m_b = themed_button("MESSAGES", PRIMARY, 50);
        o_b = themed_button("OFFERS", PURPLE, 50)
        m_b.bind(on_press=lambda x: self.show_messages());
        o_b.bind(on_press=lambda x: self.show_offers("student"));
        btns.add_widget(m_b);
        btns.add_widget(o_b);
        self.l.add_widget(btns)
        self.srch = themed_input("Search Area");
        self.srch.bind(text=lambda i, v: self.load(v.lower()));
        self.l.add_widget(self.srch)
        self.gl = GridLayout(cols=1, spacing=12, size_hint_y=None);
        self.gl.bind(minimum_height=self.gl.setter('height'));
        s = ScrollView();
        s.add_widget(self.gl);
        self.l.add_widget(s);
        self.add_widget(self.l)

    def on_enter(self):
        r = db.query("SELECT name FROM student_profiles WHERE email=?", (self.user_email,), True)
        self.name_lbl.text = f"Welcome, [b]{r['name'].upper() if r else 'GUEST'}[/b]";
        self.name_lbl.markup = True;
        self.update_credits();
        self.load()

    def load(self, q=""):
        self.gl.clear_widgets();
        sql = "SELECT * FROM tutor_profiles WHERE status='approved'";
        p = ()
        if q: sql += " AND (LOWER(area) LIKE ? OR LOWER(city) LIKE ?)"; p = (f"%{q}%", f"%{q}%")
        for t in db.query(sql, p):
            c = BoxLayout(orientation='vertical', size_hint_y=None, height=dp(160), padding=dp(15), spacing=5);
            set_rounded_panel(c)
            c.add_widget(Label(
                text=f"[b][size=18sp]{t['name'].upper()}[/size][/b]\n📚 {t['subjects']}\n📍 {t['area']}, {t.get('city', 'Hyd')}",
                markup=True, color=TEXT, halign='left', text_size=(Window.width - 80, None)))
            b = themed_button("UNLOCK", SUCCESS, 45);
            b.bind(on_press=lambda x, d=t: self.handle_req(d));
            c.add_widget(b);
            self.gl.add_widget(c)


class TutorPortal(BasePortal):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.l = BoxLayout(orientation='vertical', padding=10, spacing=10);
        set_rounded_panel(self.l, BG, 0)
        h_card = BoxLayout(size_hint_y=None, height=dp(70), padding=dp(10), spacing=dp(10));
        set_rounded_panel(h_card)
        self.name_lbl = Label(text="Welcome", color=TEXT, bold=True, font_size='14sp', halign='left');
        self.name_lbl.bind(size=lambda i, v: setattr(self.name_lbl, 'text_size', i.size))
        self.c_lbl = Label(text="0", color=(1, 1, 1, 1), bold=True, size_hint_x=None, width=dp(40))
        with self.c_lbl.canvas.before:
            Color(*SUCCESS);
            self.c_lbl.bg = RoundedRectangle(pos=self.c_lbl.pos, size=self.c_lbl.size, radius=[20, ])
        self.c_lbl.bind(pos=lambda i, v: setattr(self.c_lbl.bg, 'pos', i.pos),
                        size=lambda i, v: setattr(self.c_lbl.bg, 'size', i.size))
        h_card.add_widget(self.name_lbl);
        h_card.add_widget(Label(text="Credits:", color=MUTED, size_hint_x=None, width=50));
        h_card.add_widget(self.c_lbl)
        lo = themed_button("Out", DANGER, 35);
        lo.size_hint_x = None;
        lo.width = 80;
        lo.bind(on_press=lambda x: setattr(self.manager, 'current', 'login'));
        h_card.add_widget(lo);
        self.l.add_widget(h_card)
        btns = GridLayout(cols=2, size_hint_y=None, height=dp(55), spacing=5);
        m_b = themed_button("MESSAGES", PRIMARY, 50);
        o_b = themed_button("OFFERS", PURPLE, 50)
        m_b.bind(on_press=lambda x: self.show_messages());
        o_b.bind(on_press=lambda x: self.show_offers("tutor"));
        btns.add_widget(m_b);
        btns.add_widget(o_b);
        self.l.add_widget(btns)
        self.srch = themed_input("Search Area");
        self.srch.bind(text=lambda i, v: self.load(v.lower()));
        self.l.add_widget(self.srch)
        self.gl = GridLayout(cols=1, spacing=12, size_hint_y=None);
        self.gl.bind(minimum_height=self.gl.setter('height'));
        s = ScrollView();
        s.add_widget(self.gl);
        self.l.add_widget(s);
        self.add_widget(self.l)

    def on_enter(self):
        r = db.query("SELECT name FROM tutor_profiles WHERE email=?", (self.user_email,), True)
        self.name_lbl.text = f"Welcome, [b]{r['name'].upper() if r else 'GUEST'}[/b]";
        self.name_lbl.markup = True;
        self.update_credits();
        self.load()

    def load(self, q=""):
        self.gl.clear_widgets();
        sql = "SELECT * FROM student_profiles WHERE status='approved'";
        p = ()
        if q: sql += " AND (LOWER(area) LIKE ? OR LOWER(city) LIKE ?)"; p = (f"%{q}%", f"%{q}%")
        for s in db.query(sql, p):
            c = BoxLayout(orientation='vertical', size_hint_y=None, height=dp(160), padding=dp(15), spacing=5);
            set_rounded_panel(c)
            c.add_widget(Label(
                text=f"[color=1A73E8][b]STUDENT: {s['name'].upper()}[/b][/color]\n📖 Class {s.get('class', 'N/A')}\n📍 Area: {s['area']}",
                markup=True, color=TEXT, halign='left', text_size=(Window.width - 80, None)))
            b = themed_button("GET CONTACT", SUCCESS, 45);
            b.bind(on_press=lambda x, d=s: self.handle_req(d));
            c.add_widget(b);
            self.gl.add_widget(c)


# ==========================================
# 3. FORMS & LOGIN
# ==========================================

class StudentForm(BaseForm):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        # Main Layout
        root = BoxLayout(orientation='vertical', padding=10, spacing=10);
        set_rounded_panel(root, BG, 0)
        root.add_widget(Label(text="STUDENT REGISTRATION", font_size='22sp', bold=True, color=PRIMARY, size_hint_y=None,
                              height=dp(60)))

        # THE SCROLLVIEW FIX: Put all inputs inside here
        scroll = ScrollView(size_hint=(1, 1))
        grid = GridLayout(cols=1, spacing=8, size_hint_y=None, padding=10);
        grid.bind(minimum_height=grid.setter('height'))

        self.name_in = themed_input("Full Name");
        self.phone_in = themed_input("Phone")
        self.hno_in = themed_input("House No");
        self.strt_in = themed_input("Street")
        self.land_in = themed_input("Landmark");
        self.area_in = themed_input("Area")
        self.city_in = themed_input("City");
        self.pin_in = themed_input("Pin")
        self.cls_in = themed_input("Class");
        self.sub_in = themed_input("Subjects")

        self.doc_lbl = Label(text="No ID Uploaded", color=MUTED, size_hint_y=None, height=25)
        u_btn = themed_button("Upload ID", PRIMARY, 45);
        u_btn.bind(on_press=self.trigger_picker)
        s_btn = themed_button("SUBMIT", SUCCESS, 55);
        s_btn.bind(on_press=self.save)

        for w in [self.name_in, self.phone_in, self.hno_in, self.strt_in, self.land_in, self.area_in, self.city_in,
                  self.pin_in, self.cls_in, self.sub_in, self.doc_lbl, u_btn, s_btn]: grid.add_widget(w)
        scroll.add_widget(grid);
        root.add_widget(scroll);
        self.add_widget(root)

    def save(self, *args):
        if not all([self.name_in.text, self.phone_in.text, self.aadhar_path]): return
        db.query(
            "INSERT INTO student_profiles (email, name, phone, area, city, landmark, house_no, street, pincode, class, subjects, aadhar_path, status) VALUES (?,?,?,?,?,?,?,?,?,?,?,?, 'pending')",
            (self.user_email, self.name_in.text, self.phone_in.text, self.area_in.text, self.city_in.text,
             self.land_in.text, self.hno_in.text, self.strt_in.text, self.pin_in.text, self.cls_in.text,
             self.sub_in.text, self.aadhar_path))
        show_popup("Done", "Wait for Admin");
        self.manager.current = 'login'


class TutorForm(BaseForm):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        root = BoxLayout(orientation='vertical', padding=10, spacing=10);
        set_rounded_panel(root, BG, 0)
        root.add_widget(Label(text="TUTOR REGISTRATION", font_size='22sp', bold=True, color=PRIMARY, size_hint_y=None,
                              height=dp(60)))
        scroll = ScrollView(size_hint=(1, 1))
        grid = GridLayout(cols=1, spacing=8, size_hint_y=None, padding=10);
        grid.bind(minimum_height=grid.setter('height'))
        self.name_in = themed_input("Full Name");
        self.phone_in = themed_input("Phone")
        self.hno_in = themed_input("House No");
        self.strt_in = themed_input("Street")
        self.land_in = themed_input("Landmark");
        self.area_in = themed_input("Area")
        self.city_in = themed_input("City");
        self.pin_in = themed_input("Pin")
        self.sub_in = themed_input("Subjects");
        self.qual_in = themed_input("Qualification")
        self.exp_in = themed_input("Experience");
        self.mode_in = themed_input("Tuition Mode")
        self.doc_lbl = Label(text="No ID Uploaded", color=MUTED, size_hint_y=None, height=25)
        u_btn = themed_button("Upload ID", PRIMARY, 45);
        u_btn.bind(on_press=self.trigger_picker)
        s_btn = themed_button("SUBMIT", SUCCESS, 55);
        s_btn.bind(on_press=self.save)
        for w in [self.name_in, self.phone_in, self.hno_in, self.strt_in, self.land_in, self.area_in, self.city_in,
                  self.pin_in, self.sub_in, self.qual_in, self.exp_in, self.mode_in, self.doc_lbl, u_btn,
                  s_btn]: grid.add_widget(w)
        scroll.add_widget(grid);
        root.add_widget(scroll);
        self.add_widget(root)

    def save(self, *args):
        if not all([self.name_in.text, self.phone_in.text, self.aadhar_path]): return
        db.query(
            "INSERT INTO tutor_profiles (email, name, phone, area, city, landmark, house_no, street, pincode, subjects, qualification, experience, tuition_mode, aadhar_path, status) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?, 'pending')",
            (self.user_email, self.name_in.text, self.phone_in.text, self.area_in.text, self.city_in.text,
             self.land_in.text, self.hno_in.text, self.strt_in.text, self.pin_in.text, self.sub_in.text,
             self.qual_in.text, self.exp_in.text, self.mode_in.text, self.aadhar_path))
        show_popup("Done", "Wait for Admin");
        self.manager.current = 'login'


class Login(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        l = BoxLayout(orientation='vertical', padding=dp(40), spacing=dp(30));
        set_rounded_panel(l, BG, 0)
        l.add_widget(
            Label(text="MY TUTOR LOGIN", font_size='24sp', bold=True, color=PRIMARY, size_hint_y=None, height=dp(80)))
        self.e_in = themed_input("Email");
        self.p_in = themed_input("Password", pwd=True)
        l.add_widget(self.e_in);
        l.add_widget(self.p_in)
        btn = themed_button("LOGIN", PRIMARY, 60);
        btn.bind(on_press=self.do_login);
        l.add_widget(btn)
        s = Button(text="Sign Up", color=PRIMARY, background_color=(0, 0, 0, 0), font_size='18sp', underline=True)
        s.bind(on_press=lambda x: setattr(self.manager, 'current', 'signup'));
        l.add_widget(s);
        self.add_widget(l)

    def do_login(self, *args):
        u = db.query("SELECT * FROM users WHERE email=? AND password=?",
                     (self.e_in.text.strip().lower(), self.p_in.text), True)
        if u:
            if u['role'] == 'admin': self.manager.current = 'admin_screen'; return
            if not u['is_verified']: self.manager.temp_email = u['email']; self.manager.current = 'verify_email'; return
            table = "tutor_profiles" if u['role'] == 'tutor' else "student_profiles"
            p = db.query(f"SELECT status FROM {table} WHERE email=?", (u['email'],), True)
            if not p:
                target = f"{u['role']}_form"; self.manager.get_screen(target).user_email = u[
                    'email']; self.manager.current = target
            else:
                self.manager.get_screen(f"{u['role']}_portal").user_email = u[
                    'email']; self.manager.current = f"{u['role']}_portal"
        else:
            show_popup("Error", "Invalid Login")


class Signup(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        l = BoxLayout(orientation='vertical', padding=[dp(40), dp(20), dp(40), dp(40)], spacing=dp(15))
        set_rounded_panel(l, BG, 0)

        # LARGE BOLD TITLE
        l.add_widget(Label(text="SIGN UP", font_size='26sp', bold=True, color=PRIMARY, size_hint_y=None, height=dp(80)))

        self.e_in = themed_input("Email")
        self.p_in = themed_input("Password", pwd=True)
        self.r_in = themed_input("Referral Code (Optional)")

        # --- FIXED TOGGLE BOXES (Visual Feedback) ---
        rb = BoxLayout(size_hint_y=None, height=dp(55), spacing=dp(5))

        # Student Button
        self.s_btn = ToggleButton(
            text='Student', group='role', state='down',
            background_normal="", background_down="",
            background_color=PRIMARY, color=(1, 1, 1, 1), bold=True
        )

        # Tutor Button
        self.t_btn = ToggleButton(
            text='Tutor', group='role',
            background_normal="", background_down="",
            background_color=MUTED, color=(1, 1, 1, 1), bold=True
        )

        # Logic to swap colors when clicked
        self.s_btn.bind(on_press=self.update_toggle_colors)
        self.t_btn.bind(on_press=self.update_toggle_colors)

        rb.add_widget(self.s_btn)
        rb.add_widget(self.t_btn)

        # Add everything to layout
        for w in [self.e_in, self.p_in, rb, self.r_in]: l.add_widget(w)

        b = themed_button("REGISTER", SUCCESS, 60)
        b.bind(on_press=self.do_signup)
        l.add_widget(b)

        l.add_widget(Widget())  # Pushes everything to top
        self.add_widget(l)

    def update_toggle_colors(self, instance):
        """Changes button colors so you can see which one is selected."""
        if self.s_btn.state == 'down':
            self.s_btn.background_color = PRIMARY
            self.t_btn.background_color = MUTED
        else:
            self.s_btn.background_color = MUTED
            self.t_btn.background_color = PRIMARY

    def do_signup(self, *args):
        e, p = self.e_in.text.strip().lower(), self.p_in.text
        role = 'student' if self.s_btn.state == 'down' else 'tutor'

        if not e or not p:
            show_popup("Error", "Please fill Email and Password")
            return

        # 1. CHECK IF EMAIL ALREADY EXISTS
        existing = db.query("SELECT * FROM users WHERE email=?", (e,), True)
        if existing:
            show_popup("Account Exists", "This email is already registered. Please login or use another email.")
            return

        # 2. PROCEED IF EMAIL IS NEW
        code = generate_verification_code()
        ref = e[:3].upper() + str(random.randint(100, 999))

        success = db.query(
            "INSERT INTO users (email, password, role, verification_code, referral_code) VALUES (?,?,?,?,?)",
            (e, p, role, code, ref)
        )

        if success:
            send_verification_email_safe(e, code, lambda s: self.on_mail(s, e))
        else:
            show_popup("Error", "Database error. Please try again.")

    def on_mail(self, success, email):
        if success:
            self.manager.temp_email = email
            self.manager.current = 'verify_email'
            show_popup("Sent", "Check your email for the code.")
        else:
            show_popup("Error", "Could not send email. Check connection.")


class VerifyEmail(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        l = BoxLayout(orientation='vertical', padding=50, spacing=20);
        set_rounded_panel(l, BG, 0)
        self.c_in = themed_input("6-Digit Code");
        b = themed_button("VERIFY", SUCCESS, 55);
        b.bind(on_press=self.verify)
        l.add_widget(Label(text="Enter Email Code", color=TEXT, font_size='18sp'));
        l.add_widget(self.c_in);
        l.add_widget(b);
        self.add_widget(l)

    def verify(self, *args):
        e, c = getattr(self.manager, 'temp_email', ''), self.c_in.text.strip()
        if db.query("SELECT * FROM users WHERE email=? AND verification_code=?", (e, c), True):
            db.query("UPDATE users SET is_verified=1 WHERE email=?", (e,));
            show_popup("Done", "Login now");
            self.manager.current = 'login'


class AdminDashboard(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.l = BoxLayout(orientation='vertical', padding=10, spacing=10);
        set_rounded_panel(self.l, BG, 0)
        self.l.add_widget(
            Label(text="ADMIN PANEL", bold=True, color=PRIMARY, size_hint_y=None, height=50, font_size='22sp'))
        self.tp = TabbedPanel(do_default_tab=False);
        self.tp.tab_width = dp(85)
        self.t1 = TabbedPanelItem(text="Manage");
        self.gl_m = GridLayout(cols=1, spacing=10, size_hint_y=None);
        self.gl_m.bind(minimum_height=self.gl_m.setter('height'))
        c1 = BoxLayout(orientation='vertical', padding=5);
        set_rounded_panel(c1, (1, 1, 1, 1));
        self.sb = themed_input("Search User");
        self.sb.bind(text=lambda i, v: self.load_m(v.lower()));
        c1.add_widget(self.sb);
        s1 = ScrollView();
        s1.add_widget(self.gl_m);
        c1.add_widget(s1);
        self.t1.add_widget(c1)
        self.t2 = TabbedPanelItem(text="Verify");
        self.g2 = GridLayout(cols=1, spacing=10, size_hint_y=None);
        self.g2.bind(minimum_height=self.g2.setter('height'))
        c2 = BoxLayout();
        set_rounded_panel(c2, (1, 1, 1, 1));
        s2 = ScrollView();
        s2.add_widget(self.g2);
        c2.add_widget(s2);
        self.t2.add_widget(c2)
        self.t3 = TabbedPanelItem(text="Credits");
        self.g3 = GridLayout(cols=1, spacing=10, size_hint_y=None);
        self.g3.bind(minimum_height=self.g3.setter('height'))
        c3 = BoxLayout();
        set_rounded_panel(c3, (1, 1, 1, 1));
        s3 = ScrollView();
        s3.add_widget(self.g3);
        c3.add_widget(s3);
        self.t3.add_widget(c3)
        self.t4 = TabbedPanelItem(text="Offers");
        c4 = BoxLayout(orientation='vertical', padding=15, spacing=10);
        set_rounded_panel(c4, (0.2, 0.2, 0.2, 1))
        c4.add_widget(Label(text="Broadcast Message", color=(1, 1, 1, 1)));
        self.off_in = TextInput(hint_text="20% off", multiline=True, background_color=(0.9, 0.9, 0.9, 1));
        c4.add_widget(self.off_in)
        br = BoxLayout(size_hint_y=None, height=50, spacing=10);
        s_b = themed_button("To Students", (0.1, 0.5, 0.9, 1));
        t_b = themed_button("To Tutors", (0.5, 0.3, 0.8, 1))
        s_b.bind(on_press=lambda x: self.send_b('student'));
        t_b.bind(on_press=lambda x: self.send_b('tutor'));
        br.add_widget(s_b);
        br.add_widget(t_b);
        c3.add_widget(br);
        self.t4.add_widget(c4)
        self.tp.add_widget(self.t1);
        self.tp.add_widget(self.t2);
        self.tp.add_widget(self.t3);
        self.tp.add_widget(self.t4);
        self.l.add_widget(self.tp)
        footer = BoxLayout(size_hint_y=None, height=55, spacing=10);
        ref = themed_button("Refresh", SUCCESS);
        out = themed_button("Logout", DANGER)
        ref.bind(on_press=lambda x: self.on_enter());
        out.bind(on_press=lambda x: setattr(self.manager, 'current', 'login'));
        footer.add_widget(ref);
        footer.add_widget(out);
        self.l.add_widget(footer);
        self.add_widget(self.l)

    def on_enter(self):
        self.load_m(); self.load_v(); self.load_c()

    def send_b(self, r):
        txt = self.off_in.text.strip()
        if txt:
            db.query("INSERT INTO admin_broadcasts (target_role, message_text) VALUES (?,?)", (r, txt))
            self.off_in.text = ""
            show_popup("Done", "Sent")

    def load_m(self, q=""):
        self.gl_m.clear_widgets()
        for r, table in [('tutor', 'tutor_profiles'), ('student', 'student_profiles')]:
            sql = f"SELECT * FROM {table}";
            p = ()
            if q: sql += " WHERE LOWER(name) LIKE ? OR LOWER(email) LIKE ?"; p = (f"%{q}%", f"%{q}%")
            data = db.query(sql, p)
            for d in data:
                row = BoxLayout(size_hint_y=None, height=dp(70), padding=5, spacing=10);
                set_rounded_panel(row, (0.95, 0.95, 0.95, 1))
                row.add_widget(Label(text=f"{d['name']}\n({r})", color=(0, 0, 0, 1), font_size='11sp'))
                v_btn = themed_button("View", PRIMARY, 40);
                v_btn.bind(on_press=lambda x, dt=d: show_popup("User Details",
                                                               f"Email: {dt['email']}\nPhone: {dt['phone']}\nArea: {dt['area']}"))
                d_btn = themed_button("Del", DANGER, 40);
                d_btn.bind(
                    on_press=lambda x, e=d['email'], rl=r: [db.query(f"DELETE FROM {rl}_profiles WHERE email=?", (e,)),
                                                            self.load_m()]);
                row.add_widget(v_btn);
                row.add_widget(d_btn);
                self.gl_m.add_widget(row)

    def load_v(self):
        self.g2.clear_widgets()
        for r, table in [('tutor', 'tutor_profiles'), ('student', 'student_profiles')]:
            for p in db.query(f"SELECT * FROM {table} WHERE status='pending'"):
                row = BoxLayout(size_hint_y=None, height=dp(60), padding=5);
                set_rounded_panel(row, (0.9, 0.9, 0.9, 1));
                row.add_widget(Label(text=f"{p['name']} ({r})", color=(0, 0, 0, 1)))
                btn = themed_button("Approve", SUCCESS, 40);
                btn.bind(on_press=lambda x, e=p['email'], rl=r: [
                    db.query(f"UPDATE {rl}_profiles SET status='approved' WHERE email=?", (e,)), self.load_v()]);
                row.add_widget(btn);
                self.g2.add_widget(row)

    def load_c(self):
        self.g3.clear_widgets()
        for r in db.query("SELECT * FROM credit_purchases WHERE status!='approved'"):
            row = BoxLayout(size_hint_y=None, height=dp(70), padding=5);
            set_rounded_panel(row, (0.9, 0.9, 0.9, 1));
            row.add_widget(Label(text=f"{r['user_email']}\n{r['status']}", color=(0, 0, 0, 1), font_size='10sp'))
            btn = themed_button("Add 10", SUCCESS, 40);
            btn.bind(on_press=lambda x, rid=r['id'], e=r['user_email']: [
                db.query("UPDATE credit_purchases SET status='approved' WHERE id=?", (rid,)),
                db.query("UPDATE users SET credits=credits+10 WHERE email=?", (e,)), self.load_c()]);
            row.add_widget(btn);
            self.g3.add_widget(row)


class MyTutorApp(App):
    def build(self):
        sm = ScreenManager()
        sm.add_widget(Login(name='login'));
        sm.add_widget(Signup(name='signup'));
        sm.add_widget(VerifyEmail(name='verify_email'))
        sm.add_widget(StudentForm(name='student_form'));
        sm.add_widget(TutorForm(name='tutor_form'))
        sm.add_widget(StudentPortal(name='student_portal'));
        sm.add_widget(TutorPortal(name='tutor_portal'))
        sm.add_widget(AdminDashboard(name='admin_screen'))
        sm.add_widget(Screen(name='qr_scanner'))  # Placeholder
        return sm

    def on_start(self): db.setup_db()


if __name__ == '__main__':
    MyTutorApp().run()