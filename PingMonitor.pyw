import tkinter as tk
from tkinter import messagebox
import subprocess
import threading
import time
import json
import os
import platform

CONFIG_FILE = "ping_config.json"

# Paleta de colores - Modern Dark UI
BG_MAIN = "#0B0E14"
BG_SURFACE = "#131722"
BG_SURFACE_HOVER = "#1A202E"
BG_RACK = "#0E121B"
BG_INPUT = "#1C2230"
BORDER_SUBTLE = "#232A3B"
BORDER_RACK = "#2E374D"
BORDER_FOCUS = "#3B82F6"

TEXT_PRIMARY = "#F3F4F6"
TEXT_SECONDARY = "#8B949E"
TEXT_MUTED = "#57606A"

ACCENT_BLUE = "#3B82F6"
ACCENT_BLUE_GLOW = "#1D4ED8"
ACCENT_BLUE_HOVER = "#2563EB"
ACCENT_ORANGE = "#F59E0B"

LED_GREEN = "#10B981"
LED_GREEN_GLOW = "#065F46"
LED_GREEN_DIM = "#064E3B"

LED_RED = "#EF4444"
LED_RED_GLOW = "#7F1D1D"

LED_OFF = "#2D3343"
DANGER_FG = "#F87171"


def draw_rounded_rect(canvas, x1, y1, x2, y2, radius=12, **kwargs):
    """Dibuja un rectángulo con esquinas redondeadas suaves en un Canvas."""
    points = [
        x1 + radius, y1,
        x1 + radius, y1,
        x2 - radius, y1,
        x2 - radius, y1,
        x2, y1,
        x2, y1 + radius,
        x2, y1 + radius,
        x2, y2 - radius,
        x2, y2 - radius,
        x2, y2,
        x2 - radius, y2,
        x2 - radius, y2,
        x1 + radius, y2,
        x1 + radius, y2,
        x1, y2,
        x1, y2 - radius,
        x1, y2 - radius,
        x1, y1 + radius,
        x1, y1 + radius,
        x1, y1,
    ]
    return canvas.create_polygon(points, smooth=True, **kwargs)


class ModernPingMonitor:
    def __init__(self, root):
        self.root = root
        self.root.title("NetPulse - Rack & Ping Monitor")
        self.root.geometry("480x720")
        self.root.configure(bg=BG_MAIN)
        self.root.resizable(False, False)

        # Estado
        self.targets = self.load_config()
        self.status_map = {}
        self.latency_map = {}
        self.ping_interval = 2.0
        self.last_ping_time = time.time()
        self.blink_state = False
        self.blue_led_active = False
        self.running = True
        self.active_tab = "monitor"
        self.selected_index = None

        self.rack_widgets = []
        self.rack_links = []
        self.card_widgets = []

        self.build_ui()

        self.root.bind("<MouseWheel>", self._on_mousewheel)

        # Hilos en segundo plano
        threading.Thread(target=self.ping_loop, daemon=True).start()
        self.update_ui_loop()

    def load_config(self):
        base_dir = os.path.dirname(os.path.abspath(__file__))
        self.config_path = os.path.join(base_dir, CONFIG_FILE)

        if os.path.exists(self.config_path):
            try:
                with open(self.config_path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass

        # Los 3 primeros corresponden al Rack (Servidor Sup, Firewall, Servidor Inf)
        default_targets = [
            {"name": "Servidor Core (WAN)", "ip": "8.8.8.8"},
            {"name": "Firewall Perimetral", "ip": "1.1.1.1"},
            {"name": "Servidor Interno", "ip": "192.168.1.1"},
            {"name": "Switch Planta 1", "ip": "192.168.1.2"}
        ]
        self.save_config(default_targets)
        return default_targets

    def save_config(self, data=None):
        if data is not None:
            self.targets = data
        try:
            with open(self.config_path, "w", encoding="utf-8") as f:
                json.dump(self.targets, f, indent=4, ensure_ascii=False)
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo guardar la configuración:\n{e}")

    def build_ui(self):
        # --- CABECERA SUPERIOR ---
        top_bar = tk.Frame(self.root, bg=BG_MAIN)
        top_bar.pack(fill="x", padx=22, pady=(18, 10))

        title_box = tk.Frame(top_bar, bg=BG_MAIN)
        title_box.pack(side="left")

        tk.Label(title_box, text="NetPulse", bg=BG_MAIN, fg=TEXT_PRIMARY,
                 font=("Segoe UI", 15, "bold")).pack(anchor="w")
        tk.Label(title_box, text="Topología de Rack y Monitor ICMP", bg=BG_MAIN, fg=TEXT_SECONDARY,
                 font=("Segoe UI", 8)).pack(anchor="w")

        # --- CONTROL SEGMENTADO MODERNO ---
        nav_wrapper = tk.Frame(top_bar, bg=BG_SURFACE, padx=3, pady=3,
                               highlightbackground=BORDER_SUBTLE, highlightthickness=1)
        nav_wrapper.pack(side="right", pady=2)

        self.btn_tab_monitor = tk.Label(nav_wrapper, text="Monitor", font=("Segoe UI", 8, "bold"),
                                        padx=14, pady=5, cursor="hand2")
        self.btn_tab_monitor.pack(side="left")
        self.btn_tab_monitor.bind("<Button-1>", lambda e: self.switch_tab("monitor"))

        self.btn_tab_config = tk.Label(nav_wrapper, text="Ajustes", font=("Segoe UI", 8, "bold"),
                                       padx=14, pady=5, cursor="hand2")
        self.btn_tab_config.pack(side="left")
        self.btn_tab_config.bind("<Button-1>", lambda e: self.switch_tab("config"))

        # --- CONTENEDOR DE VISTAS ---
        self.content_area = tk.Frame(self.root, bg=BG_MAIN)
        self.content_area.pack(fill="both", expand=True, padx=20)

        self.view_monitor = tk.Frame(self.content_area, bg=BG_MAIN)
        self.build_monitor_view()

        self.view_config = tk.Frame(self.content_area, bg=BG_MAIN)
        self.build_config_view()

        # --- BARRA DE ESTADO INFERIOR ---
        self.build_status_bar()

        self.switch_tab("monitor")

    def switch_tab(self, tab_name):
        self.active_tab = tab_name
        if tab_name == "monitor":
            self.btn_tab_monitor.config(bg=BG_INPUT, fg=TEXT_PRIMARY)
            self.btn_tab_config.config(bg=BG_SURFACE, fg=TEXT_SECONDARY)
            self.view_config.pack_forget()
            self.view_monitor.pack(fill="both", expand=True)
        else:
            self.btn_tab_config.config(bg=BG_INPUT, fg=TEXT_PRIMARY)
            self.btn_tab_monitor.config(bg=BG_SURFACE, fg=TEXT_SECONDARY)
            self.view_monitor.pack_forget()
            self.view_config.pack(fill="both", expand=True)

    # =========================================================================
    # VISTA MONITOR (DIAGRAMA RACK + NODOS EXTRA)
    # =========================================================================
    def build_monitor_view(self):
        self.monitor_canvas = tk.Canvas(self.view_monitor, bg=BG_MAIN, highlightthickness=0)
        self.monitor_inner = tk.Frame(self.monitor_canvas, bg=BG_MAIN)

        self.monitor_inner.bind(
            "<Configure>",
            lambda e: self.monitor_canvas.configure(scrollregion=self.monitor_canvas.bbox("all"))
        )

        self.monitor_canvas.create_window((0, 0), window=self.monitor_inner, anchor="nw", width=440)
        self.monitor_canvas.pack(fill="both", expand=True)

        self.render_monitor_content()

    def _on_mousewheel(self, event):
        if self.active_tab == "monitor":
            self.monitor_canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    def render_monitor_content(self):
        for w in self.monitor_inner.winfo_children():
            w.destroy()

        self.rack_widgets = []
        self.rack_links = []
        self.card_widgets = []

        # 1. DIBUJAR EL DIAGRAMA DEL RACK (Pings 1, 2 y 3)
        rack_targets = self.targets[:3]
        self.draw_rack_diagram(rack_targets)

        # 2. LISTADO INFERIOR PARA EL RESTO DE PINGS (Ping 4 en adelante)
        extra_targets = self.targets[3:]
        if extra_targets:
            lbl_sec = tk.Label(self.monitor_inner, text="NODOS ADICIONALES", bg=BG_MAIN, fg=TEXT_SECONDARY,
                               font=("Segoe UI", 7, "bold"))
            lbl_sec.pack(anchor="w", padx=6, pady=(12, 4))

            for target in extra_targets:
                card_canvas = tk.Canvas(self.monitor_inner, width=432, height=60, bg=BG_MAIN, highlightthickness=0)
                card_canvas.pack(pady=4)

                bg_poly = draw_rounded_rect(card_canvas, 2, 2, 430, 58, radius=12,
                                            fill=BG_SURFACE, outline=BORDER_SUBTLE, width=1)

                card_canvas.create_text(18, 21, text=target["name"], anchor="w",
                                        fill=TEXT_PRIMARY, font=("Segoe UI", 9, "bold"))
                card_canvas.create_text(18, 40, text=target["ip"], anchor="w",
                                        fill=TEXT_SECONDARY, font=("Consolas", 8))

                status_txt = card_canvas.create_text(370, 30, text="...", anchor="e",
                                                     fill=TEXT_MUTED, font=("Consolas", 8))

                glow_oval = card_canvas.create_oval(388, 18, 412, 42, fill=BG_SURFACE, outline="")
                core_oval = card_canvas.create_oval(394, 24, 406, 36, fill=LED_OFF, outline="")

                card_canvas.bind("<Enter>", lambda e, c=card_canvas, p=bg_poly: c.itemconfig(p, fill=BG_SURFACE_HOVER))
                card_canvas.bind("<Leave>", lambda e, c=card_canvas, p=bg_poly: c.itemconfig(p, fill=BG_SURFACE))

                self.card_widgets.append({
                    "ip": target["ip"],
                    "canvas": card_canvas,
                    "glow": glow_oval,
                    "core": core_oval,
                    "status_txt": status_txt
                })

    def draw_rack_diagram(self, rack_targets):
        """Dibuja el gabinete de rack con 3 unidades: Servidor Sup, Firewall y Servidor Inf."""
        c = tk.Canvas(self.monitor_inner, width=432, height=368, bg=BG_MAIN, highlightthickness=0)
        c.pack(pady=(2, 4))

        # Chasis exterior del Rack
        draw_rounded_rect(c, 12, 6, 420, 362, radius=16, fill=BG_RACK, outline=BORDER_RACK, width=1.5)

        # Guías laterales metálicas del rack (rieles verticales con agujeros)
        c.create_line(28, 24, 28, 344, fill="#1E2536", width=2)
        c.create_line(404, 24, 404, 344, fill="#1E2536", width=2)
        for y_hole in range(30, 342, 16):
            c.create_rectangle(26, y_hole, 30, y_hole + 4, fill=BORDER_RACK, outline="")
            c.create_rectangle(402, y_hole, 406, y_hole + 4, fill=BORDER_RACK, outline="")

        # Etiqueta superior del Rack
        c.create_text(216, 20, text="RACK PRINCIPAL  •  42U", fill=TEXT_MUTED, font=("Consolas", 7, "bold"))

        # Coordenadas Y de los 3 módulos dentro del rack
        slot_specs = [
            {"y": 36,  "role": "SERVIDOR SUPERIOR", "type": "server"},
            {"y": 146, "role": "FIREWALL CENTRAL",  "type": "firewall"},
            {"y": 256, "role": "SERVIDOR INFERIOR", "type": "server"},
        ]

        # Líneas de enlace de red entre los módulos (en el centro del rack)
        link_1_2 = c.create_line(216, 118, 216, 146, fill=LED_OFF, width=2, dash=(4, 3))
        link_2_3 = c.create_line(216, 228, 216, 256, fill=LED_OFF, width=2, dash=(4, 3))
        self.rack_links = [(link_1_2, 0, 1), (link_2_3, 1, 2)]

        for idx, spec in enumerate(slot_specs):
            y1 = spec["y"]
            y2 = y1 + 82
            x1, x2 = 42, 390

            has_target = idx < len(rack_targets)
            t_name = rack_targets[idx]["name"] if has_target else f"Slot {idx + 1} sin asignar"
            t_ip = rack_targets[idx]["ip"] if has_target else "Configurar en Ajustes"

            # Caja del equipo en el rack
            outline_col = "#3B4763" if spec["type"] == "firewall" else BORDER_SUBTLE
            draw_rounded_rect(c, x1, y1, x2, y2, radius=10, fill=BG_SURFACE, outline=outline_col, width=1)

            # Dibujo vectorial del hardware a la izquierda
            if spec["type"] == "server":
                self._draw_server_icon(c, x1 + 14, y1 + 18)
            else:
                self._draw_firewall_icon(c, x1 + 14, y1 + 18)

            # Etiqueta de rol en rack
            role_color = ACCENT_ORANGE if spec["type"] == "firewall" else ACCENT_BLUE
            c.create_text(x1 + 78, y1 + 20, text=spec["role"], anchor="w",
                          fill=role_color, font=("Segoe UI", 7, "bold"))

            # Nombre configurado
            c.create_text(x1 + 78, y1 + 40, text=t_name, anchor="w",
                          fill=TEXT_PRIMARY if has_target else TEXT_MUTED, font=("Segoe UI", 10, "bold"))

            # IP configurada
            c.create_text(x1 + 78, y1 + 60, text=t_ip, anchor="w",
                          fill=TEXT_SECONDARY if has_target else TEXT_MUTED, font=("Consolas", 8))

            # Latencia
            status_txt = c.create_text(x2 - 44, y1 + 41, text="..." if has_target else "—", anchor="e",
                                       fill=TEXT_MUTED, font=("Consolas", 8))

            # LED con efecto Glow
            glow = c.create_oval(x2 - 34, y1 + 29, x2 - 10, y1 + 53, fill=BG_SURFACE, outline="")
            core = c.create_oval(x2 - 28, y1 + 35, x2 - 16, y1 + 47, fill=LED_OFF, outline="")

            if has_target:
                self.rack_widgets.append({
                    "ip": rack_targets[idx]["ip"],
                    "canvas": c,
                    "glow": glow,
                    "core": core,
                    "status_txt": status_txt
                })

    def _draw_server_icon(self, c, x, y):
        """Dibuja un icono minimalista de servidor rack de 2U con bahías de discos."""
        # Carcasa del servidor
        draw_rounded_rect(c, x, y, x + 50, y + 46, radius=6, fill="#192030", outline="#323D54", width=1)
        # Dos bandejas horizontales (2U)
        c.create_line(x + 4, y + 23, x + 46, y + 23, fill="#2A344A", width=1)
        # Rejillas de ventilación / bahías de disco
        for row_y in (y + 8, y + 30):
            for col_x in range(x + 8, x + 32, 6):
                c.create_line(col_x, row_y, col_x, row_y + 8, fill="#4B5A78", width=2)
            # Mini pilotos internos decorativos
            c.create_oval(x + 38, row_y + 2, x + 42, row_y + 6, fill="#3B82F6", outline="")

    def _draw_firewall_icon(self, c, x, y):
        """Dibuja un icono minimalista de Firewall (muro cortafuegos + escudo)."""
        draw_rounded_rect(c, x, y, x + 50, y + 46, radius=6, fill="#241B18", outline="#7C3AED" if False else "#92400E", width=1)
        # Patrón de ladrillos (muro de fuego)
        c.create_line(x + 6, y + 16, x + 44, y + 16, fill="#B45309", width=1)
        c.create_line(x + 6, y + 30, x + 44, y + 30, fill="#B45309", width=1)
        c.create_line(x + 25, y + 6, x + 25, y + 16, fill="#B45309", width=1)
        c.create_line(x + 16, y + 16, x + 16, y + 30, fill="#B45309", width=1)
        c.create_line(x + 34, y + 16, x + 34, y + 30, fill="#B45309", width=1)
        c.create_line(x + 25, y + 30, x + 25, y + 40, fill="#B45309", width=1)
        # Escudo central superpuesto
        shield_pts = [x + 25, y + 10, x + 36, y + 15, x + 34, y + 29, x + 25, y + 36, x + 16, y + 29, x + 14, y + 15]
        c.create_polygon(shield_pts, fill="#1E1B18", outline=ACCENT_ORANGE, width=1.5)

    # =========================================================================
    # VISTA CONFIGURACIÓN
    # =========================================================================
    def build_config_view(self):
        form_card = tk.Frame(self.view_config, bg=BG_SURFACE, padx=16, pady=14,
                             highlightbackground=BORDER_SUBTLE, highlightthickness=1)
        form_card.pack(fill="x", pady=(4, 10))

        tk.Label(form_card, text="AÑADIR / EDITAR HOST", bg=BG_SURFACE, fg=TEXT_SECONDARY,
                 font=("Segoe UI", 7, "bold")).pack(anchor="w", pady=(0, 8))

        fields_row = tk.Frame(form_card, bg=BG_SURFACE)
        fields_row.pack(fill="x")

        col1 = tk.Frame(fields_row, bg=BG_SURFACE)
        col1.pack(side="left", fill="x", expand=True, padx=(0, 6))
        tk.Label(col1, text="Nombre", bg=BG_SURFACE, fg=TEXT_SECONDARY, font=("Segoe UI", 8)).pack(anchor="w")
        self.entry_name = tk.Entry(col1, bg=BG_INPUT, fg=TEXT_PRIMARY, insertbackground=TEXT_PRIMARY,
                                   relief="flat", font=("Segoe UI", 9),
                                   highlightbackground=BORDER_SUBTLE, highlightthickness=1,
                                   highlightcolor=BORDER_FOCUS)
        self.entry_name.pack(fill="x", ipady=5, pady=(3, 0))

        col2 = tk.Frame(fields_row, bg=BG_SURFACE)
        col2.pack(side="left", fill="x", expand=True, padx=(6, 0))
        tk.Label(col2, text="Dirección IP / Dominio", bg=BG_SURFACE, fg=TEXT_SECONDARY, font=("Segoe UI", 8)).pack(anchor="w")
        self.entry_ip = tk.Entry(col2, bg=BG_INPUT, fg=TEXT_PRIMARY, insertbackground=TEXT_PRIMARY,
                                 relief="flat", font=("Consolas", 9),
                                 highlightbackground=BORDER_SUBTLE, highlightthickness=1,
                                 highlightcolor=BORDER_FOCUS)
        self.entry_ip.pack(fill="x", ipady=5, pady=(3, 0))

        btn_row = tk.Frame(form_card, bg=BG_SURFACE)
        btn_row.pack(fill="x", pady=(12, 0))

        btn_clear = tk.Label(btn_row, text="Limpiar", bg=BG_SURFACE, fg=TEXT_SECONDARY,
                             font=("Segoe UI", 8), padx=10, pady=5, cursor="hand2")
        btn_clear.pack(side="left")
        btn_clear.bind("<Button-1>", lambda e: self.clear_inputs())

        btn_save = tk.Label(btn_row, text="Guardar cambios", bg=ACCENT_BLUE, fg="white",
                            font=("Segoe UI", 8, "bold"), padx=14, pady=6, cursor="hand2")
        btn_save.pack(side="right")
        btn_save.bind("<Button-1>", lambda e: self.add_or_update_target())
        btn_save.bind("<Enter>", lambda e: btn_save.config(bg=ACCENT_BLUE_HOVER))
        btn_save.bind("<Leave>", lambda e: btn_save.config(bg=ACCENT_BLUE))

        tk.Label(self.view_config, text="ORDEN DE HOSTS (Los 3 primeros forman el Rack)",
                 bg=BG_MAIN, fg=TEXT_SECONDARY, font=("Segoe UI", 7, "bold")).pack(anchor="w", pady=(2, 6))

        self.config_list_frame = tk.Frame(self.view_config, bg=BG_MAIN)
        self.config_list_frame.pack(fill="both", expand=True)

        self.render_config_list()

    def render_config_list(self):
        for w in self.config_list_frame.winfo_children():
            w.destroy()

        rack_badges = ["RACK 1 • SRV SUP", "RACK 2 • FIREWALL", "RACK 3 • SRV INF"]

        for idx, t in enumerate(self.targets):
            is_sel = (self.selected_index == idx)
            bg_c = BG_INPUT if is_sel else BG_SURFACE
            border_c = ACCENT_BLUE if is_sel else BORDER_SUBTLE

            row = tk.Frame(self.config_list_frame, bg=bg_c, padx=12, pady=7,
                           highlightbackground=border_c, highlightthickness=1)
            row.pack(fill="x", pady=3)

            info = tk.Frame(row, bg=bg_c)
            info.pack(side="left", fill="x", expand=True)

            top_line = tk.Frame(info, bg=bg_c)
            top_line.pack(fill="x")

            lbl_n = tk.Label(top_line, text=t["name"], bg=bg_c, fg=TEXT_PRIMARY,
                             font=("Segoe UI", 9, "bold"), anchor="w")
            lbl_n.pack(side="left")

            if idx < 3:
                badge_fg = ACCENT_ORANGE if idx == 1 else ACCENT_BLUE
                lbl_b = tk.Label(top_line, text=f"  [{rack_badges[idx]}]", bg=bg_c, fg=badge_fg,
                                 font=("Consolas", 7, "bold"))
                lbl_b.pack(side="left")

            lbl_i = tk.Label(info, text=t["ip"], bg=bg_c, fg=TEXT_SECONDARY, font=("Consolas", 8), anchor="w")
            lbl_i.pack(fill="x")

            btn_del = tk.Label(row, text="✕", bg=bg_c, fg=TEXT_MUTED, font=("Segoe UI", 9, "bold"),
                               padx=6, pady=2, cursor="hand2")
            btn_del.pack(side="right")
            btn_del.bind("<Enter>", lambda e, b=btn_del: b.config(fg=DANGER_FG))
            btn_del.bind("<Leave>", lambda e, b=btn_del: b.config(fg=TEXT_MUTED))
            btn_del.bind("<Button-1>", lambda e, i=idx: self.delete_target(i))

            for widget in (row, info, top_line, lbl_n, lbl_i):
                widget.bind("<Button-1>", lambda e, i=idx: self.select_target(i))

    def select_target(self, idx):
        self.selected_index = idx
        target = self.targets[idx]
        self.entry_name.delete(0, tk.END)
        self.entry_name.insert(0, target["name"])
        self.entry_ip.delete(0, tk.END)
        self.entry_ip.insert(0, target["ip"])
        self.render_config_list()

    def clear_inputs(self):
        self.selected_index = None
        self.entry_name.delete(0, tk.END)
        self.entry_ip.delete(0, tk.END)
        self.render_config_list()

    def add_or_update_target(self):
        name = self.entry_name.get().strip()
        ip = self.entry_ip.get().strip()

        if not name or not ip:
            messagebox.showwarning("Datos incompletos", "Introduce un nombre y una dirección IP.")
            return

        if self.selected_index is not None and 0 <= self.selected_index < len(self.targets):
            self.targets[self.selected_index] = {"name": name, "ip": ip}
        else:
            self.targets.append({"name": name, "ip": ip})

        self.save_config()
        self.clear_inputs()
        self.render_monitor_content()

    def delete_target(self, idx):
        del self.targets[idx]
        if self.selected_index == idx:
            self.selected_index = None
        self.save_config()
        self.clear_inputs()
        self.render_monitor_content()

    # =========================================================================
    # BARRA INFERIOR (LED AZUL + MARCA DE TIEMPO)
    # =========================================================================
    def build_status_bar(self):
        footer = tk.Frame(self.root, bg=BG_MAIN)
        footer.pack(fill="x", side="bottom", padx=22, pady=(6, 16))

        pill = tk.Canvas(footer, width=432, height=34, bg=BG_MAIN, highlightthickness=0)
        pill.pack()

        draw_rounded_rect(pill, 1, 1, 431, 33, radius=10, fill=BG_SURFACE, outline=BORDER_SUBTLE, width=1)

        self.blue_glow = pill.create_oval(12, 10, 26, 24, fill=BG_SURFACE, outline="")
        self.blue_core = pill.create_oval(15, 13, 23, 21, fill=LED_OFF, outline="")

        self.status_canvas = pill
        self.timestamp_text = pill.create_text(34, 17, text="Último ping: hace 0.0s", anchor="w",
                                               fill=TEXT_SECONDARY, font=("Segoe UI", 8))

        pill.create_text(416, 17, text="● EN VIVO", anchor="e",
                         fill=TEXT_MUTED, font=("Segoe UI", 7, "bold"))

    # =========================================================================
    # LÓGICA DE PING Y ACTUALIZACIÓN VISUAL
    # =========================================================================
    def execute_ping(self, host):
        is_win = platform.system().lower() == "windows"
        param = "-n" if is_win else "-c"
        timeout_param = "-w" if is_win else "-W"
        timeout_val = "1000" if is_win else "1"

        command = ["ping", param, "1", timeout_param, timeout_val, host]

        startupinfo = None
        if is_win:
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW

        start_t = time.perf_counter()
        try:
            res = subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 startupinfo=startupinfo)
            elapsed_ms = int((time.perf_counter() - start_t) * 1000)
            return res.returncode == 0, elapsed_ms
        except Exception:
            return False, None

    def ping_loop(self):
        while self.running:
            current_targets = list(self.targets)
            if current_targets:
                self.blue_led_active = True

                threads = []
                for target in current_targets:
                    ip = target["ip"]
                    t = threading.Thread(target=self._ping_worker, args=(ip,))
                    threads.append(t)
                    t.start()

                for t in threads:
                    t.join()

                self.last_ping_time = time.time()
                time.sleep(0.25)
                self.blue_led_active = False

            time.sleep(self.ping_interval)

    def _ping_worker(self, ip):
        is_up, latency = self.execute_ping(ip)
        self.status_map[ip] = is_up
        self.latency_map[ip] = latency if is_up else None

    def _update_led_item(self, item):
        ip = item["ip"]
        status = self.status_map.get(ip, None)
        latency = self.latency_map.get(ip, None)
        c = item["canvas"]

        if status is True:
            if self.blink_state:
                c.itemconfig(item["core"], fill=LED_GREEN)
                c.itemconfig(item["glow"], fill=LED_GREEN_GLOW)
            else:
                c.itemconfig(item["core"], fill=LED_GREEN_DIM)
                c.itemconfig(item["glow"], fill=BG_SURFACE)
            c.itemconfig(item["status_txt"], text=f"{latency} ms" if latency else "ONLINE", fill=LED_GREEN)
        elif status is False:
            c.itemconfig(item["core"], fill=LED_RED)
            c.itemconfig(item["glow"], fill=LED_RED_GLOW)
            c.itemconfig(item["status_txt"], text="TIMEOUT", fill=LED_RED)
        else:
            c.itemconfig(item["core"], fill=LED_OFF)
            c.itemconfig(item["glow"], fill=BG_SURFACE)
            c.itemconfig(item["status_txt"], text="...", fill=TEXT_MUTED)

    def update_ui_loop(self):
        if not self.running:
            return

        self.blink_state = not self.blink_state

        # Actualizar los 3 equipos del Rack
        for item in self.rack_widgets:
            self._update_led_item(item)

        # Actualizar líneas de enlace del rack según estado de los nodos conectados
        if self.rack_widgets:
            c = self.rack_widgets[0]["canvas"]
            for link_id, idx_a, idx_b in self.rack_links:
                if idx_a < len(self.rack_widgets) and idx_b < len(self.rack_widgets):
                    st_a = self.status_map.get(self.rack_widgets[idx_a]["ip"], None)
                    st_b = self.status_map.get(self.rack_widgets[idx_b]["ip"], None)
                    if st_a is True and st_b is True:
                        c.itemconfig(link_id, fill=LED_GREEN_DIM)
                    elif st_a is False or st_b is False:
                        c.itemconfig(link_id, fill=LED_RED_GLOW)
                    else:
                        c.itemconfig(link_id, fill=LED_OFF)

        # Actualizar tarjetas adicionales
        for card in self.card_widgets:
            self._update_led_item(card)

        # LED azul inferior
        if self.blue_led_active:
            self.status_canvas.itemconfig(self.blue_core, fill=ACCENT_BLUE)
            self.status_canvas.itemconfig(self.blue_glow, fill=ACCENT_BLUE_GLOW)
        else:
            self.status_canvas.itemconfig(self.blue_core, fill=LED_OFF)
            self.status_canvas.itemconfig(self.blue_glow, fill=BG_SURFACE)

        elapsed = time.time() - self.last_ping_time
        self.status_canvas.itemconfig(self.timestamp_text, text=f"Último ping: hace {elapsed:.1f}s")

        self.root.after(250, self.update_ui_loop)


if __name__ == "__main__":
    root = tk.Tk()
    app = ModernPingMonitor(root)
    root.mainloop()