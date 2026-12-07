import hashlib
import os
import sqlite3
from collections import defaultdict
from datetime import date

import flet as ft

DB_FILE = "biashara.db"
SARAFU = "TZS"


# ------------------------------------------------------------------
# DATABASE
# ------------------------------------------------------------------
def db():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with db() as c:
        c.execute(
            """CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                business_name TEXT NOT NULL,
                salt BLOB NOT NULL,
                password_hash BLOB NOT NULL
            )"""
        )
        c.execute(
            """CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                type TEXT NOT NULL,          -- 'mapato' au 'matumizi'
                description TEXT NOT NULL,
                amount REAL NOT NULL,
                tdate TEXT NOT NULL,         -- YYYY-MM-DD
                FOREIGN KEY (user_id) REFERENCES users(id)
            )"""
        )


def hash_password(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 200_000)


def register_user(username, business_name, password):
    salt = os.urandom(16)
    try:
        with db() as c:
            c.execute(
                "INSERT INTO users (username, business_name, salt, password_hash) VALUES (?,?,?,?)",
                (username, business_name, salt, hash_password(password, salt)),
            )
        return True
    except sqlite3.IntegrityError:
        return False


def login_user(username, password):
    with db() as c:
        row = c.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
    if row and hash_password(password, row["salt"]) == row["password_hash"]:
        return dict(row)
    return None


def add_transaction(user_id, ttype, desc, amount, tdate):
    with db() as c:
        c.execute(
            "INSERT INTO transactions (user_id,type,description,amount,tdate) VALUES (?,?,?,?,?)",
            (user_id, ttype, desc, amount, tdate),
        )


def delete_transaction(user_id, tid):
    with db() as c:
        c.execute("DELETE FROM transactions WHERE id=? AND user_id=?", (tid, user_id))


def get_transactions(user_id):
    with db() as c:
        return c.execute(
            "SELECT * FROM transactions WHERE user_id=? ORDER BY tdate DESC, id DESC",
            (user_id,),
        ).fetchall()


def fmt(n):
    return f"{n:,.0f} {SARAFU}"


# ------------------------------------------------------------------
# UI
# ------------------------------------------------------------------
def main(page: ft.Page):
    init_db()
    page.title = "Mfumo wa Faida na Hasara"
    page.scroll = ft.ScrollMode.AUTO
    page.padding = 20
    page.theme_mode = ft.ThemeMode.LIGHT

    state = {"user": None, "mode": "login"}

    # ---------------- AUTH VIEW ----------------
    def show_auth():
        page.clean()
        is_login = state["mode"] == "login"

        username = ft.TextField(label="Jina la mtumiaji", width=320)
        business = ft.TextField(label="Jina la biashara", width=320, visible=not is_login)
        password = ft.TextField(
            label="Nenosiri", password=True, can_reveal_password=True, width=320
        )
        confirm = ft.TextField(
            label="Thibitisha nenosiri",
            password=True,
            can_reveal_password=True,
            width=320,
            visible=not is_login,
        )
        msg = ft.Text("", color=ft.Colors.RED)

        def submit(e):
            u = username.value.strip()
            p = password.value
            if not u or not p:
                msg.value = "Jaza jina la mtumiaji na nenosiri."
                page.update()
                return

            if is_login:
                user = login_user(u, p)
                if user:
                    state["user"] = user
                    show_dashboard()
                else:
                    msg.value = "Jina au nenosiri si sahihi."
                    page.update()
            else:
                b = business.value.strip()
                if not b:
                    msg.value = "Weka jina la biashara."
                elif len(p) < 6:
                    msg.value = "Nenosiri liwe na angalau herufi 6."
                elif p != confirm.value:
                    msg.value = "Manenosiri hayalingani."
                elif not register_user(u, b, p):
                    msg.value = "Jina hili la mtumiaji tayari linatumika."
                else:
                    state["mode"] = "login"
                    show_auth()
                    return
                page.update()

        def switch(e):
            state["mode"] = "register" if is_login else "login"
            show_auth()

        page.add(
            ft.Column(
                [
                    ft.Icon(ft.Icons.STOREFRONT, size=60, color=ft.Colors.BLUE),
                    ft.Text(
                        "Mfumo wa Faida na Hasara",
                        size=26,
                        weight=ft.FontWeight.BOLD,
                    ),
                    ft.Text("Ingia" if is_login else "Jisajili", size=20),
                    username,
                    business,
                    password,
                    confirm,
                    msg,
                    ft.Button(
                        "Ingia" if is_login else "Jisajili", on_click=submit, width=320
                    ),
                    ft.TextButton(
                        "Huna akaunti? Jisajili" if is_login else "Una akaunti? Ingia",
                        on_click=switch,
                    ),
                ],
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            )
        )
        page.update()

    # ---------------- DASHBOARD ----------------
    def show_dashboard():
        page.clean()
        user = state["user"]

        ttype = ft.Dropdown(
            label="Aina",
            width=160,
            value="mapato",
            options=[
                ft.dropdown.Option("mapato", "Mapato (Mauzo)"),
                ft.dropdown.Option("matumizi", "Matumizi (Gharama)"),
            ],
        )
        desc = ft.TextField(label="Maelezo (mf. mauzo ya unga)", width=260)
        amount = ft.TextField(
            label=f"Kiasi ({SARAFU})",
            width=160,
            keyboard_type=ft.KeyboardType.NUMBER,
        )
        tdate = ft.TextField(label="Tarehe (YYYY-MM-DD)", width=180, value=str(date.today()))
        form_msg = ft.Text("", color=ft.Colors.RED)

        summary_row = ft.Row(wrap=True, spacing=15)
        monthly_table = ft.DataTable(
            columns=[
                ft.DataColumn(ft.Text("Mwezi")),
                ft.DataColumn(ft.Text("Mapato"), numeric=True),
                ft.DataColumn(ft.Text("Matumizi"), numeric=True),
                ft.DataColumn(ft.Text("Faida/Hasara"), numeric=True),
            ],
            rows=[],
        )
        tx_table = ft.DataTable(
            columns=[
                ft.DataColumn(ft.Text("Tarehe")),
                ft.DataColumn(ft.Text("Aina")),
                ft.DataColumn(ft.Text("Maelezo")),
                ft.DataColumn(ft.Text("Kiasi"), numeric=True),
                ft.DataColumn(ft.Text("")),
            ],
            rows=[],
        )

        def card(title, value, color, icon):
            return ft.Container(
                content=ft.Column(
                    [
                        ft.Row([ft.Icon(icon, color=color), ft.Text(title)]),
                        ft.Text(value, size=22, weight=ft.FontWeight.BOLD, color=color),
                    ]
                ),
                padding=15,
                width=240,
                border=ft.Border.all(1, color),
                border_radius=10,
            )

        def refresh():
            rows = get_transactions(user["id"])
            mapato = sum(r["amount"] for r in rows if r["type"] == "mapato")
            matumizi = sum(r["amount"] for r in rows if r["type"] == "matumizi")
            net = mapato - matumizi

            if net > 0:
                status, col, ic = "FAIDA", ft.Colors.GREEN, ft.Icons.TRENDING_UP
            elif net < 0:
                status, col, ic = "HASARA", ft.Colors.RED, ft.Icons.TRENDING_DOWN
            else:
                status, col, ic = "SAWA (hakuna faida wala hasara)", ft.Colors.GREY, ft.Icons.REMOVE

            summary_row.controls = [
                card("Jumla ya Mapato", fmt(mapato), ft.Colors.BLUE, ft.Icons.ARROW_DOWNWARD),
                card("Jumla ya Matumizi", fmt(matumizi), ft.Colors.ORANGE, ft.Icons.ARROW_UPWARD),
                card(status, fmt(abs(net)), col, ic),
            ]
            if mapato > 0:
                margin = net / mapato * 100
                summary_row.controls.append(
                    card("Asilimia ya faida", f"{margin:.1f}%", col, ft.Icons.PERCENT)
                )

            # Muhtasari wa kila mwezi
            months = defaultdict(lambda: {"mapato": 0.0, "matumizi": 0.0})
            for r in rows:
                months[r["tdate"][:7]][r["type"]] += r["amount"]
            monthly_table.rows = []
            for m in sorted(months, reverse=True):
                d = months[m]
                n = d["mapato"] - d["matumizi"]
                monthly_table.rows.append(
                    ft.DataRow(
                        cells=[
                            ft.DataCell(ft.Text(m)),
                            ft.DataCell(ft.Text(fmt(d["mapato"]))),
                            ft.DataCell(ft.Text(fmt(d["matumizi"]))),
                            ft.DataCell(
                                ft.Text(
                                    ("Faida " if n >= 0 else "Hasara ") + fmt(abs(n)),
                                    color=ft.Colors.GREEN if n >= 0 else ft.Colors.RED,
                                    weight=ft.FontWeight.BOLD,
                                )
                            ),
                        ]
                    )
                )

            # Orodha ya miamala
            tx_table.rows = []
            for r in rows:
                is_in = r["type"] == "mapato"
                tx_table.rows.append(
                    ft.DataRow(
                        cells=[
                            ft.DataCell(ft.Text(r["tdate"])),
                            ft.DataCell(
                                ft.Text(
                                    "Mapato" if is_in else "Matumizi",
                                    color=ft.Colors.GREEN if is_in else ft.Colors.RED,
                                )
                            ),
                            ft.DataCell(ft.Text(r["description"])),
                            ft.DataCell(ft.Text(fmt(r["amount"]))),
                            ft.DataCell(
                                ft.IconButton(
                                    ft.Icons.DELETE,
                                    icon_color=ft.Colors.RED,
                                    tooltip="Futa",
                                    on_click=lambda e, tid=r["id"]: remove(tid),
                                )
                            ),
                        ]
                    )
                )
            page.update()

        def remove(tid):
            delete_transaction(user["id"], tid)
            refresh()

        def save(e):
            form_msg.color = ft.Colors.RED
            try:
                amt = float(amount.value.replace(",", ""))
                if amt <= 0:
                    raise ValueError
            except ValueError:
                form_msg.value = "Weka kiasi sahihi kinachozidi 0."
                page.update()
                return
            try:
                date.fromisoformat(tdate.value.strip())
            except ValueError:
                form_msg.value = "Tarehe iwe katika muundo YYYY-MM-DD."
                page.update()
                return
            if not desc.value.strip():
                form_msg.value = "Weka maelezo."
                page.update()
                return

            add_transaction(
                user["id"], ttype.value, desc.value.strip(), amt, tdate.value.strip()
            )
            desc.value = ""
            amount.value = ""
            form_msg.color = ft.Colors.GREEN
            form_msg.value = "Imehifadhiwa."
            refresh()

        def logout(e):
            state["user"] = None
            state["mode"] = "login"
            show_auth()

        page.add(
            ft.Row(
                [
                    ft.Column(
                        [
                            ft.Text(user["business_name"], size=26, weight=ft.FontWeight.BOLD),
                            ft.Text(f"Karibu, {user['username']}"),
                        ]
                    ),
                    ft.OutlinedButton("Toka", icon=ft.Icons.LOGOUT, on_click=logout),
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            ),
            ft.Divider(),
            summary_row,
            ft.Divider(),
            ft.Text("Ongeza Muamala", size=18, weight=ft.FontWeight.BOLD),
            ft.Row([ttype, desc, amount, tdate], wrap=True),
            ft.Button("Hifadhi", icon=ft.Icons.SAVE, on_click=save),
            form_msg,
            ft.Divider(),
            ft.Text("Muhtasari wa Kila Mwezi", size=18, weight=ft.FontWeight.BOLD),
            ft.Row([monthly_table], scroll=ft.ScrollMode.AUTO),
            ft.Divider(),
            ft.Text("Miamala Yote", size=18, weight=ft.FontWeight.BOLD),
            ft.Row([tx_table], scroll=ft.ScrollMode.AUTO),
        )
        refresh()

    show_auth()


ft.run(main)
